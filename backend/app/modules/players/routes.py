from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import DataMode, Environment, Settings, get_settings
from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse
from app.modules.players import queries
from app.modules.players.models import AthleteCategory
from app.modules.players.schemas import (
    AgeCount,
    DistrictCounts,
    DistrictStatistics,
    PersonCounts,
    RegionCounts,
    RegistrationStatistics,
    Snapshot,
    StatisticsSource,
    YearCounts,
)

router = APIRouter(
    prefix="/players/statistics",
    tags=["players"],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)

# Which source answers, by data mode: invented numbers are never mixed with real ones.
REGISTRATIONS = {DataMode.DEMO: "demo-registrations", DataMode.LIVE: "ksoc-registrations"}
DISTRICTS = {DataMode.DEMO: "demo-districts", DataMode.LIVE: "bkplay-statistics"}
# The badminton total rises about twelvefold here and the file does not say why, so it is probably
# counted differently. See docs/DATA_SOURCE_POC.md.
COMPARABLE_FROM = 2023

SettingsDep = Annotated[Settings, Depends(get_settings)]


def _not_found(message: str) -> AppError:
    return AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", message)


async def _release(
    session: SessionDep, settings: Settings, codes: dict[DataMode, str]
) -> queries.Release:
    found = await queries.latest_release(
        session,
        codes[settings.data_mode],
        synthetic=settings.data_mode is DataMode.DEMO,
        # The same limit as for collecting: the owner's own machine only.
        personal_allowed=settings.environment in (Environment.LOCAL, Environment.TEST),
    )
    if found is None:
        raise _not_found("아직 수집한 등록 통계가 없습니다.")
    return found


def _source(found: queries.Release) -> StatisticsSource:
    return StatisticsSource(
        name=found.source.name,
        url=found.source.base_url,
        released_on=found.release.modified_on,
        checked_at=found.source.last_success_at,
        stale=found.is_stale(),
    )


@router.get(
    "",
    summary="연도별, 시도별 경기인 등록 수",
    description="year를 비우면 가장 최근 연도의 시도별 값을 준다. 이름 없는 집계만 제공한다.",
)
async def registration_statistics(
    session: SessionDep,
    settings: SettingsDep,
    category: AthleteCategory = AthleteCategory.PLAYER,
    year: Annotated[int | None, Query(ge=1900, le=2100)] = None,
) -> RegistrationStatistics:
    found = await _release(session, settings, REGISTRATIONS)
    years = [
        YearCounts.model_validate(row, from_attributes=True)
        for row in await queries.annual_totals(session, found, category)
    ]
    known = [row.year for row in years]
    if not known or (year is not None and year not in known):
        raise _not_found("해당 연도의 등록 통계가 없습니다.")
    shown = year if year is not None else known[-1]
    return RegistrationStatistics(
        source=_source(found),
        category=category,
        year=shown,
        comparable_from=COMPARABLE_FROM if known[0] < COMPARABLE_FROM <= known[-1] else None,
        years=years,
        regions=[
            RegionCounts.model_validate(row, from_attributes=True)
            for row in await queries.annual_regions(session, found, category, shown)
        ],
    )


@router.get(
    "/districts",
    summary="시도와 시군구별 선수 수와 클럽 수",
    description="province에는 응답의 provinces에 있는 표기를 넣는다. "
    "합계, 연령대, 변화는 고른 시도의 값이 된다.",
)
async def district_statistics(
    session: SessionDep,
    settings: SettingsDep,
    province: Annotated[str | None, Query(min_length=1, max_length=20)] = None,
) -> DistrictStatistics:
    found = await _release(session, settings, DISTRICTS)
    provinces = [
        DistrictCounts.model_validate(row, from_attributes=True)
        for row in await queries.provinces(session, found)
    ]
    counted = [row for row in provinces if province in (None, row.label)]
    if not counted:
        raise _not_found("해당 지역의 등록 통계가 없습니다.")
    clubs = [row.club_count for row in counted if row.club_count is not None]
    districts = await queries.districts(session, found, province) if province else []
    return DistrictStatistics(
        source=_source(found),
        province=province,
        total=PersonCounts(
            male_count=sum(row.male_count for row in counted),
            female_count=sum(row.female_count for row in counted),
            person_count=sum(row.person_count for row in counted),
        ),
        club_count=sum(clubs) if clubs else None,
        ages=[
            AgeCount.model_validate(row, from_attributes=True)
            for row in await queries.ages(session, found, province)
        ],
        provinces=provinces,
        districts=[DistrictCounts.model_validate(row, from_attributes=True) for row in districts],
        history=[
            Snapshot.model_validate(row, from_attributes=True)
            for row in await queries.history(session, found, province)
        ],
    )
