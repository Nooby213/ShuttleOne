from collections.abc import Iterable
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse
from app.modules.draws.models import Draw, DrawEntry, DrawMatch, MatchStatus, Side, Stage
from app.modules.draws.schemas import (
    ClubMatch,
    ClubMatchList,
    DrawDetail,
    DrawList,
    DrawSummary,
    GroupRead,
    MatchRead,
    MatchSide,
    Placement,
    RoundRead,
    StandingRead,
)
from app.modules.tournaments.models import Tournament
from app.modules.tournaments.routes import SyntheticDep

router = APIRouter(tags=["draws"])
MAX_CLUB_MATCHES = 300


def _name(entry: DrawEntry) -> str:
    return f"{entry.club} ({entry.number})" if entry.number else entry.club


def _names(draw: Draw) -> dict[int, str]:
    return {entry.position: _name(entry) for entry in draw.entries}


def _match(match: DrawMatch, names: dict[int, str]) -> MatchRead:
    def side(entry: int | None, placeholder: str | None, scores: list[int]) -> MatchSide:
        name = names.get(entry) if entry is not None else None
        return MatchSide(entry=entry, name=name, placeholder=placeholder, scores=scores)

    return MatchRead(
        position=match.position,
        stage=Stage(match.stage),
        group_label=match.group_label,
        round_label=match.round_label,
        status=MatchStatus(match.status),
        winner=Side(match.winner) if match.winner else None,
        a=side(match.entry_a, match.placeholder_a, match.scores_a),
        b=side(match.entry_b, match.placeholder_b, match.scores_b),
        scheduled_at=match.scheduled_at,
        venue=match.venue,
        court_label=match.court_label,
    )


def _summary(draw: Draw, played: int, finished: int, placed: Iterable[DrawEntry]) -> dict[str, Any]:
    return {
        "id": draw.id,
        "discipline": draw.discipline,
        "discipline_label": draw.discipline_label,
        "label": draw.label,
        "team_count": draw.team_count,
        "match_count": played,
        "finished_count": finished,
        "complete": draw.complete,
        "placements": [
            Placement(placement=entry.placement, name=_name(entry))
            for entry in sorted(placed, key=lambda entry: entry.placement or 0)
            if entry.placement
        ],
    }


async def _family(session: AsyncSession, tournament_id: UUID, synthetic: bool) -> Select[UUID]:
    """The tournament and its merged duplicates, because each source keeps its own draws."""
    shown = await session.scalar(
        select(func.coalesce(Tournament.merged_into_id, Tournament.id)).where(
            Tournament.id == tournament_id, Tournament.is_synthetic.is_(synthetic)
        )
    )
    if shown is None:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "대회를 찾을 수 없습니다.")
    return select(Tournament.id).where(
        or_(Tournament.id == shown, Tournament.merged_into_id == shown)
    )


@router.get(
    "/tournaments/{tournament_id}/draws",
    summary="대회의 종목별 대진과 입상 클럽",
    responses={404: {"model": ErrorResponse}},
)
async def list_draws(tournament_id: UUID, session: SessionDep, synthetic: SyntheticDep) -> DrawList:
    family = await _family(session, tournament_id, synthetic)
    played = func.count().filter(DrawMatch.status != MatchStatus.BYE)
    finished = func.count().filter(DrawMatch.status == MatchStatus.FINISHED)
    counted = (
        select(DrawMatch.draw_id, played.label("played"), finished.label("finished"))
        .group_by(DrawMatch.draw_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(Draw, counted.c.played, counted.c.finished)
            .outerjoin(counted, counted.c.draw_id == Draw.id)
            .where(Draw.tournament_id.in_(family), Draw.observed_at.is_not(None))
            .order_by(Draw.source_id, Draw.sort_order)
        )
    ).all()
    placed: dict[UUID, list[DrawEntry]] = {}
    for entry in await session.scalars(
        select(DrawEntry).where(
            DrawEntry.draw_id.in_([draw.id for draw, _, _ in rows]),
            DrawEntry.placement.is_not(None),
        )
    ):
        placed.setdefault(entry.draw_id, []).append(entry)
    return DrawList(
        items=[
            DrawSummary(**_summary(draw, played or 0, done or 0, placed.get(draw.id, [])))
            for draw, played, done in rows
        ],
        # The oldest one, so the page never claims to be newer than it is.
        observed_at=min((d.observed_at for d, _, _ in rows if d.observed_at), default=None),
    )


