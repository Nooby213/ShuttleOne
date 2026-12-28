"""Draws and results, against invented pages with the providers' markup."""

import re
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.collectors import badmintongame_draws, bkplay_draws, draws
from app.collectors.draws import (
    Event,
    NormalizedDraw,
    NormalizedEntry,
    is_due,
    new_draw,
    store_draw,
)
from app.collectors.http import SourceClient
from app.core.config import DataMode, Settings
from app.core.database import get_session
from app.demo.generator import generate_dataset
from app.demo.load import load_dataset
from app.main import create_app
from app.modules.draws.models import Draw, DrawEntry, DrawMatch, DrawStanding, MatchStatus
from app.modules.sources.models import CollectionRun, EntityType, Source, SourceRecord
from app.modules.tournaments.models import Tournament, TournamentSource
from app.seed import seed_reference_data

DAY = date(2026, 12, 27)
NOW = datetime(2026, 12, 27, 3, tzinfo=UTC)  # noon in Korea
EVENT = Event(key="7", start=DAY, end=DAY)
PLAYERS = ["가나다", "라마바", "사아자", "차카타", "파하거", "너더러"]


async def no_sleep(_: float) -> None:
    pass


def cells(tag: str, *values: object) -> str:
    return "<tr>" + "".join(f"<{tag}>{value}</{tag}>" for value in values) + "</tr>"


class Site:
    """Answers with invented pages and remembers what was asked for."""

    host: str
    pages: dict[str, str]

    def __init__(self) -> None:
        self.requests: list[str] = []

    def answer(self, path: str, query: dict[str, str]) -> str:
        raise NotImplementedError

    def client(self) -> SourceClient:
        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(str(request.url))
            page = self.answer(request.url.path, dict(request.url.params))
            return httpx.Response(200, text=page)

        return SourceClient([self.host], sleep=no_sleep, transport=httpx.MockTransport(handler))


class BadmintonGame(Site):
    host = "www.badmintongame.co.kr"

    def __init__(self) -> None:
        super().__init__()
        self.published = True
        self.ages = {"1": "40대 A", "2": "50대 B"}
        self.point = 25
        self.head = "승리"

    def answer(self, path: str, query: dict[str, str]) -> str:
        assert (path, query["id"], query["tab"]) == ("/league.php", "7", "draw")
        if not self.published:
            return "<div class='bm-dv'><p class='bm-vempty'>대진표가 없습니다</p></div>"
        ages = "".join(
            f"<a href='?id=7&tab=draw&bg=3&ag={key}'>{label}<small>4</small></a>"
            for key, label in self.ages.items()
        )
        return (
            "<div class='bm-dv'><nav class='bm-dv-pick__jm'>"
            "<a class='is-on' href='?id=7&tab=draw&bg=3'>혼복</a></nav>"
            f"<nav class='bm-dv-pick__ag'>{ages}</nav>{self.draw()}</div>"
        )

    @staticmethod
    def team(index: int, club: str) -> str:
        return f"{PLAYERS[index]}, {PLAYERS[index + 1]}<small>{club}</small>"

    def draw(self) -> str:
        first, second = self.team(0, "가상매화"), self.team(2, "가상매화")
        advanced = first.replace("<small>", "<em class='bm-dv-adv'>본선</em><small>")
        heads = ["순위", "팀", self.head, "패배", "득점", "실점", "득실"]
        return f"""<div class='bm-dv-body'>
        <ol class='bm-dv-podium'><li><b class='bm-dv-podium__rk'>1위</b>
          <span class='bm-dv-podium__tn'>{first}</span></li></ol>
        <section class='bm-dv-bk'><div class='bm-dv-bk__venue'>
          <div><b>가상관</b><small>12/27(일)</small></div></div>
          <div class='bm-dv-bk__col'>결승</div>
          <div class='bm-dv-bk__m'><div class='bm-dv-bk__mh'>15:30 2 코트 7 번째 종료</div>
            <div class='bm-dv-bk__t is-win'
              title='{PLAYERS[0]}, {PLAYERS[1]} [가상매화]'><b>25</b></div>
            <div class='bm-dv-bk__t is-empty' title='2조 1위'><b>0</b></div></div></section>
        <details class='bm-dv-sec'><summary><h4>1조</h4></summary>
          <table class='bm-dv-rank'><thead>{cells("th", *heads)}
            </thead><tbody>{cells("td", 1, advanced, 1, 0, self.point, 11, 14)}
            {cells("td", 2, second, 0, 1, 11, self.point, -14)}</tbody></table>
          <ul><li class='bm-dv-card' id='dv_m_1'><span class='bm-dv-tag'>1R</span>
            <span class='bm-dv-st'>종료</span><span class='bm-dv-gym'>가상관 12/27(일)</span>
            <span class='bm-dv-when'>09:30 1 코트 3 번째</span>
            <div class='bm-dv-team is-win'><span class='bm-dv-tn'>{first}</span>
              <b class='bm-dv-sc'>{self.point}</b></div>
            <div class='bm-dv-team'><span class='bm-dv-tn'>{second}</span>
              <b class='bm-dv-sc'>11</b></div></li></ul></details></div>"""

    async def collect(self, session: AsyncSession, now: datetime = NOW) -> CollectionRun:
        return await badmintongame_draws.collect(session, self.client(), now=now)


