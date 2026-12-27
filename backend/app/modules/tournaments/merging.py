"""Decisions about possible duplicates. The caller commits."""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.tournaments.models import CandidateStatus, MergeCandidate, Tournament


def _conflict(message: str) -> AppError:
    return AppError(HTTPStatus.CONFLICT, "CONFLICT", message)


async def _lock_candidate(
    session: AsyncSession, candidate_id: UUID, *, pending: bool
) -> MergeCandidate:
    candidate = await session.get(
        MergeCandidate, candidate_id, with_for_update=True, populate_existing=True
    )
    if candidate is None:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "중복 후보를 찾을 수 없습니다.")
    if (candidate.status == CandidateStatus.PENDING) is not pending:
        raise _conflict("이미 처리된 후보입니다. 새로고침해 주세요.")
    return candidate


async def approve(session: AsyncSession, candidate_id: UUID, keep_id: UUID) -> None:
    """Hides one tournament behind the other. `keep_id` is one of the two shown to the reviewer, or
    the one it was merged into before.
    """
    candidate = await _lock_candidate(session, candidate_id, pending=True)
    # Lock both rows, and the ones they were merged into, in ID order to avoid a deadlock.
    pair = (candidate.first_id, candidate.second_id)
    targets = select(Tournament.merged_into_id).where(Tournament.id.in_(pair))
    rows = await session.scalars(
        select(Tournament)
        .where(Tournament.id.in_(pair) | Tournament.id.in_(targets))
        .order_by(Tournament.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    by_id = {row.id: row for row in rows}
    shown = {by_id[item].merged_into_id or item for item in pair}
    if len(shown) == 2:  # otherwise an earlier merge already joined them
        if keep_id in by_id:
            keep_id = by_id[keep_id].merged_into_id or keep_id
        if keep_id not in shown:
            raise _conflict("남길 대회가 바뀌었습니다. 새로고침해 주세요.")
        (hidden_id,) = shown - {keep_id}
        if await session.scalar(select(exists().where(Tournament.merged_into_id == hidden_id))):
            raise _conflict("다른 대회가 합쳐져 있는 쪽을 남겨 주세요.")
        by_id[hidden_id].merged_into_id = keep_id
        candidate.merged_id = hidden_id
    candidate.status = CandidateStatus.APPROVED
    candidate.decided_at = datetime.now(UTC)


async def reject(session: AsyncSession, candidate_id: UUID) -> None:
    candidate = await _lock_candidate(session, candidate_id, pending=True)
    candidate.status = CandidateStatus.REJECTED
    candidate.decided_at = datetime.now(UTC)


async def reopen(session: AsyncSession, candidate_id: UUID) -> None:
    """Undoes a decision. A merged tournament is shown on its own again."""
    candidate = await _lock_candidate(session, candidate_id, pending=False)
    if candidate.merged_id:
        hidden = await session.get_one(Tournament, candidate.merged_id, with_for_update=True)
        hidden.merged_into_id = None
        candidate.merged_id = None
    candidate.status = CandidateStatus.PENDING
    candidate.decided_at = None
