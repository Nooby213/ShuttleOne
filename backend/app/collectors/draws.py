"""What the collectors of draws share: which draws to read again, and how to store one."""

import asyncio
import hashlib
import logging
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.collectors.base import NormalizedDivision, TransientFetchError
from app.collectors.http import SourceClient, UnexpectedFormat
from app.collectors.pipeline import Counts, Sleep, replace_divisions, run_logged
from app.core.clock import KST
from app.modules.draws.models import (
    Draw,
    DrawEntry,
    DrawMatch,
    DrawStanding,
    MatchStatus,
    Side,
    Stage,
)
from app.modules.sources.models import CollectionRun, Source, SourceRecord
from app.modules.tournaments.models import Discipline, Tournament, TournamentSource

logger = logging.getLogger("shuttleone.collector")
# Draws are published a few days ahead, and results can still be corrected afterwards.
DAYS_AROUND_EVENT = timedelta(days=14)
REREAD_BEFORE_EVENT = timedelta(hours=20)
# Draws per run. The rest follows in the next run, so one run never keeps a site busy for long.
MAX_DRAWS_PER_RUN = 120
UNKNOWN_CLUB = "소속 미확인"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NormalizedEntry(_Model):
    club: str = Field(min_length=1, max_length=200)
    placement: int | None = Field(default=None, ge=1)


class NormalizedStanding(_Model):
    """`entry` is a position in the draw's list of entries."""

    entry: int
    rank: int | None
    won: int = Field(ge=0)
    lost: int = Field(ge=0)
    points_for: int = Field(ge=0)
    points_against: int = Field(ge=0)
    advanced: bool = False


class NormalizedGroup(_Model):
    label: str = Field(min_length=1, max_length=40)
    is_final: bool = False
    standings: list[NormalizedStanding]


class NormalizedMatch(_Model):
    stage: Stage
    group_label: str | None = Field(default=None, max_length=40)
    round_label: str = Field(max_length=40)
    round_order: int
    status: MatchStatus
    winner: Side | None = None
    entry_a: int | None
    entry_b: int | None
    placeholder_a: str | None = Field(default=None, max_length=60)
    placeholder_b: str | None = Field(default=None, max_length=60)
    scores_a: list[int] = []
    scores_b: list[int] = []
    scheduled_at: AwareDatetime | None = None
    venue: str | None = Field(default=None, max_length=200)
    court_label: str | None = Field(default=None, max_length=60)


class NormalizedDraw(_Model):
    entries: list[NormalizedEntry]
    groups: list[NormalizedGroup]
    matches: list[NormalizedMatch]

    @model_validator(mode="after")
    def check(self) -> Self:
        known = range(len(self.entries))
        used = [row.entry for group in self.groups for row in group.standings]
        used += [
            e for match in self.matches for e in (match.entry_a, match.entry_b) if e is not None
        ]
        if any(entry not in known for entry in used):
            raise ValueError("a draw refers to an entry it does not have")
        return self

    @property
    def complete(self) -> bool:
        decided = all(m.status in (MatchStatus.FINISHED, MatchStatus.BYE) for m in self.matches)
        groups = [group for group in self.groups if not group.is_final]
        ends = (
            len(groups) == 1
            or len(groups) < len(self.groups)
            or any(match.stage == Stage.KNOCKOUT for match in self.matches)
        )
        return bool(self.matches) and decided and ends


class EntryBook:
    """Recognizes the same players on one page and forgets their names.

    Names live only in this object while a page is read. What is stored is the club.
    """

    def __init__(self) -> None:
        self._positions: dict[tuple[str, str], int] = {}
        self._clubs: list[str] = []
        self.placements: dict[int, int] = {}

    def add(self, players: str, club: str) -> int:
        key = ("".join(players.split()), "".join(club.split()))
        if key not in self._positions:
            self._positions[key] = len(self._clubs)
            self._clubs.append(club or UNKNOWN_CLUB)
        return self._positions[key]

    def knows(self, players: str, club: str) -> bool:
        return ("".join(players.split()), "".join(club.split())) in self._positions

    def entries(self) -> list[NormalizedEntry]:
        return [
            NormalizedEntry(club=club, placement=self.placements.get(position))
            for position, club in enumerate(self._clubs)
        ]


