"""Import tournaments: `uv run python -m app.collectors [source ...]`.

Without arguments every available source runs. Only synthetic sources exist until a provider
gives permission.
"""

import argparse
import asyncio
import sys

from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.pipeline import collect
from app.collectors.synthetic import ADAPTERS, ensure_synthetic_sources
from app.core.config import DataMode, get_settings
from app.core.database import create_engine
from app.core.logging import configure_logging
from app.modules.sources.models import RunStatus


async def main(codes: list[str]) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.data_mode is not DataMode.DEMO:
        sys.exit("synthetic sources can only run when SHUTTLEONE_DATA_MODE=demo")
    engine = create_engine(str(settings.database_url))
    failed = False
    try:
        for code in codes:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await ensure_synthetic_sources(session)
                run = await collect(session, ADAPTERS[code])
                failed |= run.status == RunStatus.FAILED
    finally:
        await engine.dispose()
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m app.collectors", description=__doc__)
    parser.add_argument("sources", nargs="*", metavar="source", help=", ".join(ADAPTERS))
    chosen = parser.parse_args().sources
    if unknown := set(chosen) - set(ADAPTERS):
        parser.error(f"unknown source: {', '.join(sorted(unknown))}")
    sys.exit(asyncio.run(main(chosen or list(ADAPTERS))))
