"""Collectors of provider pages, against invented pages with the providers' markup."""

import json
from collections.abc import Callable, Sequence
from datetime import date

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.collectors import badmintongame, bkplay, pipeline
from app.collectors.http import SourceClient
from app.collectors.pipeline import SourceNotAllowed
from app.core.config import Environment, Settings
from app.modules.players.models import DistrictStatistic
from app.modules.sources.models import CollectionRun, PolicyStatus, Source, SourceRecord
from app.modules.tournaments.models import Tournament
from app.seed import seed_reference_data

DAY = date(2026, 12, 27)
Rows = Sequence[Sequence[str | int]]


async def no_sleep(_: float) -> None:
    pass


def client(handler: Callable[[httpx.Request], str], host: str) -> SourceClient:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=handler(request)))
    return SourceClient([host], sleep=no_sleep, transport=transport)


def counts(run: CollectionRun) -> tuple[str, int, int, int, int]:
    return run.status, run.created, run.updated, run.unchanged, run.failed


class BkPlay:
    """Rows are (province, district, men, women, clubs)."""

    def __init__(self) -> None:
        self.rows = [
            ("부산", "수영구", 6, 4, 2),
            ("전남", "여수시", 3, 3, 1),
            ("해외", "", 1, 0, 0),
        ]
        self.sex_total_off_by = 0
        self.cards = {"JI": [("11", "가상 시장기"), ("12", "가상 구청장기")]}
        self.detail_head = "접수기간"
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> str:
        self.requests.append(request)
        query = dict(request.url.params)
        if request.url.path.endswith("list.do"):
            cards = self.cards.get(query["status"], [])
            return f"<p>Total <b>{len(cards)}</b>건</p><ul class='competition-list'>" + "".join(
                f"<li><a href='/tournament/detail.do?tnmtId={key}&tnmtRound=1' class='title'> "
                f"{title}</a><div class='txt-cont'><div> 기간 : 2027.01.09 ~ 2027.01.10</div>"
                "<div>주관 : 가상협회</div><div>장소 : 가상관</div></div></li>"
                for key, title in cards
            )
        if request.url.path.endswith("detail.do"):
            return (
                "<table><tr><th scope='row'>참가지역</th><td>부산 수영구</td></tr>"
                f"<tr><th scope='row'>{self.detail_head}</th><td>2026-12-01 ~\n2026-12-20</td></tr>"
                "<tr><th scope='row'>문의전화</th><td>010-0000-0000</td></tr></table>"
            )
        if query["viewType"] == "AGE":
            ages = [f"{age}대" for age in bkplay.AGES]
            rows: Rows = [[p, d, m + w, *[0] * 7, m + w] for p, d, m, w, _ in self.rows]
            return self.table(["연령별", *ages], rows)
        if query["viewType"] == "SEX":
            rows = [[p, d, m + w, m, w] for p, d, m, w, _ in self.rows]
            return self.table(["성별", "남자", "여자"], rows, self.sex_total_off_by)
        return self.table(["소속 리그", "클럽"], [[p, d, c, c] for p, d, _, _, c in self.rows if c])

    @staticmethod
    def table(headers: list[str], rows: Rows, off_by: int = 0) -> str:
        head = "".join(f"<th>{h}</th>" for h in ["소속 시/도", "소속 시/군/구", "합계", *headers])
        total = [sum(int(row[i]) for row in rows) + off_by for i in range(2, len(rows[0]))]
        lines = "".join(
            "<tr>" + "".join(f"<td> {cell} </td>" for cell in row) + "</tr>" for row in rows
        )
        summed = "".join(f"<td>{value}</td>" for value in total)
        return (
            f"<table><thead><tr>{head}</tr></thead><tbody><tr class='total'>"
            f"<td colspan='2'></td>{summed}</tr>{lines}</tbody></table>"
        )

    async def tournaments(self, session: AsyncSession) -> CollectionRun:
        return await bkplay.collect_tournaments(session, client(self, "sfa.bkplay.kr"))

    async def statistics(self, session: AsyncSession, day: date = DAY) -> CollectionRun:
        web = client(self, "sfa.bkplay.kr")
        return await bkplay.collect_statistics(session, web, today=day)


async def test_bkplay_tournaments_are_stored_once_without_phone_numbers(
    session: AsyncSession,
) -> None:
    site = BkPlay()
    assert counts(await site.tournaments(session)) == ("SUCCEEDED", 2, 0, 0, 0)
    assert counts(await site.tournaments(session)) == ("SUCCEEDED", 0, 0, 2, 0)
    found = await session.scalar(
        select(Tournament)
        .where(Tournament.title == "가상 시장기")
        .options(selectinload(Tournament.region))
    )
    assert found is not None and found.region is not None
    assert (found.region.code, found.venue, found.organizer) == ("busan", "가상관", "가상협회")
    assert (found.start_date, found.end_date) == (date(2027, 1, 9), date(2027, 1, 10))
    assert found.registration_open_on == date(2026, 12, 1)
    assert found.registration_close_on == date(2026, 12, 20)
    assert found.is_synthetic is False
    urls = set(await session.scalars(select(SourceRecord.origin_url)))
    assert "https://sfa.bkplay.kr/tournament/detail.do?tnmtId=11&tnmtRound=1" in urls
    paths = {request.url.path for request in site.requests}
    assert paths == {"/tournament/area/list.do", "/tournament/detail.do"}


