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
from app.modules.sources.models import AccessMode, PolicyStatus, Source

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
    ("bkplay", "BKPLAY", "https://sfa.bkplay.kr/tournament/area/list.do"),
    ("badmintongame", "전국배드민턴대회", "https://www.badmintongame.co.kr/"),
    ("sponet", "스포넷", "https://play.google.com/store/apps/details?id=com.osn.sponet"),
    ("kba-results", "전문체육 경기 결과", "https://result.sports.or.kr/BM/INF500_1.do"),
    ("sports-portal", "스포츠지원포털", "https://g1.sports.or.kr/stat/stat06.do"),
    ("public-data", "공공데이터포털", "https://www.data.go.kr/data/15175270/fileData.do"),
    ("badmintonmart", "배드민턴마트", "https://badmintonmart.com/"),
    ("badmintonmania", "배드민턴매니아", "https://www.badmintonmania.co.kr/"),
    ("badmintonmarket", "배드민턴마켓", "https://www.badmintonmarket.co.kr/"),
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
    await session.commit()


async def main() -> None:
    engine = create_engine(str(get_settings().database_url))
    try:
        async with AsyncSession(engine) as session:
            await seed_reference_data(session)
    finally:
        await engine.dispose()
    sys.stdout.write(
        f"seeded {len(PROVINCES)} regions and {len(SOURCES) + len(OPEN_DATA_SOURCES)} sources\n"
    )


if __name__ == "__main__":
    asyncio.run(main())
