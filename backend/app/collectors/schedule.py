"""Decides which real sources are due, from the run log and each source's own interval."""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.pipeline import personal_use_allowed
from app.modules.sources.models import CollectionRun, RunStatus, Source, UsageScope

FIRST_RETRY = timedelta(hours=1)
# How many recent runs are read to count failures in a row. Enough to reach a daily interval.
_RECENT = 6
_WORKED = (RunStatus.SUCCEEDED, RunStatus.PARTIAL)


async def due_sources(
    session: AsyncSession, codes: Iterable[str], now: datetime | None = None
) -> list[str]:
    """Enabled sources among `codes` whose next run is due, in the given order."""
    now = now or datetime.now(UTC)
    sources = {
        source.code: source
        for source in await session.scalars(
            select(Source).where(Source.enabled, Source.poll_interval_seconds.is_not(None))
        )
        if source.usage_scope != UsageScope.PERSONAL or personal_use_allowed()
    }
    due = []
    for code in codes:
        if code not in sources:
            continue
        next_run = await _next_run(session, sources[code])
        if next_run is None or next_run <= now:
            due.append(code)
    return due


async def _next_run(session: AsyncSession, source: Source) -> datetime | None:
    """A failed source is asked again after 1, 2, 4... hours, never later than its interval.

    A run that never finished counts as failed, because the process was stopped.
    """
    runs = list(
        await session.scalars(
            select(CollectionRun)
            .where(CollectionRun.source_id == source.id, CollectionRun.status != RunStatus.SKIPPED)
            .order_by(CollectionRun.started_at.desc())
            .limit(_RECENT)
        )
    )
    if not runs:
        return None
    interval = timedelta(seconds=source.poll_interval_seconds or 0)
    failures = 0
    for run in runs:
        if run.status in _WORKED:
            break
        failures += 1
    wait = min(interval, FIRST_RETRY * 2 ** (failures - 1)) if failures else interval
    return runs[0].started_at + wait
