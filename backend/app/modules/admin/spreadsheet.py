"""Reads tournaments from an Excel or CSV file, and makes the empty file to fill in."""

import csv
import io
import re
import zipfile
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from itertools import islice
from typing import Any
from xml.etree.ElementTree import ParseError

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.modules.admin.entry import DATE_FIELDS, LABELS, TYPES
from app.seed import PROVINCES

MAX_BYTES = 1_000_000
MAX_ROWS = 300
MAX_COLUMNS = 50
# A sheet can hold a million empty rows that only have a border or a colour.
MAX_SCANNED_ROWS = 5_000
MAX_UNPACKED_BYTES = 30_000_000
REQUIRED = ("title", "start_date")

Table = Iterable[list[str]]


class FileError(ValueError):
    """The file as a whole cannot be used. The message is for the person who chose it."""


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "예" if value else "아니요"
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _excel_rows(content: bytes) -> list[list[str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > MAX_UNPACKED_BYTES:
                raise FileError("파일 내용이 너무 커요. 대회 목록만 남겨서 다시 올려 주세요.")
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            sheet = book.worksheets[0]
            sheet.reset_dimensions()  # some programs write a wrong size
            rows = islice(sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True), MAX_SCANNED_ROWS)
            return [[_cell(value) for value in row] for row in rows]
        finally:
            book.close()
    except FileError:
        raise
    except (zipfile.BadZipFile, ParseError, KeyError, ValueError, TypeError, IndexError) as exc:
        raise FileError("엑셀 파일을 읽지 못했어요. 엑셀에서 다시 저장해 주세요.") from exc


def _csv_rows(content: bytes) -> list[list[str]]:
    # Korean Excel saves "CSV" as CP949, "CSV UTF-8" with a mark, and "Unicode text" as UTF-16.
    encodings = ["utf-16"] if content[:2] in (b"\xff\xfe", b"\xfe\xff") else ["utf-8-sig", "cp949"]
    for encoding in encodings:
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileError("엑셀(.xlsx)이나 CSV 파일만 올릴 수 있어요.")
    first_line = text.lstrip().split("\n", 1)[0]
    delimiter = max(",\t;", key=first_line.count)
    try:
        rows = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        return [[cell.strip() for cell in row[:MAX_COLUMNS]] for row in rows]
    except csv.Error as exc:
        raise FileError("CSV 파일을 읽지 못했어요. 엑셀에서 다시 저장해 주세요.") from exc


def _header_key(text: str) -> str:
    return re.sub(r"[\s*]", "", text)


def read_entries(content: bytes) -> tuple[list[tuple[int, dict[str, str]]], list[str]]:
    """The filled rows with their row numbers in the file, and the columns that were not used."""
    if len(content) > MAX_BYTES:
        raise FileError("파일은 1MB까지 올릴 수 있어요.")
    if content.startswith(b"PK"):
        rows = _excel_rows(content)
    elif content.startswith(b"\xd0\xcf\x11\xe0"):
        raise FileError(
            "예전 엑셀(.xls)이나 암호가 있는 파일이에요. 암호 없는 .xlsx로 저장해 주세요."
        )
    else:
        rows = _csv_rows(content)

    filled = ((number, row) for number, row in enumerate(rows, start=1) if any(row))
    _, header = next(filled, (0, []))
    fields = {_header_key(label): name for name, label in LABELS.items()}
    columns = [fields.get(_header_key(text)) for text in header]
    missing = [LABELS[name] for name in REQUIRED if name not in columns]
    if missing:
        raise FileError(f"첫 줄에 {', '.join(missing)} 열이 없어요. 양식 파일을 받아서 써 주세요.")
    named = [name for name in columns if name]
    repeated = {LABELS[name] for name in named if named.count(name) > 1}
    if repeated:
        raise FileError(f"{', '.join(sorted(repeated))} 열이 두 번 있어요. 하나만 남겨 주세요.")

    entries = list(islice(_entries(filled, columns), MAX_ROWS + 1))
    if not entries:
        raise FileError("파일에 대회가 없어요. 둘째 줄부터 대회를 적어 주세요.")
    if len(entries) > MAX_ROWS:
        raise FileError(f"한 번에 {MAX_ROWS}개까지 올릴 수 있어요. 파일을 나눠 주세요.")
    unused = [text for text, name in zip(header, columns, strict=True) if text and not name]
    return entries, unused


def _entries(
    rows: Iterable[tuple[int, list[str]]], columns: list[str | None]
) -> Iterator[tuple[int, dict[str, str]]]:
    for number, row in rows:
        values = {name: text for name, text in zip(columns, row, strict=False) if name and text}
        if values:
            yield number, values


GUIDE = {
    "title": "꼭 적어야 해요. 이름과 시작일이 같은 대회를 다시 올리면 내용만 바뀌어요.",
    "start_date": "꼭 적어야 해요. 예: 2027-05-08",
    "end_date": "비우면 시작일 하루만 열리는 대회로 저장해요.",
    "registration_open_on": "예: 2027-04-01",
    "registration_close_on": "예: 2027-04-20",
    "region": "시도 이름이에요. 예: 서울, 경기, 전남광주",
    "venue": "예: ○○체육관",
    "organizer": "예: ○○배드민턴협회",
    "tournament_type": "생활체육 또는 전문체육",
    "divisions": "쉼표로 나눠 적어요. 예: 남자복식 30대 A/B/C, 혼합복식 40대 초심",
    "origin_url": "대회 공지나 요강이 있는 페이지 주소예요. 예: https://example.com/notice",
    "cancelled": "취소된 대회만 예라고 적어요.",
}
CHOICES = {
    "region": [short_name for _, _, short_name in PROVINCES],
    "tournament_type": list(TYPES),
    "cancelled": ["예", "아니요"],
}
WIDE = {"title": 36, "venue": 26, "organizer": 26, "divisions": 44, "origin_url": 36}


def template() -> bytes:
    """An empty first sheet, so that no example can be uploaded as a tournament by mistake."""
    book = Workbook()
    sheet = book.worksheets[0]
    sheet.title = "대회"
    guide = book.create_sheet("작성 방법")
    guide.append(["열", "적는 방법"])
    header_fill = PatternFill("solid", fgColor="101B2D")
    header_font = Font(bold=True, color="FFFFFF")
    for index, (name, label) in enumerate(LABELS.items(), start=1):
        letter = get_column_letter(index)
        sheet.cell(1, index, f"{label} *" if name in REQUIRED else label)
        sheet.column_dimensions[letter].width = WIDE.get(name, 14)
        if name in DATE_FIELDS:
            for row in range(2, MAX_ROWS + 2):
                sheet.cell(row, index).number_format = "yyyy-mm-dd"
        if name in CHOICES:
            rule = DataValidation(type="list", formula1=f'"{",".join(CHOICES[name])}"')
            rule.add(f"{letter}2:{letter}{MAX_ROWS + 1}")
            sheet.add_data_validation(rule)
        guide.append([label, GUIDE[name]])
    for cell in (*sheet[1], *guide[1]):
        cell.font, cell.fill = header_font, header_fill
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "A2"
    guide.column_dimensions["A"].width = 16
    guide.column_dimensions["B"].width = 80
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()
