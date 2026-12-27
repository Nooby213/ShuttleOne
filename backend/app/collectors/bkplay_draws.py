"""BKPLAY (sfa.bkplay.kr): groups, brackets and results, and with them the divisions.

Personal use only. The pages name players. The names tell entries apart while a page is read, and
only the clubs are kept.
"""

import asyncio
import re
from collections.abc import Iterable
from datetime import date, datetime, time
from typing import Any

from bs4 import BeautifulSoup, Tag
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.badmintongame import DISCIPLINES
from app.collectors.base import NormalizedDivision
from app.collectors.bkplay import SITE, TOURNAMENTS_CODE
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
from app.modules.tournaments.models import Grade

SOURCE_CODE = "bkplay-draws"
LIST_PAGE = f"{SITE}/tournament/getSelectedPlayingCategory"
GROUP_PAGE = f"{SITE}/tournament/qualifierMatch"
BRACKET_PAGE = f"{SITE}/tournament/roundMatch"
MAX_GROUPS = 64
NOT_PUBLIC = "대진표 공개 전"
GRADES = {grade.value: grade for grade in Grade if len(grade.value) == 1} | {"초심": Grade.BEGINNER}
STATUSES = {
    "경기예정": MatchStatus.SCHEDULED,
    "경기중": MatchStatus.IN_PROGRESS,
    "경기종료": MatchStatus.FINISHED,
    "경기완료": MatchStatus.FINISHED,
}
_WHEN = re.compile(r"(\d{4})\.(\d{1,2})\.(\d{1,2})\D*?(\d{1,2}):(\d{2})\s*(.*)$")
Slot = tuple[str, str]  # time and court, which no two matches of a draw share


class Reader:
    source_code = SOURCE_CODE
    tournament_source_code = TOURNAMENTS_CODE

    async def list_draws(self, client: SourceClient, event: Event) -> Listing:
        params = {"tnmtId": event.key.split("-")[0]}
        content = await client.get(LIST_PAGE, params)
        page = soup(content)
        # Before publication the site answers with only this notice. Its normal pages carry the same
        # words in a script, so the text alone says nothing.
        if page.select_one("a[href]") is None and NOT_PUBLIC in content.decode("utf-8", "replace"):
            return Listing()
        rows = _rows(page)
        # A tournament can have individual and team events on separate tabs.
        kinds = {
            found[1]
            for link in page.select("a[href*=tnmtTypeId]")
            if (found := re.search(r"tnmtTypeId=(\w+)", str(link.get("href"))))
        }
        if len(kinds) > 1:
            rows = {}
            for kind in sorted(kinds):
                rows |= _rows(soup(await client.get(LIST_PAGE, params | {"tnmtTypeId": kind})))
        listing = Listing()
        for key, (kind, ages, grades, count) in rows.items():
            query = params | {"playingCategoryId": key}
            label = "단체전" if kind == "타입없음" else kind
            listing.categories.append(
                Category(
                    key=key,
                    discipline=DISCIPLINES.get(kind),
                    discipline_label=label,
                    label=f"{ages} {grades}".strip().replace(",", ", "),
                    url=f"{GROUP_PAGE}?tnmtId={query['tnmtId']}&playingCategoryId={key}",
                    params=query,
                    team_count=int(count) if count.isdigit() else None,
                )
            )
            # "A,B" play together, but a person looks for one grade.
            listing.divisions += [
                NormalizedDivision(
                    discipline=DISCIPLINES.get(kind),
                    discipline_label=label,
                    age_group=ages.replace(",", ", ") or None,
                    grade=GRADES.get(grade),
                    grade_label=grade or None,
                )
                for grade in grades.split(",")
            ]
        return listing

    async def read(self, client: SourceClient, event: Event, category: Category) -> NormalizedDraw:
        first = soup(await client.get(GROUP_PAGE, category.params))
        links = [
            (text(link), found[1])
            for link in first.select("a[href*=groupId]")
            if (found := re.search(r"groupId=(\d+)", str(link.get("href"))))
        ]
        if len(links) > MAX_GROUPS:
            raise UnexpectedFormat("groups")
        pages = [(label, first) for label, _ in links[:1]]
        for label, group in links[1:]:
            content = await client.get(GROUP_PAGE, category.params | {"groupId": group})
            pages.append((label, soup(content)))
        bracket = None
        if first.select_one("a[href*=roundMatch]"):
            bracket = soup(await client.get(BRACKET_PAGE, category.params))
        return parse_draw(pages, bracket)


def _rows(page: BeautifulSoup) -> dict[str, tuple[str, str, str, str]]:
    rows = {}
    for link in page.select("a[href*=playingCategoryId]"):
        line = link.find_parent("tr")
        found = re.search(r"playingCategoryId=(\d+)", str(link.get("href")))
        cells = texts(line.find_all("td")) if line else []
        if found and len(cells) >= 4:
            rows[found[1]] = (cells[0], cells[1], cells[2], cells[3])
    if not rows and page.select_one(".match-info-detail, .no-data, table") is None:
        raise UnexpectedFormat("draw list")
    return rows


