"""Invented registration statistics, so the page can be developed and tested without real ones."""

import random
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.players.models import AthleteCategory, AthleteStatistic, DistrictStatistic
from app.modules.regions.models import Region
from app.modules.sources.models import DatasetRelease, Source

REGISTRATIONS = "demo-registrations"
DISTRICTS = "demo-districts"
AGES = ("10", "20", "30", "40", "50", "60", "70", "80")


async def load_statistics(session: AsyncSession, today: date, seed: int) -> None:
    """Replaces the invented statistics. The caller commits."""
    rng = random.Random(seed)  # noqa: S311 - repeatable demo data, not a secret
    regions = list(await session.scalars(select(Region).order_by(Region.sort_order)))
    sources = {
        source.code: source.id
        for source in await session.scalars(
            select(Source).where(Source.code.in_((REGISTRATIONS, DISTRICTS)))
        )
    }
    old = select(DatasetRelease.id).where(DatasetRelease.source_id.in_(sources.values()))
    for table in (AthleteStatistic, DistrictStatistic):
        await session.execute(delete(table).where(table.release_id.in_(old)))
    await session.execute(
        delete(DatasetRelease).where(DatasetRelease.source_id.in_(sources.values()))
    )

    def release(code: str, day: date, rows: int) -> DatasetRelease:
        return DatasetRelease(
            id=uuid4(),
            source_id=sources[code],
            modified_on=day,
            file_sha256=f"demo-{day.isoformat()}",
            row_count=rows,
        )

    # Small numbers before 2023, like the real file, so the page has a break to explain.
    years = range(2020, today.year + 1)
    annual = release(REGISTRATIONS, today, len(years) * len(regions))
    session.add(annual)
    await session.flush()
    for year in years:
        for region in regions:
            male, female = rng.randint(4, 20), rng.randint(3, 15)
            if year >= 2023:
                male, female = male * 30, female * 30
            session.add(
                AthleteStatistic(
                    source_id=annual.source_id,
                    release_id=annual.id,
                    sport="배드민턴",
                    category=AthleteCategory.PLAYER,
                    year=year,
                    region_label=region.short_name,
                    region_id=region.id,
                    male_count=male,
                    female_count=female,
                    person_count=male + female,
                )
            )

    districts = [(region, f"가상{number}구") for region in regions for number in (1, 2, 3)]
    ages = [[rng.randint(5, 90) for _ in AGES] for _ in districts]
    for days_ago in (14, 7, 0):
        day = release(DISTRICTS, today - timedelta(days=days_ago), len(districts))
        session.add(day)
        await session.flush()
        for (region, label), counts in zip(districts, ages, strict=True):
            counts[rng.randrange(len(AGES))] += rng.randint(0, 3)
            people = sum(counts)
            male = people * 3 // 5
            session.add(
                DistrictStatistic(
                    release_id=day.id,
                    province_label=region.short_name,
                    district_label=label,
                    region_id=region.id,
                    player_count=people,
                    male_count=male,
                    female_count=people - male,
                    age_counts=dict(zip(AGES, counts, strict=True)),
                    club_count=people // 40,
                )
            )
    await session.execute(
        update(Source)
        .where(Source.id.in_(sources.values()))
        .values(last_success_at=datetime.now(UTC))
    )
    await session.flush()
