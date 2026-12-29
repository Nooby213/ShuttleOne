"""Local management: sources, imports and possible duplicates.

There are no roles yet, so these routes exist only when SHUTTLEONE_LOCAL_ADMIN is on, which the
settings refuse wherever anyone but the owner could reach them.
"""

from datetime import date, datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.collectors.pipeline import SourceNotAllowed, collect
from app.collectors.synthetic import ADAPTERS, ensure_synthetic_sources
from app.core.config import DataMode, Settings, get_settings
from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse
from app.modules.admin.models import AuditLog
from app.modules.sources.models import CollectionRun, PolicyStatus, RunStatus, Source, SourceRecord
from app.modules.tournaments import merging
from app.modules.tournaments.models import (
    CandidateStatus,
    MergeCandidate,
    Tournament,
    TournamentSource,
    TournamentStatus,
)

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
ACTOR = "local-admin"


async def require_local_caller(
    request: Request, x_shuttleone_admin: Annotated[str | None, Header()] = None
) -> None:
    """Stops other websites open in the developer's browser from reaching these routes.

    A page cannot add this header to a cross-origin request without permission from CORS, and the
    host check defeats a domain name that is pointed at this machine.
    """
    if x_shuttleone_admin != "1" or request.url.hostname not in LOCAL_HOSTS:
        raise AppError(HTTPStatus.FORBIDDEN, "FORBIDDEN", "접근 권한이 없습니다.")


router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_local_caller)],
    responses={403: {"model": ErrorResponse}},
)


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    created: int
    updated: int
    unchanged: int
    failed: int
    error_class: str | None


class RunWithSource(RunRead):
    source_name: str


class SourceRead(BaseModel):
    code: str
    name: str
    policy_status: PolicyStatus
    enabled: bool
    can_collect: bool
    last_success_at: datetime | None


class CandidateTournament(BaseModel):
    id: UUID
    title: str
    region: str | None
    venue: str | None
    organizer: str | None
    start_date: date
    end_date: date
    registration_open_on: date | None
    registration_close_on: date | None
    status_override: TournamentStatus | None
    division_count: int
    sources: list[str]


class CandidateRead(BaseModel):
    id: UUID
    status: CandidateStatus
    title_similarity: int
    same_venue: bool
    tournaments: list[CandidateTournament]
    merged_id: UUID | None
    decided_at: datetime | None


class ApproveRequest(BaseModel):
    keep_id: UUID


def _audit(session: AsyncSession, action: str, target: str) -> None:
    session.add(AuditLog(actor=ACTOR, action=action, target=target))


@router.get("/sources", summary="출처와 수집 가능 여부")
async def list_sources(session: SessionDep) -> list[SourceRead]:
    sources = await session.scalars(select(Source).order_by(Source.name))
    return [
        SourceRead(
            code=source.code,
            name=source.name,
            policy_status=PolicyStatus(source.policy_status),
            enabled=source.enabled,
            can_collect=source.code in ADAPTERS
            and (ADAPTERS[source.code].is_synthetic or source.enabled),
            last_success_at=source.last_success_at,
        )
        for source in sources
    ]


