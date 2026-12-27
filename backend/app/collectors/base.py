"""The contract between a source and the import pipeline."""

import hashlib
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any, Protocol, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.modules.tournaments.models import Discipline, Grade, TournamentStatus, TournamentType

RawItem = Mapping[str, Any]


class TransientFetchError(Exception):
    """The source may answer if asked again, for example after a timeout or a 503."""


class NormalizedDivision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    discipline: Discipline | None
    discipline_label: str = Field(min_length=1, max_length=60)
    age_group: str | None = Field(default=None, max_length=60)
    grade: Grade | None
    grade_label: str | None = Field(default=None, max_length=60)


class NormalizedTournament(BaseModel):
    """What every source is turned into. None means the source did not say."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    external_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    tournament_type: TournamentType | None = None
    region_code: str | None = None
    organizer: str | None = Field(default=None, max_length=200)
    venue: str | None = Field(default=None, max_length=200)
    start_date: date
    end_date: date
    registration_open_on: date | None = None
    registration_close_on: date | None = None
    status_override: TournamentStatus | None = None
    origin_url: HttpUrl | None = None
    source_updated_at: AwareDatetime | None = None
    divisions: list[NormalizedDivision] = []

    @model_validator(mode="after")
    def check_date_order(self) -> Self:
        if self.start_date > self.end_date:
            raise ValueError("a tournament cannot end before it starts")
        opens, closes = self.registration_open_on, self.registration_close_on
        if opens and closes and opens > closes:
            raise ValueError("registration cannot close before it opens")
        return self

    def content_hash(self) -> str:
        # The source's own timestamp can move without any change that matters here.
        content = self.model_dump_json(exclude={"source_updated_at"})
        return hashlib.sha256(content.encode()).hexdigest()


class TournamentAdapter(Protocol):
    source_code: str
    # Synthetic adapters read local fixtures. Every other one needs an enabled, approved source.
    is_synthetic: bool

    async def fetch(self) -> Iterable[RawItem]:
        """Raises TransientFetchError when trying again makes sense."""
        ...

    def normalize(self, raw: RawItem) -> NormalizedTournament:
        """Raises ValueError, KeyError or TypeError for an item that cannot be used."""
        ...
