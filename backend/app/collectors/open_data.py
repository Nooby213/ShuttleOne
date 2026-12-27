"""Registration statistics from the public data portal (data.go.kr, dataset 15175270).

The file is published without conditions on reuse and without a login. The steps are those of the
page's own download button. When the portal asks for a CAPTCHA the import stops.
"""

import asyncio
import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.http import SourceClient
from app.collectors.pipeline import Counts, Sleep, run_logged
from app.modules.players.models import AthleteCategory, AthleteStatistic
from app.modules.regions.models import Region
from app.modules.sources.models import CollectionRun, DatasetRelease, Source
from app.seed import PROVINCES

SOURCE_CODE = "ksoc-registrations"
DATASET_ID = "15175270"
PORTAL = "https://www.data.go.kr"
SPORT = "배드민턴"
COLUMNS = ["경기인구분", "연도", "시도", "종목", "남자", "여자", "계"]
CATEGORIES = {"선수": AthleteCategory.PLAYER, "지도자": AthleteCategory.COACH}
NO_REGION = "시도없음"
REGIONS = {short_name: code for code, _, short_name in PROVINCES} | {
    "광주": "jeonnam-gwangju",
    "전남": "jeonnam-gwangju",
}
# A release that suddenly holds far fewer rows is more likely broken than true.
MIN_SHARE_OF_LAST_RELEASE = 0.9


class UnexpectedFormat(Exception):
    """The page or the file no longer looks the way this collector knows it."""


class CaptchaRequired(Exception):
    """The portal wants a person. The collector stops instead of working around it."""


class Row(BaseModel):
    model_config = ConfigDict(frozen=True)

    category: AthleteCategory
    year: int = Field(ge=1900, le=2100)
    region_label: str
    male_count: int = Field(ge=0)
    female_count: int = Field(ge=0)
    person_count: int = Field(ge=0)

    @model_validator(mode="after")
    def check_sum(self) -> "Row":
        if self.male_count + self.female_count != self.person_count:
            raise ValueError("male and female do not add up to the total")
        return self


@dataclass
class Parsed:
    rows: list[Row]
    rejected: int


async def fetch_modified_on(client: SourceClient) -> date:
    raw = await client.get(f"{PORTAL}/catalog/{DATASET_ID}/fileData.json")
    try:
        return date.fromisoformat(json.loads(raw)["dateModified"])
    except (ValueError, KeyError, TypeError) as exc:
        raise UnexpectedFormat("metadata") from exc


async def fetch_file(client: SourceClient) -> bytes:
    page = (await client.get(f"{PORTAL}/data/{DATASET_ID}/fileData.do")).decode("utf-8", "replace")
    detail = re.search(rf"fn_fileDataDown\('{DATASET_ID}', '(uddi:[0-9a-f-]+)'", page)
    if detail is None:
        raise UnexpectedFormat("download button")
    answer = await client.post(
        f"{PORTAL}/tcs/dss/selectFileDataDownload.do",
        {
            "publicDataPk": DATASET_ID,
            "publicDataDetailPk": detail[1],
            "atchFileId": "",
            "fileDetailSn": "1",
            "publicDataTyCode": "PR0051",
        },
    )
    try:
        info = json.loads(answer)
        file = {"atchFileId": info["atchFileId"], "fileDetailSn": str(info["fileDetailSn"])}
        name = info["dataSetFileDetailInfo"]["dataNm"]
        limit = json.loads(await client.post(f"{PORTAL}/cmm/cmm/check-limit.json", file))
        needs_captcha = limit["needCaptcha"]
    except (ValueError, KeyError, TypeError) as exc:
        raise UnexpectedFormat("download details") from exc
    if needs_captcha is not False:
        raise CaptchaRequired
    return await client.get(f"{PORTAL}/cmm/cmm/fileDownload.do", {**file, "dataNm": name})


