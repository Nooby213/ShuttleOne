from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, one_of
from app.modules.regions.models import Region
from app.modules.sources.models import SourceRecord


class TournamentStatus(StrEnum):
    UPCOMING = "UPCOMING"
    ONGOING = "ONGOING"
    FINISHED = "FINISHED"
    CANCELLED = "CANCELLED"
    UNKNOWN = "UNKNOWN"


class RegistrationStatus(StrEnum):
    NOT_OPEN = "NOT_OPEN"
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    UNKNOWN = "UNKNOWN"


class TournamentType(StrEnum):
    AMATEUR = "AMATEUR"
    ELITE = "ELITE"


class Discipline(StrEnum):
    MENS_SINGLES = "MS"
    WOMENS_SINGLES = "WS"
    MENS_DOUBLES = "MD"
    WOMENS_DOUBLES = "WD"
    MIXED_DOUBLES = "XD"


class Grade(StrEnum):
    S = "S"
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    BEGINNER = "BEGINNER"  # 초심


class CandidateStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class Tournament(Base):
    """A nationwide tournament. Null always means "not confirmed", never "none"."""

    __tablename__ = "tournaments"
    __table_args__ = (
        CheckConstraint("start_date <= end_date", name="dates_ordered"),
        CheckConstraint(
            "registration_open_on <= registration_close_on", name="registration_dates_ordered"
        ),
        CheckConstraint(one_of("tournament_type", TournamentType), name="tournament_type_valid"),
        CheckConstraint(one_of("status_override", TournamentStatus), name="status_valid"),
        CheckConstraint(
            one_of("registration_status_override", RegistrationStatus),
            name="registration_status_valid",
        ),
        CheckConstraint("rules_url ~ '^https?://'", name="rules_url_http"),
        CheckConstraint("canonical_url ~ '^https?://'", name="canonical_url_http"),
        CheckConstraint(
            "NOT is_synthetic OR starts_with(title, '[데모] ')", name="synthetic_is_labelled"
        ),
        CheckConstraint("merged_into_id <> id", name="not_merged_into_itself"),
        Index("ix_tournaments_merged_into_id", "merged_into_id"),
        Index("ix_tournaments_start_date_id", "start_date", "id"),
        Index("ix_tournaments_region_id_start_date", "region_id", "start_date"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200))
    is_synthetic: Mapped[bool]
    tournament_type: Mapped[str | None] = mapped_column(String(20))
    region_id: Mapped[UUID | None] = mapped_column(ForeignKey("regions.id"))
    organizer: Mapped[str | None] = mapped_column(String(200))
    venue: Mapped[str | None] = mapped_column(String(200))
    start_date: Mapped[date]
    end_date: Mapped[date]
    timezone: Mapped[str] = mapped_column(String(40), server_default="Asia/Seoul")
    registration_open_on: Mapped[date | None]
    registration_close_on: Mapped[date | None]
    # Statuses follow from the dates (see queries.py). An override records what the organizer
    # announced when that differs, such as a cancellation or an early close.
    status_override: Mapped[str | None] = mapped_column(String(20))
    registration_status_override: Mapped[str | None] = mapped_column(String(20))
    rules_url: Mapped[str | None] = mapped_column(Text)
    canonical_url: Mapped[str | None] = mapped_column(Text)
    capabilities: Mapped[list[str]] = mapped_column(ARRAY(String(40)), server_default=text("'{}'"))
    # Set when a reviewer decided this is the same event as another row. Both rows stay, each fed by
    # its own source, so clearing this column undoes the merge. The target is never merged itself.
    merged_into_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("tournaments.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    region: Mapped[Region | None] = relationship()
    divisions: Mapped[list["Division"]] = relationship(
        order_by="Division.sort_order", cascade="all, delete-orphan", passive_deletes=True
    )
    source_links: Mapped[list["TournamentSource"]] = relationship(
        order_by="TournamentSource.priority", passive_deletes=True
    )
    merged: Mapped[list["Tournament"]] = relationship(order_by="Tournament.id", viewonly=True)


class Division(Base):
    """One event players enter. Labels keep the organizer's wording; codes are for filtering."""

    __tablename__ = "divisions"
    __table_args__ = (
        CheckConstraint(one_of("discipline", Discipline), name="discipline_valid"),
        CheckConstraint(one_of("grade", Grade), name="grade_valid"),
        Index("ix_divisions_tournament_id", "tournament_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tournament_id: Mapped[UUID] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"))
    discipline: Mapped[str | None] = mapped_column(String(20))
    discipline_label: Mapped[str] = mapped_column(String(60))
    age_group: Mapped[str | None] = mapped_column(String(60))
    grade: Mapped[str | None] = mapped_column(String(20))
    grade_label: Mapped[str | None] = mapped_column(String(60))
    eligibility_text: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int]


class TournamentSource(Base):
    """Links a tournament to a provider record. One record belongs to at most one tournament."""

    __tablename__ = "tournament_sources"
    __table_args__ = (Index("ix_tournament_sources_tournament_id", "tournament_id"),)

    source_record_id: Mapped[UUID] = mapped_column(
        ForeignKey("source_records.id", ondelete="CASCADE"), primary_key=True
    )
    tournament_id: Mapped[UUID] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"))
    priority: Mapped[int] = mapped_column(server_default="0")

    record: Mapped[SourceRecord] = relationship()


class MergeCandidate(Base):
    """Two tournaments that may be the same event. Only a person decides, and only once per pair."""

    __tablename__ = "merge_candidates"
    __table_args__ = (
        UniqueConstraint("first_id", "second_id"),
        CheckConstraint("first_id < second_id", name="pair_ordered"),
        CheckConstraint(one_of("status", CandidateStatus), name="status_valid"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    first_id: Mapped[UUID] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"))
    second_id: Mapped[UUID] = mapped_column(ForeignKey("tournaments.id", ondelete="CASCADE"))
    title_similarity: Mapped[int]  # percent
    same_venue: Mapped[bool]
    status: Mapped[str] = mapped_column(String(20), server_default=CandidateStatus.PENDING)
    # The row this decision hid. Null when the pair already belonged together.
    merged_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("tournaments.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    first: Mapped[Tournament] = relationship(foreign_keys=[first_id])
    second: Mapped[Tournament] = relationship(foreign_keys=[second_id])
