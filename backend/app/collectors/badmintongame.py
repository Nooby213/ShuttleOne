"""전국배드민턴대회 (badmintongame.co.kr): listed tournaments with their divisions.

Personal use only. The pages with draws and results name players, so they are not read.
"""

import asyncio
import json
import re
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import NormalizedDivision, NormalizedTournament, RawItem
from app.collectors.http import SourceClient, UnexpectedFormat
from app.collectors.pipeline import Sleep
from app.collectors.region_names import REGIONS
from app.collectors.web import collect_pages, soup, text
from app.modules.sources.models import CollectionRun
from app.modules.tournaments.models import Discipline, Grade, TournamentStatus

SITE = "https://www.badmintongame.co.kr"
SOURCE_CODE = "badmintongame"
MAX_TOURNAMENTS = 200
DISCIPLINES = {
    "남단": Discipline.MENS_SINGLES,
    "여단": Discipline.WOMENS_SINGLES,
    "남복": Discipline.MENS_DOUBLES,
    "여복": Discipline.WOMENS_DOUBLES,
    "혼복": Discipline.MIXED_DOUBLES,
}
# "C1" and "C2" are subdivisions of C. Any other label keeps its text but gets no grade.
_GRADE = re.compile(r"([SABCD])\d?")


async def fetch(client: SourceClient) -> list[RawItem]:
    page = soup(await client.get(f"{SITE}/league.php", {"list": "1"}))
    total = re.search(r"총\s*(\d+)\s*개 대회", text(page))
    regions: dict[str, str] = {}
    for card in page.select("a.bm-league"):
        link = re.search(r"league\.php\?id=(\d+)", str(card.get("href")))
        if link is None:
            raise UnexpectedFormat("list item")
        regions[link[1]] = text(card.select_one(".bm-league__region"))
    if total is None or len(regions) != int(total[1]) or len(regions) > MAX_TOURNAMENTS:
        raise UnexpectedFormat("list")
    items: list[RawItem] = []
    for key, region in regions.items():
        detail = parse_detail(await client.get(f"{SITE}/league.php", {"id": key}))
        items.append(detail | {"id": key, "region": region})
    return items


def parse_detail(content: bytes) -> dict[str, Any]:
    page = soup(content)
    event: dict[str, Any] | None = None
    for script in page.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except ValueError as exc:
            raise UnexpectedFormat("event data") from exc
        if isinstance(data, dict) and data.get("@type") == "SportsEvent":
            event = data
    if event is None:
        raise UnexpectedFormat("event data")
    registration = ""
    for label in page.select(".bm-info__row dt"):
        if text(label) == "접수 일정":
            registration = text(label.find_next_sibling("dd"))
    divisions = [
        (text(section.find("h4")), text(cells[0]), text(cells[1]))
        for section in page.select(".bm-event")
        for row in section.select("tbody tr")
        if len(cells := row.find_all("td")) == 2 and text(cells[1])
    ]
    return {"event": event, "registration": registration, "divisions": divisions}


def registration_dates(value: str, start: date) -> tuple[date | None, date | None]:
    """ "12월 1일 ~ 1월 2일 18시" has no years. Both days fall in the year up to the start."""
    found = re.findall(r"(\d{1,2})월\s*(\d{1,2})일", value)
    if len(found) != 2:
        return None, None

    def latest_before(month: int, day: int, limit: date) -> date:
        year = limit.year if (month, day) <= (limit.month, limit.day) else limit.year - 1
        return date(year, month, day)

    (open_month, open_day), (close_month, close_day) = [(int(m), int(d)) for m, d in found]
    closes = latest_before(close_month, close_day, start)
    return latest_before(open_month, open_day, closes), closes


def venue(location: Any) -> str | None:
    """One place, or a list of them when the event uses several halls."""
    places = location if isinstance(location, list) else [location]
    return ", ".join(place["name"] for place in places if place and place.get("name")) or None


def normalize(raw: RawItem) -> NormalizedTournament:
    event = raw["event"]
    start = date.fromisoformat(event["startDate"][:10])
    opens, closes = registration_dates(raw["registration"], start)
    cancelled = str(event.get("eventStatus", "")).endswith("EventCancelled")
    return NormalizedTournament(
        external_id=raw["id"],
        title=event["name"],
        region_code=REGIONS.get(raw["region"].split("-")[0]),  # "충남-청양군"
        venue=venue(event.get("location")),
        start_date=start,
        end_date=date.fromisoformat((event.get("endDate") or event["startDate"])[:10]),
        registration_open_on=opens,
        registration_close_on=closes,
        status_override=TournamentStatus.CANCELLED if cancelled else None,
        origin_url=f"{SITE}/league.php?id={raw['id']}",
        divisions=[
            NormalizedDivision(
                discipline=DISCIPLINES.get(discipline),
                discipline_label=discipline,
                age_group=age or None,
                grade=Grade(match[1]) if (match := _GRADE.fullmatch(grade)) else None,
                grade_label=grade,
            )
            for discipline, age, grade in raw["divisions"]
        ],
    )


async def collect_tournaments(
    session: AsyncSession, client: SourceClient | None = None, *, sleep: Sleep = asyncio.sleep
) -> CollectionRun:
    return await collect_pages(session, SOURCE_CODE, fetch, normalize, client, sleep)
