from datetime import date
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.modules.tournaments.models import (
    Discipline,
    Grade,
    RegistrationStatus,
    TournamentStatus,
    TournamentType,
)


class DemoDivisionGroup(BaseModel):
    """One discipline and age group. Each grade becomes its own division."""

    model_config = ConfigDict(extra="forbid")

    discipline: Discipline
    age_group: str
    grades: list[Grade] = Field(min_length=1)


class DemoTournament(BaseModel):
    """Synthetic subset of the tournament contract in docs/03-DATA-API.md."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^demo-")
    title: str = Field(pattern=r"^\[데모\] ")
    tournament_type: TournamentType
    region_code: str
    organizer: str = Field(pattern="가상")
    venue: str | None = Field(pattern="가상")
    start_date: date
    end_date: date
    timezone: Literal["Asia/Seoul"] = "Asia/Seoul"
    registration_open_on: date | None
    registration_close_on: date | None
    # Statuses as of the dataset's reference date. The API derives its own from the dates.
    status: TournamentStatus
    registration_status: RegistrationStatus
    divisions: list[DemoDivisionGroup]
    data_mode: Literal["DEMO"] = "DEMO"
    capabilities: list[str]
    observed_at: AwareDatetime

    @model_validator(mode="after")
    def check_date_order(self) -> Self:
        if self.start_date > self.end_date:
            raise ValueError("a tournament cannot end before it starts")
        opens, closes = self.registration_open_on, self.registration_close_on
        if opens and closes and not opens <= closes < self.start_date:
            raise ValueError("registration must close before the tournament starts")
        return self


class DemoDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notice: Literal["SYNTHETIC DATA. NOT REAL TOURNAMENTS."] = (
        "SYNTHETIC DATA. NOT REAL TOURNAMENTS."
    )
    seed: int
    reference_date: date
    tournaments: list[DemoTournament]
