import logging
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import DataMode, Environment, Settings, get_settings
from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse

logger = logging.getLogger("shuttleone.system")
router = APIRouter(tags=["system"])


class HealthRead(BaseModel):
    status: Literal["ok"] = "ok"


class MetaRead(BaseModel):
    environment: Environment
    data_mode: DataMode


@router.get("/health", summary="프로세스 상태")
async def health() -> HealthRead:
    return HealthRead()


@router.get(
    "/health/ready", summary="DB를 포함한 준비 상태", responses={503: {"model": ErrorResponse}}
)
async def ready(session: SessionDep) -> HealthRead:
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("database not ready", extra={"fields": {"error": type(exc).__name__}})
        raise AppError(
            HTTPStatus.SERVICE_UNAVAILABLE, "NOT_READY", "데이터베이스에 연결할 수 없습니다."
        ) from exc
    return HealthRead()


@router.get("/meta", summary="실행 환경과 데이터 모드")
async def meta(settings: Annotated[Settings, Depends(get_settings)]) -> MetaRead:
    return MetaRead(environment=settings.environment, data_mode=settings.data_mode)
