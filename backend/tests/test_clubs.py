"""Club meetings: fair rounds, results that are kept, and clubs that cannot see each other."""

from collections import Counter
from collections.abc import AsyncIterator
from itertools import product
from typing import Any
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import get_session
from app.main import create_app
from app.modules.clubs.models import (
    Club,
    ClubDraw,
    ClubMatch,
    ClubMatchPlayer,
    ClubMember,
    ClubParticipant,
    ClubScoreEvent,
    Grade,
)
from app.modules.clubs.planner import Game, Round, TooFewPlayers, level_gap, make_rounds
from app.modules.clubs.scoring import Record, is_final_score, rank, tally

GRADES = list(Grade)


def people(count: int) -> dict[int, Grade | None]:
    return {n: GRADES[n % len(GRADES)] for n in range(count)}


def games_of(rounds: list[Round[int]]) -> Counter[int]:
    return Counter(player for r in rounds for game in r.games for player in game.players)


def partner_counts(rounds: list[Round[int]]) -> Counter[frozenset[int]]:
    return Counter(frozenset(side) for r in rounds for game in r.games for side in (game.a, game.b))


# --- the planner --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "courts", "balanced"),
    list(product((4, 5, 8, 10, 12, 15, 20), (1, 2, 3), (False, True))),
)
def test_rounds_are_complete_and_games_are_shared_evenly(
    count: int, courts: int, balanced: bool
) -> None:
    rounds = make_rounds(people(count), courts=courts, rounds=9, seed=7, balanced=balanced)
    for round_ in rounds:
        assert len(round_.games) == min(courts, count // 4)
        playing = [player for game in round_.games for player in game.players]
        # Everyone is somewhere exactly once.
        assert sorted([*playing, *round_.bench]) == list(range(count))
    for upto in range(1, len(rounds) + 1):
        played = games_of(rounds[:upto])
        assert max(played.values()) - min(played[n] for n in range(count)) <= 1


def test_twelve_people_on_two_courts_play_twice_in_three_rounds() -> None:
    for seed in range(20):
        rounds = make_rounds(people(12), courts=2, rounds=3, seed=seed, balanced=True)
        assert set(games_of(rounds).values()) == {2}
        assert max(partner_counts(rounds).values()) == 1


def test_the_same_seed_repeats_the_plan_and_another_does_not() -> None:
    def plan(seed: int) -> list[Round[int]]:
        return make_rounds(people(14), courts=3, rounds=5, seed=seed, balanced=True)

    assert plan(1) == plan(1)
    assert plan(1) != plan(2)


def test_balancing_narrows_the_level_gap() -> None:
    grades = people(16)

    def total_gap(balanced: bool) -> int:
        rounds = make_rounds(grades, courts=4, rounds=6, seed=3, balanced=balanced)
        return sum(level_gap(game, grades) or 0 for r in rounds for game in r.games)

    assert total_gap(True) * 3 < total_gap(False)


def test_an_unknown_level_is_not_reported_as_balanced() -> None:
    assert level_gap(Game((1, 2), (3, 4)), {1: Grade.A, 2: Grade.A, 3: Grade.A, 4: None}) is None


def test_fewer_than_four_people_cannot_play() -> None:
    with pytest.raises(TooFewPlayers):
        make_rounds(people(3), courts=1, rounds=1, seed=1, balanced=False)


def test_someone_who_comes_late_does_not_have_to_catch_up() -> None:
    early = {n: None for n in range(8)}
    before = make_rounds(early, courts=1, rounds=6, seed=1, balanced=False)
    everyone = {n: None for n in range(9)}
    after = make_rounds(everyone, courts=1, rounds=9, seed=1, balanced=False, played=before)
    late = games_of(after)[8]
    assert 3 <= late <= 5  # a ninth of 36 places is 4


# --- scores -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "cap", "valid"),
    [
        ((25, 24), None, True),
        ((25, 0), None, True),
        ((26, 24), None, False),
        ((24, 20), None, False),
        ((25, 25), None, False),
        ((25, -1), None, False),
        ((25, 23), 30, True),
        ((25, 24), 30, False),
        ((27, 25), 30, True),
        ((28, 25), 30, False),
        ((30, 28), 30, True),
        ((30, 29), 30, True),
        ((30, 27), 30, False),
        ((31, 29), 30, False),
        ((26, 25), 26, True),
        ((26, 24), 26, True),
        ((26, 23), 26, False),
    ],
)
def test_final_scores_follow_the_rule(score: tuple[int, int], cap: int | None, valid: bool) -> None:
    assert is_final_score(*score, target=25, cap=cap) is valid
    assert is_final_score(*reversed(score), target=25, cap=cap) is valid


