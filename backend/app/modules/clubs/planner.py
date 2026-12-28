"""Makes doubles rounds from the people who are there. Pure and repeatable: same input, same plan.

Who plays is decided first and never traded away: whoever has had the smallest share of the games
since arriving, then whoever has waited longest. Then the players of a round are arranged so that
partners and opponents repeat little and, if asked, the two sides are about as strong. That search
starts from several random orders and keeps the best one, which is good but not proven optimal.
"""

import random
from collections import Counter
from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from app.modules.clubs.models import Grade

ALGORITHM = "rotation-1"
PLAYERS = 4
STARTS = 6

PARTNER_AGAIN = 100
OPPONENT_AGAIN = 10
LEVEL_GAP = 15
LEVELS = {Grade.BEGINNER: 0, Grade.D: 1, Grade.C: 2, Grade.B: 3, Grade.A: 4, Grade.S: 5}

type Pair[P] = tuple[P, P]


@dataclass(frozen=True)
class Game[P: Hashable]:
    a: Pair[P]
    b: Pair[P]

    @property
    def players(self) -> tuple[P, P, P, P]:
        return (*self.a, *self.b)


@dataclass(frozen=True)
class Round[P: Hashable]:
    """Games in the order of the courts, and who sat out. Together they are everyone there."""

    games: tuple[Game[P], ...]
    bench: tuple[P, ...]


class TooFewPlayers(ValueError):
    pass


class _History[P: Hashable]:
    def __init__(self) -> None:
        # Games a person would have had if every round were shared out evenly, minus those played.
        self.owed: dict[P, Fraction] = {}
        self.last_played: dict[P, int] = {}
        self.partners: Counter[frozenset[P]] = Counter()
        self.opponents: Counter[frozenset[P]] = Counter()
        self.rounds = 0

    def add(self, round_: Round[P]) -> None:
        self.rounds += 1
        playing = [player for game in round_.games for player in game.players]
        there = [*playing, *round_.bench]
        for player in there:
            self.owed[player] = self.owed.get(player, Fraction(0)) + Fraction(
                len(playing), len(there)
            )
        for player in playing:
            self.owed[player] -= 1
            self.last_played[player] = self.rounds
        for game in round_.games:
            self.partners.update((frozenset(game.a), frozenset(game.b)))
            self.opponents.update(frozenset((x, y)) for x in game.a for y in game.b)


def level_gap[P: Hashable](game: Game[P], grades: Mapping[P, Grade | None]) -> int | None:
    """The difference between the sides' summed levels. None when someone's level is not known."""
    total = 0
    for sign, side in ((1, game.a), (-1, game.b)):
        for player in side:
            grade = grades.get(player)
            if grade is None:
                return None
            total += sign * LEVELS[grade]
    return abs(total)


def make_rounds[P: Hashable](
    grades: Mapping[P, Grade | None],
    *,
    courts: int,
    rounds: int,
    seed: int,
    balanced: bool,
    played: Iterable[Round[P]] = (),
) -> list[Round[P]]:
    """Plans `rounds` more rounds for the people in `grades`, given the rounds before."""
    if len(grades) < PLAYERS:
        raise TooFewPlayers
    rng = random.Random(seed)  # noqa: S311 - repeatable on purpose, nothing secret
    history = _History[P]()
    for round_ in played:
        history.add(round_)

    result = []
    for _ in range(rounds):
        order = list(grades)
        rng.shuffle(order)
        order.sort(key=lambda p: (-history.owed.get(p, Fraction(0)), history.last_played.get(p, 0)))
        size = min(courts, len(order) // PLAYERS) * PLAYERS
        games = _arrange(order[:size], history, grades if balanced else None, rng)
        bench = set(order[size:])
        round_ = Round(games, tuple(p for p in grades if p in bench))
        history.add(round_)
        result.append(round_)
    return result


def _arrange[P: Hashable](
    players: list[P],
    history: _History[P],
    grades: Mapping[P, Grade | None] | None,
    rng: random.Random,
) -> tuple[Game[P], ...]:
    def cost(four: Sequence[P]) -> int:
        a, b, c, d = four
        partners, opponents = history.partners, history.opponents
        # Squares make a third time much worse than a second one.
        total = PARTNER_AGAIN * (
            partners[frozenset((a, b))] ** 2 + partners[frozenset((c, d))] ** 2
        )
        for pair in ((a, c), (a, d), (b, c), (b, d)):
            total += OPPONENT_AGAIN * opponents[frozenset(pair)] ** 2
        if grades is not None:
            gap = level_gap(Game((a, b), (c, d)), grades)
            # An unknown level must not look like a perfect balance.
            total += LEVEL_GAP * (1 if gap is None else gap**2)
        return total

    best: tuple[int, list[P]] | None = None
    seats = list(combinations(range(len(players)), 2))
    for _ in range(STARTS):
        order = players[:]
        rng.shuffle(order)
        costs = [cost(order[i : i + PLAYERS]) for i in range(0, len(order), PLAYERS)]
        improved = True
        while improved and any(costs):
            improved = False
            for i, j in seats:
                x, y = i // PLAYERS, j // PLAYERS
                before = costs[x] + (costs[y] if x != y else 0)
                if not before:
                    continue
                order[i], order[j] = order[j], order[i]
                new_x = cost(order[x * PLAYERS : (x + 1) * PLAYERS])
                new_y = cost(order[y * PLAYERS : (y + 1) * PLAYERS]) if x != y else 0
                if new_x + new_y < before:
                    costs[x] = new_x
                    if x != y:
                        costs[y] = new_y
                    improved = True
                else:
                    order[i], order[j] = order[j], order[i]
        if best is None or sum(costs) < best[0]:
            best = (sum(costs), order)
        if best[0] == 0:
            break
    assert best is not None  # noqa: S101 - STARTS is positive
    order = best[1]
    return tuple(
        Game((order[i], order[i + 1]), (order[i + 2], order[i + 3]))
        for i in range(0, len(order), PLAYERS)
    )
