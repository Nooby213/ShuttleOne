from collections.abc import AsyncIterator, Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import kst_today
from app.core.config import DataMode, Settings
from app.core.database import get_session
from app.demo.generator import generate_dataset
from app.demo.load import load_dataset
from app.main import create_app
from app.modules.regions.models import Region
from app.modules.sources.models import EntityType, Source, SourceRecord
from app.modules.tournaments.models import Division, Tournament, TournamentSource

TODAY = date(2027, 3, 10)
URL = "/api/v1/tournaments"


def app_client(settings: Settings, session: AsyncSession) -> AsyncClient:
    app = create_app(settings)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[kst_today] = lambda: TODAY
    return AsyncClient(transport=ASGITransport(app), base_url="http://test")


@pytest.fixture
async def api(settings: Settings, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    async with app_client(settings, session) as client:
        yield client


async def add(session: AsyncSession, title: str, **values: Any) -> Tournament:
    region_code = values.pop("region", None)
    divisions: Sequence[tuple[str, str]] = values.pop("divisions", [])
    if region_code:
        values["region_id"] = await session.scalar(
            select(Region.id).where(Region.code == region_code)
        )
    defaults: dict[str, Any] = {
        "is_synthetic": True,
        "start_date": date(2027, 4, 3),
        "end_date": date(2027, 4, 4),
    }
    tournament = Tournament(
        title=f"[데모] {title}",
        divisions=[
            Division(discipline=discipline, discipline_label=discipline, grade=grade, sort_order=i)
            for i, (discipline, grade) in enumerate(divisions)
        ],
        **(defaults | values),
    )
    session.add(tournament)
    await session.commit()
    return tournament


async def titles(api: AsyncClient, **params: Any) -> list[str]:
    response = await api.get(URL, params=params)
    assert response.status_code == 200, response.text
    return [item["title"].removeprefix("[데모] ") for item in response.json()["items"]]


@pytest.mark.parametrize(
    ("start", "end", "override", "expected"),
    [
        (date(2027, 3, 11), date(2027, 3, 12), None, "UPCOMING"),
        (date(2027, 3, 10), date(2027, 3, 12), None, "ONGOING"),
        (date(2027, 3, 8), date(2027, 3, 10), None, "ONGOING"),
        (date(2027, 3, 8), date(2027, 3, 9), None, "FINISHED"),
        (date(2027, 3, 11), date(2027, 3, 12), "CANCELLED", "CANCELLED"),
    ],
)
async def test_status_follows_dates_unless_overridden(
    api: AsyncClient,
    session: AsyncSession,
    start: date,
    end: date,
    override: str | None,
    expected: str,
) -> None:
    await add(session, "대회", start_date=start, end_date=end, status_override=override)
    item = (await api.get(URL)).json()["items"][0]
    assert item["status"] == expected
    assert await titles(api, status=expected) == ["대회"]


@pytest.mark.parametrize(
    ("opens", "closes", "overrides", "expected"),
    [
        (date(2027, 3, 11), date(2027, 3, 20), {}, "NOT_OPEN"),
        (date(2027, 3, 10), date(2027, 3, 20), {}, "OPEN"),
        (date(2027, 3, 1), date(2027, 3, 10), {}, "OPEN"),
        (date(2027, 3, 1), date(2027, 3, 9), {}, "CLOSED"),
        (None, date(2027, 3, 9), {}, "CLOSED"),
        (None, date(2027, 3, 20), {}, "UNKNOWN"),
        (date(2027, 3, 1), None, {}, "UNKNOWN"),
        (date(2027, 3, 11), None, {}, "NOT_OPEN"),
        (None, None, {}, "UNKNOWN"),
        (date(2027, 3, 1), date(2027, 3, 20), {"registration_status_override": "CLOSED"}, "CLOSED"),
        (date(2027, 3, 1), date(2027, 3, 20), {"status_override": "CANCELLED"}, "CLOSED"),
    ],
)
async def test_registration_status(
    api: AsyncClient,
    session: AsyncSession,
    opens: date | None,
    closes: date | None,
    overrides: dict[str, str],
    expected: str,
) -> None:
    await add(
        session, "대회", registration_open_on=opens, registration_close_on=closes, **overrides
    )
    assert (await api.get(URL)).json()["items"][0]["registration_status"] == expected
    assert await titles(api, registration_status=expected) == ["대회"]


async def test_region_filter_accepts_several_values(
    api: AsyncClient, session: AsyncSession
) -> None:
    for region in ("busan", "gyeongnam", "seoul"):
        await add(session, region, region=region)
    await add(session, "unknown")
    assert set(await titles(api, region=["busan", "gyeongnam"])) == {"busan", "gyeongnam"}


async def test_date_filter_finds_overlapping_tournaments(
    api: AsyncClient, session: AsyncSession
) -> None:
    await add(session, "3월말", start_date=date(2027, 3, 31), end_date=date(2027, 4, 1))
    await add(session, "4월말", start_date=date(2027, 4, 30), end_date=date(2027, 5, 1))
    await add(session, "5월", start_date=date(2027, 5, 1), end_date=date(2027, 5, 2))
    assert await titles(api, **{"from": "2027-04-01", "to": "2027-04-30"}) == ["3월말", "4월말"]


async def test_discipline_and_grade_must_match_in_one_division(
    api: AsyncClient, session: AsyncSession
) -> None:
    await add(session, "남복D", divisions=[("MD", "D"), ("XD", "A")])
    await add(session, "남복A 혼복D", divisions=[("MD", "A"), ("XD", "D")])
    assert await titles(api, discipline="MD", grade="D") == ["남복D"]
    assert len(await titles(api, grade="D")) == 2


async def test_text_search_covers_venue_and_escapes_wildcards(
    api: AsyncClient, session: AsyncSession
) -> None:
    await add(session, "봄 대회", venue="가상체육관 100%")
    await add(session, "가을 대회", organizer="가상 운영단")
    assert await titles(api, q="100%") == ["봄 대회"]
    assert await titles(api, q=" 운영단 ") == ["가을 대회"]
    assert await titles(api, q="%_%") == []


@pytest.mark.parametrize("sort", ["start_date", "registration_close"])
async def test_paging_visits_every_tournament_once(
    api: AsyncClient, session: AsyncSession, sort: str
) -> None:
    await load_dataset(session, generate_dataset(1, TODAY))
    seen: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 7, "sort": sort} | ({"cursor": cursor} if cursor else {})
        body = (await api.get(URL, params=params)).json()
        assert body["total"] == 48
        seen += body["items"]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len({item["id"] for item in seen}) == 48
    key = "start_date" if sort == "start_date" else "registration_close_on"
    order = [(item[key] or "9999-12-31", item["id"]) for item in seen]
    assert order == sorted(order)


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2027-05-01", "to": "2027-04-01"},
        {"from": "tomorrow"},
        {"grade": "Z"},
        {"limit": 101},
        {"cursor": "broken"},
        {"cursor": "가나"},
        {"cursor": "WzEsMiwzXQ"},  # valid base64 and JSON, wrong content
        {"cursor": "MQ"},  # the number 1
        {"unknown": "x"},
    ],
)
async def test_bad_parameters_are_rejected(api: AsyncClient, params: dict[str, Any]) -> None:
    response = await api.get(URL, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_cursor_from_another_sort_is_rejected(
    api: AsyncClient, session: AsyncSession
) -> None:
    await add(session, "가")
    await add(session, "나")
    cursor = (await api.get(URL, params={"limit": 1})).json()["next_cursor"]
    response = await api.get(URL, params={"cursor": cursor, "sort": "registration_close"})
    assert response.status_code == 422


async def test_detail_shows_divisions_and_provenance(
    api: AsyncClient, session: AsyncSession
) -> None:
    source_id = await session.scalar(select(Source.id).where(Source.code == "bkplay"))
    observed = datetime(2027, 3, 1, 3, tzinfo=UTC)
    record = SourceRecord(
        source_id=source_id,
        entity_type=EntityType.TOURNAMENT,
        external_id="x-1",
        origin_url="https://example.invalid/1",
        observed_at=observed,
    )
    tournament = await add(
        session,
        "상세",
        region="jeju",
        divisions=[("XD", "A"), ("MD", "D")],
        source_links=[TournamentSource(record=record)],
    )
    body = (await api.get(f"{URL}/{tournament.id}")).json()
    assert body["region"]["short_name"] == "제주"
    assert body["venue"] is None
    assert [division["discipline"] for division in body["divisions"]] == ["XD", "MD"]
    assert body["disciplines"] == ["MD", "XD"]
    assert body["sources"] == [
        {
            "name": "BKPLAY",
            "origin_url": "https://example.invalid/1",
            "observed_at": "2027-03-01T03:00:00Z",
            "source_updated_at": None,
        }
    ]
    assert body["observed_at"] == "2027-03-01T03:00:00Z"


async def test_unknown_tournament_is_404(api: AsyncClient) -> None:
    response = await api.get(f"{URL}/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert (await api.get(f"{URL}/not-a-uuid")).status_code == 422


async def test_demo_and_real_tournaments_are_never_mixed(
    settings: Settings, session: AsyncSession
) -> None:
    demo = await add(session, "가상")
    real = Tournament(
        title="실제",
        is_synthetic=False,
        start_date=date(2027, 4, 3),
        end_date=date(2027, 4, 3),
    )
    session.add(real)
    await session.commit()
    for mode, shown, hidden in ((DataMode.DEMO, demo, real), (DataMode.LIVE, real, demo)):
        async with app_client(settings.model_copy(update={"data_mode": mode}), session) as client:
            items = (await client.get(URL)).json()["items"]
            assert [item["id"] for item in items] == [str(shown.id)]
            assert (await client.get(f"{URL}/{hidden.id}")).status_code == 404


async def test_synthetic_title_must_be_labelled(session: AsyncSession) -> None:
    session.add(
        Tournament(
            title="표시 없음",
            is_synthetic=True,
            start_date=TODAY,
            end_date=TODAY,
        )
    )
    with pytest.raises(IntegrityError, match="synthetic_is_labelled"):
        await session.flush()


async def test_demo_load_is_repeatable_and_agrees_with_the_api(
    api: AsyncClient, session: AsyncSession
) -> None:
    dataset = generate_dataset(1, TODAY)
    await load_dataset(session, dataset)
    first = (await api.get(URL, params={"limit": 100})).json()
    await load_dataset(session, dataset)
    session.expire_all()
    assert (await api.get(URL, params={"limit": 100})).json() == first
    assert await session.scalar(select(func.count()).select_from(SourceRecord)) == 48

    expected = {t.title + str(t.start_date): t for t in dataset.tournaments}
    for item in first["items"]:
        demo = expected[item["title"] + item["start_date"]]
        assert (item["status"], item["registration_status"]) == (
            demo.status,
            demo.registration_status,
        )
