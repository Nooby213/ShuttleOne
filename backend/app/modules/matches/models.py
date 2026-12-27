from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, one_of


class StageType(StrEnum):
    GROUP = "GROUP"
    ELIMINATION = "ELIMINATION"
    OTHER = "OTHER"


class MatchStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    FINISHED = "FINISHED"
    POSTPONED = "POSTPONED"
    CANCELLED = "CANCELLED"


class ResultType(StrEnum):
    NORMAL = "NORMAL"
    WALKOVER = "WALKOVER"
    RETIREMENT = "RETIREMENT"
    DISQUALIFICATION = "DISQUALIFICATION"
    BYE = "BYE"
    UNKNOWN = "UNKNOWN"


class Side(StrEnum):
    A = "A"
    B = "B"


class SlotKind(StrEnum):
    DIRECT = "DIRECT"
    GROUP_RANK = "GROUP_RANK"
    FEEDER = "FEEDER"
    BYE = "BYE"
    TBD = "TBD"


class FeederOutcome(StrEnum):
    WINNER = "WINNER"
    LOSER = "LOSER"


class GameStatus(StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    FINISHED = "FINISHED"


class ScoreEventType(StrEnum):
    UPDATED = "UPDATED"
    CORRECTED = "CORRECTED"


class ReviewReason(StrEnum):
    # An earlier result changed, but this match was already filled in from the old one.
    DOWNSTREAM_CHANGED = "DOWNSTREAM_CHANGED"
    # The source names other participants for a match that already started.
    PARTICIPANT_CHANGED = "PARTICIPANT_CHANGED"
    # The source changed a final result without saying that it is newer or why.
    UNEXPLAINED_CHANGE = "UNEXPLAINED_CHANGE"


class Ruleset(Base):
    """Scoring rules as an organizer published them. Null means the rule is not known."""

    __tablename__ = "rulesets"
    __table_args__ = (
        UniqueConstraint("name", "version"),
        CheckConstraint("games_to_win > 0", name="games_to_win_positive"),
        CheckConstraint("target_points > 0", name="target_points_positive"),
        CheckConstraint("win_margin > 0", name="win_margin_positive"),
        CheckConstraint("cap >= target_points", name="cap_reachable"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(server_default="1")
    games_to_win: Mapped[int]
    target_points: Mapped[int | None]
    win_margin: Mapped[int | None]
    cap: Mapped[int | None]
    # TieBreak values in order (see standings.py). Null: standings are never ranked by us.
    tie_break_policy: Mapped[list[str] | None] = mapped_column(ARRAY(String(40)))
    source_reference: Mapped[str | None] = mapped_column(Text)


class Court(Base):
    """A court of one tournament. `venue` is set when a tournament uses several places."""

    __tablename__ = "courts"
    __table_args__ = (
        UniqueConstraint("tournament_id", "venue", "label", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"))
    venue: Mapped[str | None] = mapped_column(String(200))
    label: Mapped[str] = mapped_column(String(40))
    sort_order: Mapped[int]


class Stage(Base):
    __tablename__ = "stages"
    __table_args__ = (
        UniqueConstraint("division_id", "sort_order"),
        CheckConstraint(one_of("type", StageType), name="type_valid"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    division_id: Mapped[UUID] = mapped_column(ForeignKey("divisions.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(20))
    sort_order: Mapped[int]
    label: Mapped[str] = mapped_column(String(60))


class Entry(Base):
    """A team or player as entered in one division. Never a person across tournaments."""

    __tablename__ = "entries"
    __table_args__ = (Index("ix_entries_division_id", "division_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    division_id: Mapped[UUID] = mapped_column(ForeignKey("divisions.id", ondelete="CASCADE"))
    display_name: Mapped[str] = mapped_column(String(100))
    source_team_ref: Mapped[str | None] = mapped_column(String(200))
    # When false the API never returns the name.
    public_visibility: Mapped[bool] = mapped_column(server_default=text("false"))


# Everything below a division is deleted with it. The database deletes the tables in no fixed
# order, so every foreign key inside a division cascades too.
class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint(one_of("status", MatchStatus), name="status_valid"),
        CheckConstraint(one_of("result_type", ResultType), name="result_type_valid"),
        CheckConstraint(
            "(status = 'FINISHED') = (result_type IS NOT NULL)", name="finished_has_result_type"
        ),
        CheckConstraint(
            "winner_entry_id IS NULL OR status = 'FINISHED'", name="winner_only_when_finished"
        ),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_matches_stage_id_scheduled_at", "stage_id", "scheduled_at"),
        Index("ix_matches_status_updated_at", "status", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    stage_id: Mapped[UUID] = mapped_column(ForeignKey("stages.id", ondelete="CASCADE"))
    group_key: Mapped[str | None] = mapped_column(String(20))
    round_label: Mapped[str] = mapped_column(String(40))
    round_order: Mapped[int]
    match_order: Mapped[int]  # position inside the round, top to bottom
    court_id: Mapped[UUID | None] = mapped_column(ForeignKey("courts.id", ondelete="CASCADE"))
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), server_default=MatchStatus.SCHEDULED)
    result_type: Mapped[str | None] = mapped_column(String(20))
    winner_entry_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("entries.id", ondelete="CASCADE")
    )
    official_result: Mapped[bool] = mapped_column(server_default=text("false"))
    corrected: Mapped[bool] = mapped_column(server_default=text("false"))
    # Counts our own changes. Never compare it with a number from a source.
    version: Mapped[int] = mapped_column(server_default="1")
    # The one source that may change this match, and how new the last accepted snapshot was.
    source_id: Mapped[UUID | None] = mapped_column(ForeignKey("sources.id"))
    source_revision: Mapped[int | None] = mapped_column(BigInteger)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    stage: Mapped[Stage] = relationship()
    court: Mapped[Court | None] = relationship()
    slots: Mapped[list["MatchSlot"]] = relationship(
        order_by="MatchSlot.side",
        foreign_keys="MatchSlot.match_id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    games: Mapped[list["MatchGame"]] = relationship(
        order_by="MatchGame.game_number", cascade="all, delete-orphan", passive_deletes=True
    )


class MatchSlot(Base):
    """One side of a match: who plays, or where that will come from.

    `entry_id` is only what the source confirmed. What follows from other results is a projection,
    calculated when read and shown as such.
    """

    __tablename__ = "match_slots"
    __table_args__ = (
        CheckConstraint(one_of("side", Side), name="side_valid"),
        CheckConstraint(one_of("slot_kind", SlotKind), name="slot_kind_valid"),
        CheckConstraint(one_of("feeder_outcome", FeederOutcome), name="feeder_outcome_valid"),
        CheckConstraint(
            "(slot_kind = 'FEEDER') = (feeder_match_id IS NOT NULL)"
            " AND (slot_kind = 'FEEDER') = (feeder_outcome IS NOT NULL)",
            name="feeder_complete",
        ),
        CheckConstraint(
            "(slot_kind = 'GROUP_RANK') = (feeder_stage_id IS NOT NULL)"
            " AND (slot_kind = 'GROUP_RANK') = (feeder_group_key IS NOT NULL)"
            " AND (slot_kind = 'GROUP_RANK') = (feeder_rank IS NOT NULL)",
            name="group_rank_complete",
        ),
        CheckConstraint("slot_kind <> 'DIRECT' OR entry_id IS NOT NULL", name="direct_has_entry"),
        CheckConstraint(
            "slot_kind NOT IN ('BYE', 'TBD') OR entry_id IS NULL", name="empty_has_no_entry"
        ),
        CheckConstraint("feeder_match_id <> match_id", name="not_fed_by_itself"),
        CheckConstraint("feeder_rank > 0", name="feeder_rank_positive"),
        Index("ix_match_slots_feeder_match_id", "feeder_match_id"),
        Index("ix_match_slots_feeder_stage_id", "feeder_stage_id"),
        Index("ix_match_slots_entry_id", "entry_id"),
    )

    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True
    )
    side: Mapped[str] = mapped_column(String(1), primary_key=True)
    slot_kind: Mapped[str] = mapped_column(String(20))
    entry_id: Mapped[UUID | None] = mapped_column(ForeignKey("entries.id", ondelete="CASCADE"))
    feeder_match_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE")
    )
    feeder_outcome: Mapped[str | None] = mapped_column(String(10))
    feeder_stage_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("stages.id", ondelete="CASCADE")
    )
    feeder_group_key: Mapped[str | None] = mapped_column(String(20))
    feeder_rank: Mapped[int | None]


class MatchGame(Base):
    __tablename__ = "match_games"
    __table_args__ = (
        CheckConstraint("game_number > 0", name="game_number_positive"),
        CheckConstraint("score_a >= 0 AND score_b >= 0", name="scores_not_negative"),
        CheckConstraint(one_of("status", GameStatus), name="status_valid"),
    )

    match_id: Mapped[UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True
    )
    game_number: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    score_a: Mapped[int]
    score_b: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))


class ScoreEvent(Base):
    """Every accepted change of a match, never edited. The newest one equals the match."""

    __tablename__ = "score_events"
    __table_args__ = (
        UniqueConstraint("match_id", "version"),
        UniqueConstraint("source_id", "external_event_id"),
        CheckConstraint(one_of("event_type", ScoreEventType), name="event_type_valid"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    version: Mapped[int]
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    external_event_id: Mapped[str | None] = mapped_column(String(200))
    event_type: Mapped[str] = mapped_column(String(20))
    source_revision: Mapped[int | None] = mapped_column(BigInteger)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    correction_reason: Mapped[str | None] = mapped_column(String(200))


class GroupStanding(Base):
    """A standing published by the source. It wins over anything calculated from the matches."""

    __tablename__ = "group_standings"
    __table_args__ = (
        CheckConstraint("rank > 0", name="rank_positive"),
        Index("ix_group_standings_entry_id", "entry_id"),
    )

    stage_id: Mapped[UUID] = mapped_column(
        ForeignKey("stages.id", ondelete="CASCADE"), primary_key=True
    )
    group_key: Mapped[str] = mapped_column(String(20), primary_key=True)
    entry_id: Mapped[UUID] = mapped_column(
        ForeignKey("entries.id", ondelete="CASCADE"), primary_key=True
    )
    rank: Mapped[int | None]
    played: Mapped[int]
    won: Mapped[int]
    lost: Mapped[int]
    games_for: Mapped[int | None]
    games_against: Mapped[int | None]
    points_for: Mapped[int | None]
    points_against: Mapped[int | None]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MatchReview(Base):
    """Something about a match that a person has to look at. Nothing was overwritten."""

    __tablename__ = "match_reviews"
    __table_args__ = (
        CheckConstraint(one_of("reason", ReviewReason), name="reason_valid"),
        Index(
            "uq_match_reviews_open",
            "match_id",
            "reason",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    match_id: Mapped[UUID] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
