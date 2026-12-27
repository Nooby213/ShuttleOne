from datetime import date
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

TournamentStatus = Literal["UPCOMING", "ONGOING", "FINISHED", "CANCELLED", "UNKNOWN"]
RegistrationStatus = Literal["NOT_OPEN", "OPEN", "CLOSED", "UNKNOWN"]


class DemoTournament(BaseModel):
    """Synthetic subset of the tournament contract in docs/03-DATA-API.md."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^demo-")
    title: str = Field(pattern=r"^\[데모\] ")
    region_code: str
    start_date: date
    end_date: date
    timezone: Literal["Asia/Seoul"] = "Asia/Seoul"
    registration_open_on: date
    registration_close_on: date
    status: TournamentStatus
    registration_status: RegistrationStatus
    data_mode: Literal["DEMO"] = "DEMO"
    capabilities: list[str]
    observed_at: AwareDatetime

    @model_validator(mode="after")
    def check_date_order(self) -> Self:
        if not (
            self.registration_open_on
            <= self.registration_close_on
            < self.start_date
            <= self.end_date
        ):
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
