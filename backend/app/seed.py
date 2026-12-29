"""Load reference data: `uv run python -m app.seed`. Safe to run repeatedly."""

import asyncio
import sys
from datetime import date
from typing import Any
from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import create_engine
from app.modules.regions.models import Region
from app.modules.sources.models import AccessMode, PolicyStatus, Source, UsageScope

# (code, official name, short name) in the order shown to users. Gwangju and Jeonnam merged on
# 2026-07-01, which leaves 16 provinces: see docs/05-SOURCES.md.
PROVINCES = [
    ("seoul", "서울특별시", "서울"),
    ("busan", "부산광역시", "부산"),
    ("daegu", "대구광역시", "대구"),
    ("incheon", "인천광역시", "인천"),
    ("jeonnam-gwangju", "전남광주통합특별시", "전남광주"),
    ("daejeon", "대전광역시", "대전"),
    ("ulsan", "울산광역시", "울산"),
    ("sejong", "세종특별자치시", "세종"),
    ("gyeonggi", "경기도", "경기"),
    ("gangwon", "강원특별자치도", "강원"),
    ("chungbuk", "충청북도", "충북"),
    ("chungnam", "충청남도", "충남"),
    ("jeonbuk", "전북특별자치도", "전북"),
    ("gyeongbuk", "경상북도", "경북"),
    ("gyeongnam", "경상남도", "경남"),
    ("jeju", "제주특별자치도", "제주"),
]

# Candidates from docs/05-SOURCES.md. None of them is approved, so none can be collected.
SOURCES = [
    ("sponet", "스포넷", "https://play.google.com/store/apps/details?id=com.osn.sponet"),
    ("kba-results", "전문체육 경기 결과", "https://result.sports.or.kr/BM/INF500_1.do"),
    ("sports-portal", "스포츠지원포털", "https://g1.sports.or.kr/stat/stat06.do"),
    ("public-data", "공공데이터포털", "https://www.data.go.kr/data/15175270/fileData.do"),
    ("badmintonmart", "배드민턴마트", "https://badmintonmart.com/"),
]

# Open data whose licence was read and allows reuse without conditions. Approving a source is a
# reviewed change to this list; everything else stays disabled. See docs/DATA_SOURCE_POC.md.
OPEN_DATA_SOURCES: list[dict[str, Any]] = [
    {
        "code": "ksoc-registrations",
        "name": "대한체육회 시도별 경기인 등록 현황",
        "base_url": "https://www.data.go.kr/data/15175270/fileData.do",
        "access_mode": AccessMode.FILE,
        "policy_status": PolicyStatus.APPROVED,
        "enabled": True,
        "capabilities": ["athlete_statistics"],
        "allowlisted_hosts": ["www.data.go.kr"],
        "poll_interval_seconds": 86_400,
        "policy_url": "https://www.data.go.kr/catalog/15175270/fileData.json",
        "policy_checked_on": date(2026, 12, 27),
    },
]