def parse_draw(
    groups: Iterable[tuple[str, BeautifulSoup]], bracket: BeautifulSoup | None
) -> NormalizedDraw:
    groups = list(groups)
    book = EntryBook()
    pages = [*(page for _, page in groups), *([bracket] if bracket else [])]
    # Team events name no players, and then a bracket at the end belongs to the club's name.
    individual = any(
        page.select_one("#matchList p.name, #match .team .info span + span") for page in pages
    )
    options = {}
    for page in pages:
        for option in page.select("#selectTeam option"):
            club, _, players = (
                text(option).rpartition("(") if individual else (text(option), "", "")
            )
            options[str(option.get("value"))] = (players, club.strip())
    # By the site's own entry number, so the order does not follow the results.
    for key in sorted((k for k in options if k.isdigit() and int(k)), key=int):
        book.add(*_named(*options[key]))
    tables = [_group(label, page, book) for label, page in groups]
    matches = [
        _match(box, Stage.GROUP, label, "", order, book)
        for label, page in groups
        for order, (_, box) in enumerate(_boxes(page), start=1)
    ]
    knockout = list(_knockout(bracket, book)) if bracket else []
    if not matches and not knockout and not any(table.standings for table in tables):
        raise UnexpectedFormat("draw")
    _place(book, tables, matches, knockout)
    return NormalizedDraw(
        entries=book.entries(),
        groups=[table for table in tables if table.standings],
        matches=[*matches, *knockout],
    )


def _named(players: str, club: str) -> tuple[str, str]:
    """One spelling for "a, b", "a / b" and "a b"."""
    return re.sub(r"[\s,/()]+", "/", players).strip("/"), club


def _group(label: str, page: BeautifulSoup, book: EntryBook) -> NormalizedGroup:
    table = page.select_one("#result-table table")
    standings: list[NormalizedStanding] = []
    if table is None:
        return NormalizedGroup(label=label, standings=[])
    heads = texts(table.select("thead tr:first-child th"))
    if heads[:4] != ["순위", "팀명", "승", "패"] or heads[-1] != "Point":
        raise UnexpectedFormat("group table")
    for row in table.select("tbody tr"):
        cells = row.find_all("td")
        if len(cells) < 7:
            continue
        rank = text(cells[0])
        standings.append(
            NormalizedStanding(
                entry=book.add(*_cell_team(cells[1])),
                rank=int(rank) if rank.isdigit() else None,
                won=int(text(cells[2]) or 0),
                lost=int(text(cells[3]) or 0),
                points_for=int(text(cells[-3]) or 0),
                points_against=int(text(cells[-2]) or 0),
            )
        )
    return NormalizedGroup(label=label, standings=standings)


def _cell_team(cell: Tag) -> tuple[str, str]:
    """ "club <br> ( player / player )", or only a club for team events."""
    parts = text(cell)
    if cell.find("br") is None:
        return "", parts
    # Clubs have brackets in their names too, so only the last pair holds the players.
    club, _, players = parts.rpartition("(")
    return _named(players, club.strip())


def _boxes(page: BeautifulSoup) -> list[tuple[Slot, dict[str, Any]]]:
    """The match list, which has the full date and the state of every match."""
    boxes = []
    for box in page.select("#matchList .match-box"):
        when = _WHEN.search(text(box.select_one(".date")))
        status = STATUSES.get(text(box.select_one(".flag")).replace(" ", ""))
        left, right = box.select_one(".vs-block .left"), box.select_one(".vs-block .right")
        if status is None or left is None or right is None:
            raise UnexpectedFormat("match")
        pairs = []
        for line in box.select(".center .score > div"):
            values = [int(value) for value in re.findall(r"\d+", text(line))]
            if len(values) == 2:
                pairs.append(values)
        winner = None
        for side, team in ((Side.A, left), (Side.B, right)):
            if status == MatchStatus.FINISHED and "win" in (team.get("class") or []):
                winner = side
        scheduled_at, court = None, ""
        if when:
            year, month, day, hour, minute = (int(value) for value in when.groups()[:5])
            scheduled_at = datetime.combine(date(year, month, day), time(hour, minute), KST)
            court = when[6]
        slot = (f"{when[4]}:{when[5]}" if when else "", court)
        started = status != MatchStatus.SCHEDULED
        boxes.append(
            (
                slot,
                {
                    "status": status,
                    "winner": winner,
                    "teams": [_box_team(left), _box_team(right)],
                    "scores_a": [pair[0] for pair in pairs] if started else [],
                    "scores_b": [pair[1] for pair in pairs] if started else [],
                    "scheduled_at": scheduled_at,
                    "venue": text(page.select_one("#matchList .detail span:nth-of-type(3)")),
                    "court_label": court or None,
                },
            )
        )
    return boxes


