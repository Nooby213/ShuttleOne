"""Turns what a person typed, in the form or in a file, into a tournament and back."""

import re
from collections.abc import Iterable, Mapping
from datetime import date
from itertools import groupby, product
from typing import Any

from pydantic import HttpUrl, TypeAdapter, ValidationError

from app.collectors.base import NormalizedDivision, NormalizedTournament
from app.collectors.region_names import REGIONS
from app.modules.tournaments.models import (
    Discipline,
    Grade,
    Tournament,
    TournamentStatus,
    TournamentType,
)
from app.seed import PROVINCES

# Field names and what people see, in the order of the template's columns.
LABELS = {
    "title": "대회명",
    "start_date": "시작일",
    "end_date": "종료일",
    "registration_open_on": "접수 시작일",
    "registration_close_on": "접수 마감일",
    "region": "지역",
    "venue": "장소",
    "organizer": "주최",
    "tournament_type": "구분",
    "divisions": "종목과 급수",
    "origin_url": "원문 주소",
    "cancelled": "대회 취소",
}
DATE_FIELDS = ("start_date", "end_date", "registration_open_on", "registration_close_on")
MAX_TEXT = 200
MAX_LABEL = 60
MAX_DIVISIONS = 300

TYPES = {"생활체육": TournamentType.AMATEUR, "전문체육": TournamentType.ELITE}
YES = {"예", "네", "취소", "o", "y", "yes", "true"}
NO = {"아니요", "아니오", "x", "n", "no", "false"}
_REGIONS = {
    **REGIONS,
    **{name: code for code, name, _ in PROVINCES},
    **{code: code for code, _, _ in PROVINCES},
    # Names from before the provinces were renamed or merged.
    "광주광역시": "jeonnam-gwangju",
    "전라남도": "jeonnam-gwangju",
    "강원도": "gangwon",
    "전라북도": "jeonbuk",
}
_DISCIPLINES = {
    name: discipline
    for discipline, names in {
        Discipline.MENS_SINGLES: ("남자단식", "남단"),
        Discipline.WOMENS_SINGLES: ("여자단식", "여단"),
        Discipline.MENS_DOUBLES: ("남자복식", "남복"),
        Discipline.WOMENS_DOUBLES: ("여자복식", "여복"),
        Discipline.MIXED_DOUBLES: ("혼합복식", "혼복"),
    }.items()
    for name in names
}
_DATE = re.compile(
    r"(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*[.일]?|(\d{4})(\d\d)(\d\d)"
)
# Words for a grade that has no code to filter by.
UNRANKED_GRADES = {"자강", "준자강", "신인", "입문"}
_GRADE = re.compile(r"([SABCD])\d?(?:조|급)?", re.IGNORECASE)
_URL: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)


class EntryError(ValueError):
    """Everything that is wrong with one entry, in words for the person who typed it."""

    def __init__(self, messages: list[str]) -> None:
        super().__init__(" ".join(messages))
        self.messages = messages


def _date(text: str) -> date:
    match = _DATE.fullmatch(text)
    if match is None:
        raise ValueError
    year, month, day = (int(part) for part in match.groups() if part)
    if not 2000 <= year <= 2100:
        raise ValueError
    return date(year, month, day)


def _grade(label: str) -> Grade | None:
    if label == "초심":
        return Grade.BEGINNER
    match = _GRADE.fullmatch(label)
    return Grade(match[1].upper()) if match else None


def _is_grade(label: str) -> bool:
    return label in UNRANKED_GRADES or _grade(label) is not None


def _split(text: str) -> list[str]:
    return [part for part in text.split("/") if part]


def parse_divisions(text: str) -> list[NormalizedDivision]:
    """ "남자복식 30대 A/B/C" on each line or between commas. Age and grade can be left out."""
    found: dict[NormalizedDivision, None] = {}  # keeps the order and drops repeats
    for line in re.split(r"[\n,;]+", text):
        line = re.sub(r"\s*/\s*", "/", line)
        words = re.sub(r"(남자|여자|혼합)\s+(단식|복식)", r"\1\2", line).split()
        if not words:
            continue
        name, *rest = words
        if _is_grade(name):  # "남자복식 A, B" would otherwise make an event called "B"
            raise EntryError(["급수가 여러 개면 남자복식 A/B/C처럼 /로 나눠 적어 주세요."])
        grades: list[str] = []
        # A last word is a grade when it is a known one, or when it cannot be an age.
        if rest and (
            any(_is_grade(part) for part in _split(rest[-1]))
            or (len(rest) == 1 and not re.search(r"\d|부$", rest[0]))
        ):
            grades = _split(rest.pop())
        ages: list[str | None] = [*_split(" ".join(rest))] or [None]
        labels: list[str | None] = [*grades] or [None]
        for age, grade in product(ages, labels):
            division = NormalizedDivision(
                discipline=_DISCIPLINES.get(name),
                discipline_label=name,
                age_group=age,
                grade=_grade(grade) if grade else None,
                grade_label=grade,
            )
            found[division] = None
    return list(found)