def test_ranking_uses_wins_then_difference_then_points_and_shares_ties() -> None:
    records = tally([("ab", "cd", 25, 20), ("ac", "bd", 25, 10)])
    assert records["a"] == Record(games=2, wins=2, points_for=50, points_against=30)
    # Both won once: c lost by less than b did.
    assert [(place, player) for place, player, _ in rank(records)] == [
        (1, "a"),
        (2, "c"),
        (3, "b"),
        (4, "d"),
    ]
    tied = rank(tally([("ab", "cd", 25, 20)]))
    assert [place for place, _, _ in tied] == [1, 1, 3, 3]


# --- the API ------------------------------------------------------------------------------------


class Meeting:
    """A club with one meeting, driven through the API."""

    def __init__(self, session: AsyncSession, client: AsyncClient) -> None:
        self.session, self.client = session, client
        self.club = self.path = ""

    async def start(self, count: int, **rule: Any) -> None:
        created = await self.client.post("/clubs", json={"name": " 셔틀  클럽 "})
        self.club = f"/clubs/{created.json()['id']}"
        items = [{"name": f"회원{n:02}", "grade": GRADES[n % 6]} for n in range(count)]
        assert (await self.client.post(f"{self.club}/members", json={"items": items})).is_success
        body = {"held_on": "2027-01-09", **rule}
        created = await self.client.post(f"{self.club}/sessions", json=body)
        self.path = f"{self.club}/sessions/{created.json()['id']}"
        await self.attend(count)

    async def read(self) -> dict[str, Any]:
        response = await self.client.get(self.path)
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    async def read_club(self) -> dict[str, Any]:
        body: dict[str, Any] = (await self.client.get(self.club)).json()
        return body

    async def attend(self, count: int) -> None:
        """The first `count` members are there, and nobody else."""
        members = [p["member_id"] for p in (await self.read())["people"] if p["member_id"]]
        body = {"member_ids": members[:count]}
        assert (await self.client.put(f"{self.path}/attendance", json=body)).status_code == 204

    async def draft(self, **options: Any) -> Response:
        body = {
            "court_count": 2,
            "round_count": 3,
            "balanced": True,
            "expected_version": (await self.read())["version"],
            **options,
        }
        return await self.client.post(f"{self.path}/draws", json=body)

    async def publish(self) -> Response:
        draft = (await self.read())["draft"]
        return await self.client.post(
            f"{self.path}/draws/{draft['id']}/publish", json={"expected_version": draft["version"]}
        )

    async def score(self, match: dict[str, Any], a: int, b: int, **extra: Any) -> Response:
        body = {
            "status": "FINISHED",
            "score_a": a,
            "score_b": b,
            "expected_version": match["version"],
            **extra,
        }
        return await self.client.post(f"{self.path}/matches/{match['id']}/result", json=body)