@router.get("/collection-runs", summary="최근 수집 기록")
async def list_runs(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[RunWithSource]:
    runs = await session.scalars(
        select(CollectionRun)
        .options(joinedload(CollectionRun.source))
        .order_by(CollectionRun.started_at.desc(), CollectionRun.id)
        .limit(limit)
    )
    return [
        RunWithSource(**RunRead.model_validate(run).model_dump(), source_name=run.source.name)
        for run in runs
    ]


@router.post(
    "/sources/{code}/retry",
    summary="한 출처를 지금 다시 가져오기",
    responses={409: {"model": ErrorResponse}},
)
async def retry_source(
    code: str, session: SessionDep, settings: Annotated[Settings, Depends(get_settings)]
) -> RunRead:
    adapter = ADAPTERS.get(code)
    synthetic_in_live = (
        adapter is not None and adapter.is_synthetic and settings.data_mode is not DataMode.DEMO
    )
    if adapter is None or synthetic_in_live:
        raise AppError(HTTPStatus.CONFLICT, "CONFLICT", "수집할 수 없는 출처입니다.")
    if adapter.is_synthetic:
        await ensure_synthetic_sources(session)
    _audit(session, "source.retry", f"source:{code}")
    try:
        # Fixtures finish at once. A real source needs the worker process instead of this request.
        run = await collect(session, adapter)
    except SourceNotAllowed as exc:
        raise AppError(HTTPStatus.CONFLICT, "CONFLICT", "승인되지 않은 출처입니다.") from exc
    return RunRead.model_validate(run)


def _candidate_tournament(tournament: Tournament) -> CandidateTournament:
    return CandidateTournament(
        id=tournament.id,
        title=tournament.title,
        region=tournament.region.short_name if tournament.region else None,
        venue=tournament.venue,
        organizer=tournament.organizer,
        start_date=tournament.start_date,
        end_date=tournament.end_date,
        registration_open_on=tournament.registration_open_on,
        registration_close_on=tournament.registration_close_on,
        status_override=TournamentStatus(tournament.status_override)
        if tournament.status_override
        else None,
        division_count=len(tournament.divisions),
        sources=[link.record.source.name for link in tournament.source_links],
    )


@router.get("/merge-candidates", summary="중복 후보")
async def list_candidates(
    session: SessionDep,
    status: Annotated[CandidateStatus, Query()] = CandidateStatus.PENDING,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[CandidateRead]:
    candidates = (
        await session.scalars(
            select(MergeCandidate)
            .where(MergeCandidate.status == status)
            .order_by(
                MergeCandidate.decided_at.desc(), MergeCandidate.created_at, MergeCandidate.id
            )
            .limit(limit)
        )
    ).all()
    pairs = {item.id: [item.first_id, item.second_id] for item in candidates}
    loaded = await session.scalars(
        select(Tournament)
        .where(Tournament.id.in_([side for pair in pairs.values() for side in pair]))
        .options(
            joinedload(Tournament.region),
            selectinload(Tournament.divisions),
            selectinload(Tournament.source_links)
            .joinedload(TournamentSource.record)
            .joinedload(SourceRecord.source),
        )
    )
    tournaments = {item.id: _candidate_tournament(item) for item in loaded}
    return [
        CandidateRead(
            id=item.id,
            status=CandidateStatus(item.status),
            title_similarity=item.title_similarity,
            same_venue=item.same_venue,
            tournaments=[tournaments[side] for side in pairs[item.id]],
            merged_id=item.merged_id,
            decided_at=item.decided_at,
        )
        for item in candidates
    ]


DECISION_RESPONSES: dict[int | str, dict[str, type[ErrorResponse]]] = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
}


@router.post(
    "/merge-candidates/{candidate_id}/approve",
    status_code=204,
    summary="같은 대회로 합치기",
    responses={**DECISION_RESPONSES},
)
async def approve_candidate(candidate_id: UUID, body: ApproveRequest, session: SessionDep) -> None:
    await merging.approve(session, candidate_id, body.keep_id)
    _audit(session, "merge.approve", f"candidate:{candidate_id} keep:{body.keep_id}")
    await session.commit()


@router.post(
    "/merge-candidates/{candidate_id}/reject",
    status_code=204,
    summary="다른 대회로 두기",
    responses={**DECISION_RESPONSES},
)
async def reject_candidate(candidate_id: UUID, session: SessionDep) -> None:
    await merging.reject(session, candidate_id)
    _audit(session, "merge.reject", f"candidate:{candidate_id}")
    await session.commit()


@router.post(
    "/merge-candidates/{candidate_id}/reopen",
    status_code=204,
    summary="결정 되돌리기",
    responses={**DECISION_RESPONSES},
)
async def reopen_candidate(candidate_id: UUID, session: SessionDep) -> None:
    await merging.reopen(session, candidate_id)
    _audit(session, "merge.reopen", f"candidate:{candidate_id}")
    await session.commit()
