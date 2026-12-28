"""Which final scores a rule allows, and the ranking they add up to. Pure functions."""

from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass


def is_final_score(first: int, second: int, *, target: int, cap: int | None) -> bool:
    """One game to `target`. With a cap, a win takes two points more until the cap is reached."""
    high, low = max(first, second), min(first, second)
    if low < 0:
        return False
    if cap is None:
        return high == target and low < target
    if high == target:
        return low <= target - 2
    if target < high < cap:
        return high - low == 2
    return high == cap and low in (cap - 1, cap - 2)


@dataclass
class Record:
    games: int = 0
    wins: int = 0
    points_for: int = 0
    points_against: int = 0

    @property
    def order(self) -> tuple[int, int, int]:
        """Wins, then the point difference, then the points scored, all descending."""
        return (-self.wins, self.points_against - self.points_for, -self.points_for)


type Result[P] = tuple[Sequence[P], Sequence[P], int, int]


def tally[P: Hashable](results: Iterable[Result[P]]) -> dict[P, Record]:
    records: dict[P, Record] = {}
    for side_a, side_b, score_a, score_b in results:
        for side, own, other in ((side_a, score_a, score_b), (side_b, score_b, score_a)):
            for player in side:
                record = records.setdefault(player, Record())
                record.games += 1
                record.wins += own > other
                record.points_for += own
                record.points_against += other
    return records


def rank[P: Hashable](records: dict[P, Record]) -> list[tuple[int, P, Record]]:
    """Equal records share a rank, and the next one is skipped."""
    ordered = sorted(records.items(), key=lambda item: item[1].order)
    result: list[tuple[int, P, Record]] = []
    for position, (player, record) in enumerate(ordered, start=1):
        tied = result and result[-1][2].order == record.order
        result.append((result[-1][0] if tied else position, player, record))
    return result
