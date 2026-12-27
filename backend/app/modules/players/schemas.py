from datetime import date, datetime

from pydantic import BaseModel, Field

from app.modules.players.models import AthleteCategory


class StatisticsSource(BaseModel):
    """Where the numbers come from and how old they are."""

    name: str
    url: str
    released_on: date = Field(
        description="파일 수정일. 기준일이 없는 출처는 값이 바뀐 것을 수집한 날"
    )
    checked_at: datetime | None = Field(description="마지막으로 수집에 성공한 시각")
    stale: bool = Field(description="수집 주기의 3배가 지나도록 수집에 성공하지 못함")


class PersonCounts(BaseModel):
    male_count: int
    female_count: int
    person_count: int


class YearCounts(PersonCounts):
    year: int


class RegionCounts(PersonCounts):
    region_label: str = Field(description="출처가 쓴 표기")


class RegistrationStatistics(BaseModel):
    source: StatisticsSource
    category: AthleteCategory
    year: int
    comparable_from: int | None = Field(
        description="이 해부터 집계 범위가 달라 보여 이전 값과 이어서 비교할 수 없음"
    )
    years: list[YearCounts]
    regions: list[RegionCounts] = Field(description="year의 시도별 값, 많은 순")


class DistrictCounts(PersonCounts):
    label: str = Field(description="출처가 쓴 표기")
    club_count: int | None = Field(description="출처에 클럽이 없으면 null")


class AgeCount(BaseModel):
    age: int = Field(description="연령대의 시작 나이")
    person_count: int


class Snapshot(BaseModel):
    observed_on: date
    person_count: int
    club_count: int | None


class DistrictStatistics(BaseModel):
    source: StatisticsSource
    province: str | None
    total: PersonCounts
    club_count: int | None
    ages: list[AgeCount]
    provinces: list[DistrictCounts] = Field(description="전국 시도, 많은 순")
    districts: list[DistrictCounts] = Field(description="고른 시도의 시군구, 많은 순")
    history: list[Snapshot] = Field(description="값이 달라진 날의 합계, 최신순")
