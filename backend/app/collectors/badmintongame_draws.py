"""전국배드민턴대회 (badmintongame.co.kr): groups, brackets and results.

Personal use only. The pages name players. The names tell entries apart while a page is read, and
only the clubs are kept.
"""

import asyncio
import re
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup, Tag
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.badmintongame import DISCIPLINES, SITE
from app.collectors.badmintongame import SOURCE_CODE as TOURNAMENTS
from app.collectors.draws import (
    Category,
    EntryBook,
    Event,
    Listing,
    NormalizedDraw,
    NormalizedGroup,
    NormalizedMatch,
    NormalizedStanding,
    collect_draws,
)
from app.collectors.http import SourceClient, UnexpectedFormat
from app.collectors.pipeline import Sleep
from app.collectors.web import soup, text, texts
from app.core.clock import KST
from app.modules.draws.models import MatchStatus, Side, Stage
from app.modules.sources.models import CollectionRun

SOURCE_CODE = "badmintongame-draws"
PAGE = f"{SITE}/league.php"
_CLUB = re.compile(r"^(.*?)\s*\[(.*)\]$", re.DOTALL)
_DAY = re.compile(r"(\d{1,2})/(\d{1,2})")
_TIME = re.compile(r"(\d{1,2}):(\d{2})")


class Reader:
    source_code = SOURCE_CODE
    tournament_source_code = TOURNAMENTS

    async def list_draws(self, client: SourceClient, event: Event) -> Listing:
        params = {"id": event.key, "tab": "draw"}
        page = soup(await client.get(PAGE, params))
        kinds = page.select(".bm-dv-pick__jm a")
        if not kinds:
            if page.select_one(".bm-dv .bm-vempty") is None:
                raise UnexpectedFormat("draw list")
            return Listing()
        listing = Listing()
        for kind in kinds:
            if "is-on" not in (kind.get("class") or []):
                page = soup(await client.get(PAGE, params | _draw_params(kind)))
            links = page.select(".bm-dv-pick__ag a")
            if not links:
                raise UnexpectedFormat("draw list")
            listing.categories += [_category(event, text(kind), link) for link in links]
        return listing

    async def read(self, client: SourceClient, event: Event, category: Category) -> NormalizedDraw:
        return parse_draw(await client.get(PAGE, category.params), event)


def _draw_params(link: Tag) -> dict[str, str]:
    query = parse_qs(urlsplit(str(link.get("href"))).query)
    found: dict[str, str] = {name: query[name][0] for name in ("bg", "ag") if name in query}
    if "bg" not in found:
        raise UnexpectedFormat("draw link")
    return found


def _category(event: Event, discipline: str, link: Tag) -> Category:
    params = _draw_params(link)
    count = text(link.find("small"))
    label = " ".join(str(part).strip() for part in link.find_all(string=True, recursive=False))
    query = "".join(f"&{name}={value}" for name, value in params.items())
    return Category(
        key="-".join(params.values()),
        discipline=DISCIPLINES.get(discipline),
        discipline_label=discipline,
        label=label.strip(),
        url=f"{PAGE}?id={event.key}&tab=draw{query}",
        params={"id": event.key, "tab": "draw"} | params,
        team_count=int(count) if count.isdigit() else None,
    )


def parse_draw(content: bytes, event: Event) -> NormalizedDraw:
    page = soup(content)
    if page.select_one(".bm-dv-body") is None:
        raise UnexpectedFormat("draw")
    book = EntryBook()
    # The groups come first, because they give every entry its club.
    sections = [(text(s.select_one("summary h4")), s) for s in page.select("details.bm-dv-sec")]
    group_matches = [
        _group_match(card, label, event, book)
        for label, section in sections
        for card in sorted(section.select("li.bm-dv-card"), key=_match_id)
    ]
    groups = [_group(label, section, book) for label, section in sections]
    if final := page.select_one("section.bm-dv-tri"):
        label = text(final.select_one("caption")).removesuffix(" 순위") or "결선"
        groups.append(_group(label, final, book, is_final=True))
    knockout = list(_knockout(page, event, book))
    for place in page.select(".bm-dv-podium li"):
        rank = re.match(r"\d+", text(place.select_one(".bm-dv-podium__rk")))
        name = place.select_one(".bm-dv-podium__tn")
        if rank and name:
            book.placements[book.add(*_team(name))] = int(rank[0])
    if not groups and not knockout:
        raise UnexpectedFormat("draw")
    return NormalizedDraw(
        entries=book.entries(), groups=groups, matches=[*group_matches, *knockout]
    )


def _match_id(card: Tag) -> int:
    found = re.search(r"\d+", str(card.get("id", "")))
    return int(found[0]) if found else 0


def _team(cell: Tag) -> tuple[str, str]:
    """Players and club of a cell like "<players> <em>본선</em><small><club></small>"."""
    players = "".join(str(part) for part in cell.find_all(string=True, recursive=False))
    return players, text(cell.find("small"))


def _group(label: str, section: Tag, book: EntryBook, *, is_final: bool = False) -> NormalizedGroup:
    table = section.select_one("table.bm-dv-rank")
    heads = texts(table.select("thead th")) if table else []
    if table is None or heads != ["순위", "팀", "승리", "패배", "득점", "실점", "득실"]:
        raise UnexpectedFormat("group table")
    standings = []
    for row in table.select("tbody tr"):
        cells = row.find_all("td")
        rank = text(cells[0])
        won, lost, points_for, points_against = (int(text(cell) or 0) for cell in cells[2:6])
        standings.append(
            NormalizedStanding(
                entry=book.add(*_team(cells[1])),
                rank=int(rank) if rank.isdigit() else None,
                won=won,
                lost=lost,
                points_for=points_for,
                points_against=points_against,
                advanced=cells[1].select_one(".bm-dv-adv") is not None,
            )
        )
    return NormalizedGroup(label=label, is_final=is_final, standings=standings)