@pytest.fixture
async def client(settings: Settings, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app(settings.model_copy(update={"local_admin": True}))
    app.dependency_overrides[get_session] = lambda: session
    async with AsyncClient(
        transport=ASGITransport(app),
        base_url="http://localhost/api/v1",
        headers={"X-ShuttleOne-Admin": "1"},
    ) as client:
        yield client


@pytest.fixture
async def meeting(session: AsyncSession, client: AsyncClient) -> Meeting:
    return Meeting(session, client)


def names(players: list[dict[str, str]]) -> list[str]:
    return [player["name"] for player in players]


async def test_a_meeting_from_attendance_to_standings(meeting: Meeting) -> None:
    await meeting.start(12)
    assert (await meeting.draft()).status_code == 204
    before = await meeting.read()
    assert (before["draft"]["fewest_games"], before["draft"]["most_games"]) == (2, 2)
    assert before["draft"]["repeated_partners"] == 0
    assert before["rounds"] == []

    assert (await meeting.publish()).status_code == 204
    published = await meeting.read()
    assert published["draft"] is None
    assert [r["round"] for r in published["rounds"]] == [1, 2, 3]
    for planned, round_ in zip(before["draft"]["rounds"], published["rounds"], strict=True):
        assert planned["bench"] == round_["bench"]
        assert [(m["a"], m["b"]) for m in planned["matches"]] == [
            (m["a"], m["b"]) for m in round_["matches"]
        ]
    assert published["standings"] == []

    first, second = published["rounds"][0]["matches"]
    assert (await meeting.score(first, 25, 20)).status_code == 204
    assert (await meeting.score(second, 11, 25)).status_code == 204
    standings = (await meeting.read())["standings"]
    assert [row["rank"] for row in standings] == [1, 1, 3, 3, 5, 5, 7, 7]
    assert {row["player"]["name"] for row in standings[:2]} == set(names(second["b"]))

    club = await meeting.read_club()
    assert club["name"] == "셔틀 클럽"
    assert club["sessions"][0]["present_count"] == 12
    assert (club["sessions"][0]["match_count"], club["sessions"][0]["finished_count"]) == (6, 2)
    records = {m["name"]: m for m in club["members"]}
    winner = records[names(second["b"])[0]]
    assert winner["session_count"] == 1
    assert winner["record"] == {
        "games": 1,
        "wins": 1,
        "losses": 0,
        "points_for": 25,
        "points_against": 11,
    }


async def test_replanning_keeps_played_rounds_and_evens_out_the_rest(meeting: Meeting) -> None:
    await meeting.start(12)
    await meeting.draft(round_count=6)
    await meeting.publish()
    before = (await meeting.read())["rounds"]
    for match in before[0]["matches"]:
        await meeting.score(match, 25, 20)

    await meeting.attend(10)  # two went home
    refused = await meeting.draft(round_count=6)
    assert (refused.status_code, "1라운드" in refused.json()["error"]["message"]) == (409, True)
    assert (await meeting.draft(from_round=8, round_count=8)).status_code == 409
    assert (await meeting.draft(from_round=2, round_count=5)).status_code == 204
    draft = (await meeting.read())["draft"]
    assert draft["most_games"] - draft["fewest_games"] <= 1
    await meeting.publish()

    after = (await meeting.read())["rounds"]
    assert after[0]["matches"][0]["score_a"] == 25
    assert [m["id"] for m in after[0]["matches"]] == [m["id"] for m in before[0]["matches"]]
    assert [r["round"] for r in after] == [1, 2, 3, 4, 5]
    gone = {"회원10", "회원11"}
    for round_ in after[1:]:
        everyone = [round_["bench"], *(m[s] for m in round_["matches"] for s in ("a", "b"))]
        assert not gone & {name for players in everyone for name in names(players)}
    # The first plan is still on record.
    count = select(func.count()).select_from(ClubDraw).where(ClubDraw.status == "PUBLISHED")
    assert await meeting.session.scalar(count) == 2


async def test_a_draft_is_edited_by_swapping_and_refused_once_outdated(meeting: Meeting) -> None:
    await meeting.start(9)
    await meeting.draft(seed=5)
    draft = (await meeting.read())["draft"]
    round_ = draft["rounds"][0]
    playing, waiting = round_["matches"][0]["a"][0], round_["bench"][0]
    path = f"{meeting.path}/draws/{draft['id']}"
    body = {
        "round": 1,
        "first_id": playing["id"],
        "second_id": waiting["id"],
        "expected_version": draft["version"],
    }
    assert (await meeting.client.post(f"{path}/swap", json=body)).status_code == 204
    swapped = (await meeting.read())["draft"]
    assert swapped["rounds"][0]["bench"] == [playing]
    assert swapped["rounds"][0]["matches"][0]["a"][0] == waiting
    assert swapped["rounds"][1:] == draft["rounds"][1:]

    # The same page again, a stranger, and one person twice.
    assert (await meeting.client.post(f"{path}/swap", json=body)).status_code == 409
    body["expected_version"] = swapped["version"]
    for other in (str(uuid4()), playing["id"]):
        response = await meeting.client.post(f"{path}/swap", json={**body, "second_id": other})
        assert response.status_code == 404

    stale = {"expected_version": draft["version"]}
    assert (await meeting.client.post(f"{path}/publish", json=stale)).status_code == 409
    await meeting.attend(8)
    assert (await meeting.read())["draft"]["outdated"] is True
    assert (await meeting.publish()).status_code == 409
    assert (await meeting.client.delete(path)).status_code == 204
    assert (await meeting.read())["draft"] is None


async def test_a_seed_repeats_a_draft_and_old_pages_cannot_make_one(meeting: Meeting) -> None:
    await meeting.start(10)
    await meeting.draft(seed=42)
    first = (await meeting.read())["draft"]
    await meeting.draft(seed=42)
    second = (await meeting.read())["draft"]
    assert first["id"] != second["id"]
    assert first["rounds"] == second["rounds"]
    assert (await meeting.draft(expected_version=0)).status_code == 409


async def test_too_few_people_are_explained(meeting: Meeting) -> None:
    await meeting.start(3)
    response = await meeting.draft()
    assert response.status_code == 409
    assert "지금 출석은 3명" in response.json()["error"]["message"]


async def test_results_are_checked_corrected_and_cancelled_with_a_history(
    meeting: Meeting,
) -> None:
    await meeting.start(4, target_points=21, point_cap=30)
    await meeting.draft(court_count=1, round_count=1)
    await meeting.publish()

    async def match() -> dict[str, Any]:
        found: dict[str, Any] = (await meeting.read())["rounds"][0]["matches"][0]
        return found

    original = await match()
    refused = await meeting.score(original, 21, 20)
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "INVALID_SCORE")
    assert (await meeting.score(original, 21, 18)).status_code == 204
    # Sent twice, then another score from a page that is out of date.
    assert (await meeting.score(original, 21, 18)).status_code == 204
    assert (await meeting.score(original, 21, 3)).status_code == 409
    assert (await match())["corrections"] == 0

    corrected = await meeting.score(await match(), 18, 21, reason="거꾸로 적음")
    assert corrected.status_code == 204
    now = await match()
    assert (now["score_a"], now["score_b"], now["corrections"]) == (18, 21, 1)
    winners = (await meeting.read())["standings"][:2]
    assert {row["player"]["name"] for row in winners} == set(names(now["b"]))

    cancel = {"status": "CANCELLED", "expected_version": now["version"]}
    path = f"{meeting.path}/matches/{now['id']}/result"
    assert (await meeting.client.post(path, json={**cancel, "score_a": 1})).status_code == 422
    assert (await meeting.client.post(path, json=cancel)).status_code == 204
    assert (await meeting.read())["standings"] == []
    assert (await meeting.read_club())["sessions"][0]["match_count"] == 0

    history = await meeting.session.execute(
        select(ClubScoreEvent.version, ClubScoreEvent.score_a, ClubScoreEvent.reason).order_by(
            ClubScoreEvent.version
        )
    )
    assert [tuple(row) for row in history] == [
        (2, 21, None),
        (3, 18, "거꾸로 적음"),
        (4, None, None),
    ]


