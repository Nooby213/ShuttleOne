from http import HTTPStatus
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.clock import TodayDep
from app.core.config import DataMode, Settings, get_settings
from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse
from app.modules.regions.schemas import RegionRead
from app.modules.tournaments import queries
from app.modules.tournaments.models import Discipline, Grade, Tournament
from app.modules.tournaments.schemas import (
    DivisionRead,
    SourceConflict,
    TournamentDetail,
    TournamentFilter,
    TournamentPage,
    TournamentSourceRead,
    TournamentSummary,
)

router = APIRouter(prefix="/tournaments", tags=["tournaments"])


def serves_synthetic(settings: Annotated[Settings, Depends(get_settings)]) -> bool:
    """Demo mode serves only synthetic rows and live mode only real ones, never a mix."""
    return settings.data_mode is DataMode.DEMO


SyntheticDep = Annotated[bool, Depends(serves_synthetic)]


def _summary_fields(row: queries.TournamentRow) -> dict[str, Any]:
    tournament = row.tournament
    disciplines = {division.discipline for division in tournament.divisions}
    grades = {division.grade for division in tournament.divisions}
    return {
        "id": tournament.id,
        "title": tournament.title,
        "data_mode": "DEMO" if tournament.is_synthetic else "LIVE",
        "tournament_type": tournament.tournament_type,
        "region": RegionRead.model_validate(tournament.region) if tournament.region else None,
        "venue": tournament.venue,
        "start_date": tournament.start_date,
        "end_date": tournament.end_date,
        "timezone": tournament.timezone,
        "registration_open_on": tournament.registration_open_on,
        "registration_close_on": tournament.registration_close_on,
        "status": row.status,
        "registration_status": row.registration_status,
        "disciplines": [value for value in Discipline if value in disciplines],
        "grades": [value for value in Grade if value in grades],
    }


CONFLICT_FIELDS: tuple[
    Literal["start_date", "end_date", "registration_open_on", "registration_close_on"], ...
] = ("start_date", "end_date", "registration_open_on", "registration_close_on")


def _conflicts(shown: Tournament) -> list[SourceConflict]:
    """Dates and announced statuses that merged sources disagree on. Unknown is no disagreement."""
    conflicts = []
    for other in shown.merged:
        source = ", ".join(link.record.source.name for link in other.source_links)
        for field in CONFLICT_FIELDS:
            value = getattr(other, field)
            if value is not None and value != getattr(shown, field):
                conflicts.append(
                    SourceConflict(field=field, source=source, value=value.isoformat())
                )
        if other.status_override and other.status_override != shown.status_override:
            conflicts.append(
                SourceConflict(field="status", source=source, value=other.status_override)
            )
    return conflicts


@router.get(
    "",
    summary="대회 목록",
    description="같은 조건의 여러 값은 하나만 맞아도 되고, 서로 다른 조건은 모두 맞아야 한다. "
    "상태는 한국 날짜를 기준으로 계산한다.",
    responses={422: {"model": ErrorResponse}},
)
async def list_tournaments(
    session: SessionDep,
    today: TodayDep,
    synthetic: SyntheticDep,
    filters: Annotated[TournamentFilter, Query()],
) -> TournamentPage:
    rows, total, next_cursor = await queries.list_tournaments(
        session, filters, today, synthetic=synthetic
    )
    return TournamentPage(
        items=[TournamentSummary(**_summary_fields(row)) for row in rows],
        total=total,
        next_cursor=next_cursor,
    )


@router.get(
    "/{tournament_id}",
    summary="대회 상세",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_tournament(
    tournament_id: UUID, session: SessionDep, today: TodayDep, synthetic: SyntheticDep
) -> TournamentDetail:
    row = await queries.get_tournament(session, tournament_id, today, synthetic=synthetic)
    if row is None:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "대회를 찾을 수 없습니다.")
    tournament = row.tournament
    records = [
        link.record for item in (tournament, *tournament.merged) for link in item.source_links
    ]
    return TournamentDetail(
        **_summary_fields(row),
        organizer=tournament.organizer,
        rules_url=tournament.rules_url,
        canonical_url=tournament.canonical_url,
        capabilities=tournament.capabilities,
        divisions=[
            DivisionRead.model_validate(division, from_attributes=True)
            for division in tournament.divisions
        ],
        sources=[
            TournamentSourceRead(
                name=record.source.name,
                origin_url=record.origin_url,
                observed_at=record.observed_at,
                source_updated_at=record.source_updated_at,
            )
            for record in records
        ],
        conflicts=_conflicts(tournament),
        observed_at=max((record.observed_at for record in records), default=None),
    )