def _box_team(side: Tag) -> tuple[str, str]:
    club = side.select_one("p:not(.name)")
    return _named(text(side.select_one("p.name")), text(club))


def _match(
    box: dict[str, Any], stage: Stage, group: str | None, label: str, order: int, book: EntryBook
) -> NormalizedMatch:
    values = {name: value for name, value in box.items() if name != "teams"}
    values["venue"] = values["venue"] or None
    (entry_a, held_a), (entry_b, held_b) = (_side(team, book) for team in box["teams"])
    return NormalizedMatch(
        stage=stage,
        group_label=group,
        round_label=label,
        round_order=order,
        entry_a=entry_a,
        entry_b=entry_b,
        placeholder_a=held_a,
        placeholder_b=held_b,
        **values,
    )


def _side(team: tuple[str, str], book: EntryBook) -> tuple[int | None, str | None]:
    players, club = team
    if players or book.knows(players, club):
        return book.add(players, club), None
    # Neither players nor a known team: a note such as "1조 1위".
    return None, club or None


def _knockout(page: BeautifulSoup, book: EntryBook) -> Iterable[NormalizedMatch]:
    boxes = dict(_boxes(page))
    labels = texts(page.select(".tournament-headers span"))
    columns = page.select(".tournament-brackets ul.bracket")
    if columns and len(labels) != len(columns):
        raise UnexpectedFormat("bracket")
    for order, (label, column) in enumerate(zip(labels, columns, strict=False), start=1):
        for item in column.select("li.item"):
            teams = item.select(".team")
            if len(teams) != 2:
                raise UnexpectedFormat("bracket")
            sides = [_bracket_team(team) for team in teams]
            head = text(item.select_one(".time"))
            if "부전승" in head:
                (entry_a, held_a), (entry_b, held_b) = (
                    (None, None) if side[1].lower() == "bye" else _side(side, book)
                    for side in sides
                )
                yield NormalizedMatch(
                    stage=Stage.KNOCKOUT,
                    round_label=label,
                    round_order=order,
                    status=MatchStatus.BYE,
                    entry_a=entry_a,
                    entry_b=entry_b,
                    placeholder_a=held_a,
                    placeholder_b=held_b,
                )
                continue
            clock, _, court = head.partition(" ")
            box = boxes.get((clock, court))
            if box is None or sorted(box["teams"]) != sorted(sides):
                box = _from_bracket(teams, sides, box, court)
            yield _match(box, Stage.KNOCKOUT, None, label, order, book)


def _bracket_team(team: Tag) -> tuple[str, str]:
    spans = texts(team.select(".info span"))
    return _named(spans[1] if len(spans) > 1 else "", spans[0] if spans else "")


def _from_bracket(
    teams: list[Tag], sides: list[tuple[str, str]], box: dict[str, Any] | None, court: str
) -> dict[str, Any]:
    """The bracket alone: who plays, and the points without the day."""
    a, b = ([int(v) for v in texts(team.select(".score span")) if v.isdigit()] for team in teams)
    wins = [len(team.select(".score .win")) for team in teams]
    finished = wins[0] != wins[1] and len(a) == len(b)
    return {
        "status": MatchStatus.FINISHED if finished else MatchStatus.SCHEDULED,
        "winner": (Side.A if wins[0] > wins[1] else Side.B) if finished else None,
        "teams": sides,
        "scores_a": a if finished else [],
        "scores_b": b if finished else [],
        "scheduled_at": box["scheduled_at"] if box else None,
        "venue": box["venue"] if box else None,
        "court_label": court or None,
    }


def _place(
    book: EntryBook,
    tables: list[NormalizedGroup],
    matches: list[NormalizedMatch],
    knockout: list[NormalizedMatch],
) -> None:
    """The page has no list of winners, but the final or the only group decides them."""
    if knockout:
        final = knockout[-1]
        last = [match for match in knockout if match.round_order == final.round_order]
        if len(last) == 1 and final.winner:
            sides = [final.entry_a, final.entry_b]
            first, second = sides if final.winner == Side.A else reversed(sides)
            if first is not None and second is not None:
                book.placements |= {first: 1, second: 2}
    elif len(tables) == 1 and all(match.status == MatchStatus.FINISHED for match in matches):
        for row in tables[0].standings:
            if row.rank and row.rank <= 3:
                book.placements[row.entry] = row.rank


async def collect(
    session: AsyncSession,
    client: SourceClient | None = None,
    *,
    sleep: Sleep = asyncio.sleep,
    now: datetime | None = None,
) -> CollectionRun:
    return await collect_draws(session, Reader(), client, sleep=sleep, now=now)
