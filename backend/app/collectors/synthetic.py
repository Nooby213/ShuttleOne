"""Two invented sources that describe some of the same events in different shapes."""

import json
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import (
    NormalizedDivision,
    NormalizedTournament,
    RawItem,
    TournamentAdapter,
)
from app.modules.sources.models import Source
from app.modules.tournaments.models import Discipline, Grade, TournamentStatus, TournamentType
from app.seed import PROVINCES

FIXTURES = Path(__file__).parents[3] / "fixtures" / "synthetic"
# Not providers: these rows stay disabled and unapproved like any other.
SYNTHETIC_SOURCES = {
    "demo": "셔틀원 가상 데이터",
    "demo-a": "가상 출처 가",
    "demo-b": "가상 출처 나",
    "demo-shop-a": "가상 쇼핑몰 가",
    "demo-shop-b": "가상 쇼핑몰 나",
    "demo-registrations": "셔틀원 가상 등록 통계",
    "demo-districts": "셔틀원 가상 지역 통계",
}
DISCIPLINES = {
    "남자단식": Discipline.MENS_SINGLES,
    "여자단식": Discipline.WOMENS_SINGLES,
    "남자복식": Discipline.MENS_DOUBLES,
    "여자복식": Discipline.WOMENS_DOUBLES,
    "혼합복식": Discipline.MIXED_DOUBLES,
}
GRADES = {
    "S조": Grade.S,
    "A조": Grade.A,
    "B조": Grade.B,
    "C조": Grade.C,
    "D조": Grade.D,
    "초심": Grade.BEGINNER,
}
REGIONS = {short_name: code for code, _, short_name in PROVINCES}


async def ensure_synthetic_sources(session: AsyncSession) -> None:
    for code, name in SYNTHETIC_SOURCES.items():
        await session.execute(
            insert(Source)
            .values(id=uuid4(), code=code, name=name, base_url="https://demo.invalid/")
            .on_conflict_do_nothing(index_elements=[Source.code])
        )


def _read(name: str) -> Iterable[RawItem]:
    items: list[dict[str, Any]] = json.loads((FIXTURES / name).read_text("utf-8"))["items"]
    return items


def _dotted_range(text: str) -> tuple[date, date]:
    """ "2027.05.08 ~ 2027.05.09" """
    start, end = (datetime.strptime(part.strip(), "%Y.%m.%d").date() for part in text.split("~"))
    return start, end


class SourceA:
    """Korean field names, date ranges in one string, and divisions."""

    source_code = "demo-a"
    is_synthetic = True

    async def fetch(self) -> Iterable[RawItem]:
        return _read("source-a.json")

    def normalize(self, raw: RawItem) -> NormalizedTournament:
        start, end = _dotted_range(raw["대회기간"])
        opens, closes = _dotted_range(raw["접수기간"]) if raw.get("접수기간") else (None, None)
        return NormalizedTournament(
            external_id=str(raw["번호"]),
            title=raw["대회명"],
            tournament_type=TournamentType.AMATEUR,
            # An unknown region stays unknown instead of being guessed.
            region_code=REGIONS.get(raw.get("지역", "")),
            organizer=raw.get("주최"),
            venue=raw.get("장소"),
            start_date=start,
            end_date=end,
            registration_open_on=opens,
            registration_close_on=closes,
            status_override=TournamentStatus.CANCELLED if raw.get("취소") else None,
            divisions=[
                NormalizedDivision(
                    discipline=DISCIPLINES.get(event),
                    discipline_label=event,
                    grade=GRADES.get(grade),
                    grade_label=grade,
                )
                for event, grades in raw.get("종목", {}).items()
                for grade in grades
            ],
        )


class SourceB:
    """English field names and ISO dates, without divisions, like a public open-data file."""

    source_code = "demo-b"
    is_synthetic = True

    async def fetch(self) -> Iterable[RawItem]:
        return _read("source-b.json")

    def normalize(self, raw: RawItem) -> NormalizedTournament:
        return NormalizedTournament(
            external_id=raw["id"],
            title=raw["name"],
            region_code=REGIONS.get(raw.get("region", "")),
            organizer=raw.get("organizer"),
            venue=raw.get("place"),
            start_date=raw["begin"],
            end_date=raw["end"],
            registration_open_on=raw.get("apply_begin"),
            registration_close_on=raw.get("apply_end"),
            source_updated_at=raw.get("updated_at"),
        )


ADAPTERS: dict[str, TournamentAdapter] = {
    adapter.source_code: adapter for adapter in (SourceA(), SourceB())
}
