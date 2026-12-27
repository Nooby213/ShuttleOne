"""Local management: tournaments entered by hand or uploaded in a file."""

from datetime import date
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse
from app.modules.admin import entry, manual, spreadsheet
from app.modules.admin.models import AuditLog
from app.modules.admin.routes import ACTOR, require_local_caller

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_local_caller)],
    responses={403: {"model": ErrorResponse}},
)

Line = Annotated[str, Field(max_length=2000)]


class EntryText(BaseModel):
    """The form as typed. Dates, names and divisions are read the same way as in a file."""

    model_config = {"extra": "forbid"}

    title: Line
    start_date: Line
    end_date: Line = ""
    registration_open_on: Line = ""
    registration_close_on: Line = ""
    region: Line = ""
    venue: Line = ""
    organizer: Line = ""
    tournament_type: Line = ""
    divisions: Annotated[str, Field(max_length=10_000)] = ""
    origin_url: Line = ""
    cancelled: Line = ""


class ManualTournament(BaseModel):
    id: UUID
    title: str
    start_date: date
    end_date: date
    region: str | None
    venue: str | None
    cancelled: bool
    needs_review: bool = Field(description="다른 출처에 같은 대회로 보이는 것이 있음")
    merged: bool = Field(description="다른 출처의 대회로 합쳐져 목록에 따로 나오지 않음")


class SavedTournament(BaseModel):
    id: UUID


class ImportRow(BaseModel):
    row: int
    title: str
    start_date: date | None
    end_date: date | None
    outcome: manual.Outcome
    problems: list[str]


class ImportResult(BaseModel):
    saved: bool
    rows: list[ImportRow]
    unused_columns: list[str]


Responses = dict[int | str, dict[str, Any]]
NOT_FOUND: Responses = {404: {"model": ErrorResponse}}
REFUSED: Responses = {409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}}


def _audit(session: SessionDep, action: str, target: str) -> None:
    session.add(AuditLog(actor=ACTOR, action=action, target=target))


@router.get("/tournaments", summary="직접 등록한 대회")
async def list_manual(session: SessionDep) -> list[ManualTournament]:
    review = await manual.awaiting_review(session)
    return [
        ManualTournament(
            id=item.id,
            title=item.title,
            start_date=item.start_date,
            end_date=item.end_date,
            region=item.region.short_name if item.region else None,
            venue=item.venue,
            cancelled=item.status_override is not None,
            needs_review=item.id in review,
            merged=item.merged_into_id is not None,
        )
        for item in (stored.tournament for stored in await manual.list_all(session))
    ]


@router.post("/tournaments", status_code=201, summary="대회 직접 등록", responses={**REFUSED})
async def create_manual(body: EntryText, session: SessionDep) -> SavedTournament:
    tournament_id = await manual.save(session, body.model_dump())
    _audit(session, "tournament.create", f"tournament:{tournament_id}")
    await session.commit()
    return SavedTournament(id=tournament_id)


@router.get("/tournaments/{tournament_id}", summary="수정할 내용", responses={**NOT_FOUND})
async def read_manual(tournament_id: UUID, session: SessionDep) -> EntryText:
    return EntryText(**entry.to_text((await manual.get(session, tournament_id)).item))


@router.put(
    "/tournaments/{tournament_id}",
    status_code=204,
    summary="직접 등록한 대회 수정",
    responses={**NOT_FOUND, **REFUSED},
)
async def update_manual(tournament_id: UUID, body: EntryText, session: SessionDep) -> None:
    await manual.save(session, body.model_dump(), tournament_id)
    _audit(session, "tournament.update", f"tournament:{tournament_id}")
    await session.commit()


@router.delete(
    "/tournaments/{tournament_id}",
    status_code=204,
    summary="직접 등록한 대회 삭제",
    responses={**NOT_FOUND},
)
async def delete_manual(tournament_id: UUID, session: SessionDep) -> None:
    await manual.remove(session, tournament_id)
    _audit(session, "tournament.delete", f"tournament:{tournament_id}")
    await session.commit()


@router.get("/tournament-template", summary="업로드 양식(엑셀)", response_class=Response)
def download_template() -> Response:
    return Response(spreadsheet.template(), media_type=XLSX)


async def _limited_body(request: Request) -> bytes:
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > spreadsheet.MAX_BYTES:
            break  # read_entries refuses it
    return bytes(content)


@router.post(
    "/tournament-imports",
    summary="파일로 대회 등록",
    description="본문은 .xlsx나 CSV 파일 그대로다. `dry_run`이면 저장하지 않고 결과만 알려 준다.",
    responses={**REFUSED},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
async def import_file(
    request: Request, session: SessionDep, dry_run: Annotated[bool, Query()] = True
) -> ImportResult:
    content = await _limited_body(request)
    try:
        rows, unused = await run_in_threadpool(spreadsheet.read_entries, content)
    except spreadsheet.FileError as exc:
        raise AppError(HTTPStatus.UNPROCESSABLE_ENTITY, "VALIDATION_ERROR", str(exc)) from exc
    if dry_run:
        planned = await manual.plan(session, rows)
    else:
        planned = await manual.import_rows(session, rows)
        _audit(session, "tournament.import", f"rows:{len(rows)}")
        await session.commit()
    return ImportResult(
        saved=not dry_run,
        rows=[
            ImportRow(
                row=row.row,
                title=row.title,
                start_date=row.item.start_date if row.item else None,
                end_date=row.item.end_date if row.item else None,
                outcome=row.outcome,
                problems=row.problems,
            )
            for row in planned
        ],
        unused_columns=unused,
    )