class BkPlay(Site):
    host = "sfa.bkplay.kr"
    # Every normal page carries this in a script, published or not.
    script = "<script>function f() { alert('대진표 공개 전입니다.'); }</script>"

    def __init__(self) -> None:
        super().__init__()
        self.published = True
        self.state = "경기종료"

    def answer(self, path: str, query: dict[str, str]) -> str:
        assert query["tnmtId"] == "7"
        if not self.published:
            return "<script>alert('대진표 공개 전입니다.'); location.href = '/';</script>"
        if path.endswith("getSelectedPlayingCategory"):
            return (
                f"{self.script}<table><tr><td>남복</td><td>40대</td><td>A,B</td><td>3</td>"
                "<td><a href='/tournament/qualifierMatch?tnmtId=7&playingCategoryId=5'>보기</a>"
                "</td></tr></table>"
            )
        assert query["playingCategoryId"] == "5"
        clubs = ["가상매화", "가상(대나무)", "가상매화"]
        teams = [(clubs[i], f"{PLAYERS[2 * i]} / {PLAYERS[2 * i + 1]}") for i in range(3)]
        options = "".join(
            f"<option value='{100 + i}'>{club}({names})</option>"
            for i, (club, names) in enumerate(teams)
        )
        select_team = (
            f"<select id='selectTeam'><option value='0'>전체(팀)</option>{options}</select>"
        )
        if path.endswith("roundMatch"):
            return self.script + select_team + self.bracket(teams)
        lines = "".join(
            f"<tr><td>{rank}</td><td>{teams[i][0]}<br>({teams[i][1]})</td><td>{won}</td>"
            f"<td>{1 - won}</td><td>21</td><td>9</td><td>12</td></tr>"
            for rank, (i, won) in enumerate([(1, 1), (0, 0)], start=1)
        )
        return (
            f"{self.script}<a href='?tnmtId=7&playingCategoryId=5&groupId=1'>1조</a>"
            f"<a href='/tournament/roundMatch?tnmtId=7&playingCategoryId=5'>본선</a>{select_team}"
            "<div id='result-table'><table><thead><tr><th>순위</th><th>팀명</th><th>승</th>"
            f"<th>패</th><th>Point</th></tr></thead><tbody>{lines}</tbody></table></div>"
            + self.box(teams[0], teams[1], "10:00 3코트 2번", (12, 21))
        )

    def box(
        self,
        left: tuple[str, str],
        right: tuple[str, str],
        when: str,
        score: tuple[int, int],
    ) -> str:
        def side(name: str, team: tuple[str, str], won: bool) -> str:
            return (
                f"<div class='{name}{' win' if won else ''}'><p>{team[0]}</p>"
                f"<p class='name'>{team[1]}</p></div>"
            )

        return (
            f"<div id='matchList'><div class='match-box'><span class='flag'>{self.state}</span>"
            f"<span class='date'>2026.12.27 (일) {when}</span><div class='vs-block'>"
            f"{side('left', left, score[0] > score[1])}"
            f"<div class='center'><div class='score'><div>{score[0]} : {score[1]}</div></div></div>"
            f"{side('right', right, score[1] > score[0])}</div></div></div>"
        )

    def bracket(self, teams: list[tuple[str, str]]) -> str:
        def team(value: tuple[str, str]) -> str:
            club, names = value
            return (
                f"<div class='team'><div class='info'><span>{club}</span><span>{names}</span>"
                "</div></div>"
            )

        return (
            "<div id='match'><div class='tournament-headers'><span>준결승</span><span>결승</span>"
            "</div><div class='tournament-brackets'><ul class='bracket'><li class='item'>"
            f"<div class='time'>부전승</div>{team(teams[2])}{team(('bye', ''))}</li></ul>"
            "<ul class='bracket'><li class='item'><div class='time'>15:00 1코트 9번</div>"
            f"{team(teams[2])}{team(teams[1])}</li></ul></div></div>"
            + self.box(teams[2], teams[1], "15:00 1코트 9번", (21, 19))
        )

    async def collect(self, session: AsyncSession, now: datetime = NOW) -> CollectionRun:
        return await bkplay_draws.collect(session, self.client(), now=now)


