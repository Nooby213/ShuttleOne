"""One meeting: who is there, the plan, the results."""

import asyncio
import secrets
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.errors import AppError
from app.modules.clubs.models import (
    Club,
    ClubDraw,
    ClubMatch,
    ClubMatchPlayer,
    ClubMember,
    ClubParticipant,
    ClubScoreEvent,
    ClubSession,
    DrawStatus,
    Grade,
    MatchStatus,
    Side,
)
from app.modules.clubs.planner import (
    ALGORITHM,
    Game,
    Round,
    TooFewPlayers,
    level_gap,
    make_rounds,
)
from app.modules.clubs.schemas import (
    MAX_PEOPLE,
    AttendanceWrite,
    DraftRead,
    DrawCreate,
    DrawSettings,
    MatchRead,
    PersonRead,
    PersonWrite,
    PlannedMatch,
    PlannedRound,
    PlayerRead,
    RecordRead,
    ResultWrite,
    RoundRead,
    SessionDetail,
    StandingRead,
    SwapWrite,
)
from app.modules.clubs.scoring import Record, Result, is_final_score, rank, tally

type People = Mapping[UUID, ClubParticipant]

DEFAULT_SETTINGS = DrawSettings(court_count=2, round_count=6, balanced=True)


def not_found(what: str) -> AppError:
    return AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", f"{what} 찾을 수 없습니다.")


def conflict(message: str) -> AppError:
    return AppError(HTTPStatus.CONFLICT, "CONFLICT", message)


