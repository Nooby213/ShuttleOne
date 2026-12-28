"""The owner's clubs. Served like /admin, because there is no login yet.

Names of other people are kept here, so these routes never exist outside a local copy. See
docs/adr/016-single-operator-clubs.md for what has to come before anyone else uses them.
"""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import SessionDep
from app.core.errors import ErrorResponse
from app.modules.admin.routes import ACTOR, require_local_caller
from app.modules.clubs import sessions
from app.modules.clubs.models import (
    Club,
    ClubMatch,
    ClubMember,
    ClubParticipant,
    ClubSession,
    Grade,
    MatchStatus,
)
from app.modules.clubs.schemas import (
    AttendanceWrite,
    ClubDetail,
    ClubList,
    ClubSummary,
    ClubWrite,
    Created,
    DrawCreate,
    MemberRead,
    MembersWrite,
    MemberUpdate,
    PersonWrite,
    PublishWrite,
    ResultWrite,
    SessionDetail,
    SessionSummary,
    SessionWrite,
    SwapWrite,
)
from app.modules.clubs.scoring import Record, Result, tally
from app.modules.clubs.sessions import conflict, finished_results, not_found, record_read

FORMER_MEMBER = "탈퇴 회원"

router = APIRouter(
    prefix="/clubs",
    tags=["clubs"],
    dependencies=[Depends(require_local_caller)],
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


async def _get_club(session: AsyncSession, club_id: UUID) -> Club:
    club = await session.get(Club, club_id)
    if club is None:
        raise not_found("동호회를")
    return club


async def _get_member(session: AsyncSession, club_id: UUID, member_id: UUID) -> ClubMember:
    member = await session.get(ClubMember, member_id)
    if member is None or member.club_id != club_id:
        raise not_found("회원을")
    return member


async def _commit_names(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("같은 이름의 회원이 이미 있어요. 구분되게 적어 주세요.") from exc


@router.get("", summary="내 동호회")
async def list_clubs(session: SessionDep) -> ClubList:
    members = (
        select(func.count())
        .where(ClubMember.club_id == Club.id, ClubMember.left_at.is_(None))
        .scalar_subquery()
    )
    meetings = select(func.count()).where(ClubSession.club_id == Club.id).scalar_subquery()
    rows = await session.execute(
        select(Club.id, Club.name, members, meetings).order_by(Club.created_at, Club.id)
    )
    return ClubList(
        items=[
            ClubSummary(id=id_, name=name, member_count=member_count, session_count=session_count)
            for id_, name, member_count, session_count in rows
        ]
    )


@router.post("", status_code=201, summary="동호회 만들기")
async def create_club(body: ClubWrite, session: SessionDep) -> Created:
    club = Club(name=body.name)
    session.add(club)
    await session.commit()
    return Created(id=club.id)


@router.get("/{club_id}", summary="동호회의 회원, 모임, 누적 기록")
async def read_club(club_id: UUID, session: SessionDep) -> ClubDetail:
    club = await _get_club(session, club_id)
    meetings = (
        await session.scalars(
            select(ClubSession)
            .where(ClubSession.club_id == club_id)
            .order_by(ClubSession.held_on.desc(), ClubSession.created_at.desc())
        )
    ).all()
    present = {
        session_id: count
        for session_id, count in await session.execute(
            select(ClubParticipant.session_id, func.count())
            .join(ClubSession, ClubSession.id == ClubParticipant.session_id)
            .where(ClubSession.club_id == club_id, ClubParticipant.present)
            .group_by(ClubParticipant.session_id)
        )
    }
    matches: dict[UUID, list[ClubMatch]] = {meeting.id: [] for meeting in meetings}
    for match in await session.scalars(
        select(ClubMatch)
        .join(ClubSession, ClubSession.id == ClubMatch.session_id)
        .where(ClubSession.club_id == club_id, ClubMatch.status != MatchStatus.CANCELLED)
        .options(selectinload(ClubMatch.players))
        .execution_options(populate_existing=True)
    ):
        matches[match.session_id].append(match)

    # A participant exists for one meeting, so results are joined over meetings by member.
    member_of = {
        participant_id: member_id
        for participant_id, member_id in await session.execute(
            select(ClubParticipant.id, ClubParticipant.member_id)
            .join(ClubSession, ClubSession.id == ClubParticipant.session_id)
            .where(ClubSession.club_id == club_id)
        )
    }
    results: list[Result[UUID | None]] = []
    attended: dict[UUID | None, set[UUID]] = {}
    for session_id, items in matches.items():
        for a, b, score_a, score_b in finished_results(items):
            sides = [member_of[p] for p in a], [member_of[p] for p in b]
            results.append((*sides, score_a, score_b))
            for member_id in (*sides[0], *sides[1]):
                attended.setdefault(member_id, set()).add(session_id)
    records = tally(results)

    members = await session.scalars(
        select(ClubMember).where(ClubMember.club_id == club_id).order_by(ClubMember.name)
    )
    return ClubDetail(
        id=club.id,
        name=club.name,
        members=[
            MemberRead(
                id=member.id,
                name=member.name,
                grade=Grade(member.grade) if member.grade else None,
                active=member.left_at is None,
                session_count=len(attended.get(member.id, ())),
                record=record_read(records.get(member.id, Record())),
            )
            for member in members
        ],
        sessions=[
            SessionSummary(
                id=meeting.id,
                held_on=meeting.held_on,
                venue=meeting.venue,
                present_count=present.get(meeting.id, 0),
                match_count=len(matches[meeting.id]),
                finished_count=sum(
                    match.status == MatchStatus.FINISHED for match in matches[meeting.id]
                ),
            )
            for meeting in meetings
        ],
    )


@router.delete("/{club_id}", status_code=204, summary="동호회와 모든 기록 지우기")
async def delete_club(club_id: UUID, session: SessionDep) -> None:
    await session.execute(delete(Club).where(Club.id == club_id))
    await session.commit()


@router.post(
    "/{club_id}/members",
    status_code=204,
    summary="회원 한꺼번에 추가",
    description="한 명이라도 이름이 겹치면 아무도 추가하지 않는다.",
)
async def add_members(club_id: UUID, body: MembersWrite, session: SessionDep) -> None:
    await _get_club(session, club_id)
    session.add_all(ClubMember(club_id=club_id, **item.model_dump()) for item in body.items)
    await _commit_names(session)


@router.patch(
    "/{club_id}/members/{member_id}",
    status_code=204,
    summary="회원 고치기, 내보내기, 다시 들이기",
)
async def update_member(
    club_id: UUID, member_id: UUID, body: MemberUpdate, session: SessionDep
) -> None:
    member = await _get_member(session, club_id, member_id)
    if "name" in body.model_fields_set:
        member.name = body.name
    if "grade" in body.model_fields_set:
        member.grade = body.grade
    if "active" in body.model_fields_set and body.active != (member.left_at is None):
        member.left_at = None if body.active else datetime.now(UTC)
    await _commit_names(session)


@router.delete(
    "/{club_id}/members/{member_id}",
    status_code=204,
    summary="회원 정보 지우기",
    description="모임에 나온 적이 있으면 다른 사람의 기록이 깨지지 않게 이름과 급수만 지운다.",
)
async def erase_member(club_id: UUID, member_id: UUID, session: SessionDep) -> None:
    member = await _get_member(session, club_id, member_id)
    attended = await session.scalar(
        select(func.count()).where(ClubParticipant.member_id == member.id)
    )
    if attended:
        member.name, member.grade = FORMER_MEMBER, None
        member.left_at = member.left_at or datetime.now(UTC)
    else:
        await session.delete(member)
    await session.commit()


@router.post("/{club_id}/sessions", status_code=201, summary="모임 만들기")
async def create_session(club_id: UUID, body: SessionWrite, session: SessionDep) -> Created:
    await _get_club(session, club_id)
    meeting = ClubSession(club_id=club_id, **body.model_dump())
    session.add(meeting)
    await session.commit()
    return Created(id=meeting.id)


@router.get("/{club_id}/sessions/{session_id}", summary="모임의 출석, 대진, 결과, 순위")
async def read_session(club_id: UUID, session_id: UUID, session: SessionDep) -> SessionDetail:
    return await sessions.read_session(session, club_id, session_id)


@router.delete("/{club_id}/sessions/{session_id}", status_code=204, summary="모임과 결과 지우기")
async def delete_session(club_id: UUID, session_id: UUID, session: SessionDep) -> None:
    await session.execute(
        delete(ClubSession).where(ClubSession.id == session_id, ClubSession.club_id == club_id)
    )
    await session.commit()


@router.put("/{club_id}/sessions/{session_id}/attendance", status_code=204, summary="출석 정하기")
async def set_attendance(
    club_id: UUID, session_id: UUID, body: AttendanceWrite, session: SessionDep
) -> None:
    await sessions.set_attendance(session, club_id, session_id, body)


@router.post("/{club_id}/sessions/{session_id}/guests", status_code=204, summary="게스트 추가")
async def add_guest(
    club_id: UUID, session_id: UUID, body: PersonWrite, session: SessionDep
) -> None:
    await sessions.add_guest(session, club_id, session_id, body)


@router.post(
    "/{club_id}/sessions/{session_id}/draws",
    status_code=204,
    summary="복식 편성 미리보기 만들기",
    description="from_round 앞의 라운드는 그대로 두고, 그때까지의 경기 수와 짝을 이어서 계산한다.",
)
async def create_draw(
    club_id: UUID, session_id: UUID, body: DrawCreate, session: SessionDep
) -> None:
    await sessions.create_draft(session, club_id, session_id, body)


@router.post(
    "/{club_id}/sessions/{session_id}/draws/{draw_id}/swap",
    status_code=204,
    summary="미리보기의 한 라운드에서 두 사람 바꾸기",
)
async def swap_players(
    club_id: UUID, session_id: UUID, draw_id: UUID, body: SwapWrite, session: SessionDep
) -> None:
    await sessions.swap_players(session, club_id, session_id, draw_id, body)


@router.post(
    "/{club_id}/sessions/{session_id}/draws/{draw_id}/publish",
    status_code=204,
    summary="미리보기를 대진으로 확정",
)
async def publish_draw(
    club_id: UUID, session_id: UUID, draw_id: UUID, body: PublishWrite, session: SessionDep
) -> None:
    await sessions.publish(session, club_id, session_id, draw_id, body.expected_version)


@router.delete(
    "/{club_id}/sessions/{session_id}/draws/{draw_id}",
    status_code=204,
    summary="미리보기 버리기",
)
async def discard_draw(club_id: UUID, session_id: UUID, draw_id: UUID, session: SessionDep) -> None:
    await sessions.discard_draft(session, club_id, session_id, draw_id)


@router.post(
    "/{club_id}/sessions/{session_id}/matches/{match_id}/result",
    status_code=204,
    summary="경기 결과 기록, 정정, 취소",
    description="바꿀 때마다 이전 값이 이력에 남는다. SCHEDULED는 잘못 적은 결과를 지운다.",
)
async def set_result(
    club_id: UUID, session_id: UUID, match_id: UUID, body: ResultWrite, session: SessionDep
) -> None:
    await sessions.set_result(session, club_id, session_id, match_id, body, ACTOR)
