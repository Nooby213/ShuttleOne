import csv
import io
from collections.abc import AsyncIterator, Sequence
from datetime import date, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import NormalizedTournament
from app.collectors.pipeline import region_ids, store_item
from app.core.clock import kst_today
from app.core.config import DataMode, Settings
from app.core.database import get_session
from app.main import create_app
from app.modules.admin import entry, spreadsheet
from app.modules.admin.models import AuditLog
from app.modules.sources.models import CollectionRun, Source, SourceRecord
from app.modules.tournaments.models import MergeCandidate, Tournament

ADMIN = {"X-ShuttleOne-Admin": "1"}
FORM = {
    "title": "시험용 봄 대회",
    "start_date": "2027-05-08",
    "end_date": "2027-05-09",
    "registration_open_on": "2027-04-01",
    "registration_close_on": "2027-04-20",
    "region": "busan",
    "venue": "시험체육관",
    "organizer": "시험협회",
    "tournament_type": "생활체육",
    "divisions": "남자복식 30대 A/B\n혼합복식 초심",
    "origin_url": "https://example.com/notice",
    "cancelled": "",
}


@pytest.fixture
async def api(settings: Settings, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app(settings.model_copy(update={"local_admin": True, "data_mode": DataMode.LIVE}))
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[kst_today] = lambda: date(2027, 3, 10)
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://localhost/api/v1", headers=ADMIN
    ) as client:
        yield client


async def create(api: AsyncClient, **changes: str) -> str:
    response = await api.post("/admin/tournaments", json=FORM | changes)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def upload(api: AsyncClient, content: bytes, *, save: bool = True) -> dict[str, Any]:
    response = await api.post(
        "/admin/tournament-imports", params={"dry_run": not save}, content=content
    )
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def as_csv(*rows: Sequence[str], encoding: str = "utf-8-sig") -> bytes:
    output = io.StringIO()
    csv.writer(output).writerows(rows)
    return output.getvalue().encode(encoding)


def as_excel(*rows: Sequence[Any]) -> bytes:
    book = Workbook()
    for row in rows:
        book.worksheets[0].append(list(row))
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def outcomes(result: dict[str, Any]) -> list[str]:
    return [row["outcome"] for row in result["rows"]]


async def test_entry_is_listed_with_its_source_link(api: AsyncClient) -> None:
    tournament_id = await create(api)
    (listed,) = (await api.get("/tournaments", params={"grade": "BEGINNER"})).json()["items"]
    assert (listed["id"], listed["data_mode"]) == (tournament_id, "LIVE")
    assert listed["region"]["code"] == "busan"
    detail = (await api.get(f"/tournaments/{tournament_id}")).json()
    assert [(d["age_group"], d["grade_label"]) for d in detail["divisions"]] == [
        ("30대", "A"),
        ("30대", "B"),
        (None, "초심"),
    ]
    (source,) = detail["sources"]
    assert (source["name"], source["origin_url"]) == ("직접 등록", "https://example.com/notice")


async def test_form_shows_what_was_saved_and_an_empty_field_clears_it(
    api: AsyncClient, session: AsyncSession
) -> None:
    tournament_id = await create(api)
    url = f"/admin/tournaments/{tournament_id}"
    assert (await api.get(url)).json() == FORM
    emptied = {name: "" for name in FORM} | {
        "title": "시험용 새 이름",
        "start_date": "2027-05-15",
        "cancelled": "예",
    }
    assert (await api.put(url, json=emptied)).status_code == 204
    assert (await api.get(url)).json() == emptied | {"end_date": "2027-05-15"}
    detail = (await api.get(f"/tournaments/{tournament_id}")).json()
    assert (detail["status"], detail["region"], detail["divisions"]) == ("CANCELLED", None, [])
    assert detail["sources"][0]["origin_url"] is None
    assert list(await session.scalars(select(AuditLog.action))) == [
        "tournament.create",
        "tournament.update",
    ]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"title": " "}, "대회명을 적어"),
        ({"start_date": "5월 8일"}, "시작일을 2027-05-08처럼"),
        ({"start_date": "2027-02-30"}, "시작일을 2027-05-08처럼"),
        ({"end_date": "2027-05-07"}, "종료일이 시작일보다"),
        ({"registration_close_on": "2027-03-01"}, "접수 마감일이 접수 시작일보다"),
        ({"region": "경남도청"}, "지역을"),
        ({"origin_url": "javascript:alert(1)"}, "원문 주소를"),
        ({"divisions": "남자복식 A, B"}, "A/B/C처럼"),
        ({"venue": "가" * 201}, "200자"),
    ],
)
async def test_wrong_values_are_explained(
    api: AsyncClient, changes: dict[str, str], message: str
) -> None:
    response = await api.post("/admin/tournaments", json=FORM | changes)
    assert response.status_code == 422
    assert message in response.json()["error"]["message"]


