"""Statistics API and schedule. Every number here is invented."""

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.schedule import due_sources
from app.collectors.synthetic import ensure_synthetic_sources
from app.core.config import DataMode, Environment, Settings, get_settings
from app.core.database import get_session
from app.demo.statistics import load_statistics
from app.main import create_app
from app.modules.players.models import AthleteStatistic, DistrictStatistic
from app.modules.sources.models import CollectionRun, DatasetRelease, PolicyStatus, Source

URL = "/api/v1/players/statistics"
NOW = datetime(2026, 12, 27, 12, tzinfo=UTC)


def app_client(settings: Settings, session: AsyncSession) -> AsyncClient:
    app = create_app(settings)
    app.dependency_overrides[get_session] = lambda: session
    return AsyncClient(transport=ASGITransport(app), base_url="http://test")


@pytest.fixture
async def live(settings: Settings, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    values = {"data_mode": DataMode.LIVE}
    async with app_client(settings.model_copy(update=values), session) as client:
        yield client


async def add_release(session: AsyncSession, code: str, day: date) -> DatasetRelease:
    source_id = await session.scalar(select(Source.id).where(Source.code == code))
    assert source_id is not None
    release = DatasetRelease(
        id=uuid4(), source_id=source_id, modified_on=day, file_sha256=uuid4().hex, row_count=1
    )
    session.add(release)
    await session.flush()
    return release


async def add_years(
    session: AsyncSession, release: DatasetRelease, *rows: tuple[int, str, int, int]
) -> None:
    session.add_all(
        AthleteStatistic(
            source_id=release.source_id,
            release_id=release.id,
            sport="배드민턴",
            category="PLAYER",
            year=year,
            region_label=label,
            male_count=male,
            female_count=female,
            person_count=male + female,
        )
        for year, label, male, female in rows
    )
    await session.flush()


async def add_districts(
    session: AsyncSession, release: DatasetRelease, *rows: tuple[str, str, int, int, int | None]
) -> None:
    session.add_all(
        DistrictStatistic(
            release_id=release.id,
            province_label=province,
            district_label=district,
            player_count=male + female,
            male_count=male,
            female_count=female,
            age_counts={"10": male, "20": female},
            club_count=clubs,
        )
        for province, district, male, female, clubs in rows
    )
    await session.flush()


async def test_registrations_show_the_latest_year_and_the_break(
    live: AsyncClient, session: AsyncSession
) -> None:
    old = await add_release(session, "ksoc-registrations", date(2026, 1, 1))
    await add_years(session, old, (2026, "제주", 500, 0))
    new = await add_release(session, "ksoc-registrations", date(2026, 10, 22))
    await add_years(session, new, (2022, "서울", 1, 1), (2026, "서울", 3, 2), (2026, "부산", 6, 1))
    body = (await live.get(URL)).json()
    assert (body["year"], body["comparable_from"]) == (2026, 2023)
    # A row that the newest file dropped is not counted.
    assert [(row["year"], row["person_count"]) for row in body["years"]] == [(2022, 2), (2026, 12)]
    assert [row["region_label"] for row in body["regions"]] == ["부산", "서울"]
    assert body["source"]["released_on"] == "2026-10-22"

    earlier = (await live.get(URL, params={"year": 2022})).json()
    assert [row["person_count"] for row in earlier["regions"]] == [2]
    assert (await live.get(URL, params={"year": 2010})).status_code == 404
    assert (await live.get(URL, params={"category": "COACH"})).status_code == 404
    assert (await live.get(URL, params={"category": "x"})).status_code == 422


async def test_districts_add_up_for_the_country_and_for_one_province(
    live: AsyncClient, session: AsyncSession
) -> None:
    before = await add_release(session, "bkplay-statistics", date(2026, 12, 20))
    await add_districts(session, before, ("부산", "수영구", 5, 4, 2))
    latest = await add_release(session, "bkplay-statistics", date(2026, 12, 27))
    await add_districts(
        session,
        latest,
        ("부산", "수영구", 6, 4, 2),
        ("부산", "동구", 1, 0, None),
        ("해외", "일본", 1, 1, None),
    )
    country = (await live.get(f"{URL}/districts")).json()
    assert (country["total"]["person_count"], country["club_count"]) == (13, 2)
    assert country["districts"] == []
    assert [(row["label"], row["club_count"]) for row in country["provinces"]] == [
        ("부산", 2),
        ("해외", None),
    ]
    assert country["ages"] == [{"age": 10, "person_count": 8}, {"age": 20, "person_count": 5}]
    assert [row["person_count"] for row in country["history"]] == [13, 9]

    busan = (await live.get(f"{URL}/districts", params={"province": "부산"})).json()
    assert (busan["total"]["male_count"], busan["total"]["female_count"]) == (7, 4)
    assert [row["label"] for row in busan["districts"]] == ["수영구", "동구"]
    assert busan["ages"][0]["person_count"] == 7
    assert [row["person_count"] for row in busan["history"]] == [11, 9]
    assert len(busan["provinces"]) == 2

    missing = await live.get(f"{URL}/districts", params={"province": "없는곳"})
    assert missing.status_code == 404


async def test_demo_and_real_numbers_never_mix(
    settings: Settings, live: AsyncClient, session: AsyncSession
) -> None:
    await ensure_synthetic_sources(session)
    for _ in range(2):  # loading again replaces
        await load_statistics(session, date(2026, 12, 27), 1)
    for path in (URL, f"{URL}/districts"):
        assert (await live.get(path)).status_code == 404
    async with app_client(settings, session) as demo:
        years = (await demo.get(URL)).json()
        districts = (await demo.get(f"{URL}/districts")).json()
    assert "가상" in years["source"]["name"]
    assert "가상" in districts["source"]["name"]
    assert len(districts["history"]) == 3


async def test_personal_and_withdrawn_sources_are_hidden(
    settings: Settings, live: AsyncClient, session: AsyncSession
) -> None:
    personal = await add_release(session, "bkplay-statistics", date(2026, 12, 27))
    await add_districts(session, personal, ("부산", "수영구", 6, 4, 2))
    staging = settings.model_copy(
        update={"data_mode": DataMode.LIVE, "environment": Environment.STAGING}
    )
    async with app_client(staging, session) as client:
        assert (await client.get(f"{URL}/districts")).status_code == 404
    assert (await live.get(f"{URL}/districts")).status_code == 200
    await session.execute(
        update(Source)
        .where(Source.code == "bkplay-statistics")
        .values(enabled=False, policy_status=PolicyStatus.EXPIRED)
    )
    assert (await live.get(f"{URL}/districts")).status_code == 404


@pytest.mark.parametrize(("days", "stale"), [(2, False), (4, True)])
async def test_old_checks_are_marked_stale(
    live: AsyncClient, session: AsyncSession, days: int, stale: bool
) -> None:
    release = await add_release(session, "ksoc-registrations", date(2026, 10, 22))
    await add_years(session, release, (2026, "서울", 3, 2))
    await session.execute(
        update(Source)
        .where(Source.code == "ksoc-registrations")
        .values(last_success_at=datetime.now(UTC) - timedelta(days=days))
    )
    assert (await live.get(URL)).json()["source"]["stale"] is stale


async def log_runs(session: AsyncSession, code: str, *runs: tuple[str, float]) -> None:
    """Each run is a status and how many hours before NOW it started."""
    source_id = await session.scalar(select(Source.id).where(Source.code == code))
    await session.execute(delete(CollectionRun).where(CollectionRun.source_id == source_id))
    session.add_all(
        CollectionRun(source_id=source_id, status=status, started_at=NOW - timedelta(hours=hours))
        for status, hours in runs
    )
    await session.flush()


@pytest.mark.parametrize(
    ("runs", "due"),
    [
        ([], True),
        ([("SUCCEEDED", 23)], False),
        ([("SUCCEEDED", 24)], True),
        ([("PARTIAL", 23)], False),
        ([("FAILED", 0.5), ("SUCCEEDED", 24)], False),
        ([("FAILED", 1)], True),
        # The third failure in a row waits four hours.
        ([("FAILED", 3), ("FAILED", 5), ("FAILED", 6)], False),
        ([("FAILED", 4), ("FAILED", 6), ("FAILED", 7)], True),
        # Many failures never wait longer than the interval.
        ([("FAILED", 24 + n) for n in range(9)], True),
        ([("RUNNING", 0.5)], False),
        ([("RUNNING", 2)], True),
        ([("SKIPPED", 0.1), ("SUCCEEDED", 25)], True),
    ],
)
async def test_when_a_daily_source_is_due(
    session: AsyncSession, runs: list[tuple[str, float]], due: bool
) -> None:
    await log_runs(session, "ksoc-registrations", *runs)
    found = await due_sources(session, ["ksoc-registrations"], NOW)
    assert found == (["ksoc-registrations"] if due else [])


async def test_only_enabled_and_allowed_sources_are_scheduled(
    session: AsyncSession, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    codes = ["bkplay-statistics", "sponet", "ksoc-registrations", "unknown"]
    assert await due_sources(session, codes, NOW) == ["bkplay-statistics", "ksoc-registrations"]
    monkeypatch.setattr(get_settings(), "environment", Environment.STAGING)
    assert await due_sources(session, codes, NOW) == ["ksoc-registrations"]
