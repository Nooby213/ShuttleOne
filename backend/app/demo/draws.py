"""Invented groups, brackets and results, so the pages can be developed and tested offline."""

import random
from collections.abc import Iterable
from datetime import datetime, time, timedelta
from itertools import combinations
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.draws import (
    Category,
    NormalizedDraw,
    NormalizedEntry,
    NormalizedGroup,
    NormalizedMatch,
    NormalizedStanding,
    new_draw,
    store_draw,
)
from app.core.clock import KST
from app.demo.schemas import DemoDataset, DemoTournament
from app.modules.draws.models import MatchStatus, Side, Stage

CLUBS = ["가상매화", "가상대나무", "가상소나무", "가상은행", "가상느티", "가상단풍", "가상매화"]
DRAWS_PER_TOURNAMENT = 4
TARGET = 25
Score = tuple[int, int]


def tournament_uuid(demo_id: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"https://demo.invalid/{demo_id}")


def _score(rng: random.Random) -> Score:
    low = rng.randint(8, TARGET - 2)
    return (TARGET, low) if rng.random() < 0.5 else (low, TARGET)


def _match(
    teams: tuple[int | None, int | None], score: Score | None, start: datetime, court: int
) -> dict[str, object]:
    return {
        "status": MatchStatus.FINISHED if score else MatchStatus.SCHEDULED,
        "winner": (Side.A if score[0] > score[1] else Side.B) if score else None,
        "entry_a": teams[0],
        "entry_b": teams[1],
        "scores_a": [score[0]] if score else [],
        "scores_b": [score[1]] if score else [],
        "scheduled_at": start,
        "court_label": f"{court}코트",
    }


def _standings(
    teams: Iterable[int], played: list[tuple[int, int, Score]], *, done: bool
) -> list[NormalizedStanding]:
    rows = []
    for team in teams:
        own = [(a, b) for one, _, (a, b) in played if one == team]
        own += [(b, a) for _, two, (a, b) in played if two == team]
        won = sum(a > b for a, b in own)
        rows.append((won, sum(a - b for a, b in own), sum(a for a, _ in own), team, len(own)))
    rows.sort(reverse=True)
    return [
        NormalizedStanding(
            entry=team,
            rank=rank,
            won=won,
            lost=count - won,
            points_for=scored,
            points_against=scored - difference,
            advanced=done and rank <= 2,
        )
        for rank, (won, difference, scored, team, count) in enumerate(rows, start=1)
    ]


def generate_draw(rng: random.Random, start: datetime, venue: str, progress: int) -> NormalizedDraw:
    """Two groups, semifinals and a final. `progress` runs from 0 (not started) to 3 (finished)."""
    clubs = rng.sample(CLUBS, 6)
    matches: list[NormalizedMatch] = []
    groups: list[NormalizedGroup] = []
    clock = start
    for number, teams in enumerate([(0, 1, 2), (3, 4, 5)], start=1):
        played = []
        for order, (one, two) in enumerate(combinations(teams, 2), start=1):
            score = _score(rng) if progress > 1 or (progress == 1 and order == 1) else None
            if score:
                played.append((one, two, score))
            at = clock + timedelta(minutes=30 * order)
            matches.append(
                NormalizedMatch.model_validate(
                    _match((one, two), score, at, number)
                    | {
                        "stage": Stage.GROUP,
                        "group_label": f"{number}조",
                        "round_label": f"{order}R",
                        "round_order": order,
                        "venue": venue,
                    }
                )
            )
        groups.append(
            NormalizedGroup(
                label=f"{number}조", standings=_standings(teams, played, done=progress > 1)
            )
        )
    clock += timedelta(hours=3)
    known = progress > 1
    top = [[row.entry for row in group.standings] for group in groups]
    pairs = [(top[0][0], top[1][1]), (top[1][0], top[0][1])]
    held = [("1조 1위", "2조 2위"), ("2조 1위", "1조 2위")]
    finalists: list[int] = []
    losers: list[int] = []
    for index, pair in enumerate(pairs):
        score = _score(rng) if progress > 2 else None
        if score:
            finalists.append(pair[score[0] < score[1]])
            losers.append(pair[score[0] > score[1]])
        matches.append(
            NormalizedMatch.model_validate(
                _match(pair if known else (None, None), score, clock, index + 1)
                | {
                    "stage": Stage.KNOCKOUT,
                    "round_label": "준결승",
                    "round_order": 1,
                    "venue": venue,
                    "placeholder_a": None if known else held[index][0],
                    "placeholder_b": None if known else held[index][1],
                }
            )
        )
    score = _score(rng) if progress > 2 else None
    ends = (finalists[0], finalists[1]) if score else (None, None)
    matches.append(
        NormalizedMatch.model_validate(
            _match(ends, score, clock + timedelta(hours=1), 1)
            | {
                "stage": Stage.KNOCKOUT,
                "round_label": "결승",
                "round_order": 2,
                "venue": venue,
            }
        )
    )
    placements: dict[int, int] = {}
    if score:
        best = finalists if score[0] > score[1] else finalists[::-1]
        placements = {best[0]: 1, best[1]: 2, losers[0]: 3, losers[1]: 3}
    return NormalizedDraw(
        entries=[
            NormalizedEntry(club=club, placement=placements.get(position))
            for position, club in enumerate(clubs)
        ],
        groups=groups,
        matches=matches,
    )


def _categories(item: DemoTournament, labels: dict[str, str]) -> list[Category]:
    return [
        Category(
            key=f"{item.id}-{order}",
            discipline=group.discipline,
            discipline_label=labels[group.discipline],
            label=f"{group.age_group} {'초심' if grade == 'BEGINNER' else f'{grade}조'}",
            url="",
            params={},
            team_count=6,
        )
        for order, (group, grade) in enumerate(
            (group, grade) for group in item.divisions for grade in group.grades
        )
    ][:DRAWS_PER_TOURNAMENT]


async def load_draws(
    session: AsyncSession, dataset: DemoDataset, source_id: UUID, labels: dict[str, str]
) -> None:
    """Adds draws to the demo tournaments that have started. The caller commits."""
    rng = random.Random(dataset.seed)  # noqa: S311 - repeatable demo data, not a secret
    for item in dataset.tournaments:
        if item.status not in ("ONGOING", "FINISHED"):
            continue
        start = datetime.combine(item.start_date, time(9), KST)
        for order, category in enumerate(_categories(item, labels)):
            progress = 3 if item.status == "FINISHED" else 3 - order
            draw = generate_draw(rng, start, item.venue or "가상체육관", progress)
            row = new_draw(tournament_uuid(item.id), source_id, category, order)
            session.add(row)
            await session.flush()
            await store_draw(session, row, category, order, draw, item.observed_at)
