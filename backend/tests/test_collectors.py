from collections.abc import AsyncIterator, Iterable
from datetime import date
from typing import Any
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.collectors.base import NormalizedTournament, RawItem, TransientFetchError
from app.collectors.duplicates import same_venue, title_similarity
from app.collectors.pipeline import SourceNotAllowed, collect
from app.collectors.synthetic import SourceA, SourceB, ensure_synthetic_sources
from app.core.clock import kst_today
from app.core.config import Settings
from app.core.database import get_session
from app.main import create_app
from app.modules.admin.models import AuditLog
from app.modules.sources.models import CollectionRun, SourceRecord
from app.modules.tournaments.models import MergeCandidate, Tournament

ADMIN = {"X-ShuttleOne-Admin": "1"}


class FakeSource:
    source_code = "demo-a"
    is_synthetic = True

    def __init__(self, *items: dict[str, Any], failures: int = 0) -> None:
        self.items = items
        self.failures = failures

    async def fetch(self) -> Iterable[RawItem]:
        if self.failures:
            self.failures -= 1
            raise TransientFetchError
        return self.items

    def normalize(self, raw: RawItem) -> NormalizedTournament:
        return NormalizedTournament(**raw)


class OtherFakeSource(FakeSource):
    source_code = "demo-b"


def item(external_id: str = "1", **changes: Any) -> dict[str, Any]:
    base = {
        "external_id": external_id,
        "title": "[데모] 봄바람 대회",
        "region_code": "busan",
        "venue": "가상체육관",
        "start_date": date(2027, 5, 8),
        "end_date": date(2027, 5, 9),
    }
    return base | changes


async def no_sleep(_: float) -> None:
    pass


@pytest.fixture
async def db(session: AsyncSession) -> AsyncSession:
    await ensure_synthetic_sources(session)
    await session.commit()
    return session


@pytest.fixture
async def api(settings: Settings, db: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app(settings.model_copy(update={"local_admin": True}))
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[kst_today] = lambda: date(2027, 3, 10)
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://localhost/api/v1", headers=ADMIN
    ) as client:
        yield client


def counts(run: CollectionRun) -> tuple[str, int, int, int, int]:
    return run.status, run.created, run.updated, run.unchanged, run.failed


async def count(session: AsyncSession, model: type[Any]) -> int:
    return await session.scalar(select(func.count()).select_from(model)) or 0


async def test_fixtures_import_once_however_often_they_run(db: AsyncSession) -> None:
    assert counts(await collect(db, SourceA())) == ("SUCCEEDED", 4, 0, 0, 0)
    # One item ends before it starts. The others are still stored.
    assert counts(await collect(db, SourceB())) == ("PARTIAL", 3, 0, 0, 1)
    assert counts(await collect(db, SourceA())) == ("SUCCEEDED", 0, 0, 4, 0)
    assert counts(await collect(db, SourceB())) == ("PARTIAL", 0, 0, 3, 1)
    assert await count(db, Tournament) == await count(db, SourceRecord) == 7


async def test_change_updates_the_same_tournament_and_keeps_known_values(
    db: AsyncSession,
) -> None:
    await collect(db, FakeSource(item()))
    before = await db.scalar(select(Tournament.id))
    run = await collect(db, FakeSource(item(venue=None, end_date=date(2027, 5, 10))))
    assert counts(run) == ("SUCCEEDED", 0, 1, 0, 0)
    tournament = (await db.scalars(select(Tournament))).one()
    assert tournament.id == before
    assert tournament.end_date == date(2027, 5, 10)
    assert tournament.venue == "가상체육관"


async def test_rejected_item_does_not_disturb_the_stored_one(db: AsyncSession) -> None:
    await collect(db, FakeSource(item()))
    # The title breaks a database rule, which validation does not know about.
    run = await collect(db, FakeSource(item(title="표시 없음"), item("2", title="[데모] 다른")))
    assert counts(run) == ("PARTIAL", 1, 0, 0, 1)
    titles = set(await db.scalars(select(Tournament.title)))
    assert titles == {"[데모] 봄바람 대회", "[데모] 다른"}
    assert counts(await collect(db, FakeSource(item()))) == ("SUCCEEDED", 0, 0, 1, 0)


