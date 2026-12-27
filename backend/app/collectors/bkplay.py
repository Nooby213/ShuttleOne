"""BKPLAY (sfa.bkplay.kr): open tournaments, and members and clubs by district.

Personal use only. Draws and results are read by `bkplay_draws`.
"""

import asyncio
import hashlib
import json
import re
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import NormalizedTournament, RawItem
from app.collectors.http import SourceClient, UnexpectedFormat
from app.collectors.pipeline import Counts, Sleep, run_logged
from app.collectors.region_names import REGIONS
from app.collectors.web import collect_pages, soup, text, texts
from app.core.clock import kst_today
from app.modules.players.models import DistrictStatistic
from app.modules.regions.models import Region
from app.modules.sources.models import CollectionRun, DatasetRelease, Source

SITE = "https://sfa.bkplay.kr"
TOURNAMENTS_CODE = "bkplay"
STATISTICS_CODE = "bkplay-statistics"
# In progress, open, registration closed, opening soon. Finished ones are left alone.
STATUSES = ("TP", "JI", "JC", "JB")
PAGE_SIZE = 50
MAX_PAGES = 10
AGES = ("80", "70", "60", "50", "40", "30", "20", "10")
MIN_SHARE_OF_LAST_RELEASE = 0.9
_DATE = re.compile(r"(\d{4})[.-](\d{1,2})[.-](\d{1,2})")


async def fetch_tournaments(client: SourceClient) -> list[RawItem]:
    found: dict[str, dict[str, str]] = {}
    for status in STATUSES:
        for page in range(1, MAX_PAGES + 1):
            params = {"status": status, "pageNo": str(page), "pageRowCnt": str(PAGE_SIZE)}
            cards, total = parse_list(await client.get(f"{SITE}/tournament/area/list.do", params))
            found |= {card["id"]: card for card in cards}
            if page * PAGE_SIZE >= total:
                break
    items: list[RawItem] = []
    for card in found.values():
        params = {"tnmtId": card["id"], "tnmtRound": card["round"]}
        content = await client.get(f"{SITE}/tournament/detail.do", params)
        items.append(card | parse_detail(content))
    return items


def parse_list(content: bytes) -> tuple[list[dict[str, str]], int]:
    page = soup(content)
    found = re.search(r"Total\s*([\d,]+)\s*건", text(page))
    if found is None:
        raise UnexpectedFormat("list")
    total = int(found[1].replace(",", ""))
    cards = []
    for title in page.select("ul.competition-list li a.title"):
        link = re.search(r"tnmtId=(\d+)&tnmtRound=(\d+)", str(title.get("href")))
        body = title.find_next("div", class_="txt-cont")
        if link is None or body is None:
            raise UnexpectedFormat("list item")
        card = {"id": link[1], "round": link[2], "title": text(title)}
        for line in body.find_all("div"):
            label, _, value = text(line).partition(" : ")
            card[label] = value
        cards.append(card)
    if total and not cards:
        raise UnexpectedFormat("empty list")
    return cards, total


def parse_detail(content: bytes) -> dict[str, str]:
    """The table on the page. It has a phone number too, which is not kept."""
    rows = {}
    for head in soup(content).select("th[scope=row]"):
        if (label := text(head)) in ("참가지역", "접수기간", "주최", "주관"):
            rows[label] = text(head.find_next_sibling("td"))
    if "접수기간" not in rows:
        raise UnexpectedFormat("detail")
    return rows


def dates(value: str) -> list[date]:
    return [date(int(year), int(month), int(day)) for year, month, day in _DATE.findall(value)]


def normalize_tournament(raw: RawItem) -> NormalizedTournament:
    start, end = dates(raw["기간"])
    registration = dates(raw["접수기간"])
    opens, closes = registration if len(registration) == 2 else (None, None)
    return NormalizedTournament(
        external_id=f"{raw['id']}-{raw['round']}",
        title=raw["title"],
        # Who may enter, which for a local tournament is also where it is. Otherwise unknown.
        region_code=REGIONS.get(raw.get("참가지역", "").split(" ")[0]),
        organizer=raw.get("주관") or raw.get("주최") or None,
        venue=raw.get("장소") or None,
        start_date=start,
        end_date=end,
        registration_open_on=opens,
        registration_close_on=closes,
        origin_url=f"{SITE}/tournament/detail.do?tnmtId={raw['id']}&tnmtRound={raw['round']}",
    )


async def collect_tournaments(
    session: AsyncSession, client: SourceClient | None = None, *, sleep: Sleep = asyncio.sleep
) -> CollectionRun:
    return await collect_pages(
        session, TOURNAMENTS_CODE, fetch_tournaments, normalize_tournament, client, sleep
    )


