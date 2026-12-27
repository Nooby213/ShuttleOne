from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.regions.schemas import RegionRead
from app.modules.tournaments.models import (
    Discipline,
    Grade,
    RegistrationStatus,
    TournamentStatus,
    TournamentType,
)

Sort = Literal["start_date", "registration_close"]


class TournamentFilter(BaseModel):
    """Query parameters of the list. Values of one parameter are alternatives (OR)."""

    model_config = {"extra": "forbid"}

    q: str | None = Field(default=None, max_length=50, description="대회명, 장소, 주최 검색")
    region: list[str] = Field(default=[], max_length=20, description="지역 코드")
    from_: date | None = Field(default=None, alias="from", description="이 날짜 이후에 열리는 대회")
    to: date | None = Field(default=None, description="이 날짜 이전에 열리는 대회")
    status: list[TournamentStatus] = Field(default=[], max_length=10)
    registration_status: list[RegistrationStatus] = Field(default=[], max_length=10)
    tournament_type: list[TournamentType] = Field(default=[], max_length=10)
    discipline: list[Discipline] = Field(
        default=[], max_length=10, description="급수와 함께 쓰면 한 종목이 둘 다 만족해야 함"
    )
    grade: list[Grade] = Field(default=[], max_length=10)
    sort: Sort = "start_date"
    cursor: str | None = Field(default=None, max_length=200)
    limit: Annotated[int, Field(ge=1, le=100)] = 20


class TournamentSummary(BaseModel):
    id: UUID
    title: str
    data_mode: Literal["DEMO", "LIVE"]
    tournament_type: TournamentType | None
    region: RegionRead | None
    venue: str | None
    start_date: date
    end_date: date
    timezone: str
    registration_open_on: date | None
    registration_close_on: date | None
    status: TournamentStatus
    registration_status: RegistrationStatus
    disciplines: list[Discipline]
    grades: list[Grade]


class TournamentPage(BaseModel):
    items: list[TournamentSummary]
    total: int
    next_cursor: str | None


class DivisionRead(BaseModel):
    id: UUID
    discipline: Discipline | None
    discipline_label: str
    age_group: str | None
    grade: Grade | None
    grade_label: str | None
    eligibility_text: str | None


class TournamentSourceRead(BaseModel):
    name: str
    origin_url: str | None
    observed_at: datetime
    source_updated_at: datetime | None


class SourceConflict(BaseModel):
    """Another source says something else than the value shown."""

    field: Literal[
        "start_date", "end_date", "registration_open_on", "registration_close_on", "status"
    ]
    source: str
    value: str


class TournamentDetail(TournamentSummary):
    organizer: str | None
    rules_url: str | None
    canonical_url: str | None
    capabilities: list[str]
    divisions: list[DivisionRead]
    sources: list[TournamentSourceRead]
    conflicts: list[SourceConflict]
    observed_at: datetime | None = Field(description="출처에서 마지막으로 확인한 시각")
