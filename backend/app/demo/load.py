"""Replace the demo data in the database: `uv run python -m app.demo.load`.

This also clears what the synthetic sources imported (`python -m app.collectors`). Dates are
relative to today, so run it again when the demo looks old.
Tournament IDs stay the same.
"""

import argparse
import asyncio
import sys
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.synthetic import SYNTHETIC_SOURCES, ensure_synthetic_sources
from app.core.clock import kst_today
from app.core.config import DataMode, get_settings
from app.core.database import create_engine
from app.demo.draws import load_draws, tournament_uuid
from app.demo.generator import DEFAULT_COUNT, DEFAULT_SEED, generate_dataset
from app.demo.prices import load_prices
from app.demo.schemas import DemoDataset, DemoTournament
from app.demo.statistics import load_statistics
from app.modules.regions.models import Region
from app.modules.sources.models import EntityType, Source, SourceRecord
from app.modules.tournaments.models import (
    Discipline,
    Division,
    Grade,
    Tournament,
    TournamentSource,
    TournamentStatus,
)

DEMO_SOURCE = "demo"
DISCIPLINE_LABELS = {
    Discipline.MENS_SINGLES: "남자단식",
    Discipline.WOMENS_SINGLES: "여자단식",
    Discipline.MENS_DOUBLES: "남자복식",
    Discipline.WOMENS_DOUBLES: "여자복식",
    Discipline.MIXED_DOUBLES: "혼합복식",
}


def _divisions(item: DemoTournament) -> list[Division]:
    expanded = [(group, grade) for group in item.divisions for grade in group.grades]
    return [
        Division(
            discipline=group.discipline,
            discipline_label=DISCIPLINE_LABELS[group.discipline],
            age_group=group.age_group,
            grade=grade,
            grade_label="초심" if grade is Grade.BEGINNER else f"{grade}조",
            sort_order=order,
        )
        for order, (group, grade) in enumerate(expanded)
    ]


async def load_dataset(session: AsyncSession, dataset: DemoDataset) -> None:
    await ensure_synthetic_sources(session)
    synthetic = select(Source.id).where(Source.code.in_(SYNTHETIC_SOURCES))
    source_id = await session.scalar(select(Source.id).where(Source.code == DEMO_SOURCE))
    await session.execute(delete(Tournament).where(Tournament.is_synthetic))
    await session.execute(delete(SourceRecord).where(SourceRecord.source_id.in_(synthetic)))

    regions = {region.code: region for region in await session.scalars(select(Region))}
    for item in dataset.tournaments:
        record = SourceRecord(
            source_id=source_id,
            entity_type=EntityType.TOURNAMENT,
            external_id=item.id,
            observed_at=item.observed_at,
        )
        session.add(
            Tournament(
                id=tournament_uuid(item.id),
                title=item.title,
                is_synthetic=True,
                tournament_type=item.tournament_type,
                region_id=regions[item.region_code].id,
                organizer=item.organizer,
                venue=item.venue,
                start_date=item.start_date,
                end_date=item.end_date,
                registration_open_on=item.registration_open_on,
                registration_close_on=item.registration_close_on,
                status_override=item.status if item.status is TournamentStatus.CANCELLED else None,
                capabilities=item.capabilities,
                divisions=_divisions(item),
                source_links=[TournamentSource(record=record)],
            )
        )
    await session.flush()
    if source_id is not None:
        labels = {str(code): label for code, label in DISCIPLINE_LABELS.items()}
        await load_draws(session, dataset, source_id, labels)
    await session.commit()


async def main(reference_date: date, count: int) -> None:
    settings = get_settings()
    if settings.data_mode is not DataMode.DEMO:
        sys.exit("demo data can only be loaded when SHUTTLEONE_DATA_MODE=demo")
    engine = create_engine(str(settings.database_url))
    try:
        async with AsyncSession(engine) as session:
            await load_dataset(session, generate_dataset(DEFAULT_SEED, reference_date, count))
            await load_prices(session, reference_date)
            await load_statistics(session, reference_date, DEFAULT_SEED)
            await session.commit()
    finally:
        await engine.dispose()
    sys.stdout.write(f"loaded {count} tournaments, statistics and prices around {reference_date}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m app.demo.load", description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=None)
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
    args = parser.parse_args()
    asyncio.run(main(args.date or kst_today(), args.count))
