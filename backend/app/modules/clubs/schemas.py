from datetime import date
from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.modules.clubs.models import Grade, MatchStatus

MAX_PEOPLE = 60
MAX_ROUNDS = 20


def _one_line(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("must not be blank")
    return value


PersonName = Annotated[str, Field(max_length=20), AfterValidator(_one_line)]


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class ClubWrite(Strict):
    name: Annotated[str, Field(max_length=60), AfterValidator(_one_line)]


class PersonWrite(Strict):
    name: PersonName
    grade: Grade | None = Field(default=None, description="동호회 안에서 정한 수준. 공식 급수 아님")


class MembersWrite(Strict):
    items: Annotated[list[PersonWrite], Field(min_length=1, max_length=200)]


class MemberUpdate(Strict):
    """Only the fields that are sent change."""

    name: PersonName = ""
    grade: Grade | None = None
    active: bool = True


class SessionWrite(Strict):
    held_on: date
    venue: str | None = Field(default=None, max_length=100)
    target_points: Annotated[int, Field(ge=5, le=50)] = 25
    point_cap: int | None = Field(
        default=None, le=60, description="듀스를 끝내는 점수. 비어 있으면 듀스가 없다"
    )

    @model_validator(mode="after")
    def cap_is_above_target(self) -> Self:
        if self.point_cap is not None and self.point_cap <= self.target_points:
            raise ValueError("point_cap must be above target_points")
        return self


class AttendanceWrite(Strict):
    """Everyone who is there now. Whoever is left out is absent."""

    member_ids: Annotated[list[UUID], Field(max_length=MAX_PEOPLE)]
    guest_ids: Annotated[list[UUID], Field(max_length=MAX_PEOPLE)] = []


class DrawSettings(BaseModel):
    court_count: Annotated[int, Field(ge=1, le=12)]
    round_count: Annotated[int, Field(ge=1, le=MAX_ROUNDS, description="모임 전체 라운드 수")]
    balanced: bool = Field(description="두 팀의 실력 합을 비슷하게 맞춘다")


class DrawCreate(DrawSettings, Strict):
    from_round: Annotated[int, Field(ge=1, le=MAX_ROUNDS)] = 1
    seed: Annotated[int, Field(ge=0, lt=2**32)] | None = Field(
        default=None, description="같은 조건에 같은 값을 주면 같은 편성이 나온다"
    )
    expected_version: int = Field(description="화면에서 본 모임의 version")

    @model_validator(mode="after")
    def rounds_remain(self) -> Self:
        if self.from_round > self.round_count:
            raise ValueError("round_count must not be below from_round")
        return self


class SwapWrite(Strict):
    round: int
    first_id: UUID
    second_id: UUID
    expected_version: int = Field(description="화면에서 본 편성의 version")


class PublishWrite(Strict):
    expected_version: int = Field(description="화면에서 본 편성의 version")


class ResultWrite(Strict):
    status: MatchStatus
    score_a: int | None = None
    score_b: int | None = None
    reason: str | None = Field(default=None, max_length=200, description="고치는 이유")
    expected_version: int = Field(description="화면에서 본 경기의 version")

    @model_validator(mode="after")
    def score_belongs_to_finished(self) -> Self:
        given = (self.score_a is not None) + (self.score_b is not None)
        if given != (2 if self.status is MatchStatus.FINISHED else 0):
            raise ValueError("a finished match needs both scores and others have none")
        return self


class RecordRead(BaseModel):
    games: int
    wins: int
    losses: int
    points_for: int
    points_against: int


class MemberRead(BaseModel):
    id: UUID
    name: str
    grade: Grade | None
    active: bool
    session_count: int = Field(description="점수가 기록된 경기를 한 모임 수")
    record: RecordRead


class SessionSummary(BaseModel):
    id: UUID
    held_on: date
    venue: str | None
    present_count: int
    match_count: int = Field(description="취소를 뺀 경기 수")
    finished_count: int


class ClubSummary(BaseModel):
    id: UUID
    name: str
    member_count: int
    session_count: int


class ClubList(BaseModel):
    items: list[ClubSummary]


class ClubDetail(BaseModel):
    id: UUID
    name: str
    members: list[MemberRead]
    sessions: list[SessionSummary]


class Created(BaseModel):
    id: UUID


class PersonRead(BaseModel):
    """`participant_id` is null for a member who has not been at this meeting."""

    participant_id: UUID | None
    member_id: UUID | None
    name: str
    grade: Grade | None
    present: bool


class PlayerRead(BaseModel):
    id: UUID
    name: str


class PlannedMatch(BaseModel):
    court: int
    a: list[PlayerRead]
    b: list[PlayerRead]
    level_gap: int | None = Field(
        description="두 팀 수준 합의 차이. 모르는 사람이 있으면 비어 있다"
    )


class PlannedRound(BaseModel):
    round: int
    matches: list[PlannedMatch]
    bench: list[PlayerRead]


class DraftRead(BaseModel):
    id: UUID
    version: int
    outdated: bool = Field(description="편성한 뒤 출석이나 확정된 대진이 바뀌어 확정할 수 없다")
    seed: int
    from_round: int
    settings: DrawSettings
    rounds: list[PlannedRound]
    fewest_games: int = Field(
        description="이미 확정된 라운드까지 더한, 가장 적게 뛰는 사람의 경기 수"
    )
    most_games: int
    repeated_partners: int = Field(description="두 번 이상 같은 편이 되는 짝의 수")


class MatchRead(BaseModel):
    id: UUID
    court: int
    status: MatchStatus
    a: list[PlayerRead]
    b: list[PlayerRead]
    score_a: int | None
    score_b: int | None
    version: int
    corrections: int = Field(description="처음 기록한 뒤 바꾼 횟수")


class RoundRead(BaseModel):
    round: int
    matches: list[MatchRead]
    bench: list[PlayerRead]


class StandingRead(BaseModel):
    rank: int
    player: PlayerRead
    record: RecordRead


class SessionDetail(BaseModel):
    id: UUID
    club_id: UUID
    club_name: str
    held_on: date
    venue: str | None
    target_points: int
    point_cap: int | None
    version: int
    people: list[PersonRead]
    settings: DrawSettings = Field(description="마지막으로 쓴 편성 조건")
    draft: DraftRead | None
    rounds: list[RoundRead]
    standings: list[StandingRead] = Field(
        description="점수가 기록된 경기만. 승, 득실차, 득점 순이고 모두 같으면 공동 순위"
    )
