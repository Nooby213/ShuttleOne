"""Fetch, normalize, validate and store the tournaments of one source."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.collectors.base import (
    NormalizedDivision,
    NormalizedTournament,
    RawItem,
    TournamentAdapter,
    TransientFetchError,
)
from app.collectors.duplicates import propose_duplicates
from app.core.config import get_settings
from app.modules.regions.models import Region
from app.modules.sources.models import (
    CollectionRun,
    EntityType,
    RunStatus,
    Source,
    SourceRecord,
    UsageScope,
)
from app.modules.tournaments.models import Division, Tournament, TournamentSource

logger = logging.getLogger("shuttleone.collector")
MAX_ATTEMPTS = 3
Sleep = Callable[[float], Awaitable[None]]


class SourceNotAllowed(Exception):
    """The source is unknown, or it is a real provider that may not be collected here."""


def personal_use_allowed() -> bool:
    """Sources for the owner's own use are only collected where nobody else can see them."""
    return get_settings().owner_only


@dataclass
class Counts:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    failed: int = 0


async def collect(
    session: AsyncSession, adapter: TournamentAdapter, *, sleep: Sleep = asyncio.sleep
) -> CollectionRun:
    """Imports one source and logs the run. A failed run leaves the stored tournaments as they were.

    Running it again is safe: an item is recognized by its ID at the source.
    """

    async def work(source: Source) -> tuple[Counts, int]:
        items, retries = await with_retries(adapter.fetch, sleep)
        counts = await store_all(
            session,
            adapter.source_code,
            adapter.normalize,
            source.id,
            items,
            is_synthetic=adapter.is_synthetic,
        )
        return counts, retries

    return await run_logged(session, adapter.source_code, work, is_synthetic=adapter.is_synthetic)


async def run_logged(
    session: AsyncSession,
    source_code: str,
    work: Callable[[Source], Awaitable[tuple[Counts, int]]],
    *,
    is_synthetic: bool = False,
) -> CollectionRun:
    """Runs one import in a transaction under a lock, and records how it went.

    `work` returns its counts and how often it had to retry.
    """
    source = await session.scalar(select(Source).where(Source.code == source_code))
    if source is None or not (is_synthetic or source.enabled):
        raise SourceNotAllowed(source_code)
    if source.usage_scope == UsageScope.PERSONAL and not personal_use_allowed():
        raise SourceNotAllowed(source_code)
    source_id = source.id
    run = CollectionRun(source_id=source_id, status=RunStatus.RUNNING)
    session.add(run)
    await session.commit()
    run_id = run.id

    retries = 0
    counts = Counts()
    error: str | None = None
    try:
        # Held until the transaction ends, so two runs of one source never overlap.
        # A slow provider can leave the transaction idle longer than a hosted database allows.
        await session.execute(text("SET LOCAL idle_in_transaction_session_timeout = 0"))
        lock_key = func.hashtextextended(f"collect:{source_code}", 0)
        if not await session.scalar(select(func.pg_try_advisory_xact_lock(lock_key))):
            status = RunStatus.SKIPPED
        else:
            counts, retries = await work(await session.get_one(Source, source_id))
            status = RunStatus.PARTIAL if counts.failed else RunStatus.SUCCEEDED
            await session.execute(
                update(Source).where(Source.id == source_id).values(last_success_at=_now())
            )
    except Exception as exc:
        # One broken source must not stop the others, so the failure is logged, not raised.
        await session.rollback()
        logger.exception("collection failed", extra={"fields": {"source": source_code}})
        status, error, counts = RunStatus.FAILED, type(exc).__name__, Counts()
        if isinstance(exc, TransientFetchError):
            retries = MAX_ATTEMPTS - 1
    await session.execute(
        update(CollectionRun)
        .where(CollectionRun.id == run_id)
        .values(
            status=status,
            finished_at=_now(),
            retries=retries,
            error_class=error,
            **asdict(counts),
        )
    )
    await session.commit()
    logger.info(
        "collection finished",
        extra={"fields": {"source": source_code, "status": status.value, **asdict(counts)}},
    )
    return await session.get_one(CollectionRun, run_id, populate_existing=True)


def _now() -> datetime:
    return datetime.now(UTC)


async def with_retries[T](call: Callable[[], Awaitable[T]], sleep: Sleep) -> tuple[T, int]:
    attempt = 0
    while True:
        try:
            return await call(), attempt
        except TransientFetchError:
            attempt += 1
            if attempt == MAX_ATTEMPTS:
                raise
            await sleep(2.0**attempt)


