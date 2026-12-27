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
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, one_of


class PolicyStatus(StrEnum):
    NOT_CHECKED = "NOT_CHECKED"
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class AccessMode(StrEnum):
    UNKNOWN = "UNKNOWN"
    API = "API"
    FEED = "FEED"
    FILE = "FILE"
    HTML = "HTML"
    MANUAL = "MANUAL"


class UsageScope(StrEnum):
    OPEN = "OPEN"
    # The provider's terms bar commercial use or passing the data on: the owner's own copy only.
    PERSONAL = "PERSONAL"


class EntityType(StrEnum):
    TOURNAMENT = "TOURNAMENT"


class RunStatus(StrEnum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class Source(Base):
    """An external data provider. The database refuses to enable one that is not approved."""

    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint("NOT enabled OR policy_status = 'APPROVED'", name="enabled_needs_approval"),
        CheckConstraint(one_of("policy_status", PolicyStatus), name="policy_status_valid"),
        CheckConstraint(one_of("access_mode", AccessMode), name="access_mode_valid"),
        CheckConstraint(one_of("usage_scope", UsageScope), name="usage_scope_valid"),
        CheckConstraint(
            "poll_interval_seconds IS NULL OR poll_interval_seconds > 0",
            name="poll_interval_positive",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    base_url: Mapped[str] = mapped_column(Text)
    access_mode: Mapped[str] = mapped_column(String(20), server_default=AccessMode.UNKNOWN)
    enabled: Mapped[bool] = mapped_column(server_default=false())
    policy_status: Mapped[str] = mapped_column(String(20), server_default=PolicyStatus.NOT_CHECKED)
    # Approved capabilities and hosts only. Candidates are described in docs/05-SOURCES.md.
    capabilities: Mapped[list[str]] = mapped_column(ARRAY(String(40)), server_default=text("'{}'"))
    allowlisted_hosts: Mapped[list[str]] = mapped_column(
        ARRAY(String(255)), server_default=text("'{}'")
    )
    usage_scope: Mapped[str] = mapped_column(String(20), server_default=UsageScope.OPEN)
    # What the approval rests on: the licence or agreement, and the day someone read it.
    policy_url: Mapped[str | None] = mapped_column(Text)
    policy_checked_on: Mapped[date | None]
    poll_interval_seconds: Mapped[int | None]
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SourceRecord(Base):
    """One item at one provider. The unique key makes repeated imports of the same item safe."""

    __tablename__ = "source_records"
    __table_args__ = (
        UniqueConstraint("source_id", "entity_type", "external_id"),
        CheckConstraint(one_of("entity_type", EntityType), name="entity_type_valid"),
        CheckConstraint("origin_url ~ '^https?://'", name="origin_url_http"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    entity_type: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(200))
    origin_url: Mapped[str | None] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # SHA-256 of the normalized item, so an unchanged item is recognized without storing it.
    content_hash: Mapped[str | None] = mapped_column(String(64))

    source: Mapped[Source] = relationship()


class CollectionRun(Base):
    """The log of one import from one source."""

    __tablename__ = "collection_runs"
    __table_args__ = (
        CheckConstraint(one_of("status", RunStatus), name="status_valid"),
        Index("ix_collection_runs_source_id_started_at", "source_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created: Mapped[int] = mapped_column(server_default="0")
    updated: Mapped[int] = mapped_column(server_default="0")
    unchanged: Mapped[int] = mapped_column(server_default="0")
    failed: Mapped[int] = mapped_column(server_default="0")
    retries: Mapped[int] = mapped_column(server_default="0")
    # The exception type only. Messages can contain provider data.
    error_class: Mapped[str | None] = mapped_column(String(100))

    source: Mapped[Source] = relationship()


class DatasetRelease(Base):
    """One version of a published file. The hash tells a new date from new content."""

    __tablename__ = "dataset_releases"
    __table_args__ = (UniqueConstraint("source_id", "file_sha256"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    modified_on: Mapped[date]
    file_sha256: Mapped[str] = mapped_column(String(64))
    row_count: Mapped[int]
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