async def test_same_title_and_start_is_refused(api: AsyncClient) -> None:
    await create(api)
    other = await create(api, start_date="2027-05-09")
    assert (await api.post("/admin/tournaments", json=FORM)).status_code == 409
    assert (await api.put(f"/admin/tournaments/{other}", json=FORM)).status_code == 409


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("남복 A조", [("MD", "남복", None, "A", "A조")]),
        ("혼합 복식 45세 이상 c1", [("XD", "혼합복식", "45세 이상", "C", "c1")]),
        ("여자단식", [("WS", "여자단식", None, None, None)]),
        ("단체전 일반부", [(None, "단체전", "일반부", None, None)]),
        (
            "남자복식 50대 D/자강",
            [("MD", "남자복식", "50대", "D", "D"), ("MD", "남자복식", "50대", None, "자강")],
        ),
        (
            "남자복식 30대 / 40대",
            [("MD", "남자복식", "30대", None, None), ("MD", "남자복식", "40대", None, None)],
        ),
        (
            "남자복식\n남자복식 A; 남자복식 A",
            [("MD", "남자복식", None, None, None), ("MD", "남자복식", None, "A", "A")],
        ),
    ],
)
def test_divisions_survive_a_round_trip(text: str, expected: list[tuple[str | None, ...]]) -> None:
    divisions = entry.parse_divisions(text)
    assert [
        (d.discipline, d.discipline_label, d.age_group, d.grade, d.grade_label) for d in divisions
    ] == expected
    assert entry.parse_divisions(entry.format_divisions(divisions)) == divisions


HEADER = ("대회명 *", "시작일 *", "종료일", "지역", "장소", "종목과 급수", "비고")


async def test_upload_previews_saves_and_can_be_repeated(
    api: AsyncClient, session: AsyncSession
) -> None:
    content = as_excel(
        HEADER,
        (
            "시험용 가을 대회",
            datetime(2027, 10, 2),
            datetime(2027, 10, 3),
            "충남 청양군",
            "가",
            "남복 A/B",
        ),
        (),
        ("시험용 겨울 대회", "2027. 12. 4.", None, "광주", None, None, "메모"),
        ("시험용 잘못된 대회", "내년 봄"),
        ("시험용 겨울  대회", 20271204),
    )
    preview = await upload(api, content, save=False)
    assert outcomes(preview) == ["created", "created", "invalid", "invalid"]
    assert [row["row"] for row in preview["rows"]] == [2, 4, 5, 6]
    assert "4행" in preview["rows"][3]["problems"][0]
    assert (preview["saved"], preview["unused_columns"]) == (False, ["비고"])
    assert await session.scalar(select(func.count()).select_from(Tournament)) == 0

    saved = await upload(api, content)
    assert saved == preview | {"saved": True}
    page = (await api.get("/tournaments")).json()
    assert [(t["title"], t["end_date"], t["region"]["code"]) for t in page["items"]] == [
        ("시험용 가을 대회", "2027-10-03", "chungnam"),
        ("시험용 겨울 대회", "2027-12-04", "jeonnam-gwangju"),
    ]
    run = (await session.scalars(select(CollectionRun))).one()
    assert (run.status, run.created, run.failed) == ("PARTIAL", 2, 2)

    assert outcomes(await upload(api, content)) == ["unchanged", "unchanged", "invalid", "invalid"]
    assert await session.scalar(select(func.count()).select_from(Tournament)) == 2


async def test_upload_changes_an_entry_but_keeps_what_the_file_leaves_empty(
    api: AsyncClient,
) -> None:
    tournament_id = await create(api, cancelled="예")
    header = ("대회명", "시작일", "장소", "대회 취소")
    content = as_csv(header, (FORM["title"], "2027/5/8", "새 체육관", "아니요"), encoding="cp949")
    assert outcomes(await upload(api, content)) == ["updated"]
    after = (await api.get(f"/admin/tournaments/{tournament_id}")).json()
    assert after == FORM | {"venue": "새 체육관"}
    # The stored start of registration counts too.
    bad = as_csv(
        ("대회명", "시작일", "접수 마감일"), (FORM["title"], FORM["start_date"], "2027-03-01")
    )
    assert "빨라요" in (await upload(api, bad))["rows"][0]["problems"][0]