# Collected for the owner's own use where nobody else can see it, which the pipeline enforces. The
# terms bar commercial use and passing the data on. See docs/DATA_COLLECTION_STRATEGY.md.
_PERSONAL = {
    "access_mode": AccessMode.HTML,
    "policy_status": PolicyStatus.APPROVED,
    "enabled": True,
    "usage_scope": UsageScope.PERSONAL,
    "policy_checked_on": date(2026, 12, 27),
}
_BKPLAY = {
    "allowlisted_hosts": ["sfa.bkplay.kr"],
    "policy_url": "https://sfa.bkplay.kr/terms/use.do",
}
PERSONAL_SOURCES: list[dict[str, Any]] = [
    {
        **_PERSONAL,
        **_BKPLAY,
        "code": "bkplay",
        "name": "BKPLAY",
        "base_url": "https://sfa.bkplay.kr/tournament/area/list.do",
        "capabilities": ["tournaments"],
        "poll_interval_seconds": 43_200,
    },
    {
        **_PERSONAL,
        **_BKPLAY,
        "code": "bkplay-statistics",
        "name": "BKPLAY 등록 현황",
        "base_url": "https://sfa.bkplay.kr/org/statistics/member.do?viewType=AGE",
        "capabilities": ["district_statistics"],
        "poll_interval_seconds": 86_400,
    },
    {
        **_PERSONAL,
        "code": "badmintongame",
        "name": "전국배드민턴대회",
        "base_url": "https://www.badmintongame.co.kr/",
        "capabilities": ["tournaments"],
        "allowlisted_hosts": ["www.badmintongame.co.kr"],
        "poll_interval_seconds": 43_200,
        "policy_url": "https://www.badmintongame.co.kr/bbs/content.php?co_id=provision",
    },
    # Every two hours: results during an event are useful the same day, and a run without anything
    # to read again makes no more than one request for each tournament.
    {
        **_PERSONAL,
        **_BKPLAY,
        "code": "bkplay-draws",
        "name": "BKPLAY 대진과 결과",
        "base_url": "https://sfa.bkplay.kr/tournament/area/list.do",
        "capabilities": ["draws", "results"],
        "poll_interval_seconds": 7_200,
    },
    {
        **_PERSONAL,
        "code": "badmintongame-draws",
        "name": "전국배드민턴대회 대진과 결과",
        "base_url": "https://www.badmintongame.co.kr/",
        "capabilities": ["draws", "results"],
        "allowlisted_hosts": ["www.badmintongame.co.kr"],
        "poll_interval_seconds": 7_200,
        "policy_url": "https://www.badmintongame.co.kr/bbs/content.php?co_id=provision",
    },
    {
        **_PERSONAL,
        "code": "badmintonmarket",
        "name": "배드민턴마켓",
        "base_url": "https://www.badmintonmarket.co.kr/",
        "capabilities": ["prices"],
        "allowlisted_hosts": ["www.badmintonmarket.co.kr"],
        "poll_interval_seconds": 43_200,
        "policy_url": "https://www.badmintonmarket.co.kr/html/join_terms.html",
    },
    {
        **_PERSONAL,
        "code": "badmintonmania",
        "name": "배드민턴매니아",
        "base_url": "https://www.badmintonmania.co.kr/",
        "capabilities": ["prices"],
        "allowlisted_hosts": ["www.badmintonmania.co.kr"],
        "poll_interval_seconds": 43_200,
        # robots.txt closes the page with the terms, so only the rules for robots were read.
        "policy_url": "https://www.badmintonmania.co.kr/robots.txt",
    },
]


async def seed_reference_data(session: AsyncSession) -> None:
    for order, (code, name, short_name) in enumerate(PROVINCES, start=1):
        values = {"name": name, "short_name": short_name, "sort_order": order}
        await session.execute(
            insert(Region)
            .values(id=uuid4(), code=code, **values)
            .on_conflict_do_update(index_elements=[Region.code], set_=values)
        )
    candidates = [{"code": c, "name": n, "base_url": url} for c, n, url in SOURCES]
    for values in [*candidates, *OPEN_DATA_SOURCES]:
        # Existing rows stay untouched, so a reseed cannot undo an approval decision.
        await session.execute(
            insert(Source)
            .values(id=uuid4(), **values)
            .on_conflict_do_nothing(index_elements=[Source.code])
        )
    for values in PERSONAL_SOURCES:
        # Databases from before this list hold some of these as unchecked candidates.
        await session.execute(
            insert(Source)
            .values(id=uuid4(), **values)
            .on_conflict_do_update(
                index_elements=[Source.code],
                set_=values,
                where=Source.policy_status == PolicyStatus.NOT_CHECKED,
            )
        )
    await session.commit()


async def main() -> None:
    engine = create_engine(str(get_settings().database_url))
    try:
        async with AsyncSession(engine) as session:
            await seed_reference_data(session)
    finally:
        await engine.dispose()
    sources = len(SOURCES) + len(OPEN_DATA_SOURCES) + len(PERSONAL_SOURCES)
    sys.stdout.write(f"seeded {len(PROVINCES)} regions and {sources} sources\n")


if __name__ == "__main__":
    asyncio.run(main())
