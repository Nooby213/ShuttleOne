from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.draws.models import MatchStatus, Side, Stage
from app.modules.tournaments.models import Discipline


class Placement(BaseModel):
    placement: int
    name: str


class DrawSummary(BaseModel):
    id: UUID
    discipline: Discipline | None
    discipline_label: str
    label: str
    team_count: int | None
    match_count: int = Field(description="부전승을 뺀 경기 수")
    finished_count: int
    complete: bool
    placements: list[Placement]


class DrawList(BaseModel):
    items: list[DrawSummary]
    observed_at: datetime | None = Field(description="출처에서 마지막으로 확인한 시각")


class MatchSide(BaseModel):
    entry: int | None
    name: str | None = Field(description="클럽 이름. 같은 클럽이 여럿이면 번호를 붙인다")
    placeholder: str | None = Field(description="아직 정해지지 않은 자리에 출처가 적은 말")
    scores: list[int]


class MatchRead(BaseModel):
    position: int
    stage: Stage
    group_label: str | None
    round_label: str
    status: MatchStatus
    winner: Side | None
    a: MatchSide
    b: MatchSide
    scheduled_at: datetime | None
    venue: str | None
    court_label: str | None


class StandingRead(BaseModel):
    entry: int
    name: str
    rank: int | None
    won: int
    lost: int
    points_for: int
    points_against: int
    advanced: bool


class GroupRead(BaseModel):
    label: str
    is_final: bool
    standings: list[StandingRead]
    matches: list[MatchRead]


class RoundRead(BaseModel):
    label: str
    matches: list[MatchRead]


class DrawDetail(DrawSummary):
    tournament_id: UUID
    tournament_title: str
    source_name: str
    origin_url: str | None
    observed_at: datetime
    groups: list[GroupRead]
    rounds: list[RoundRead]


class ClubMatch(BaseModel):
    draw_id: UUID
    draw_label: str
    match: MatchRead


class ClubMatchList(BaseModel):
    items: list[ClubMatch]
    truncated: bool