async def test_guests_play_but_are_not_members(meeting: Meeting) -> None:
    await meeting.start(3)
    path = f"{meeting.path}/guests"
    assert (await meeting.client.post(path, json={"name": "손님"})).status_code == 204
    for taken in ("손님", "회원01"):
        assert (await meeting.client.post(path, json={"name": taken})).status_code == 409
    await meeting.draft(court_count=1, round_count=1)
    draft = (await meeting.read())["draft"]
    assert draft["rounds"][0]["matches"][0]["level_gap"] is None
    await meeting.publish()
    await meeting.score((await meeting.read())["rounds"][0]["matches"][0], 25, 20)
    assert len((await meeting.read())["standings"]) == 4
    assert [m["record"]["games"] for m in (await meeting.read_club())["members"]] == [1, 1, 1]


async def test_member_names_stay_distinct_and_can_be_erased(meeting: Meeting) -> None:
    await meeting.start(4)
    path = f"{meeting.club}/members"
    twice = {"items": [{"name": "새 회원"}, {"name": "회원00"}]}
    assert (await meeting.client.post(path, json=twice)).status_code == 409
    members = (await meeting.read_club())["members"]
    assert len(members) == 4
    invalid: list[list[dict[str, str]]] = [[], [{"name": " "}], [{"name": "가", "grade": "E"}]]
    for items in invalid:
        assert (await meeting.client.post(path, json={"items": items})).status_code == 422

    first, second = (f"{path}/{member['id']}" for member in members[:2])
    assert (await meeting.client.patch(second, json={"name": "회원00"})).status_code == 409
    assert (await meeting.client.patch(first, json={"active": False})).status_code == 204
    assert (await meeting.client.patch(second, json={"name": "회원00"})).status_code == 204
    # The name is taken now, so the first one cannot come back under it.
    assert (await meeting.client.patch(first, json={"active": True})).status_code == 409
    grades = {m["id"]: m["grade"] for m in (await meeting.read_club())["members"]}
    assert grades[members[1]["id"]] == members[1]["grade"]

    # Someone who has been at a meeting leaves an empty place, anyone else leaves nothing.
    await meeting.client.post(path, json={"items": [{"name": "잠깐"}]})
    brief = next(m for m in (await meeting.read_club())["members"] if m["name"] == "잠깐")
    for target in (first, f"{path}/{brief['id']}"):
        assert (await meeting.client.delete(target)).status_code == 204
    meeting.session.expire_all()
    left = {m["id"]: m for m in (await meeting.read_club())["members"]}
    assert brief["id"] not in left
    erased = left[members[0]["id"]]
    assert (erased["name"], erased["grade"], erased["active"]) == ("탈퇴 회원", None, False)