async def get_club_session(
    session: AsyncSession, club_id: UUID, session_id: UUID, *, lock: bool = False
) -> ClubSession:
    """The club in the path has to own the meeting. Changes lock it, so they run one by one."""
    query = select(ClubSession).where(ClubSession.id == session_id, ClubSession.club_id == club_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    meeting = await session.scalar(query)
    if meeting is None:
        raise not_found("모임을")
    return meeting


async def _people(session: AsyncSession, meeting: ClubSession) -> dict[UUID, ClubParticipant]:
    rows = await session.scalars(
        select(ClubParticipant)
        .where(ClubParticipant.session_id == meeting.id)
        .options(joinedload(ClubParticipant.member))
        .execution_options(populate_existing=True)
    )
    return {row.id: row for row in rows}


async def _matches(session: AsyncSession, meeting: ClubSession) -> Sequence[ClubMatch]:
    rows = await session.scalars(
        select(ClubMatch)
        .where(ClubMatch.session_id == meeting.id)
        .options(selectinload(ClubMatch.players))
        .order_by(ClubMatch.round, ClubMatch.court)
        .execution_options(populate_existing=True)
    )
    return rows.all()


async def _draws(session: AsyncSession, meeting: ClubSession) -> dict[UUID, ClubDraw]:
    rows = await session.scalars(
        select(ClubDraw)
        .where(ClubDraw.session_id == meeting.id)
        .order_by(ClubDraw.published_at.nulls_last(), ClubDraw.id)
        .execution_options(populate_existing=True)
    )
    return {row.id: row for row in rows}


# --- who is there -------------------------------------------------------------------------------


async def set_attendance(
    session: AsyncSession, club_id: UUID, session_id: UUID, body: AttendanceWrite
) -> None:
    meeting = await get_club_session(session, club_id, session_id, lock=True)
    people = await _people(session, meeting)
    by_member = {p.member_id: p for p in people.values() if p.member_id}
    guests = {p.id for p in people.values() if p.member_id is None}
    members, guest_ids = set(body.member_ids), set(body.guest_ids)
    new = members - by_member.keys()
    known = set(
        await session.scalars(
            select(ClubMember.id).where(
                ClubMember.id.in_(new), ClubMember.club_id == club_id, ClubMember.left_at.is_(None)
            )
        )
    )
    if known != new or not guest_ids <= guests:
        raise not_found("출석할 사람을")
    if len(members) + len(guest_ids) > MAX_PEOPLE:
        raise conflict(f"한 모임에는 {MAX_PEOPLE}명까지 출석할 수 있어요.")

    changed = bool(new)
    for participant in people.values():
        present = participant.member_id in members or participant.id in guest_ids
        changed |= participant.present != present
        participant.present = present
    session.add_all(
        ClubParticipant(session_id=meeting.id, member_id=member_id, present=True)
        for member_id in new
    )
    if changed:
        meeting.version += 1
    await session.commit()


async def add_guest(
    session: AsyncSession, club_id: UUID, session_id: UUID, body: PersonWrite
) -> None:
    meeting = await get_club_session(session, club_id, session_id, lock=True)
    people = await _people(session, meeting)
    members = await session.scalars(
        select(ClubMember.name).where(ClubMember.club_id == club_id, ClubMember.left_at.is_(None))
    )
    if body.name in {*members, *(p.name for p in people.values())}:
        raise conflict("같은 이름이 이미 있어요. 구분되게 적어 주세요.")
    if sum(p.present for p in people.values()) >= MAX_PEOPLE:
        raise conflict(f"한 모임에는 {MAX_PEOPLE}명까지 출석할 수 있어요.")
    session.add(
        ClubParticipant(
            session_id=meeting.id, guest_name=body.name, guest_grade=body.grade, present=True
        )
    )
    meeting.version += 1
    await session.commit()


# --- the plan -----------------------------------------------------------------------------------


def _game(a: list[str], b: list[str]) -> Game[UUID]:
    return Game((UUID(a[0]), UUID(a[1])), (UUID(b[0]), UUID(b[1])))


def _read_plan(plan: list[dict[str, Any]]) -> dict[int, Round[UUID]]:
    return {
        item["round"]: Round(
            tuple(_game(game["a"], game["b"]) for game in item["games"]),
            tuple(UUID(player) for player in item["bench"]),
        )
        for item in plan
    }


def _write_plan(rounds: Mapping[int, Round[UUID]]) -> list[dict[str, Any]]:
    return [
        {
            "round": number,
            "games": [{"a": [*map(str, g.a)], "b": [*map(str, g.b)]} for g in round_.games],
            "bench": [*map(str, round_.bench)],
        }
        for number, round_ in rounds.items()
    ]


def _roster(draw: ClubDraw) -> dict[UUID, Grade | None]:
    return {
        UUID(item["id"]): Grade(item["grade"]) if item["grade"] else None
        for item in draw.config["roster"]
    }


def _played(
    matches: Iterable[ClubMatch], draws: Mapping[UUID, ClubDraw], before: int
) -> list[Round[UUID]]:
    """The published rounds before one. Someone in a cancelled match was there but did not play."""
    rounds: dict[int, list[ClubMatch]] = defaultdict(list)
    for match in matches:
        if match.round < before:
            rounds[match.round].append(match)
    result = []
    for number in sorted(rounds):
        games = []
        for match in rounds[number]:
            if match.status != MatchStatus.CANCELLED:
                a, b = match.side(Side.A), match.side(Side.B)
                games.append(Game((a[0], a[1]), (b[0], b[1])))
        playing = {player for game in games for player in game.players}
        roster = _roster(draws[rounds[number][0].draw_id])
        result.append(Round(tuple(games), tuple(p for p in roster if p not in playing)))
    return result


def _check_from_round(matches: Iterable[ClubMatch], from_round: int) -> None:
    last = 0
    for match in matches:
        last = max(last, match.round)
        if match.round >= from_round and match.status == MatchStatus.FINISHED:
            raise conflict(f"{match.round}라운드에 이미 점수가 있어요. 그다음부터 짜 주세요.")
    if from_round > last + 1:
        raise conflict(f"{last + 1}라운드부터 짜야 빈 라운드가 생기지 않아요.")


async def create_draft(
    session: AsyncSession, club_id: UUID, session_id: UUID, body: DrawCreate
) -> None:
    """Makes a preview. It replaces the last preview, and nothing that is published."""
    meeting = await get_club_session(session, club_id, session_id, lock=True)
    if meeting.version != body.expected_version:
        raise conflict("그 사이 출석이나 대진이 바뀌었어요. 확인하고 다시 짜 주세요.")
    people = await _people(session, meeting)
    # Sorted, so that a seed gives the same plan however the database returns the rows.
    grades = {p.id: p.grade for p in sorted(people.values(), key=lambda p: p.id) if p.present}
    matches = await _matches(session, meeting)
    _check_from_round(matches, body.from_round)
    seed = secrets.randbelow(2**32) if body.seed is None else body.seed
    played = _played(matches, await _draws(session, meeting), body.from_round)
    try:
        rounds = await asyncio.to_thread(
            make_rounds,
            grades,
            courts=body.court_count,
            rounds=body.round_count - body.from_round + 1,
            seed=seed,
            balanced=body.balanced,
            played=played,
        )
    except TooFewPlayers as exc:
        raise conflict(f"복식은 4명부터 짤 수 있어요. 지금 출석은 {len(grades)}명이에요.") from exc
    await session.execute(
        delete(ClubDraw).where(
            ClubDraw.session_id == meeting.id, ClubDraw.status == DrawStatus.DRAFT
        )
    )
    settings = DrawSettings.model_validate(body.model_dump(include=set(DrawSettings.model_fields)))
    session.add(
        ClubDraw(
            session_id=meeting.id,
            status=DrawStatus.DRAFT,
            session_version=meeting.version,
            algorithm=ALGORITHM,
            seed=seed,
            from_round=body.from_round,
            config={
                **settings.model_dump(),
                "roster": [{"id": str(p), "grade": grade} for p, grade in grades.items()],
            },
            plan=_write_plan(dict(enumerate(rounds, start=body.from_round))),
        )
    )
    await session.commit()


async def _get_draft(session: AsyncSession, meeting: ClubSession, draw_id: UUID) -> ClubDraw:
    draft = await session.scalar(
        select(ClubDraw)
        .where(
            ClubDraw.id == draw_id,
            ClubDraw.session_id == meeting.id,
            ClubDraw.status == DrawStatus.DRAFT,
        )
        .execution_options(populate_existing=True)
    )
    if draft is None:
        raise not_found("편성을")
    return draft


async def swap_players(
    session: AsyncSession, club_id: UUID, session_id: UUID, draw_id: UUID, body: SwapWrite
) -> None:
    """Two people of one round trade places. Nobody can end up twice in it, or not at all."""
    meeting = await get_club_session(session, club_id, session_id, lock=True)
    draft = await _get_draft(session, meeting, draw_id)
    if draft.version != body.expected_version:
        raise conflict("그 사이 편성이 바뀌었어요. 다시 확인해 주세요.")
    rounds = _read_plan(draft.plan)
    round_ = rounds.get(body.round)
    there = {p for g in round_.games for p in g.players} | set(round_.bench) if round_ else set()
    if (
        round_ is None
        or body.first_id == body.second_id
        or not {
            body.first_id,
            body.second_id,
        }
        <= there
    ):
        raise not_found("바꿀 사람을")
    trade = {body.first_id: body.second_id, body.second_id: body.first_id}

    def moved(player: UUID) -> UUID:
        return trade.get(player, player)

    rounds[body.round] = Round(
        tuple(
            Game((moved(g.a[0]), moved(g.a[1])), (moved(g.b[0]), moved(g.b[1])))
            for g in round_.games
        ),
        tuple(moved(p) for p in round_.bench),
    )
    draft.plan = _write_plan(rounds)
    draft.version += 1
    await session.commit()


async def publish(
    session: AsyncSession, club_id: UUID, session_id: UUID, draw_id: UUID, expected_version: int
) -> None:
    """Turns the preview into matches, in place of the unplayed ones from its first round on."""
    meeting = await get_club_session(session, club_id, session_id, lock=True)
    draft = await _get_draft(session, meeting, draw_id)
    if draft.session_version != meeting.version or draft.version != expected_version:
        raise conflict("그 사이 출석이나 편성이 바뀌었어요. 다시 짜 주세요.")
    _check_from_round(await _matches(session, meeting), draft.from_round)
    await session.execute(
        delete(ClubMatch).where(
            ClubMatch.session_id == meeting.id, ClubMatch.round >= draft.from_round
        )
    )
    for number, round_ in _read_plan(draft.plan).items():
        for court, game in enumerate(round_.games, start=1):
            match = ClubMatch(session_id=meeting.id, draw_id=draft.id, round=number, court=court)
            match.players = [
                ClubMatchPlayer(
                    side=side,
                    seat=seat,
                    session_id=meeting.id,
                    round=number,
                    participant_id=player,
                )
                for side, pair in ((Side.A, game.a), (Side.B, game.b))
                for seat, player in enumerate(pair, start=1)
            ]
            session.add(match)
    draft.status, draft.published_at = DrawStatus.PUBLISHED, datetime.now(UTC)
    meeting.version += 1
    await session.commit()


async def discard_draft(
    session: AsyncSession, club_id: UUID, session_id: UUID, draw_id: UUID
) -> None:
    meeting = await get_club_session(session, club_id, session_id, lock=True)
    await session.delete(await _get_draft(session, meeting, draw_id))
    await session.commit()


# --- results ------------------------------------------------------------------------------------


async def set_result(
    session: AsyncSession,
    club_id: UUID,
    session_id: UUID,
    match_id: UUID,
    body: ResultWrite,
    actor: str,
) -> None:
    meeting = await get_club_session(session, club_id, session_id, lock=True)
    match = await session.scalar(
        select(ClubMatch)
        .where(ClubMatch.id == match_id, ClubMatch.session_id == meeting.id)
        .execution_options(populate_existing=True)
    )
    if match is None:
        raise not_found("경기를")
    if (match.status, match.score_a, match.score_b) == (body.status, body.score_a, body.score_b):
        return  # the same request again, or nothing to change
    if match.version != body.expected_version:
        raise conflict("그 사이 이 경기의 결과가 바뀌었어요. 다시 확인해 주세요.")
    if (
        body.score_a is not None
        and body.score_b is not None
        and not is_final_score(
            body.score_a, body.score_b, target=meeting.target_points, cap=meeting.point_cap
        )
    ):
        raise AppError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "INVALID_SCORE",
            f"이 모임의 점수 규칙({score_rule(meeting)})에 맞지 않는 점수예요.",
        )
    match.status, match.score_a, match.score_b = body.status, body.score_a, body.score_b
    match.version += 1
    session.add(
        ClubScoreEvent(
            match_id=match.id,
            version=match.version,
            status=body.status,
            score_a=body.score_a,
            score_b=body.score_b,
            reason=body.reason,
            actor=actor,
        )
    )
    await session.commit()


