"""Synthetic tournaments. The same seed and reference date always give the same dataset."""

import random
from datetime import UTC, date, datetime, time, timedelta

from app.core.clock import KST
from app.demo.schemas import DemoDataset, DemoDivisionGroup, DemoTournament
from app.modules.tournaments.models import (
    Discipline,
    Grade,
    RegistrationStatus,
    TournamentStatus,
    TournamentType,
)
from app.seed import PROVINCES

DEFAULT_SEED = 20261227
DEFAULT_COUNT = 48
SATURDAY = 5
THEMES = ["새봄", "한마음", "푸른숲", "무지개", "은하수", "해오름"]
AGE_GROUPS = ["20대", "30대", "40대", "50대", "60대 이상"]
# Days from the reference date, so every status is always represented. Future ones move on to a
# Saturday up to a few weeks later, because tournaments are mostly held on weekends.
START_OFFSETS = [-30, -1, 0, 7, 21, 45, 90]


def tournament_status(start: date, end: date, today: date) -> TournamentStatus:
    if today < start:
        return TournamentStatus.UPCOMING
    return TournamentStatus.ONGOING if today <= end else TournamentStatus.FINISHED


def registration_status(opens: date, closes: date, today: date) -> RegistrationStatus:
    if today < opens:
        return RegistrationStatus.NOT_OPEN
    return RegistrationStatus.OPEN if today <= closes else RegistrationStatus.CLOSED


def generate_divisions(rng: random.Random) -> list[DemoDivisionGroup]:
    disciplines = [Discipline.MENS_DOUBLES, Discipline.WOMENS_DOUBLES, Discipline.MIXED_DOUBLES]
    if rng.random() < 0.25:
        disciplines = [Discipline.MENS_SINGLES, Discipline.WOMENS_SINGLES, *disciplines]
    first_age = rng.randint(0, 2)
    first_grade = rng.randint(0, 2)
    grades = list(Grade)[first_grade : first_grade + rng.randint(3, 4)]
    return [
        DemoDivisionGroup(discipline=discipline, age_group=age_group, grades=grades)
        for discipline in disciplines
        for age_group in AGE_GROUPS[first_age : first_age + 3]
    ]


def generate_dataset(seed: int, reference_date: date, count: int = DEFAULT_COUNT) -> DemoDataset:
    rng = random.Random(seed)  # noqa: S311 - reproducible demo data, not security
    tournaments = []
    for index in range(count):
        region_code, _, region_name = PROVINCES[index % len(PROVINCES)]
        offset = START_OFFSETS[index % len(START_OFFSETS)]
        start = reference_date + timedelta(days=offset)
        if offset > 0:
            start += timedelta(days=rng.randint(0, 20))
            start += timedelta(days=(SATURDAY - start.weekday()) % 7)
        end = start + timedelta(days=1)
        closes = start - timedelta(days=rng.randint(10, 14))
        opens = closes - timedelta(days=rng.randint(14, 28))
        cancelled = index % 11 == 5
        unconfirmed = index % 13 == 6  # venue and registration dates not announced yet
        registration = registration_status(opens, closes, reference_date)
        if unconfirmed:
            registration = RegistrationStatus.UNKNOWN
        if cancelled:
            registration = RegistrationStatus.CLOSED
        tournaments.append(
            DemoTournament(
                id=f"demo-tournament-{index + 1:02d}",
                title=f"[데모] {region_name} {rng.choice(THEMES)} 가상 배드민턴대회",
                tournament_type=TournamentType.AMATEUR,
                region_code=region_code,
                organizer=f"{region_name} 가상 배드민턴 운영단",
                venue=None if unconfirmed else f"{region_name} 가상체육관",
                start_date=start,
                end_date=end,
                registration_open_on=None if unconfirmed else opens,
                registration_close_on=None if unconfirmed else closes,
                status=TournamentStatus.CANCELLED
                if cancelled
                else tournament_status(start, end, reference_date),
                registration_status=registration,
                divisions=generate_divisions(rng),
                capabilities=["schedule"],
                observed_at=datetime.combine(reference_date, time(), KST).astimezone(UTC),
            )
        )
    return DemoDataset(seed=seed, reference_date=reference_date, tournaments=tournaments)