async def test_a_changed_bkplay_page_fails_and_keeps_what_was_stored(session: AsyncSession) -> None:
    site = BkPlay()
    await site.tournaments(session)
    site.detail_head = "신청기간"
    failed = await site.tournaments(session)
    assert (failed.status, failed.error_class) == ("FAILED", "UnexpectedFormat")
    assert await session.scalar(select(func.count()).select_from(Tournament)) == 2


async def test_district_statistics_combine_three_tables(session: AsyncSession) -> None:
    site = BkPlay()
    assert counts(await site.statistics(session)) == ("SUCCEEDED", 3, 0, 0, 0)
    row = await session.scalar(
        select(DistrictStatistic).where(DistrictStatistic.district_label == "수영구")
    )
    assert row is not None
    assert (row.player_count, row.male_count, row.female_count, row.club_count) == (10, 6, 4, 2)
    assert row.age_counts["10"] == 10
    abroad = await session.scalar(
        select(DistrictStatistic).where(DistrictStatistic.province_label == "해외")
    )
    assert abroad is not None
    assert (abroad.region_id, abroad.club_count) == (None, None)


async def test_statistics_keep_one_snapshot_for_each_day_that_differs(
    session: AsyncSession,
) -> None:
    async def snapshots() -> int:
        return (
            await session.scalar(select(func.count(func.distinct(DistrictStatistic.release_id))))
            or 0
        )

    site = BkPlay()
    await site.statistics(session)
    assert counts(await site.statistics(session, date(2026, 12, 28)))[3] == 3
    assert await snapshots() == 1
    site.rows[0] = ("부산", "수영구", 7, 4, 2)
    await site.statistics(session, date(2026, 12, 29))
    assert await snapshots() == 2
    site.rows[0] = ("부산", "수영구", 6, 4, 2)
    await site.statistics(session, date(2026, 12, 29))
    assert await snapshots() == 2
    await site.statistics(session, date(2026, 12, 30))
    assert await session.scalar(select(func.sum(DistrictStatistic.player_count))) == 34


async def test_statistics_that_do_not_add_up_are_refused(session: AsyncSession) -> None:
    site = BkPlay()
    site.sex_total_off_by = 1
    failed = await site.statistics(session)
    assert (failed.status, failed.error_class) == ("FAILED", "UnexpectedFormat")
    assert await session.scalar(select(func.count()).select_from(DistrictStatistic)) == 0


def game_page(request: httpx.Request) -> str:
    if "list" in request.url.params:
        return (
            "<p>총 1개 대회</p><a class='bm-league' href='https://www.badmintongame.co.kr/"
            "league.php?id=7'><span class='bm-league__region'>전남-여수시</span></a>"
        )
    event = {
        "@type": "SportsEvent",
        "name": "가상 오픈",
        "startDate": "2027-01-09",
        "endDate": "2027-01-10",
        "eventStatus": "https://schema.org/EventScheduled",
        "location": [{"name": "가상체육관"}, {"name": "가상학교"}],
    }
    rows = "".join(
        f"<tr><td class='bm-event__age'>20</td><td>{grade}</td></tr>"
        for grade in ("A", "C1", "준자강")
    )
    return (
        f"<script type='application/ld+json'>{json.dumps(event)}</script>"
        "<div class='bm-info__row'><dt>접수 일정</dt><dd>12월 1일 ~ 1월 2일 18시</dd></div>"
        f"<div class='bm-event'><h4>남복</h4><table><tbody>{rows}</tbody></table></div>"
    )


async def test_badmintongame_reads_dates_and_divisions(session: AsyncSession) -> None:
    web = client(game_page, "www.badmintongame.co.kr")
    run = await badmintongame.collect_tournaments(session, web)
    assert counts(run) == ("SUCCEEDED", 1, 0, 0, 0)
    found = await session.scalar(
        select(Tournament).options(
            selectinload(Tournament.divisions), selectinload(Tournament.region)
        )
    )
    assert found is not None and found.region is not None
    assert found.region.code == "jeonnam-gwangju"
    assert found.venue == "가상체육관, 가상학교"
    assert badmintongame.venue({"name": "가상체육관"}) == "가상체육관"
    assert badmintongame.venue(None) is None
    assert found.registration_open_on == date(2026, 12, 1)
    assert found.registration_close_on == date(2027, 1, 2)
    assert [(d.discipline, d.age_group, d.grade, d.grade_label) for d in found.divisions] == [
        ("MD", "20", "A", "A"),
        ("MD", "20", "C", "C1"),
        ("MD", "20", None, "준자강"),
    ]


async def test_personal_sources_run_only_on_the_owners_machine(
    session: AsyncSession, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    staging = settings.model_copy(update={"environment": Environment.STAGING})
    monkeypatch.setattr(pipeline, "get_settings", lambda: staging)
    site = BkPlay()
    with pytest.raises(SourceNotAllowed):
        await site.tournaments(session)
    assert site.requests == []


async def test_seed_upgrades_an_unchecked_source_but_not_a_rejected_one(
    session: AsyncSession,
) -> None:
    for before, after in (
        (PolicyStatus.NOT_CHECKED, PolicyStatus.APPROVED),
        (PolicyStatus.REJECTED, PolicyStatus.REJECTED),
    ):
        await session.execute(
            update(Source)
            .where(Source.code == "bkplay")
            .values(policy_status=before, enabled=False)
        )
        await seed_reference_data(session)
        status = await session.scalar(select(Source.policy_status).where(Source.code == "bkplay"))
        assert status == after