async def test_one_club_cannot_reach_into_another(meeting: Meeting) -> None:
    await meeting.start(4)
    await meeting.draft(court_count=1, round_count=1)
    await meeting.publish()
    await meeting.draft(court_count=1, round_count=1)
    body = await meeting.read()
    match, draft = body["rounds"][0]["matches"][0], body["draft"]
    member = body["people"][0]["member_id"]

    other = Meeting(meeting.session, meeting.client)
    await other.start(4)
    client = meeting.client
    foreign = f"{other.club}/sessions/{body['id']}"
    refused = [
        await client.get(foreign),
        await client.put(f"{foreign}/attendance", json={"member_ids": []}),
        await client.put(f"{other.path}/attendance", json={"member_ids": [member]}),
        await client.post(f"{foreign}/guests", json={"name": "손님"}),
        await client.patch(f"{other.club}/members/{member}", json={"name": "바꿈"}),
        await client.delete(f"{other.club}/members/{member}"),
        await client.post(
            f"{other.path}/draws/{draft['id']}/publish", json={"expected_version": 1}
        ),
        await client.post(
            f"{other.path}/matches/{match['id']}/result",
            json={"status": "FINISHED", "score_a": 25, "score_b": 1, "expected_version": 1},
        ),
    ]
    assert [response.status_code for response in refused] == [404] * len(refused)
    await client.delete(foreign)
    assert (await meeting.read())["version"] == body["version"]


async def test_deleting_a_club_leaves_nothing(meeting: Meeting) -> None:
    await meeting.start(4)
    await meeting.draft(court_count=1, round_count=1)
    await meeting.publish()
    await meeting.score((await meeting.read())["rounds"][0]["matches"][0], 25, 20)
    assert (await meeting.client.delete(meeting.path)).status_code == 204
    # The rollback of the test never commits, so the postponed checks are asked for here.
    await meeting.session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    await meeting.session.execute(text("SET CONSTRAINTS ALL DEFERRED"))
    assert await meeting.session.scalar(select(func.count()).select_from(ClubMatch)) == 0
    assert len((await meeting.read_club())["members"]) == 4
    created = await meeting.client.post(f"{meeting.club}/sessions", json={"held_on": "2027-01-16"})
    meeting.path = f"{meeting.club}/sessions/{created.json()['id']}"
    await meeting.attend(4)
    await meeting.draft(court_count=1, round_count=1)
    await meeting.publish()
    assert (await meeting.client.delete(meeting.club)).status_code == 204
    await meeting.session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    for table in (Club, ClubMember, ClubParticipant, ClubDraw, ClubMatch, ClubScoreEvent):
        assert await meeting.session.scalar(select(func.count()).select_from(table)) == 0


async def test_the_database_refuses_the_same_person_twice_in_a_round(meeting: Meeting) -> None:
    await meeting.start(8)
    await meeting.draft(round_count=1)
    await meeting.publish()
    players = (await meeting.session.scalars(select(ClubMatchPlayer))).all()
    players[0].participant_id = players[-1].participant_id
    with pytest.raises(IntegrityError):
        async with meeting.session.begin_nested():
            await meeting.session.flush()


async def test_clubs_exist_only_for_the_owner(settings: Settings, client: AsyncClient) -> None:
    assert (await client.get("/clubs")).json() == {"items": []}
    assert (await client.get("/clubs", headers={"X-ShuttleOne-Admin": ""})).status_code == 403
    assert (await client.get("/clubs", headers={"Host": "evil.example"})).status_code == 403
    app = create_app(settings)
    async with AsyncClient(transport=ASGITransport(app), base_url="http://localhost") as public:
        response = await public.get("/api/v1/clubs", headers={"X-ShuttleOne-Admin": "1"})
    assert response.status_code == 404
