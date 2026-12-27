"""Import tournaments: `uv run python -m app.collectors [source ...]`.

Without arguments the synthetic sources run. A real source has to be named, for example
`ksoc-registrations`, so that nobody contacts a provider by accident.
"""

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors import badmintongame, badmintonmania, badmintonmarket, bkplay, open_data
from app.collectors.pipeline import collect
from app.collectors.synthetic import ADAPTERS, ensure_synthetic_sources
from app.core.config import DataMode, get_settings
from app.core.database import create_engine
from app.core.logging import configure_logging
from app.modules.sources.models import CollectionRun, RunStatus

REAL_SOURCES: dict[str, Callable[[AsyncSession], Awaitable[CollectionRun]]] = {
    open_data.SOURCE_CODE: open_data.collect_registrations,
    bkplay.STATISTICS_CODE: bkplay.collect_statistics,
    bkplay.TOURNAMENTS_CODE: bkplay.collect_tournaments,
    badmintongame.SOURCE_CODE: badmintongame.collect_tournaments,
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


if __name__ == "__main__":
    known = [*ADAPTERS, *REAL_SOURCES]
    parser = argparse.ArgumentParser(prog="python -m app.collectors", description=__doc__)
    parser.add_argument(
        "sources", nargs="*", metavar="source", help=", ".join([*ADAPTERS, *REAL_SOURCES])
    )
    chosen = parser.parse_args().sources
    if unknown := set(chosen) - set(known):
        parser.error(f"unknown source: {', '.join(sorted(unknown))}")
    sys.exit(asyncio.run(main(chosen or list(ADAPTERS))))