Table = dict[tuple[str, str], list[int]]


def parse_table(content: bytes, headers: list[str]) -> Table:
    """One table, checked against its own total row and row sums."""
    table = soup(content).find("table")
    if table is None or texts(table.select("thead th")) != headers:
        raise UnexpectedFormat("statistics table")
    total: list[int] | None = None
    rows: Table = {}
    for line in table.select("tbody tr"):
        cells = texts(line.find_all("td"))
        try:
            if "total" in (line.get("class") or []):
                total = [int(cell) for cell in cells[1:]]
                continue
            key, values = (cells[0], cells[1]), [int(cell) for cell in cells[2:]]
            valid = key not in rows and values[0] == sum(values[1:])
        except (ValueError, IndexError) as exc:
            raise UnexpectedFormat("statistics row") from exc
        if not valid:
            raise UnexpectedFormat("statistics row")
        rows[key] = values
    if not rows or total != [sum(column) for column in zip(*rows.values(), strict=True)]:
        raise UnexpectedFormat("statistics total")
    return rows


async def fetch_statistics(client: SourceClient) -> list[dict[str, Any]]:
    async def table(page: str, view: str, *headers: str) -> Table:
        content = await client.get(f"{SITE}/org/statistics/{page}", {"viewType": view})
        return parse_table(content, ["소속 시/도", "소속 시/군/구", "합계", *headers])

    ages = await table("member.do", "AGE", "연령별", *(f"{age}대" for age in AGES))
    sexes = await table("member.do", "SEX", "성별", "남자", "여자")
    clubs = await table("team.do", "CITY", "소속 리그", "클럽")
    # The site can change between two requests. Then the next run gets a consistent pair.
    if ages.keys() != sexes.keys() or any(ages[key][0] != sexes[key][0] for key in ages):
        raise UnexpectedFormat("age and sex tables disagree")
    return [
        {
            "province_label": key[0],
            "district_label": key[1],
            "player_count": sexes[key][0],
            "male_count": sexes[key][1],
            "female_count": sexes[key][2],
            "age_counts": dict(zip(AGES, ages[key][1:], strict=True)),
            "club_count": clubs[key][0] if key in clubs else None,
        }
        for key in sorted(ages)
    ]


async def collect_statistics(
    session: AsyncSession,
    client: SourceClient | None = None,
    *,
    sleep: Sleep = asyncio.sleep,
    today: date | None = None,
) -> CollectionRun:
    """Keeps a snapshot for each day on which the numbers differ from the last one.

    The site shows no reference date, so these snapshots are the only history there is.
    """

    async def work(source: Source) -> tuple[Counts, int]:
        async with client or SourceClient(source.allowlisted_hosts, sleep=sleep) as http:
            rows = await fetch_statistics(http)
        counts = await _store_statistics(session, source.id, rows, today or kst_today())
        return counts, http.retries

    return await run_logged(session, STATISTICS_CODE, work)


async def _store_statistics(
    session: AsyncSession, source_id: UUID, rows: list[dict[str, Any]], today: date
) -> Counts:
    last = await session.scalar(
        select(DatasetRelease)
        .where(DatasetRelease.source_id == source_id)
        .order_by(DatasetRelease.modified_on.desc())
        .limit(1)
    )
    if last and last.file_sha256 == _digest(rows, last.modified_on):
        return Counts(unchanged=len(rows))
    if last and len(rows) < last.row_count * MIN_SHARE_OF_LAST_RELEASE:
        raise UnexpectedFormat("too few rows")
    if last and last.modified_on == today:
        # One snapshot a day: the newest wins.
        release = last
        await session.execute(
            delete(DistrictStatistic).where(DistrictStatistic.release_id == last.id)
        )
    else:
        release = DatasetRelease(id=uuid4(), source_id=source_id, modified_on=today)
        session.add(release)
    release.file_sha256, release.row_count = _digest(rows, today), len(rows)
    await session.flush()
    regions = {region.code: region.id for region in await session.scalars(select(Region))}
    session.add_all(
        DistrictStatistic(
            release_id=release.id,
            region_id=regions.get(REGIONS.get(row["province_label"], "")),
            **row,
        )
        for row in rows
    )
    await session.flush()
    return Counts(created=len(rows))


def _digest(rows: list[dict[str, Any]], day: date) -> str:
    """Includes the day, because the same numbers may return later."""
    content = json.dumps([day.isoformat(), rows], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()