async def test_temporary_failure_is_retried_within_a_limit(db: AsyncSession) -> None:
    run = await collect(db, FakeSource(item(), failures=2), sleep=no_sleep)
    assert (run.status, run.retries) == ("SUCCEEDED", 2)
    run = await collect(db, FakeSource(item(), failures=3), sleep=no_sleep)
    assert (run.status, run.retries, run.error_class) == ("FAILED", 2, "TransientFetchError")


async def test_one_broken_source_leaves_the_list_working(
    api: AsyncClient, db: AsyncSession
) -> None:
    class Broken(FakeSource):
        async def fetch(self) -> Iterable[RawItem]:
            raise RuntimeError("private detail")

    await collect(db, OtherFakeSource(item()))
    run = await collect(db, Broken())
    assert (run.status, run.error_class) == ("FAILED", "RuntimeError")
    assert (await api.get("/tournaments")).json()["total"] == 1
    logged = (await api.get("/admin/collection-runs")).json()
    assert {entry["status"] for entry in logged} == {"SUCCEEDED", "FAILED"}
    assert "private detail" not in str(logged)


async def test_overlapping_run_is_skipped(db: AsyncSession, engine: AsyncEngine) -> None:
    async with engine.connect() as other:
        await other.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended('collect:demo-a', 0))")
        )
        run = await collect(db, FakeSource(item()))
    assert counts(run) == ("SKIPPED", 0, 0, 0, 0)


async def test_unapproved_provider_is_never_contacted(db: AsyncSession) -> None:
    class Real(FakeSource):
        source_code = "sponet"
        is_synthetic = False

        async def fetch(self) -> Iterable[RawItem]:
            raise AssertionError("must not be called")

    with pytest.raises(SourceNotAllowed):
        await collect(db, Real())
    assert await count(db, CollectionRun) == 0


@pytest.mark.parametrize(
    ("first", "second", "similar"),
    [
        ("제3회 부산 갈매기 배드민턴대회", "2027 부산광역시 갈매기 배드민턴 대회", True),
        ("부산 갈매기 배드민턴대회", "부산 등대 배드민턴대회", False),
        ("전국 배드민턴대회", "제2회 배드민턴대회", False),  # nothing left to compare
    ],
)
def test_title_similarity(first: str, second: str, similar: bool) -> None:
    assert (title_similarity(first, second) >= 75) is similar
    assert title_similarity(first, second) == title_similarity(second, first)


def test_venue_comparison() -> None:
    assert same_venue("부산 체육관", "부산체육관")
    assert not same_venue(None, None)


async def test_only_cross_source_overlaps_become_candidates(db: AsyncSession) -> None:
    await collect(db, FakeSource(item("1"), item("2")))
    assert await count(db, MergeCandidate) == 0  # one source does not repeat itself
    later = item("3", start_date=date(2027, 6, 5), end_date=date(2027, 6, 6))
    elsewhere = item("4", region_code="jeju")
    await collect(db, OtherFakeSource(later, elsewhere))
    assert await count(db, MergeCandidate) == 0
    await collect(db, OtherFakeSource(item("5")))
    assert await count(db, MergeCandidate) == 2


async def pending(api: AsyncClient) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = (await api.get("/admin/merge-candidates")).json()
    return result