async def store_all(
    session: AsyncSession,
    source_code: str,
    normalize: Callable[[RawItem], NormalizedTournament],
    source_id: UUID,
    items: Iterable[RawItem],
    *,
    is_synthetic: bool = False,
) -> Counts:
    counts = Counts()
    regions = await region_ids(session)
    for position, raw in enumerate(items):
        try:
            item = normalize(raw)
            async with session.begin_nested():
                outcome = await store_item(
                    session, source_id, regions, item, is_synthetic=is_synthetic
                )
        except (ValueError, KeyError, TypeError, IntegrityError, DataError) as exc:
            counts.failed += 1
            # Name the position and the error type, never the content.
            fields = {
                "source": source_code,
                "position": position,
                "error": type(exc).__name__,
            }
            logger.warning("item rejected", extra={"fields": fields})
        else:
            setattr(counts, outcome, getattr(counts, outcome) + 1)
    return counts


async def region_ids(session: AsyncSession) -> dict[str, UUID]:
    return {region.code: region.id for region in await session.scalars(select(Region))}


async def store_item(
    session: AsyncSession,
    source_id: UUID,
    regions: dict[str, UUID],
    item: NormalizedTournament,
    *,
    is_synthetic: bool = False,
    clear_missing: bool = False,
) -> str:
    """Returns the name of the count it belongs to. `clear_missing` lets None erase a value, for a
    person who emptied a field on purpose.
    """
    content_hash = item.content_hash()
    record = await session.scalar(
        select(SourceRecord).where(
            SourceRecord.source_id == source_id,
            SourceRecord.entity_type == EntityType.TOURNAMENT,
            SourceRecord.external_id == item.external_id,
        )
    )
    known = record is not None
    if record is None:
        record = SourceRecord(
            source_id=source_id,
            entity_type=EntityType.TOURNAMENT,
            external_id=item.external_id,
        )
        session.add(record)
    changed = record.content_hash != content_hash
    record.observed_at = _now()
    record.source_updated_at = item.source_updated_at or record.source_updated_at
    if not changed:
        return "unchanged"
    record.content_hash = content_hash
    if item.origin_url or clear_missing:
        record.origin_url = str(item.origin_url) if item.origin_url else None

    tournament = None
    if known:
        tournament = await session.scalar(
            select(Tournament)
            .join(Tournament.source_links)
            .where(TournamentSource.source_record_id == record.id)
            .options(selectinload(Tournament.divisions))
        )
    if tournament is None:
        tournament = Tournament(
            is_synthetic=is_synthetic,
            divisions=[],
            source_links=[TournamentSource(record=record)],
        )
        session.add(tournament)
    _apply(tournament, item, regions, clear_missing)
    await session.flush()
    await propose_duplicates(session, tournament, source_id)
    return "updated" if known else "created"


def _apply(
    tournament: Tournament,
    item: NormalizedTournament,
    regions: dict[str, UUID],
    clear_missing: bool,
) -> None:
    tournament.title = item.title
    tournament.start_date = item.start_date
    tournament.end_date = item.end_date
    # An announced cancellation can be withdrawn, so this one is allowed to become empty again.
    tournament.status_override = item.status_override
    optional = {
        "tournament_type": item.tournament_type,
        "region_id": regions.get(item.region_code or ""),
        "organizer": item.organizer,
        "venue": item.venue,
        "registration_open_on": item.registration_open_on,
        "registration_close_on": item.registration_close_on,
    }
    for name, value in optional.items():
        # A value that disappears is more often a parsing problem than a correction: keep it.
        if value is not None or clear_missing:
            setattr(tournament, name, value)
    replace_divisions(tournament, item.divisions, clear_missing=clear_missing)


def replace_divisions(
    tournament: Tournament, divisions: list[NormalizedDivision], *, clear_missing: bool = False
) -> None:
    """Keeps the stored rows when nothing changed, or when a source lists none."""
    fields = ("discipline", "discipline_label", "age_group", "grade", "grade_label")
    current = [tuple(getattr(row, name) for name in fields) for row in tournament.divisions]
    wanted = [tuple(getattr(row, name) for name in fields) for row in divisions]
    if wanted != current and (wanted or clear_missing):
        tournament.divisions = [
            Division(**row.model_dump(), sort_order=order) for order, row in enumerate(divisions)
        ]