def score_rule(meeting: ClubSession) -> str:
    if meeting.point_cap is None:
        return f"{meeting.target_points}점, 듀스 없음"
    return f"{meeting.target_points}점, 듀스는 {meeting.point_cap}점까지"


def record_read(record: Record) -> RecordRead:
    return RecordRead(
        games=record.games,
        wins=record.wins,
        losses=record.games - record.wins,
        points_for=record.points_for,
        points_against=record.points_against,
    )


def finished_results(matches: Iterable[ClubMatch]) -> list[Result[UUID]]:
    return [
        (match.side(Side.A), match.side(Side.B), match.score_a, match.score_b)
        for match in matches
        if match.score_a is not None and match.score_b is not None
    ]


# --- reading ------------------------------------------------------------------------------------


def _players(ids: Iterable[UUID], people: People) -> list[PlayerRead]:
    return [PlayerRead(id=player, name=people[player].name) for player in ids]


def _read_draft(
    draft: ClubDraw, meeting: ClubSession, played: Iterable[Round[UUID]], people: People
) -> DraftRead:
    grades = _roster(draft)
    planned = _read_plan(draft.plan)
    games: Counter[UUID] = Counter()
    partners: Counter[frozenset[UUID]] = Counter()
    for round_ in (*played, *planned.values()):
        for game in round_.games:
            games.update(game.players)
            partners.update((frozenset(game.a), frozenset(game.b)))
    return DraftRead(
        id=draft.id,
        version=draft.version,
        outdated=draft.session_version != meeting.version,
        seed=draft.seed,
        from_round=draft.from_round,
        settings=DrawSettings.model_validate(draft.config),
        rounds=[
            PlannedRound(
                round=number,
                matches=[
                    PlannedMatch(
                        court=court,
                        a=_players(game.a, people),
                        b=_players(game.b, people),
                        level_gap=level_gap(game, grades),
                    )
                    for court, game in enumerate(round_.games, start=1)
                ],
                bench=_players(round_.bench, people),
            )
            for number, round_ in planned.items()
        ],
        fewest_games=min(games[player] for player in grades),
        most_games=max(games[player] for player in grades),
        repeated_partners=sum(count > 1 for count in partners.values()),
    )