@dataclass(frozen=True)
class Event:
    """The tournament a draw belongs to. `key` is its ID at the source."""

    key: str
    start: date
    end: date


@dataclass(frozen=True)
class Category:
    """One draw that the source lists."""

    key: str
    discipline: Discipline | None
    discipline_label: str
    label: str
    url: str
    params: dict[str, str]
    team_count: int | None = None


@dataclass
class Listing:
    categories: list[Category] = field(default_factory=list)
    # Only when the source has no better place for them.
    divisions: list[NormalizedDivision] = field(default_factory=list)


class DrawReader(Protocol):
    source_code: str
    tournament_source_code: str  # whose tournaments these draws belong to

    async def list_draws(self, client: SourceClient, event: Event) -> Listing:
        """An empty listing means that nothing is published yet."""
        ...

    async def read(
        self, client: SourceClient, event: Event, category: Category
    ) -> NormalizedDraw: ...


def is_due(draw: Draw, event: Event, now: datetime) -> bool:
    if draw.observed_at is None:
        return True
    today, last = now.astimezone(KST).date(), draw.observed_at.astimezone(KST).date()
    if today > event.end:
        return last <= event.end  # one last look after the event
    if today < event.start:
        return now - draw.observed_at >= REREAD_BEFORE_EVENT
    return not draw.complete


async def collect_draws(
    session: AsyncSession,
    reader: DrawReader,
    client: SourceClient | None = None,
    *,
    sleep: Sleep = asyncio.sleep,
    now: datetime | None = None,
) -> CollectionRun:
    """Reads the draws of current tournaments that are already stored."""
    now = now or datetime.now(UTC)

    async def work(source: Source) -> tuple[Counts, int]:
        counts = Counts()
        source_id = source.id
        async with client or SourceClient(source.allowlisted_hosts, sleep=sleep) as http:
            try:
                await _collect(session, reader, http, source_id, now, counts)
            except TransientFetchError:
                # Keep what was read. The next run continues with the draws that are missing.
                if not (counts.created or counts.updated or counts.unchanged):
                    raise
                counts.failed += 1
        if counts.failed and not (counts.created or counts.updated or counts.unchanged):
            raise UnexpectedFormat("no draw could be read")
        return counts, http.retries

    return await run_logged(session, reader.source_code, work)


async def _collect(
    session: AsyncSession,
    reader: DrawReader,
    client: SourceClient,
    source_id: UUID,
    now: datetime,
    counts: Counts,
) -> None:
    left = MAX_DRAWS_PER_RUN
    for tournament, event in await _events(session, reader, now):
        stored = {
            draw.source_key: draw
            for draw in await session.scalars(
                select(Draw).where(Draw.tournament_id == tournament.id, Draw.source_id == source_id)
            )
        }
        if stored and not any(is_due(draw, event, now) for draw in stored.values()):
            continue
        try:
            listing = await reader.list_draws(client, event)
        except (ValueError, UnexpectedFormat) as exc:
            _reject(reader, event.key, exc, counts)
            continue
        if listing.divisions:
            replace_divisions(tournament, listing.divisions)
        if listing.categories:
            # The organizer can divide the events anew before the start.
            gone = stored.keys() - {category.key for category in listing.categories}
            await session.execute(delete(Draw).where(Draw.id.in_([stored[k].id for k in gone])))
        # All draws are noted before the first is read. A run that stops early is then continued.
        for order, category in enumerate(listing.categories):
            if category.key not in stored:
                stored[category.key] = new_draw(tournament.id, source_id, category, order)
                session.add(stored[category.key])
        await session.flush()
        for order, category in enumerate(listing.categories):
            if not is_due(stored[category.key], event, now):
                continue
            if left == 0:
                return
            left -= 1
            try:
                draw = await reader.read(client, event, category)
                async with session.begin_nested():
                    row = stored[category.key]
                    outcome = await store_draw(session, row, category, order, draw, now)
            except (
                ValueError,
                KeyError,
                TypeError,
                IndexError,
                UnexpectedFormat,
                IntegrityError,
                DataError,
            ) as exc:
                _reject(reader, f"{event.key}/{category.key}", exc, counts)
            else:
                setattr(counts, outcome, getattr(counts, outcome) + 1)


