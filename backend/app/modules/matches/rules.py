"""Scoring rules without a database, so club matches (M3) can use the same functions."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

SideName = Literal["A", "B"]


@dataclass(frozen=True)
class Rules:
    """None means the organizer's rule is not known, and then nothing is concluded from it."""

    games_to_win: int
    target_points: int | None = None
    win_margin: int | None = None
    cap: int | None = None


@dataclass(frozen=True)
class GameScore:
    a: int
    b: int
    finished: bool

    @property
    def leader(self) -> SideName | None:
        if self.a == self.b:
            return None
        return "A" if self.a > self.b else "B"


class RuleViolation(ValueError):
    """The score cannot happen under the known rules."""


def game_is_won(rules: Rules, a: int, b: int) -> bool | None:
    """Whether this score ends a game. None when the rules do not say."""
    if rules.target_points is None or rules.win_margin is None:
        return None
    high, low = max(a, b), min(a, b)
    if rules.cap is not None and high >= rules.cap:
        return high > low
    return high >= rules.target_points and high - low >= rules.win_margin


def _check_final_score(rules: Rules, game: GameScore) -> None:
    if game.leader is None:
        raise RuleViolation("a finished game needs a winner")
    won = game_is_won(rules, game.a, game.b)
    if won is None:
        return
    high, low = max(game.a, game.b), min(game.a, game.b)
    if not won or (rules.cap is not None and high > rules.cap):
        raise RuleViolation("a finished game does not reach a winning score")
    if game_is_won(rules, high - 1, low):
        raise RuleViolation("a game went on after it was won")


def games_won(games: Sequence[GameScore]) -> tuple[int, int]:
    leaders = [game.leader for game in games if game.finished]
    return leaders.count("A"), leaders.count("B")


def check_games(rules: Rules, games: Sequence[GameScore], winner: SideName | None) -> None:
    """Checks a running match, or with `winner` a match that was played to the end."""
    won = {"A": 0, "B": 0}
    for number, game in enumerate(games, start=1):
        if rules.games_to_win in won.values():
            raise RuleViolation("a game was played after the match was decided")
        if game.finished:
            _check_final_score(rules, game)
            assert game.leader is not None  # noqa: S101 - checked just above
            won[game.leader] += 1
        else:
            if number != len(games):
                raise RuleViolation("only the last game can be unfinished")
            if rules.cap is not None and max(game.a, game.b) > rules.cap:
                raise RuleViolation("a score is above the cap")
    if winner is not None and won[winner] != rules.games_to_win:
        raise RuleViolation("the winner did not win enough games")