async def add_tournament(
    session: AsyncSession, source_code: str, external_id: str, **values: Any
) -> Tournament:
    source_id = await session.scalar(select(Source.id).where(Source.code == source_code))
    record = SourceRecord(
        source_id=source_id,
        entity_type=EntityType.TOURNAMENT,
        external_id=external_id,
        observed_at=NOW,
    )
    defaults: dict[str, Any] = {"start_date": DAY, "end_date": DAY, "is_synthetic": False}
    tournament = Tournament(
        title="가상 대회", source_links=[TournamentSource(record=record)], **(defaults | values)
    )
    session.add(tournament)
    await session.commit()
    return tournament


@pytest.fixture
async def ready(session: AsyncSession) -> AsyncSession:
    """Real sources are allowed only for personal use, which is what `live` stands for here."""
    await seed_reference_data(session)
    return session


@pytest.fixture
async def live(settings: Settings, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app(settings.model_copy(update={"data_mode": DataMode.LIVE}))
    app.dependency_overrides[get_session] = lambda: session
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
        yield client


def counts(run: CollectionRun) -> tuple[str, int, int, int, int]:
    return run.status, run.created, run.updated, run.unchanged, run.failed


async def everything_stored(session: AsyncSession) -> str:
    """All text of the draw tables."""
    found = []
    for table in (Draw, DrawEntry, DrawStanding, DrawMatch):
        rows = await session.execute(select(table.__table__))
        found += [str(tuple(row)) for row in rows]
    return "\n".join(found)


async def test_badmintongame_draw_is_stored_without_names(
    ready: AsyncSession, live: AsyncClient
) -> None:
    site = BadmintonGame()
    tournament = await add_tournament(ready, "badmintongame", "7")
    assert counts(await site.collect(ready)) == ("SUCCEEDED", 2, 0, 0, 0)

    stored = await everything_stored(ready)
    assert "가상매화" in stored
    assert not any(name in stored for name in PLAYERS)

    listed = (await live.get(f"/api/v1/tournaments/{tournament.id}/draws")).json()
    first = listed["items"][0]
    assert (first["discipline"], first["label"], first["team_count"]) == ("XD", "40대 A", 4)
    assert (first["match_count"], first["finished_count"]) == (2, 2)
    assert first["placements"] == [{"placement": 1, "name": "가상매화 (1)"}]

    draw = (await live.get(f"/api/v1/draws/{first['id']}")).json()
    assert draw["origin_url"].endswith("/league.php?id=7&tab=draw&bg=3&ag=1")
    group = draw["groups"][0]
    assert [(row["name"], row["won"], row["advanced"]) for row in group["standings"]] == [
        ("가상매화 (1)", 1, True),
        ("가상매화 (2)", 0, False),
    ]
    match = group["matches"][0]
    assert (match["winner"], match["a"]["scores"], match["b"]["scores"]) == ("A", [25], [11])
    assert match["scheduled_at"] == "2026-12-27T00:30:00Z"
    assert (match["venue"], match["court_label"]) == ("가상관", "1코트 3번째")
    final = draw["rounds"][0]["matches"][0]
    assert (final["a"]["name"], final["b"]["placeholder"]) == ("가상매화 (1)", "2조 1위")


async def test_bkplay_draw_fills_the_divisions(ready: AsyncSession, live: AsyncClient) -> None:
    site = BkPlay()
    tournament = await add_tournament(ready, "bkplay", "7-1")
    assert counts(await site.collect(ready)) == ("SUCCEEDED", 1, 0, 0, 0)
    stored = await everything_stored(ready)
    assert not any(name in stored for name in PLAYERS)

    detail = (await live.get(f"/api/v1/tournaments/{tournament.id}")).json()
    assert [(d["discipline"], d["age_group"], d["grade"]) for d in detail["divisions"]] == [
        ("MD", "40대", "A"),
        ("MD", "40대", "B"),
    ]
    listed = (await live.get(f"/api/v1/tournaments/{tournament.id}/draws")).json()
    draw = (await live.get(f"/api/v1/draws/{listed['items'][0]['id']}")).json()
    assert [row["name"] for row in draw["groups"][0]["standings"]] == [
        "가상(대나무)",
        "가상매화 (1)",
    ]
    bye, final = (part["matches"][0] for part in draw["rounds"])
    assert (bye["status"], bye["a"]["name"], bye["b"]["name"]) == ("BYE", "가상매화 (2)", None)
    assert (final["a"]["name"], final["winner"], final["a"]["scores"]) == (
        "가상매화 (2)",
        "A",
        [21],
    )
    # A bye is not a match that somebody plays.
    assert (draw["match_count"], draw["finished_count"]) == (2, 2)


@pytest.mark.parametrize(
    ("site", "source", "key"),
    [(BadmintonGame, "badmintongame", "7"), (BkPlay, "bkplay", "7-1")],
)
async def test_a_draw_that_is_not_published_is_not_an_error(
    ready: AsyncSession, site: type[BadmintonGame | BkPlay], source: str, key: str
) -> None:
    pages = site()
    pages.published = False
    await add_tournament(ready, source, key)
    assert counts(await pages.collect(ready)) == ("SUCCEEDED", 0, 0, 0, 0)


async def test_a_match_that_has_not_ended_has_no_winner(ready: AsyncSession) -> None:
    site = BkPlay()
    site.state = "경기예정"
    await add_tournament(ready, "bkplay", "7-1")
    await site.collect(ready)
    match = await ready.scalar(select(DrawMatch).where(DrawMatch.group_label.is_not(None)))
    assert match is not None
    assert (match.status, match.winner, match.scores_a) == (MatchStatus.SCHEDULED, None, [])
    assert (await ready.scalars(select(Draw.complete))).all() == [False]


async def test_a_changed_page_keeps_the_stored_draw(ready: AsyncSession) -> None:
    site = BadmintonGame()
    await add_tournament(ready, "badmintongame", "7")
    await site.collect(ready)
    before = await everything_stored(ready)
    site.head = "이김"
    failed = await site.collect(ready, NOW + timedelta(days=1))
    assert (failed.status, failed.error_class) == ("FAILED", "UnexpectedFormat")
    assert await everything_stored(ready) == before


async def test_finished_draws_are_read_once_more_and_then_left_alone(ready: AsyncSession) -> None:
    site = BadmintonGame()
    await add_tournament(ready, "badmintongame", "7")
    await site.collect(ready)

    site.requests.clear()
    assert counts(await site.collect(ready, NOW + timedelta(hours=2))) == ("SUCCEEDED", 0, 0, 0, 0)
    assert site.requests == []  # finished during the event: nothing to ask

    site.point = 24  # corrected after the event, and one draw is gone
    del site.ages["2"]
    after = await site.collect(ready, NOW + timedelta(days=1))
    assert counts(after) == ("SUCCEEDED", 0, 1, 0, 0)
    assert await ready.scalar(select(func.count()).select_from(Draw)) == 1
    points = await ready.scalars(select(DrawStanding.points_for).order_by(DrawStanding.position))
    assert points.all() == [24, 11]

    site.requests.clear()
    await site.collect(ready, NOW + timedelta(days=2))
    assert site.requests == []


async def test_a_run_reads_a_limited_number_of_draws(
    ready: AsyncSession, live: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(draws, "MAX_DRAWS_PER_RUN", 2)
    site = BadmintonGame()
    site.ages = {str(number): f"{number}0대" for number in range(2, 6)}
    tournament = await add_tournament(ready, "badmintongame", "7")
    assert (await site.collect(ready)).created == 2
    # The draws that wait for the next run are not shown as empty ones.
    listed = await live.get(f"/api/v1/tournaments/{tournament.id}/draws")
    assert len(listed.json()["items"]) == 2
    assert (await site.collect(ready)).created == 2
    assert (await site.collect(ready)).created == 0


async def test_only_tournaments_around_today_are_asked_for(ready: AsyncSession) -> None:
    site = BadmintonGame()
    far = DAY + timedelta(days=15)
    await add_tournament(ready, "badmintongame", "7", start_date=far, end_date=far)
    await site.collect(ready)
    assert site.requests == []


@pytest.mark.parametrize(
    ("now", "observed", "complete", "due"),
    [
        (NOW, NOW - timedelta(hours=2), False, True),
        (NOW, NOW - timedelta(hours=2), True, False),
        (NOW - timedelta(days=3), NOW - timedelta(days=3, hours=2), False, False),
        (NOW - timedelta(days=3), NOW - timedelta(days=4), False, True),
        (NOW + timedelta(days=1), NOW, True, True),
        (NOW + timedelta(days=2), NOW + timedelta(days=1), False, False),
    ],
)
def test_when_a_draw_is_due(now: datetime, observed: datetime, complete: bool, due: bool) -> None:
    assert is_due(Draw(observed_at=observed, complete=complete), EVENT, now) is due


def test_a_year_is_taken_from_the_event() -> None:
    event = Event(key="7", start=date(2026, 12, 31), end=date(2027, 1, 1))
    found = badmintongame_draws._scheduled_at("1/1(금)", "09:00", event)
    assert found is not None and found.date() == date(2027, 1, 1)


async def test_club_matches_include_a_merged_tournament(
    ready: AsyncSession, live: AsyncClient
) -> None:
    shown = await add_tournament(ready, "badmintongame", "7")
    merged = await add_tournament(ready, "bkplay", "7-1", merged_into_id=shown.id)
    await BadmintonGame().collect(ready)
    await BkPlay().collect(ready)
    url = f"/api/v1/tournaments/{shown.id}"
    assert len((await live.get(f"{url}/draws")).json()["items"]) == 3
    assert len((await live.get(f"/api/v1/tournaments/{merged.id}/draws")).json()["items"]) == 3

    found = (await live.get(f"{url}/club-matches", params={"club": "대나무"})).json()
    assert [(item["draw_label"], item["match"]["b"]["name"]) for item in found["items"]] == [
        ("남복 40대 A, B", "가상(대나무)"),
        ("남복 40대 A, B", "가상(대나무)"),
    ]
    times = [item["match"]["scheduled_at"] for item in found["items"]]
    assert times == sorted(times)
    none = (await live.get(f"{url}/club-matches", params={"club": "%"})).json()
    assert none == {"items": [], "truncated": False}


async def test_demo_and_live_draws_stay_apart(
    session: AsyncSession, settings: Settings, live: AsyncClient
) -> None:
    await load_dataset(session, generate_dataset(1, DAY))
    draw = await session.scalar(select(Draw).options(selectinload(Draw.matches)).limit(1))
    assert draw is not None
    assert (await live.get(f"/api/v1/draws/{draw.id}")).status_code == 404
    assert (await live.get(f"/api/v1/tournaments/{draw.tournament_id}/draws")).status_code == 404

    app = create_app(settings)
    app.dependency_overrides[get_session] = lambda: session
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as demo:
        body = (await demo.get(f"/api/v1/draws/{draw.id}")).json()
        listed = (await demo.get(f"/api/v1/tournaments/{draw.tournament_id}/draws")).json()
    assert body["tournament_title"].startswith("[데모] ")
    assert body["origin_url"] is None
    assert all(re.match("가상", row["name"]) for row in body["groups"][0]["standings"])
    assert len(listed["items"]) == 4


async def test_storing_the_same_draw_again_changes_nothing(ready: AsyncSession) -> None:
    tournament = await add_tournament(ready, "bkplay", "7-1")
    source_id = await ready.scalar(select(Source.id).where(Source.code == "bkplay-draws"))
    assert source_id is not None
    category = draws.Category("5", None, "단체전", "A", "https://sfa.bkplay.kr/x", {})
    draw = NormalizedDraw(entries=[NormalizedEntry(club="가상매화")], groups=[], matches=[])

    row = new_draw(tournament.id, source_id, category, 0)
    ready.add(row)
    await ready.flush()
    assert await store_draw(ready, row, category, 0, draw, NOW) == "created"
    assert await store_draw(ready, row, category, 0, draw, NOW) == "unchanged"