async def test_failed_upload_changes_nothing(
    api: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    async def breaks_on_second(*args: Any, **kwargs: Any) -> str:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError
        return await store_item(*args, **kwargs)

    monkeypatch.setattr("app.modules.admin.manual.store_item", breaks_on_second)
    rows = [(f"시험용 {n}차 대회", "2027-05-08") for n in (1, 2)]
    response = await api.post(
        "/admin/tournament-imports?dry_run=false", content=as_csv(("대회명", "시작일"), *rows)
    )
    assert response.status_code == 500
    assert await session.scalar(select(func.count()).select_from(Tournament)) == 0


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "대회명, 시작일 열이 없어요"),
        (as_csv(("이름", "시작일")), "대회명 열이 없어요"),
        (as_csv(("대회명", "시작일", "시작일")), "두 번"),
        (as_csv(("대회명", "시작일")), "대회가 없어요"),
        (as_csv(("대회명", "시작일"), *[("가", "나")] * 301), "300개까지"),
        (b"PK\x03\x04 broken", "읽지 못했어요"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", ".xls"),
        (b"\x89PNG\r\n\x1a\n\xff\xff\xff", "올릴 수 있어요"),
        (b"a" * 1_000_001, "1MB"),
    ],
)
async def test_unusable_file_is_explained(api: AsyncClient, content: bytes, message: str) -> None:
    response = await api.post("/admin/tournament-imports", content=content)
    assert response.status_code == 422
    assert message in response.json()["error"]["message"]


async def test_template_can_be_filled_in_and_uploaded(api: AsyncClient) -> None:
    template = (await api.get("/admin/tournament-template")).content
    with pytest.raises(spreadsheet.FileError, match="대회가 없어요"):
        spreadsheet.read_entries(template)
    book = load_workbook(io.BytesIO(template))
    sheet = book.worksheets[0]
    assert sheet.max_column == len(entry.LABELS)
    for column, text in enumerate(FORM.values(), start=1):
        sheet.cell(2, column, "부산" if text == "busan" else text)
    output = io.BytesIO()
    book.save(output)
    (row,) = (await upload(api, output.getvalue()))["rows"]
    assert (row["row"], row["outcome"]) == (2, "created")
    (listed,) = (await api.get("/admin/tournaments")).json()
    assert (await api.get(f"/admin/tournaments/{listed['id']}")).json() == FORM


async def collected(session: AsyncSession) -> None:
    """The same event as FORM, as if a real source had reported it."""
    source_id = (await session.scalars(select(Source.id).where(Source.code == "bkplay"))).one()
    item = NormalizedTournament(
        external_id="1",
        title="시험용 봄 대회",
        region_code="busan",
        start_date=date(2027, 5, 8),
        end_date=date(2027, 5, 8),
    )
    await store_item(session, source_id, await region_ids(session), item)
    await session.commit()


async def test_duplicate_of_a_collected_tournament_is_reviewed_and_deletion_restores_it(
    api: AsyncClient, session: AsyncSession
) -> None:
    await collected(session)
    tournament_id = await create(api)
    assert (await api.get("/admin/tournaments")).json()[0]["needs_review"] is True
    (candidate,) = (await api.get("/admin/merge-candidates")).json()
    approve = f"/admin/merge-candidates/{candidate['id']}/approve"
    assert (await api.post(approve, json={"keep_id": tournament_id})).status_code == 204
    assert (await api.get("/tournaments")).json()["total"] == 1

    assert (await api.delete(f"/admin/tournaments/{tournament_id}")).status_code == 204
    (left,) = (await api.get("/tournaments")).json()["items"]
    assert left["id"] != tournament_id
    assert (await api.get("/admin/tournaments")).json() == []
    assert await session.scalar(select(func.count()).select_from(MergeCandidate)) == 0
    assert await session.scalar(select(func.count()).select_from(SourceRecord)) == 1


async def test_collected_tournament_cannot_be_edited_here(
    api: AsyncClient, session: AsyncSession
) -> None:
    await collected(session)
    tournament_id = await session.scalar(select(Tournament.id))
    url = f"/admin/tournaments/{tournament_id}"
    assert (await api.get(url)).status_code == 404
    assert (await api.put(url, json=FORM)).status_code == 404
    assert (await api.delete(url)).status_code == 404


async def test_entry_needs_the_local_admin(api: AsyncClient, client: AsyncClient) -> None:
    assert (await client.post("/api/v1/admin/tournaments", json=FORM)).status_code == 404
    for path in ("/admin/tournaments", "/admin/tournament-imports"):
        response = await api.post(path, json=FORM, headers={"X-ShuttleOne-Admin": ""})
        assert response.status_code == 403
