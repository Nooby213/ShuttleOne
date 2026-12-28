"""Matches a club runs itself. Kept apart from imported tournaments: nothing here refers to them."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, one_of


class Grade(StrEnum):
    """The club's own estimate of a level, never an official grade."""

    S = "S"
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    BEGINNER = "BEGINNER"


class DrawStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


class MatchStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    FINISHED = "FINISHED"
    CANCELLED = "CANCELLED"


class Side(StrEnum):
    A = "A"
    B = "B"


class Club(Base):
    __tablename__ = "clubs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClubMember(Base):
    """A person on the club's list. Not an account: nobody signs in yet."""

    __tablename__ = "club_members"
    __table_args__ = (
        CheckConstraint(one_of("grade", Grade), name="grade_valid"),
        # Two people with one name could not be told apart on a match list.
        Index(
            "uq_club_members_active_name",
            "club_id",
            "name",
            unique=True,
            postgresql_where=text("left_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    club_id: Mapped[UUID] = mapped_column(ForeignKey("clubs.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(20))
    grade: Mapped[str | None] = mapped_column(String(10))
    # Set when someone leaves, so that the results of others stay complete.
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClubSession(Base):
    """One meeting of a club."""

    __tablename__ = "club_sessions"
    __table_args__ = (
        CheckConstraint("target_points BETWEEN 5 AND 50", name="target_points_range"),
        CheckConstraint("point_cap > target_points AND point_cap <= 60", name="point_cap_range"),
        Index("ix_club_sessions_club_id_held_on", "club_id", "held_on"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    club_id: Mapped[UUID] = mapped_column(ForeignKey("clubs.id", ondelete="CASCADE"))
    held_on: Mapped[date]
    venue: Mapped[str | None] = mapped_column(String(100))
    target_points: Mapped[int]
    # Where a deuce ends. Null means there is no deuce.
    point_cap: Mapped[int | None]
    # Counts changes to who is there and to the published draw, so that an old draft is refused.
    version: Mapped[int] = mapped_column(server_default="1", default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClubParticipant(Base):
    """Someone at a meeting: a member, or a guest who exists only there."""

    __tablename__ = "club_participants"
    __table_args__ = (
        UniqueConstraint("session_id", "member_id"),
        UniqueConstraint("session_id", "guest_name", name="uq_club_participants_guest_name"),
        CheckConstraint("num_nonnulls(member_id, guest_name) = 1", name="member_or_guest"),
        CheckConstraint(one_of("guest_grade", Grade), name="guest_grade_valid"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("club_sessions.id", ondelete="CASCADE"))
    # Deferred, so that deleting a whole club can remove both sides in any order.
    member_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("club_members.id", deferrable=True, initially="DEFERRED")
    )
    guest_name: Mapped[str | None] = mapped_column(String(20))
    guest_grade: Mapped[str | None] = mapped_column(String(10))
    present: Mapped[bool]

    member: Mapped[ClubMember | None] = relationship()

    @property
    def name(self) -> str:
        return self.member.name if self.member else self.guest_name or ""

    @property
    def grade(self) -> Grade | None:
        value = self.member.grade if self.member else self.guest_grade
        return Grade(value) if value else None


class ClubDraw(Base):
    """A generated plan, with everything needed to generate it again.

    `plan` is the plan as last seen before publishing, manual swaps included. Published plans are
    kept unchanged. The matches of a later one replace those of an earlier one from `from_round` on.
    """

    __tablename__ = "club_draws"
    __table_args__ = (
        CheckConstraint(one_of("status", DrawStatus), name="status_valid"),
        CheckConstraint("from_round >= 1", name="from_round_positive"),
        Index(
            "uq_club_draws_one_draft",
            "session_id",
            unique=True,
            postgresql_where=text("status = 'DRAFT'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("club_sessions.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20))
    version: Mapped[int] = mapped_column(server_default="1", default=1)
    session_version: Mapped[int]
    algorithm: Mapped[str] = mapped_column(String(20))
    seed: Mapped[int] = mapped_column(BigInteger)
    from_round: Mapped[int]
    # court_count, round_count, balanced, and the roster with grades as they were.
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    plan: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClubMatch(Base):
    __tablename__ = "club_matches"
    __table_args__ = (
        UniqueConstraint("session_id", "round", "court"),
        # Lets the players' rows repeat session and round without disagreeing with the match.
        UniqueConstraint("id", "session_id", "round"),
        CheckConstraint(one_of("status", MatchStatus), name="status_valid"),
        CheckConstraint(
            "CASE WHEN status = 'FINISHED'"
            " THEN score_a >= 0 AND score_b >= 0 AND score_a <> score_b"
            " AND num_nulls(score_a, score_b) = 0"
            " ELSE num_nonnulls(score_a, score_b) = 0 END",
            name="score_only_when_finished",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("club_sessions.id", ondelete="CASCADE"))
    draw_id: Mapped[UUID] = mapped_column(ForeignKey("club_draws.id", ondelete="CASCADE"))
    round: Mapped[int]
    court: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default=MatchStatus.SCHEDULED)
    score_a: Mapped[int | None]
    score_b: Mapped[int | None]
    version: Mapped[int] = mapped_column(server_default="1", default=1)

    players: Mapped[list["ClubMatchPlayer"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )

    def side(self, side: Side) -> list[UUID]:
        seats = sorted((p.seat, p.participant_id) for p in self.players if p.side == side)
        return [participant_id for _, participant_id in seats]


class ClubMatchPlayer(Base):
    __tablename__ = "club_match_players"
    __table_args__ = (
        ForeignKeyConstraint(
            ["match_id", "session_id", "round"],
            ["club_matches.id", "club_matches.session_id", "club_matches.round"],
            ondelete="CASCADE",
        ),
        # Nobody plays twice in one round.
        UniqueConstraint("participant_id", "round"),
        CheckConstraint(one_of("side", Side), name="side_valid"),
        CheckConstraint("seat IN (1, 2)", name="seat_valid"),
    )

    match_id: Mapped[UUID] = mapped_column(primary_key=True)
    side: Mapped[str] = mapped_column(String(1), primary_key=True)
    seat: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[UUID]
    round: Mapped[int]
    participant_id: Mapped[UUID] = mapped_column(
        ForeignKey("club_participants.id", deferrable=True, initially="DEFERRED")
    )


class ClubScoreEvent(Base):
    """Every change to a result, corrections included. Rows are only added."""

    __tablename__ = "club_score_events"
    __table_args__ = (CheckConstraint(one_of("status", MatchStatus), name="status_valid"),)

    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("club_matches.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(20))
    score_a: Mapped[int | None]
    score_b: Mapped[int | None]
    reason: Mapped[str | None] = mapped_column(String(200))
    actor: Mapped[str] = mapped_column(String(60))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
