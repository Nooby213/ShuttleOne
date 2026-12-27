from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    false,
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


class EntityType(StrEnum):
    TOURNAMENT = "TOURNAMENT"


class Source(Base):
    """An external data provider. The database refuses to enable one that is not approved."""

    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint("NOT enabled OR policy_status = 'APPROVED'", name="enabled_needs_approval"),
        CheckConstraint(one_of("policy_status", PolicyStatus), name="policy_status_valid"),
        CheckConstraint(one_of("access_mode", AccessMode), name="access_mode_valid"),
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

    source: Mapped[Source] = relationship()