async def test_two_become_one_only_after_approval_and_can_be_undone(
    api: AsyncClient, db: AsyncSession
) -> None:
    await collect(db, SourceA())
    await collect(db, SourceB())
    query = {"q": "갈매기"}
    assert (await api.get("/tournaments", params=query)).json()["total"] == 2

    (candidate,) = [c for c in await pending(api) if "갈매기" in c["tournaments"][0]["title"]]
    (dolphin,) = [c for c in await pending(api) if c["id"] != candidate["id"]]
    statuses = {t["status_override"] for t in dolphin["tournaments"]}
    assert statuses == {"CANCELLED", None}
    keep, hidden = sorted(candidate["tournaments"], key=lambda t: -t["division_count"])
    url = f"/admin/merge-candidates/{candidate['id']}"
    assert (await api.post(f"{url}/approve", json={"keep_id": keep["id"]})).status_code == 204

    page = (await api.get("/tournaments", params=query)).json()
    assert [entry["id"] for entry in page["items"]] == [keep["id"]]
    detail = (await api.get(f"/tournaments/{hidden['id']}")).json()  # the old link still works
    assert detail["id"] == keep["id"]
    assert {source["name"] for source in detail["sources"]} == {"가상 출처 가", "가상 출처 나"}
    assert detail["conflicts"] == [
        {"field": "registration_close_on", "source": "가상 출처 나", "value": "2027-04-18"}
    ]

    # Another import neither splits them nor asks again.
    await collect(db, SourceA())
    await collect(db, SourceB())
    assert (await api.get("/tournaments", params=query)).json()["total"] == 1

    assert (await api.post(f"{url}/reject")).status_code == 409
    assert (await api.post(f"{url}/reopen")).status_code == 204
    assert (await api.get("/tournaments", params=query)).json()["total"] == 2
    actions = set(await db.scalars(select(AuditLog.action)))
    assert actions == {"merge.approve", "merge.reopen"}


async def test_rejected_pair_is_not_proposed_again(api: AsyncClient, db: AsyncSession) -> None:
    await collect(db, FakeSource(item()))
    await collect(db, OtherFakeSource(item()))
    (candidate,) = await pending(api)
    assert (await api.post(f"/admin/merge-candidates/{candidate['id']}/reject")).status_code == 204
    await collect(db, OtherFakeSource(item(organizer="가상 운영단")))
    assert await pending(api) == []
    assert (await api.get("/tournaments")).json()["total"] == 2


async def test_three_sources_never_form_a_chain(api: AsyncClient, db: AsyncSession) -> None:
    class Third(FakeSource):
        source_code = "demo"

    for source in (FakeSource, OtherFakeSource, Third):
        await collect(db, source(item()))
    ids = list(
        await db.scalars(
            select(Tournament.id)
            .join(Tournament.source_links)
            .join(SourceRecord)
            .order_by(SourceRecord.observed_at)
        )
    )
    by_pair = {frozenset(UUID(t["id"]) for t in c["tournaments"]): c for c in await pending(api)}
    a, b, c = ids

    async def approve(first: UUID, second: UUID, keep: UUID) -> int:
        candidate = by_pair[frozenset((first, second))]
        response = await api.post(
            f"/admin/merge-candidates/{candidate['id']}/approve", json={"keep_id": str(keep)}
        )
        return response.status_code

    assert await approve(a, b, keep=a) == 204
    assert await approve(a, c, keep=c) == 409  # a already holds b
    assert await approve(b, c, keep=b) == 204  # b stands for a
    assert await approve(a, c, keep=a) == 204  # already joined, only recorded
    assert (await api.get("/tournaments")).json()["total"] == 1
    db.expire_all()
    merged = {t.id: t.merged_into_id for t in await db.scalars(select(Tournament))}
    assert merged == {a: None, b: a, c: a}


async def test_retry_runs_one_source_and_is_audited(api: AsyncClient, db: AsyncSession) -> None:
    response = await api.post("/admin/sources/demo-a/retry")
    assert response.json()["created"] == 4
    assert (await api.post("/admin/sources/bkplay/retry")).status_code == 409
    assert list(await db.scalars(select(AuditLog.target))) == ["source:demo-a"]
    listed = {s["code"]: s for s in (await api.get("/admin/sources")).json()}
    assert listed["demo-a"]["can_collect"] is True
    assert listed["bkplay"]["can_collect"] is False


async def test_admin_is_closed_by_default_and_to_other_websites(
    api: AsyncClient, client: AsyncClient
) -> None:
    assert (await client.get("/api/v1/admin/sources", headers=ADMIN)).status_code == 404
    url = "/admin/sources/demo-a/retry"
    assert (await api.post(url, headers={"X-ShuttleOne-Admin": ""})).status_code == 403
    assert (await api.post(url, headers={"Host": "evil.example"})).status_code == 403
