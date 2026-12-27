"""Finds tournaments from different sources that look like the same event. It never merges them."""

import re
from difflib import SequenceMatcher
from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sources.models import SourceRecord
from app.modules.tournaments.models import MergeCandidate, Tournament, TournamentSource
from app.seed import PROVINCES

# Words that nearly every title has. Numbers other than years and editions stay, because
# "1차" and "2차" are different events.
_REGIONS = sorted({name for _, long, short in PROVINCES for name in (long, short)}, key=len)[::-1]
_COMMON = re.compile(
    r"\[데모\]|20\d\d년?|제?\s*\d+\s*회|배드민턴|대회|가상|전국|" + "|".join(_REGIONS)
)
_NOT_WORD = re.compile(r"[\W_]+")
SIMILAR_TITLE = 75
SIMILAR_TITLE_AT_SAME_VENUE = 50


def title_key(title: str) -> str:
    return _NOT_WORD.sub("", _COMMON.sub(" ", title)).lower()


def title_similarity(first: str, second: str) -> int:
    a, b = sorted((title_key(first), title_key(second)))  # the ratio depends on the order
    if not a or not b:
        return 0
    return round(SequenceMatcher(None, a, b, autojunk=False).ratio() * 100)


def same_venue(first: str | None, second: str | None) -> bool:
    if not first or not second:
        return False
    return _NOT_WORD.sub("", first).lower() == _NOT_WORD.sub("", second).lower()


async def propose_duplicates(session: AsyncSession, tournament: Tournament, source_id: UUID) -> int:
    """Adds candidates for one new or changed tournament. A pair that was decided stays decided."""
    from_same_source = (
        exists()
        .where(TournamentSource.tournament_id == Tournament.id)
        .where(TournamentSource.source_record_id == SourceRecord.id)
        .where(SourceRecord.source_id == source_id)
    )
    nearby = select(Tournament).where(
        Tournament.id != tournament.id,
        Tournament.is_synthetic.is_(tournament.is_synthetic),
        Tournament.start_date <= tournament.end_date,
        Tournament.end_date >= tournament.start_date,
        ~from_same_source,
    )
    if tournament.region_id:
        nearby = nearby.where(
            or_(Tournament.region_id.is_(None), Tournament.region_id == tournament.region_id)
        )
    proposed = 0
    for other in await session.scalars(nearby):
        similarity = title_similarity(tournament.title, other.title)
        venue = same_venue(tournament.venue, other.venue)
        if similarity < (SIMILAR_TITLE_AT_SAME_VENUE if venue else SIMILAR_TITLE):
            continue
        first_id, second_id = sorted((tournament.id, other.id))
        added = await session.scalar(
            insert(MergeCandidate)
            .values(
                first_id=first_id,
                second_id=second_id,
                title_similarity=similarity,
                same_venue=venue,
            )
            .on_conflict_do_nothing(index_elements=["first_id", "second_id"])
            .returning(MergeCandidate.id)
        )
        proposed += added is not None
    return proposed
