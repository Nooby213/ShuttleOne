import base64
import binascii
import json
from dataclasses import dataclass
from datetime import date
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, case, exists, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.errors import AppError
from app.modules.regions.models import Region
from app.modules.sources.models import SourceRecord
from app.modules.tournaments.models import (
    Division,
    RegistrationStatus,
    Tournament,
    TournamentSource,
    TournamentStatus,
)
from app.modules.tournaments.schemas import Sort, TournamentFilter

FAR_FUTURE = date(9999, 12, 31)


@dataclass(frozen=True)
class TournamentRow:
    tournament: Tournament
    status: TournamentStatus
    registration_status: RegistrationStatus


def status_on(today: date) -> ColumnElement[str]:
    return case(
        (Tournament.status_override.is_not(None), Tournament.status_override),
        (Tournament.start_date > today, TournamentStatus.UPCOMING.value),
        (Tournament.end_date >= today, TournamentStatus.ONGOING.value),
        else_=TournamentStatus.FINISHED.value,
    )


def registration_status_on(today: date) -> ColumnElement[str]:
    """A missing date never matches a comparison, so partial dates can end up UNKNOWN."""
    opens, closes = Tournament.registration_open_on, Tournament.registration_close_on
    return case(
        (
            Tournament.status_override == TournamentStatus.CANCELLED,
            RegistrationStatus.CLOSED.value,
        ),
        (
            Tournament.registration_status_override.is_not(None),
            Tournament.registration_status_override,
        ),
        (closes < today, RegistrationStatus.CLOSED.value),
        (opens > today, RegistrationStatus.NOT_OPEN.value),
        (and_(opens <= today, closes >= today), RegistrationStatus.OPEN.value),
        else_=RegistrationStatus.UNKNOWN.value,
    )


def _sort_key(sort: Sort) -> ColumnElement[date]:
    if sort == "registration_close":
        return func.coalesce(Tournament.registration_close_on, FAR_FUTURE)
    return Tournament.start_date.expression


def _encode_cursor(sort: Sort, key: date, tournament_id: UUID) -> str:
    raw = json.dumps([sort, key.isoformat(), tournament_id.hex]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str, sort: Sort) -> tuple[date, UUID]:
    try:
        raw = base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True)
        cursor_sort, key, tournament_id = json.loads(raw)
        if cursor_sort != sort:
            raise ValueError("cursor belongs to another sort order")
        return date.fromisoformat(key), UUID(tournament_id)
    except (ValueError, TypeError, AttributeError, binascii.Error) as exc:
        raise AppError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "VALIDATION_ERROR",
            "입력값을 확인해 주세요: query.cursor",
        ) from exc


def _conditions(
    filters: TournamentFilter, today: date, *, synthetic: bool
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [
        Tournament.is_synthetic.is_(synthetic),
        Tournament.merged_into_id.is_(None),
    ]
    if q := (filters.q or "").strip():
        conditions.append(
            or_(
                *(
                    column.icontains(q, autoescape=True)
                    for column in (Tournament.title, Tournament.venue, Tournament.organizer)
                )
            )
        )
    if filters.region:
        region_ids = select(Region.id).where(Region.code.in_(filters.region))
        conditions.append(Tournament.region_id.in_(region_ids))
    # Overlap, so a tournament that spans the edge of the range is still found.
    if filters.from_:
        conditions.append(Tournament.end_date >= filters.from_)
    if filters.to:
        conditions.append(Tournament.start_date <= filters.to)
    if filters.status:
        conditions.append(status_on(today).in_(filters.status))
    if filters.registration_status:
        conditions.append(registration_status_on(today).in_(filters.registration_status))
    if filters.tournament_type:
        conditions.append(Tournament.tournament_type.in_(filters.tournament_type))
    if filters.discipline or filters.grade:
        # One division must match both: men's doubles A plus mixed D is not men's doubles D.
        division = [Division.tournament_id == Tournament.id]
        if filters.discipline:
            division.append(Division.discipline.in_(filters.discipline))
        if filters.grade:
            division.append(Division.grade.in_(filters.grade))
        conditions.append(exists().where(*division))
    return conditions


def _select_rows(today: date) -> Select[Tournament, str, str]:
    return select(Tournament, status_on(today), registration_status_on(today)).options(
        joinedload(Tournament.region), selectinload(Tournament.divisions)
    )


def _to_row(tournament: Tournament, status: str, registration_status: str) -> TournamentRow:
    return TournamentRow(
        tournament, TournamentStatus(status), RegistrationStatus(registration_status)
    )


async def list_tournaments(
    session: AsyncSession, filters: TournamentFilter, today: date, *, synthetic: bool
) -> tuple[list[TournamentRow], int, str | None]:
    """Returns one page, the number of matches on all pages, and the next cursor."""
    if filters.from_ and filters.to and filters.from_ > filters.to:
        raise AppError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "VALIDATION_ERROR",
            "시작 날짜는 종료 날짜보다 늦을 수 없습니다.",
        )
    conditions = _conditions(filters, today, synthetic=synthetic)
    key = _sort_key(filters.sort)
    page = _select_rows(today).where(*conditions).order_by(key, Tournament.id)
    if filters.cursor:
        page = page.where(
            tuple_(key, Tournament.id) > tuple_(*_decode_cursor(filters.cursor, filters.sort))
        )
    total = await session.scalar(select(func.count()).select_from(Tournament).where(*conditions))
    # One extra row tells whether another page exists.
    found = (await session.execute(page.limit(filters.limit + 1))).all()
    rows = [_to_row(*row) for row in found[: filters.limit]]
    if len(found) <= filters.limit:
        return rows, total or 0, None
    last = rows[-1].tournament
    last_key = last.start_date
    if filters.sort == "registration_close":
        last_key = last.registration_close_on or FAR_FUTURE
    return rows, total or 0, _encode_cursor(filters.sort, last_key, last.id)


async def get_tournament(
    session: AsyncSession, tournament_id: UUID, today: date, *, synthetic: bool
) -> TournamentRow | None:
    """A merged tournament answers with the one it was merged into, so old links keep working."""
    shown_id = (
        select(func.coalesce(Tournament.merged_into_id, Tournament.id))
        .where(Tournament.id == tournament_id)
        .scalar_subquery()
    )
    provenance = (
        selectinload(Tournament.source_links)
        .joinedload(TournamentSource.record)
        .joinedload(SourceRecord.source)
    )
    statement = (
        _select_rows(today)
        .where(Tournament.id == shown_id, Tournament.is_synthetic.is_(synthetic))
        .options(provenance, selectinload(Tournament.merged).options(provenance))
    )
    row = (await session.execute(statement)).one_or_none()
    return _to_row(*row) if row else None