async def read_session(session: AsyncSession, club_id: UUID, session_id: UUID) -> SessionDetail:
    meeting = await get_club_session(session, club_id, session_id)
    club = await session.get_one(Club, club_id)
    people = await _people(session, meeting)
    matches = await _matches(session, meeting)
    draws = await _draws(session, meeting)
    changes = {
        match_id: count
        for match_id, count in await session.execute(
            select(ClubScoreEvent.match_id, func.count())
            .join(ClubMatch, ClubMatch.id == ClubScoreEvent.match_id)
            .where(ClubMatch.session_id == meeting.id)
            .group_by(ClubScoreEvent.match_id)
        )
    }
    members = await session.scalars(
        select(ClubMember).where(ClubMember.club_id == club_id, ClubMember.left_at.is_(None))
    )
    listed = [
        PersonRead(
            participant_id=p.id,
            member_id=p.member_id,
            name=p.name,
            grade=p.grade,
            present=p.present,
        )
        for p in people.values()
    ]
    seen = {p.member_id for p in people.values()}
    listed += [
        PersonRead(
            participant_id=None,
            member_id=member.id,
            name=member.name,
            grade=Grade(member.grade) if member.grade else None,
            present=False,
        )
        for member in members
        if member.id not in seen
    ]

    by_round: dict[int, list[ClubMatch]] = defaultdict(list)
    for match in matches:
        by_round[match.round].append(match)
    rounds = []
    for number, items in by_round.items():
        playing = {player.participant_id for match in items for player in match.players}
        roster = _roster(draws[items[0].draw_id])
        rounds.append(
            RoundRead(
                round=number,
                matches=[
                    MatchRead(
                        id=match.id,
                        court=match.court,
                        status=MatchStatus(match.status),
                        a=_players(match.side(Side.A), people),
                        b=_players(match.side(Side.B), people),
                        score_a=match.score_a,
                        score_b=match.score_b,
                        version=match.version,
                        corrections=max(0, changes.get(match.id, 0) - 1),
                    )
                    for match in items
                ],
                bench=_players((p for p in roster if p not in playing), people),
            )
        )

    # Drafts come last, after the published draws in their order.
    latest = next(reversed(draws.values()), None)
    draft = latest if latest and latest.status == DrawStatus.DRAFT else None
    return SessionDetail(
        id=meeting.id,
        club_id=club.id,
        club_name=club.name,
        held_on=meeting.held_on,
        venue=meeting.venue,
        target_points=meeting.target_points,
        point_cap=meeting.point_cap,
        version=meeting.version,
        people=sorted(listed, key=lambda p: (p.member_id is None, p.name)),
        settings=DrawSettings.model_validate(latest.config) if latest else DEFAULT_SETTINGS,
        draft=_read_draft(draft, meeting, _played(matches, draws, draft.from_round), people)
        if draft
        else None,
        rounds=rounds,
        standings=[
            StandingRead(
                rank=place,
                player=PlayerRead(id=player, name=people[player].name),
                record=record_read(record),
            )
            for place, player, record in rank(tally(finished_results(matches)))
        ],
    )