@router.get(
    "/draws/{draw_id}",
    summary="한 종목의 조별 순위, 경기와 본선 대진",
    responses={404: {"model": ErrorResponse}},
)
async def get_draw(draw_id: UUID, session: SessionDep, synthetic: SyntheticDep) -> DrawDetail:
    row = (
        await session.execute(
            select(Draw, Tournament)
            .join(Tournament, Tournament.id == Draw.tournament_id)
            .where(Draw.id == draw_id, Tournament.is_synthetic.is_(synthetic))
            .options(
                joinedload(Draw.source),
                selectinload(Draw.entries),
                selectinload(Draw.standings),
                selectinload(Draw.matches),
            )
        )
    ).one_or_none()
    if row is None or row[0].observed_at is None:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "대진표를 찾을 수 없습니다.")
    draw, tournament = row
    names = _names(draw)
    groups: dict[str, GroupRead] = {}
    for line in draw.standings:
        group = groups.setdefault(
            line.group_label,
            GroupRead(label=line.group_label, is_final=line.is_final, standings=[], matches=[]),
        )
        group.standings.append(
            StandingRead(
                entry=line.entry,
                name=names[line.entry],
                rank=line.rank,
                won=line.won,
                lost=line.lost,
                points_for=line.points_for,
                points_against=line.points_against,
                advanced=line.advanced,
            )
        )
    rounds: dict[int, RoundRead] = {}
    for match in draw.matches:
        if match.stage == Stage.KNOCKOUT:
            found = rounds.setdefault(
                match.round_order, RoundRead(label=match.round_label, matches=[])
            )
            found.matches.append(_match(match, names))
        else:
            label = match.group_label or ""
            group = groups.setdefault(
                label, GroupRead(label=label, is_final=False, standings=[], matches=[])
            )
            group.matches.append(_match(match, names))
    played = [match for match in draw.matches if match.status != MatchStatus.BYE]
    finished = sum(match.status == MatchStatus.FINISHED for match in played)
    return DrawDetail(
        **_summary(draw, len(played), finished, draw.entries)
        # The count in the source's menu is not always the number of teams in its draw.
        | {"team_count": len(draw.entries)},
        tournament_id=tournament.merged_into_id or tournament.id,
        tournament_title=tournament.title,
        source_name=draw.source.name,
        origin_url=draw.origin_url,
        observed_at=draw.observed_at,
        groups=list(groups.values()),
        rounds=[rounds[order] for order in sorted(rounds)],
    )


@router.get(
    "/tournaments/{tournament_id}/club-matches",
    summary="한 클럽의 모든 경기, 시간순",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def list_club_matches(
    tournament_id: UUID,
    session: SessionDep,
    synthetic: SyntheticDep,
    club: Annotated[str, Query(min_length=1, max_length=50, description="클럽 이름의 일부")],
) -> ClubMatchList:
    family = await _family(session, tournament_id, synthetic)
    if not (needle := club.strip()):
        return ClubMatchList(items=[], truncated=False)
    playing = and_(
        DrawEntry.draw_id == DrawMatch.draw_id,
        or_(DrawEntry.position == DrawMatch.entry_a, DrawEntry.position == DrawMatch.entry_b),
        DrawEntry.club.icontains(needle, autoescape=True),
    )
    rows = (
        await session.execute(
            select(DrawMatch, Draw)
            .join(Draw, Draw.id == DrawMatch.draw_id)
            .where(
                Draw.tournament_id.in_(family),
                DrawMatch.status != MatchStatus.BYE,
                select(DrawEntry).where(playing).exists(),
            )
            .order_by(
                DrawMatch.scheduled_at.nulls_last(),
                Draw.sort_order,
                DrawMatch.draw_id,
                DrawMatch.position,
            )
            .limit(MAX_CLUB_MATCHES + 1)
        )
    ).all()
    names: dict[UUID, dict[int, str]] = {}
    for entry in await session.scalars(
        select(DrawEntry).where(DrawEntry.draw_id.in_({draw.id for _, draw in rows}))
    ):
        names.setdefault(entry.draw_id, {})[entry.position] = _name(entry)
    return ClubMatchList(
        items=[
            ClubMatch(
                draw_id=draw.id,
                draw_label=f"{draw.discipline_label} {draw.label}",
                match=_match(match, names[draw.id]),
            )
            for match, draw in rows[:MAX_CLUB_MATCHES]
        ],
        truncated=len(rows) > MAX_CLUB_MATCHES,
    )