def _reject(reader: DrawReader, key: str, exc: Exception, counts: Counts) -> None:
    counts.failed += 1
    # The error type only: a message could quote a name from the page.
    fields = {"source": reader.source_code, "item": key, "error": type(exc).__name__}
    logger.warning("draw rejected", extra={"fields": fields})


async def _events(
    session: AsyncSession, reader: DrawReader, now: datetime
) -> list[tuple[Tournament, Event]]:
    """Tournaments around today, the running ones first."""
    today = now.astimezone(KST).date()
    rows = await session.execute(
        select(Tournament, SourceRecord.external_id)
        .join(TournamentSource, TournamentSource.tournament_id == Tournament.id)
        .join(SourceRecord, SourceRecord.id == TournamentSource.source_record_id)
        .join(Source, Source.id == SourceRecord.source_id)
        .where(
            Source.code == reader.tournament_source_code,
            Tournament.start_date <= today + DAYS_AROUND_EVENT,
            Tournament.end_date >= today - DAYS_AROUND_EVENT,
        )
        .options(selectinload(Tournament.divisions))
    )
    events = [(t, Event(key=key, start=t.start_date, end=t.end_date)) for t, key in rows]
    return sorted(
        events,
        key=lambda item: (
            not item[1].start <= today <= item[1].end,
            abs((item[1].start - today).days),
            item[1].key,
        ),
    )


def _heading(category: Category, order: int) -> dict[str, Any]:
    return {
        "discipline": category.discipline,
        "discipline_label": category.discipline_label,
        "label": category.label,
        "sort_order": order,
        "team_count": category.team_count,
        "origin_url": category.url or None,
    }


def new_draw(tournament_id: UUID, source_id: UUID, category: Category, order: int) -> Draw:
    return Draw(
        tournament_id=tournament_id,
        source_id=source_id,
        source_key=category.key,
        content_hash="",
        complete=False,
        **_heading(category, order),
    )


async def store_draw(
    session: AsyncSession,
    row: Draw,
    category: Category,
    order: int,
    draw: NormalizedDraw,
    now: datetime,
) -> str:
    """Returns "created", "updated" or "unchanged"."""
    heading = _heading(category, order)
    content = f"{sorted((k, str(v)) for k, v in heading.items())}{draw.model_dump_json()}"
    digest = hashlib.sha256(content.encode()).hexdigest()
    first, row.observed_at = row.observed_at is None, now
    if row.content_hash == digest:
        return "unchanged"
    for name, value in heading.items():
        setattr(row, name, value)
    row.content_hash, row.complete = digest, draw.complete
    await session.flush()
    for table in (DrawMatch, DrawStanding, DrawEntry):
        await session.execute(delete(table).where(table.draw_id == row.id))
    session.add_all(_entries(row.id, draw.entries))
    await session.flush()
    session.add_all(
        DrawStanding(
            draw_id=row.id,
            group_order=group_order,
            position=position,
            group_label=group.label,
            is_final=group.is_final,
            **standing.model_dump(),
        )
        for group_order, group in enumerate(draw.groups)
        for position, standing in enumerate(group.standings)
    )
    session.add_all(
        DrawMatch(draw_id=row.id, position=position, **match.model_dump())
        for position, match in enumerate(draw.matches)
    )
    await session.flush()
    return "created" if first else "updated"


def _entries(draw_id: UUID, entries: Sequence[NormalizedEntry]) -> list[DrawEntry]:
    totals = Counter(entry.club for entry in entries)
    seen: Counter[str] = Counter()
    rows = []
    for position, entry in enumerate(entries):
        seen[entry.club] += 1
        rows.append(
            DrawEntry(
                draw_id=draw_id,
                position=position,
                club=entry.club,
                number=seen[entry.club] if totals[entry.club] > 1 else None,
                placement=entry.placement,
            )
        )
    return rows