def _status(label: str) -> MatchStatus:
    if "종료" in label:
        return MatchStatus.FINISHED
    if "진행" in label or "경기중" in label.replace(" ", ""):
        return MatchStatus.IN_PROGRESS
    return MatchStatus.SCHEDULED


def _scores(cells: Iterable[Tag | None], status: MatchStatus) -> tuple[list[int], list[int]]:
    a, b = ([int(value) for value in re.findall(r"\d+", text(cell))] for cell in cells)
    if status == MatchStatus.SCHEDULED or len(a) != len(b):
        return [], []
    return a, b


def _winner(teams: list[Tag], status: MatchStatus) -> Side | None:
    if status == MatchStatus.FINISHED:
        for side, team in zip(Side, teams, strict=True):
            if "is-win" in (team.get("class") or []):
                return side
    return None


def _scheduled_at(day: str, clock: str, event: Event) -> datetime | None:
    """ "12/27(일)" has no year. It is the day during or closest to the event."""
    found_day, found_time = _DAY.search(day), _TIME.search(clock)
    if found_time is None:
        return None
    if found_day is None:
        if event.start != event.end:
            return None
        on = event.start
    else:
        month, number = int(found_day[1]), int(found_day[2])
        years = {event.start.year, event.end.year}
        on = min(
            (date(year, month, number) for year in years),
            key=lambda value: abs(value - event.start),
        )
        if not event.start - timedelta(days=7) <= on <= event.end + timedelta(days=7):
            raise UnexpectedFormat("match day")
    return datetime.combine(on, time(int(found_time[1]), int(found_time[2])), KST)


def _court(value: str) -> str | None:
    """ "4 코트 7 번째" """
    found = re.search(r"(\S+)\s*코트(?:\s*(\d+)\s*번째)?", value)
    if found is None:
        return None
    return f"{found[1]}코트" + (f" {found[2]}번째" if found[2] else "")


def _group_match(card: Tag, label: str, event: Event, book: EntryBook) -> NormalizedMatch:
    teams = card.select(".bm-dv-team")
    names = [team.select_one(".bm-dv-tn") for team in teams]
    if len(teams) != 2 or names[0] is None or names[1] is None:
        raise UnexpectedFormat("group match")
    status = _status(text(card.select_one(".bm-dv-st")))
    scores_a, scores_b = _scores([team.select_one(".bm-dv-sc") for team in teams], status)
    round_label = text(card.select_one(".bm-dv-tag"))
    number = re.search(r"\d+", round_label)
    gym = text(card.select_one(".bm-dv-gym"))
    when = text(card.select_one(".bm-dv-when"))
    return NormalizedMatch(
        stage=Stage.GROUP,
        group_label=label,
        round_label=round_label,
        round_order=int(number[0]) if number else 0,
        status=status,
        winner=_winner(teams, status),
        entry_a=book.add(*_team(names[0])),
        entry_b=book.add(*_team(names[1])),
        scores_a=scores_a,
        scores_b=scores_b,
        scheduled_at=_scheduled_at(gym, when, event),
        venue=re.sub(r"\s*\d{1,2}/\d{1,2}\s*(\(.\))?\s*$", "", gym) or None,
        court_label=_court(when),
    )


def _knockout(page: BeautifulSoup, event: Event, book: EntryBook) -> Iterable[NormalizedMatch]:
    bracket = page.select_one("section.bm-dv-bk")
    if bracket is None:
        return
    places = bracket.select(".bm-dv-bk__venue > div")
    rounds: list[str] = []
    for item in bracket.select(".bm-dv-bk__col, .bm-dv-bk__m"):
        classes = list(item.get("class") or [])
        if "bm-dv-bk__col" in classes:
            rounds.append(text(item))
            continue
        teams = item.select(".bm-dv-bk__t")
        if not rounds or len(teams) != 2:
            raise UnexpectedFormat("bracket")
        head = item.select_one(".bm-dv-bk__mh")
        status = MatchStatus.BYE if "is-bye" in classes else _status(text(head))
        sides = [_bracket_side(team, book) for team in teams]
        scores_a, scores_b = _scores([team.find("b") for team in teams], status)
        if status == MatchStatus.BYE:
            scores_a, scores_b = [], []
        place = places[len(rounds) - 1] if len(places) >= len(rounds) else None
        yield NormalizedMatch(
            stage=Stage.KNOCKOUT,
            round_label=rounds[-1],
            round_order=len(rounds),
            status=status,
            winner=_winner(teams, status),
            entry_a=sides[0][0],
            entry_b=sides[1][0],
            placeholder_a=sides[0][1],
            placeholder_b=sides[1][1],
            scores_a=scores_a,
            scores_b=scores_b,
            scheduled_at=_scheduled_at(
                text(place.find("small")) if place else "", text(head), event
            ),
            venue=(text(place.find("b")) or None) if place else None,
            court_label=_court(text(head)),
        )


def _bracket_side(team: Tag, book: EntryBook) -> tuple[int | None, str | None]:
    title = " ".join(str(team.get("title", "")).split())
    if "is-empty" in (team.get("class") or []):
        return None, title if title not in ("", "-") else None
    found = _CLUB.match(title)
    players, club = (found[1], found[2]) if found else (title, "")
    return book.add(players, club), None


async def collect(
    session: AsyncSession,
    client: SourceClient | None = None,
    *,
    sleep: Sleep = asyncio.sleep,
    now: datetime | None = None,
) -> CollectionRun:
    return await collect_draws(session, Reader(), client, sleep=sleep, now=now)
