"""Ordered change events, written in the same transaction as the change itself.

Each topic numbers its own events. Writers of one topic take turns on its stream row, so events
become visible in the order of their numbers and a reader that remembers the last number it saw
never misses one.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, String, delete, func, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

RETENTION = timedelta(days=1)


class Stream(Base):
    __tablename__ = "streams"

    topic: Mapped[str] = mapped_column(String(80), primary_key=True)
    last_seq: Mapped[int] = mapped_column(server_default="0")
    # Events up to this number are gone, so a reader that is further behind has to start over.
    pruned_through: Mapped[int] = mapped_column(server_default="0")


class OutboxEvent(Base):
    __tablename__ = "outbox"
    __table_args__ = (Index("ix_outbox_created_at", "created_at"),)

    topic: Mapped[str] = mapped_column(String(80), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    event_id: Mapped[UUID] = mapped_column(unique=True, default=uuid4)
    event_type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


@dataclass(frozen=True)
class Replay:
    """`events` is None when the cursor cannot be continued and the reader needs a new snapshot."""

    events: list[OutboxEvent] | None
    last_seq: int


async def lock_topic(session: AsyncSession, topic: str) -> None:
    """Makes the writers of a topic wait for each other until the transaction ends."""
    await session.execute(insert(Stream).values(topic=topic).on_conflict_do_nothing())
    await session.execute(select(Stream.last_seq).where(Stream.topic == topic).with_for_update())


async def publish(
    session: AsyncSession, topic: str, event_type: str, payload: dict[str, Any]
) -> int:
    statement = insert(Stream).values(topic=topic, last_seq=1)
    seq = await session.scalar(
        statement.on_conflict_do_update(
            index_elements=[Stream.topic], set_={"last_seq": Stream.last_seq + 1}
        ).returning(Stream.last_seq)
    )
    assert seq is not None  # noqa: S101 - an upsert always returns its row
    session.add(OutboxEvent(topic=topic, seq=seq, event_type=event_type, payload=payload))
    await session.flush()
    return seq


async def watermark(session: AsyncSession, topic: str) -> int:
    """The number of the newest event.

    Read it before the data of a snapshot: events after it may then already be in the data, which a
    reader recognizes by the version, but no event can be missing.
    """
    last_seq: int | None = await session.scalar(
        select(Stream.last_seq).where(Stream.topic == topic)
    )
    return last_seq or 0


async def read_after(session: AsyncSession, topic: str, cursor: int, limit: int = 200) -> Replay:
    """Up to `limit` events after the cursor, oldest first."""
    events = list(
        await session.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.topic == topic, OutboxEvent.seq > cursor)
            .order_by(OutboxEvent.seq)
            .limit(limit)
        )
    )
    # Read after the events, so a cleanup in between is noticed.
    stream = (
        await session.execute(
            select(Stream.last_seq, Stream.pruned_through).where(Stream.topic == topic)
        )
    ).one_or_none()
    last_seq, pruned_through = stream if stream else (0, 0)
    if cursor < pruned_through or cursor > last_seq:
        return Replay(None, last_seq)
    return Replay(events, last_seq)


async def restart_topics(session: AsyncSession, prefix: str) -> None:
    """Drops all events of the topics and makes every reader load a new snapshot."""
    await session.execute(delete(OutboxEvent).where(OutboxEvent.topic.startswith(prefix)))
    await session.execute(
        update(Stream)
        .where(Stream.topic.startswith(prefix))
        .values(last_seq=Stream.last_seq + 1, pruned_through=Stream.last_seq + 1)
    )


async def prune(session: AsyncSession, before: datetime) -> int:
    """Deletes old events. Returns how many."""
    newest = (
        select(OutboxEvent.topic, func.max(OutboxEvent.seq).label("seq"))
        .where(OutboxEvent.created_at < before)
        .group_by(OutboxEvent.topic)
        .subquery()
    )
    await session.execute(
        update(Stream)
        .where(Stream.topic == newest.c.topic, Stream.pruned_through < newest.c.seq)
        .values(pruned_through=newest.c.seq)
    )
    # Delete by number, not by time, so exactly the announced range disappears.
    removed = await session.scalars(
        delete(OutboxEvent)
        .where(Stream.topic == OutboxEvent.topic, OutboxEvent.seq <= Stream.pruned_through)
        .returning(OutboxEvent.seq)
    )
    return len(removed.all())