def parse(content: bytes) -> list[dict[str, str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp949")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames != COLUMNS:
        raise UnexpectedFormat("columns")
    return list(reader)


def normalize(raw_rows: list[dict[str, str]]) -> Parsed:
    """Keeps badminton only. A row that cannot be trusted is counted, not repaired."""
    parsed = Parsed(rows=[], rejected=0)
    seen: set[tuple[str, int, str]] = set()
    for raw in raw_rows:
        if raw["종목"] != SPORT:
            continue
        try:
            row = Row(
                category=CATEGORIES[raw["경기인구분"]],
                year=int(raw["연도"]),
                region_label=raw["시도"],
                male_count=int(raw["남자"]),
                female_count=int(raw["여자"]),
                person_count=int(raw["계"]),
            )
            if row.region_label not in REGIONS and row.region_label != NO_REGION:
                raise ValueError("unknown region")
            key = (row.category, row.year, row.region_label)
            if key in seen:
                raise ValueError("duplicate row")
        except (ValueError, KeyError, TypeError):
            parsed.rejected += 1
        else:
            seen.add(key)
            parsed.rows.append(row)
    return parsed


async def collect_registrations(
    session: AsyncSession, client: SourceClient | None = None, *, sleep: Sleep = asyncio.sleep
) -> CollectionRun:
    """Imports the file only when the portal reports a new date and the content differs."""

    async def work(source: Source) -> tuple[Counts, int]:
        async with client or SourceClient(source.allowlisted_hosts, sleep=sleep) as http:
            last = await session.scalar(
                select(DatasetRelease)
                .where(DatasetRelease.source_id == source.id)
                .order_by(DatasetRelease.modified_on.desc(), DatasetRelease.fetched_at.desc())
                .limit(1)
            )
            modified_on = await fetch_modified_on(http)
            if last and last.modified_on == modified_on:
                return Counts(unchanged=last.row_count), http.retries
            content = await fetch_file(http)
            return await _store(session, source.id, last, modified_on, content), http.retries

    return await run_logged(session, SOURCE_CODE, work)


async def _store(
    session: AsyncSession,
    source_id: UUID,
    last: DatasetRelease | None,
    modified_on: date,
    content: bytes,
) -> Counts:
    digest = hashlib.sha256(content).hexdigest()
    known = await session.scalar(
        select(DatasetRelease).where(
            DatasetRelease.source_id == source_id, DatasetRelease.file_sha256 == digest
        )
    )
    if known and last and known.id == last.id:
        known.modified_on = modified_on
        return Counts(unchanged=known.row_count)
    parsed = normalize(parse(content))
    if not parsed.rows:
        raise UnexpectedFormat("no badminton rows")
    if last and len(parsed.rows) < last.row_count * MIN_SHARE_OF_LAST_RELEASE:
        raise UnexpectedFormat("too few rows")

    if known is None:
        known = DatasetRelease(id=uuid4(), source_id=source_id, file_sha256=digest)
        session.add(known)
    known.modified_on, known.row_count = modified_on, len(parsed.rows)
    await session.flush()

    counts = Counts(failed=parsed.rejected)
    regions = {region.code: region.id for region in await session.scalars(select(Region))}
    fields = ("male_count", "female_count", "person_count")
    stored = {
        (row.category, row.year, row.region_label): tuple(getattr(row, name) for name in fields)
        for row in await session.scalars(
            select(AthleteStatistic).where(
                AthleteStatistic.source_id == source_id, AthleteStatistic.sport == SPORT
            )
        )
    }
    values = []
    for row in parsed.rows:
        before = stored.get((row.category, row.year, row.region_label))
        if before is None:
            counts.created += 1
        elif before != tuple(getattr(row, name) for name in fields):
            counts.updated += 1
        else:
            counts.unchanged += 1
        values.append(
            {
                "id": uuid4(),
                "source_id": source_id,
                "release_id": known.id,
                "sport": SPORT,
                "region_id": regions.get(REGIONS.get(row.region_label, "")),
                **row.model_dump(),
            }
        )
    statement = insert(AthleteStatistic).values(values)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["source_id", "sport", "category", "year", "region_label"],
            set_={name: statement.excluded[name] for name in ("release_id", "region_id", *fields)},
        )
    )
    return counts
