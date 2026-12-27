"""Group standings from finished matches. No database, so club groups (M3) can use it too."""

from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import groupby


class TieBreak(StrEnum):
    WINS = "WINS"
    HEAD_TO_HEAD = "HEAD_TO_HEAD"  # wins in the matches among the tied entries only
    GAME_DIFFERENCE = "GAME_DIFFERENCE"
    POINT_DIFFERENCE = "POINT_DIFFERENCE"
    POINTS_FOR = "POINTS_FOR"


@dataclass(frozen=True)
class Outcome[K: Hashable]:
    """A decided match. `games` is empty for walkovers, retirements and disqualifications: they
    count as won and lost, but no points are made up for them.
    """

    winner: K
    loser: K
    games: Sequence[tuple[int, int]] = ()  # winner's points first


@dataclass
class Row[K: Hashable]:
    entry: K
    rank: int | None = None
    won: int = 0
    lost: int = 0
    games_for: int = 0
    games_against: int = 0
    points_for: int = 0
    points_against: int = 0
    shared: bool = field(default=False)  # the rules leave this rank tied

    @property
    def played(self) -> int:
        return self.won + self.lost


def _split[K: Hashable](
    rows: list[Row[K]], outcomes: Sequence[Outcome[K]], policy: Sequence[TieBreak]
) -> list[list[Row[K]]]:
    """Orders rows into groups, best first. Rows in one group stay tied after the whole policy."""
    if len(rows) == 1 or not policy:
        return [rows]
    tied = {row.entry for row in rows}
    keys: dict[TieBreak, Callable[[Row[K]], int]] = {
        TieBreak.WINS: lambda row: row.won,
        TieBreak.HEAD_TO_HEAD: lambda row: sum(
            outcome.winner == row.entry and outcome.loser in tied for outcome in outcomes
        ),
        TieBreak.GAME_DIFFERENCE: lambda row: row.games_for - row.games_against,
        TieBreak.POINT_DIFFERENCE: lambda row: row.points_for - row.points_against,
        TieBreak.POINTS_FOR: lambda row: row.points_for,
    }
    key = keys[policy[0]]
    ordered = sorted(rows, key=key, reverse=True)
    return [
        final
        for _, group in groupby(ordered, key=key)
        for final in _split(list(group), outcomes, policy[1:])
    ]


def calculate[K: Hashable](
    entries: Iterable[K], outcomes: Sequence[Outcome[K]], policy: Sequence[TieBreak] | None
) -> list[Row[K]]:
    """Without a known policy the rows are counted but not ranked, in the order given."""
    rows = {entry: Row(entry) for entry in entries}
    for outcome in outcomes:
        winner, loser = rows[outcome.winner], rows[outcome.loser]
        winner.won += 1
        loser.lost += 1
        for high, low in outcome.games:
            for row, own, other in ((winner, high, low), (loser, low, high)):
                row.points_for += own
                row.points_against += other
                row.games_for += own > other
                row.games_against += other > own
    if not policy:
        return list(rows.values())
    ranked: list[Row[K]] = []
    for group in _split(list(rows.values()), outcomes, policy):
        rank = len(ranked) + 1
        for row in group:
            row.rank, row.shared = rank, len(group) > 1
            ranked.append(row)
    return ranked
