from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INTEGER
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, one_of
from app.modules.sources.models import Source
from app.modules.tournaments.models import Discipline


class Stage(StrEnum):
    GROUP = "GROUP"
    KNOCKOUT = "KNOCKOUT"


class MatchStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    FINISHED = "FINISHED"
    BYE = "BYE"


class Side(StrEnum):
    A = "A"
    B = "B"


class Draw(Base):
    """The groups and the bracket of one event as the source last showed them.

    A changed draw is replaced as a whole, so nothing outside these tables may refer to its rows.
    """

    __tablename__ = "draws"
    __table_args__ = (
        UniqueConstraint("tournament_id", "source_id", "source_key"),
        CheckConstraint(one_of("discipline", Discipline), name="discipline_valid"),
        CheckConstraint("origin_url ~ '^https?://'", name="origin_url_http"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"))
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    source_key: Mapped[str] = mapped_column(String(80))
    discipline: Mapped[str | None] = mapped_column(String(20))
    discipline_label: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(120))  # age and grade in the source's wording
    sort_order: Mapped[int]
    team_count: Mapped[int | None]
    # Every match is decided and no later stage is still missing.
    complete: Mapped[bool]
    origin_url: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    # Empty while the source lists the draw and nobody has read it yet.
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    source: Mapped[Source] = relationship()
    entries: Mapped[list["DrawEntry"]] = relationship(
        order_by="DrawEntry.position", passive_deletes=True
    )
    standings: Mapped[list["DrawStanding"]] = relationship(
        order_by="DrawStanding.group_order, DrawStanding.position", passive_deletes=True
    )
    matches: Mapped[list["DrawMatch"]] = relationship(
        order_by="DrawMatch.position", passive_deletes=True
    )


class DrawEntry(Base):
    """A pair, player or team, known only by its club. Player names are never stored."""

    __tablename__ = "draw_entries"

    draw_id: Mapped[UUID] = mapped_column(
        ForeignKey("draws.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    club: Mapped[str] = mapped_column(String(200))
    # Tells entries of one club in the same draw apart. Null when the club has only one.
    number: Mapped[int | None]
    placement: Mapped[int | None]  # final rank, 1 for the winner


class DrawStanding(Base):
    """One line of a group table, exactly as the source ranked it."""

    __tablename__ = "draw_standings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["draw_id", "entry"],
            ["draw_entries.draw_id", "draw_entries.position"],
            ondelete="CASCADE",
        ),
    )

    draw_id: Mapped[UUID] = mapped_column(
        ForeignKey("draws.id", ondelete="CASCADE"), primary_key=True
    )
    group_order: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    group_label: Mapped[str] = mapped_column(String(40))
    is_final: Mapped[bool] = mapped_column(server_default=text("false"))  # a deciding group
    entry: Mapped[int]
    rank: Mapped[int | None]
    won: Mapped[int]
    lost: Mapped[int]
    points_for: Mapped[int]
    points_against: Mapped[int]
    advanced: Mapped[bool]


class DrawMatch(Base):
    __tablename__ = "draw_matches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["draw_id", "entry_a"],
            ["draw_entries.draw_id", "draw_entries.position"],
            name="fk_draw_matches_entry_a_draw_entries",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["draw_id", "entry_b"],
            ["draw_entries.draw_id", "draw_entries.position"],
            name="fk_draw_matches_entry_b_draw_entries",
            ondelete="CASCADE",
        ),
        CheckConstraint(one_of("stage", Stage), name="stage_valid"),
        CheckConstraint(one_of("status", MatchStatus), name="status_valid"),
        CheckConstraint(one_of("winner", Side), name="winner_valid"),
        CheckConstraint("winner IS NULL OR status = 'FINISHED'", name="winner_only_when_finished"),
        CheckConstraint("cardinality(scores_a) = cardinality(scores_b)", name="scores_paired"),
        Index("ix_draw_matches_scheduled_at", "scheduled_at"),
    )

    draw_id: Mapped[UUID] = mapped_column(
        ForeignKey("draws.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    stage: Mapped[str] = mapped_column(String(20))
    group_label: Mapped[str | None] = mapped_column(String(40))
    round_label: Mapped[str] = mapped_column(String(40))
    round_order: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    winner: Mapped[str | None] = mapped_column(String(1))
    entry_a: Mapped[int | None]
    entry_b: Mapped[int | None]
    # What the source shows until the entry is known, such as "A그룹 1위".
    placeholder_a: Mapped[str | None] = mapped_column(String(60))
    placeholder_b: Mapped[str | None] = mapped_column(String(60))
    scores_a: Mapped[list[int]] = mapped_column(ARRAY(INTEGER), server_default=text("'{}'"))
    scores_b: Mapped[list[int]] = mapped_column(ARRAY(INTEGER), server_default=text("'{}'"))
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    venue: Mapped[str | None] = mapped_column(String(200))
    court_label: Mapped[str | None] = mapped_column(String(60))
