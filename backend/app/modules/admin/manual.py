"""Tournaments that a person entered. They have a source of their own, called `manual`, so the
collectors never overwrite them and the duplicate review compares them with the other sources.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from http import HTTPStatus
from uuid import UUID, uuid4

from sqlalchemy import Select, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.collectors.base import NormalizedTournament
from app.collectors.pipeline import Counts, region_ids, run_logged, store_item
from app.core.errors import AppError
from app.modules.admin import entry
from app.modules.sources.models import AccessMode, PolicyStatus, RunStatus, Source, SourceRecord
from app.modules.tournaments.models import (
    CandidateStatus,
    MergeCandidate,
    Tournament,
    TournamentSource,
)

SOURCE_CODE = "manual"
SOURCE_NAME = "직접 등록"


@dataclass(frozen=True)
class Stored:
    tournament: Tournament
    record: SourceRecord

    @property
    def item(self) -> NormalizedTournament:
        return entry.stored_item(self.tournament, self.record.external_id, self.record.origin_url)


class Outcome(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    INVALID = "invalid"


@dataclass(frozen=True)
class PlannedRow:
    row: int
    title: str
    outcome: Outcome
    item: NormalizedTournament | None = None
    problems: list[str] = field(default_factory=list)


async def _source_id(session: AsyncSession) -> UUID:
    await session.execute(
        insert(Source)
        .values(
            id=uuid4(),
            code=SOURCE_CODE,
            name=SOURCE_NAME,
            base_url="",
            access_mode=AccessMode.MANUAL,
            policy_status=PolicyStatus.APPROVED,
            enabled=True,
            capabilities=["tournaments"],
        )
        .on_conflict_do_nothing(index_elements=[Source.code])
    )
    return (await session.scalars(select(Source.id).where(Source.code == SOURCE_CODE))).one()


def _select_stored() -> Select[Tournament, SourceRecord]:
    return (
        select(Tournament, SourceRecord)
        .join(TournamentSource, TournamentSource.tournament_id == Tournament.id)
        .join(SourceRecord, SourceRecord.id == TournamentSource.source_record_id)
        .join(Source, Source.id == SourceRecord.source_id)
        .where(Source.code == SOURCE_CODE)
        .options(joinedload(Tournament.region), selectinload(Tournament.divisions))
        .execution_options(populate_existing=True)
    )


async def list_all(session: AsyncSession) -> list[Stored]:
    rows = await session.execute(
        _select_stored().order_by(Tournament.start_date, Tournament.title, Tournament.id)
    )
    return [Stored(*row) for row in rows]


async def get(session: AsyncSession, tournament_id: UUID) -> Stored:
    row = (
        await session.execute(_select_stored().where(Tournament.id == tournament_id))
    ).one_or_none()
    if row is None:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "직접 등록한 대회를 찾을 수 없습니다.")
    return Stored(*row)


async def awaiting_review(session: AsyncSession) -> set[UUID]:
    """Every tournament that may also be listed by another source."""
    pairs = await session.execute(
        select(MergeCandidate.first_id, MergeCandidate.second_id).where(
            MergeCandidate.status == CandidateStatus.PENDING
        )
    )
    return {side for pair in pairs for side in pair}


async def save(
    session: AsyncSession, values: Mapping[str, str], tournament_id: UUID | None = None
) -> UUID:
    """Saves the form: an empty field empties the stored one. The caller commits."""
    source_id = await _source_id(session)
    current = await get(session, tournament_id) if tournament_id else None
    external_id = current.record.external_id if current else str(uuid4())
    try:
        item = entry.build(entry.parse(values), external_id)
    except entry.EntryError as exc:
        raise AppError(HTTPStatus.UNPROCESSABLE_ENTITY, "VALIDATION_ERROR", str(exc)) from exc
    same = await session.scalar(
        select(Tournament.id)
        .join(Tournament.source_links)
        .join(TournamentSource.record)
        .where(
            SourceRecord.source_id == source_id,
            SourceRecord.external_id != external_id,
            Tournament.title == item.title,
            Tournament.start_date == item.start_date,
        )
        .limit(1)
    )
    if same:
        raise AppError(
            HTTPStatus.CONFLICT, "CONFLICT", "이름과 시작일이 같은 대회를 이미 등록했어요."
        )
    regions = await region_ids(session)
    await store_item(session, source_id, regions, item, clear_missing=True)
    return (
        await session.scalars(
            select(TournamentSource.tournament_id)
            .join(TournamentSource.record)
            .where(SourceRecord.source_id == source_id, SourceRecord.external_id == external_id)
        )
    ).one()


async def remove(session: AsyncSession, tournament_id: UUID) -> None:
    """Deletes an entry. Tournaments that were merged into it are shown, and reviewed, again."""
    stored = await get(session, tournament_id)
    hidden = select(Tournament.id).where(Tournament.merged_into_id == tournament_id)
    await session.execute(
        update(MergeCandidate)
        .where(
            MergeCandidate.status == CandidateStatus.APPROVED,
            or_(MergeCandidate.first_id.in_(hidden), MergeCandidate.second_id.in_(hidden)),
        )
        .values(status=CandidateStatus.PENDING, merged_id=None, decided_at=None)
        .execution_options(synchronize_session=False)
    )
    for statement in (
        delete(Tournament).where(Tournament.id == tournament_id),
        delete(SourceRecord).where(SourceRecord.id == stored.record.id),
    ):
        await session.execute(statement.execution_options(synchronize_session=False))


async def plan(
    session: AsyncSession, rows: Iterable[tuple[int, Mapping[str, str]]]
) -> list[PlannedRow]:
    """What saving a file would do. A row is recognized by title and start date, and an empty cell
    keeps what is stored.
    """
    known = {(s.tournament.title, s.tournament.start_date): s for s in await list_all(session)}
    seen: dict[tuple[str, date], int] = {}
    planned = []
    for number, values in rows:
        try:
            fields = entry.parse(values)
            key = (fields["title"], fields["start_date"])
            if key in seen:
                raise entry.EntryError([f"{seen[key]}행과 이름과 시작일이 같아요."])
            seen[key] = number
            current = known[key].item if key in known else None
            item = entry.build(
                fields, current.external_id if current else str(uuid4()), known=current
            )
        except entry.EntryError as exc:
            title = " ".join(values.get("title", "").split())[: entry.MAX_TEXT]
            planned.append(PlannedRow(number, title, Outcome.INVALID, problems=exc.messages))
            continue
        if current is None:
            outcome = Outcome.CREATED
        else:
            outcome = Outcome.UNCHANGED if item == current else Outcome.UPDATED
        planned.append(PlannedRow(number, item.title, outcome, item))
    return planned


async def import_rows(
    session: AsyncSession, rows: list[tuple[int, dict[str, str]]]
) -> list[PlannedRow]:
    """Saves the usable rows together, or none of them, and logs it like any other import."""
    await _source_id(session)
    planned: list[PlannedRow] = []

    async def work(source: Source) -> tuple[Counts, int]:
        source_id = source.id
        planned.extend(await plan(session, rows))
        regions = await region_ids(session)
        counts = Counts()
        for row in planned:
            if row.outcome in (Outcome.CREATED, Outcome.UPDATED) and row.item:
                await store_item(session, source_id, regions, row.item, clear_missing=True)
            name = "failed" if row.outcome is Outcome.INVALID else row.outcome.value
            setattr(counts, name, getattr(counts, name) + 1)
        return counts, 0

    run = await run_logged(session, SOURCE_CODE, work)
    if run.status == RunStatus.SKIPPED:
        raise AppError(HTTPStatus.CONFLICT, "CONFLICT", "다른 파일을 저장하고 있어요.")
    if run.status == RunStatus.FAILED:
        raise AppError(
            HTTPStatus.INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "저장하지 못했어요. 대회는 하나도 바뀌지 않았어요.",
        )
    return planned
