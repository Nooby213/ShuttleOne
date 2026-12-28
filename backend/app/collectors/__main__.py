"""Import data: `uv run python -m app.collectors [source ...]`.

Without arguments the synthetic sources run. A real source has to be named, for example
`ksoc-registrations`, so that nobody contacts a provider by accident. `--due` runs the real
sources whose interval has passed, for cron. `--watch` stays on and does the same by itself.
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Awaitable, Callable

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.collectors import (
    badmintongame,
    badmintongame_draws,
    badmintonmania,
    badmintonmarket,
    bkplay,
    bkplay_draws,
    open_data,
)
from app.collectors.pipeline import collect
from app.collectors.schedule import due_sources
from app.collectors.synthetic import ADAPTERS, ensure_synthetic_sources
from app.core.config import DataMode, get_settings
from app.core.database import create_engine
from app.core.logging import configure_logging
from app.modules.sources.models import CollectionRun, RunStatus

logger = logging.getLogger("shuttleone.scheduler")
WATCH_EVERY_SECONDS = 600

REAL_SOURCES: dict[str, Callable[[AsyncSession], Awaitable[CollectionRun]]] = {
    open_data.SOURCE_CODE: open_data.collect_registrations,
    bkplay.STATISTICS_CODE: bkplay.collect_statistics,
    bkplay.TOURNAMENTS_CODE: bkplay.collect_tournaments,
    badmintongame.SOURCE_CODE: badmintongame.collect_tournaments,
    # After the tournaments, because only draws of stored tournaments are read.
    bkplay_draws.SOURCE_CODE: bkplay_draws.collect,
    badmintongame_draws.SOURCE_CODE: badmintongame_draws.collect,
    badmintonmarket.SOURCE_CODE: badmintonmarket.collect_prices,
    badmintonmania.SOURCE_CODE: badmintonmania.collect_prices,
}


async def main(codes: list[str]) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.data_mode is not DataMode.DEMO and set(codes) & set(ADAPTERS):
        sys.exit("synthetic sources can only run when SHUTTLEONE_DATA_MODE=demo")
    engine = create_engine(str(settings.database_url))
    failed = False
    try:
        for code in codes:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                if code in REAL_SOURCES:
                    run = await REAL_SOURCES[code](session)
                else:
                    await ensure_synthetic_sources(session)
                    run = await collect(session, ADAPTERS[code])
                failed |= run.status == RunStatus.FAILED
    finally:
        await engine.dispose()
    return int(failed)


async def run_due(engine: AsyncEngine) -> bool:
    """Runs what is due, one source after another. Returns whether all of it worked."""
    async with AsyncSession(engine) as session:
        due = await due_sources(session, REAL_SOURCES)
    worked = True
    for code in due:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            worked &= (await REAL_SOURCES[code](session)).status != RunStatus.FAILED
    return worked


async def scheduled(*, watch: bool) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(str(settings.database_url))
    try:
        if not watch:
            return int(not await run_due(engine))
        logger.info("scheduler started", extra={"fields": {"sources": list(REAL_SOURCES)}})
        while True:
            try:
                await run_due(engine)
            except (SQLAlchemyError, OSError) as exc:
                # A database that restarts must not end the scheduler.
                logger.warning("schedule skipped", extra={"fields": {"error": type(exc).__name__}})
            await asyncio.sleep(WATCH_EVERY_SECONDS)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    known = [*ADAPTERS, *REAL_SOURCES]
    parser = argparse.ArgumentParser(prog="python -m app.collectors", description=__doc__)
    parser.add_argument(
        "sources", nargs="*", metavar="source", help=", ".join([*ADAPTERS, *REAL_SOURCES])
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--due", action="store_true", help="run the real sources that are due")
    mode.add_argument("--watch", action="store_true", help="keep running what is due")
    args = parser.parse_args()
    chosen = args.sources
    if args.due or args.watch:
        if chosen:
            parser.error("--due and --watch choose the sources themselves")
        try:
            sys.exit(asyncio.run(scheduled(watch=args.watch)))
        except KeyboardInterrupt:
            sys.exit(0)
    if unknown := set(chosen) - set(known):
        parser.error(f"unknown source: {', '.join(sorted(unknown))}")
    sys.exit(asyncio.run(main(chosen or list(ADAPTERS))))
