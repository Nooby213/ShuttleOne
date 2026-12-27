from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Integer, Row, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.players.models import AthleteCategory, AthleteStatistic, DistrictStatistic
from app.modules.sources.models import DatasetRelease, PolicyStatus, Source, UsageScope

STALE_AFTER_INTERVALS = 3
HISTORY_LIMIT = 30

_ANNUAL_SUMS = (
    func.sum(AthleteStatistic.male_count).label("male_count"),
    func.sum(AthleteStatistic.female_count).label("female_count"),
    func.sum(AthleteStatistic.person_count).label("person_count"),
)
_DISTRICT_SUMS = (
    func.sum(DistrictStatistic.male_count).label("male_count"),
    func.sum(DistrictStatistic.female_count).label("female_count"),
    func.sum(DistrictStatistic.player_count).label("person_count"),
    # Null when no district lists a club, which is not the same as zero clubs.
    func.sum(DistrictStatistic.club_count).label("club_count"),
)


@dataclass(frozen=True)
class Release:
    source: Source
    release: DatasetRelease

    def is_stale(self, now: datetime | None = None) -> bool:
        interval, checked_at = self.source.poll_interval_seconds, self.source.last_success_at
        if interval is None or checked_at is None:
            return False
        limit = timedelta(seconds=interval * STALE_AFTER_INTERVALS)
        return (now or datetime.now(UTC)) - checked_at > limit


async def latest_release(
    session: AsyncSession, source_code: str, *, synthetic: bool, personal_allowed: bool
) -> Release | None:
    """The newest release that may be shown. A withdrawn approval hides what was collected."""
    statement = (
        select(Source, DatasetRelease)
        .join(DatasetRelease, DatasetRelease.source_id == Source.id)
        .where(Source.code == source_code)
        .order_by(DatasetRelease.modified_on.desc(), DatasetRelease.fetched_at.desc())
        .limit(1)
    )
    if not synthetic:
        statement = statement.where(Source.policy_status == PolicyStatus.APPROVED)
    if not personal_allowed:
        statement = statement.where(Source.usage_scope != UsageScope.PERSONAL)
    row = (await session.execute(statement)).one_or_none()
    return Release(*row) if row else None


async def annual_totals(
    session: AsyncSession, release: Release, category: AthleteCategory
) -> list[Row[Any]]:
    # Rows that the newest file no longer contains still point at an older release.
    statement = (
        select(AthleteStatistic.year, *_ANNUAL_SUMS)
        .where(
            AthleteStatistic.release_id == release.release.id,
            AthleteStatistic.category == category,
        )
        .group_by(AthleteStatistic.year)
        .order_by(AthleteStatistic.year)
    )
    return list(await session.execute(statement))


async def annual_regions(
    session: AsyncSession, release: Release, category: AthleteCategory, year: int
) -> list[AthleteStatistic]:
    statement = (
        select(AthleteStatistic)
        .where(
            AthleteStatistic.release_id == release.release.id,
            AthleteStatistic.category == category,
            AthleteStatistic.year == year,
        )
        .order_by(AthleteStatistic.person_count.desc(), AthleteStatistic.region_label)
    )
    return list(await session.scalars(statement))


async def provinces(session: AsyncSession, release: Release) -> list[Row[Any]]:
    return await _grouped(session, release, DistrictStatistic.province_label)


async def districts(session: AsyncSession, release: Release, province: str) -> list[Row[Any]]:
    return await _grouped(session, release, DistrictStatistic.district_label, province)


async def _grouped(
    session: AsyncSession, release: Release, label: Any, province: str | None = None
) -> list[Row[Any]]:
    statement = (
        select(label.label("label"), *_DISTRICT_SUMS)
        .where(DistrictStatistic.release_id == release.release.id, _within(province))
        .group_by(label)
        .order_by(func.sum(DistrictStatistic.player_count).desc(), label)
    )
    return list(await session.execute(statement))


async def ages(session: AsyncSession, release: Release, province: str | None) -> list[Row[Any]]:
    entry = func.jsonb_each_text(DistrictStatistic.age_counts).table_valued("key", "value")
    age = entry.c.key.cast(Integer)
    statement = (
        select(age.label("age"), func.sum(entry.c.value.cast(Integer)).label("person_count"))
        .select_from(DistrictStatistic)
        .join(entry, onclause=DistrictStatistic.release_id == release.release.id)
        .where(_within(province))
        .group_by(age)
        .order_by(age)
    )
    return list(await session.execute(statement))


async def history(session: AsyncSession, release: Release, province: str | None) -> list[Row[Any]]:
    day = DatasetRelease.modified_on
    statement = (
        select(day.label("observed_on"), *_DISTRICT_SUMS[2:])
        .join(DistrictStatistic, DistrictStatistic.release_id == DatasetRelease.id)
        .where(DatasetRelease.source_id == release.source.id, _within(province))
        .group_by(day)
        .order_by(day.desc())
        .limit(HISTORY_LIMIT)
    )
    return list(await session.execute(statement))


def _within(province: str | None) -> ColumnElement[bool]:
    return true() if province is None else DistrictStatistic.province_label == province
