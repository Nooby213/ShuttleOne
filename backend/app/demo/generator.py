"""Synthetic tournaments. The same seed and reference date always give the same dataset."""

import random
from datetime import UTC, date, datetime, time, timedelta

from app.demo.schemas import (
    DemoDataset,
    DemoTournament,
    RegistrationStatus,
    TournamentStatus,
)
from app.seed import PROVINCES

THEMES = ["새봄", "한마음", "푸른숲", "무지개", "은하수", "해오름"]
# Days from the reference date to the first day, so every status is always represented.
START_OFFSETS = [-30, -1, 0, 7, 21, 45, 90]


def tournament_status(start: date, end: date, today: date) -> TournamentStatus:
    if today < start:
        return "UPCOMING"
    return "ONGOING" if today <= end else "FINISHED"


def registration_status(opens: date, closes: date, today: date) -> RegistrationStatus:
    if today < opens:
        return "NOT_OPEN"
    return "OPEN" if today <= closes else "CLOSED"


def generate_dataset(seed: int, reference_date: date, count: int = 32) -> DemoDataset:
    rng = random.Random(seed)  # noqa: S311 - reproducible demo data, not security
    tournaments = []
    for index in range(count):
        region_code, _, region_name = PROVINCES[index % len(PROVINCES)]
        start = reference_date + timedelta(days=START_OFFSETS[index % len(START_OFFSETS)])
        end = start + timedelta(days=rng.randint(1, 2))
        closes = start - timedelta(days=rng.randint(10, 14))
        opens = closes - timedelta(days=rng.randint(14, 28))
        tournaments.append(
            DemoTournament(
                id=f"demo-tournament-{index + 1:02d}",
                title=f"[데모] {region_name} {rng.choice(THEMES)} 가상 배드민턴대회",
                region_code=region_code,
                start_date=start,
                end_date=end,
                registration_open_on=opens,
                registration_close_on=closes,
                status=tournament_status(start, end, reference_date),
                registration_status=registration_status(opens, closes, reference_date),
                capabilities=["schedule"],
                observed_at=datetime.combine(reference_date, time(), UTC),
            )
        )
    return DemoDataset(seed=seed, reference_date=reference_date, tournaments=tournaments)