def format_divisions(divisions: Iterable[NormalizedDivision]) -> str:
    """The inverse of parse_divisions, with the grades of one event on one line."""
    lines = []
    for (name, age, _), group in groupby(
        divisions, lambda d: (d.discipline_label, d.age_group, d.grade_label is None)
    ):
        grades = "/".join(division.grade_label for division in group if division.grade_label)
        lines.append(" ".join(part for part in (name, age, grades) if part))
    return "\n".join(lines)


def parse(values: Mapping[str, str]) -> dict[str, Any]:
    """The fields of NormalizedTournament that were filled in. An empty text is left out."""
    fields: dict[str, Any] = {}
    problems: list[str] = []
    for name, label in LABELS.items():
        text = values.get(name, "").replace("\x00", "")
        text = text.strip() if name == "divisions" else " ".join(text.split())
        if not text:
            continue
        if name in DATE_FIELDS:
            try:
                fields[name] = _date(text)
            except ValueError:
                problems.append(f"{label}을 2027-05-08처럼 적어 주세요.")
        elif name == "region":
            # "충남 청양군" names the province first.
            code = _REGIONS.get(text) or _REGIONS.get(text.split()[0])
            if code is None:
                problems.append("지역을 서울, 경기, 전남광주처럼 시도 이름으로 적어 주세요.")
            fields["region_code"] = code
        elif name == "tournament_type":
            if text not in TYPES:
                problems.append("구분은 생활체육이나 전문체육으로 적어 주세요.")
            fields[name] = TYPES.get(text)
        elif name == "cancelled":
            if text.lower() not in YES | NO:
                problems.append("대회 취소는 예나 아니요로 적어 주세요.")
            cancelled = text.lower() in YES
            fields["status_override"] = TournamentStatus.CANCELLED if cancelled else None
        elif name == "divisions":
            try:
                fields[name] = parse_divisions(text)
            except EntryError as exc:
                problems += exc.messages
            except ValidationError:
                problems.append(f"종목, 연령, 급수는 각각 {MAX_LABEL}자까지 쓸 수 있어요.")
            else:
                if len(fields[name]) > MAX_DIVISIONS:
                    problems.append(f"종목과 급수는 {MAX_DIVISIONS}개까지 쓸 수 있어요.")
        elif name == "origin_url":
            try:
                fields[name] = _URL.validate_python(text)
            except ValidationError:
                problems.append("원문 주소를 https://로 시작하는 주소로 적어 주세요.")
        elif len(text) > MAX_TEXT:
            problems.append(f"{label}: {MAX_TEXT}자까지 쓸 수 있어요.")
        else:
            fields[name] = text
    for name in ("title", "start_date"):
        if not values.get(name, "").strip():
            problems.append(f"{LABELS[name]}을 적어 주세요.")
    if problems:
        raise EntryError(problems)
    return fields


def build(
    fields: dict[str, Any], external_id: str, known: NormalizedTournament | None = None
) -> NormalizedTournament:
    """Fills the fields that were left empty from `known`."""
    values = (known.model_dump() if known else {}) | fields | {"external_id": external_id}
    values.setdefault("end_date", values["start_date"])
    problems = []
    if values["end_date"] < values["start_date"]:
        problems.append("종료일이 시작일보다 빨라요.")
    opens, closes = values.get("registration_open_on"), values.get("registration_close_on")
    if opens and closes and closes < opens:
        problems.append("접수 마감일이 접수 시작일보다 빨라요.")
    if problems:
        raise EntryError(problems)
    return NormalizedTournament(**values)


def stored_item(
    tournament: Tournament, external_id: str, origin_url: str | None
) -> NormalizedTournament:
    """A stored tournament in the shape it was saved from."""
    return NormalizedTournament(
        external_id=external_id,
        title=tournament.title,
        tournament_type=TournamentType(tournament.tournament_type)
        if tournament.tournament_type
        else None,
        region_code=tournament.region.code if tournament.region else None,
        organizer=tournament.organizer,
        venue=tournament.venue,
        start_date=tournament.start_date,
        end_date=tournament.end_date,
        registration_open_on=tournament.registration_open_on,
        registration_close_on=tournament.registration_close_on,
        status_override=TournamentStatus(tournament.status_override)
        if tournament.status_override
        else None,
        origin_url=HttpUrl(origin_url) if origin_url else None,
        divisions=[
            NormalizedDivision(
                discipline=Discipline(row.discipline) if row.discipline else None,
                discipline_label=row.discipline_label,
                age_group=row.age_group,
                grade=Grade(row.grade) if row.grade else None,
                grade_label=row.grade_label,
            )
            for row in tournament.divisions
        ],
    )


def to_text(item: NormalizedTournament) -> dict[str, str]:
    """The texts that `parse` turns into this item again."""
    type_labels = {value: label for label, value in TYPES.items()}
    dates = {name: getattr(item, name) for name in DATE_FIELDS}
    return {
        "title": item.title,
        **{name: value.isoformat() if value else "" for name, value in dates.items()},
        "region": item.region_code or "",
        "venue": item.venue or "",
        "organizer": item.organizer or "",
        "tournament_type": type_labels[item.tournament_type] if item.tournament_type else "",
        "divisions": format_divisions(item.divisions),
        "origin_url": str(item.origin_url) if item.origin_url else "",
        "cancelled": "예" if item.status_override == TournamentStatus.CANCELLED else "",
    }
