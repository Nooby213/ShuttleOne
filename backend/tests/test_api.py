import json
import logging

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response

from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.main import create_app


def local_client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app), base_url="http://test")


def assert_error(response: Response, status: int, code: str) -> None:
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["request_id"] == response.headers["x-request-id"]


async def test_health_and_meta(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/health")).json() == {"status": "ok"}
    assert (await client.get("/api/v1/health/ready")).json() == {"status": "ok"}
    assert (await client.get("/api/v1/meta")).json() == {
        "environment": "test",
        "data_mode": "demo",
    }


async def test_ready_reports_unreachable_database(settings: Settings) -> None:
    broken = settings.model_copy(
        update={"database_url": "postgresql+psycopg://nobody:secret-value@127.0.0.1:1/none"}
    )
    async with local_client(create_app(broken)) as client:
        response = await client.get("/api/v1/health/ready")
        assert (await client.get("/api/v1/health")).status_code == 200
    assert_error(response, 503, "NOT_READY")
    assert "secret-value" not in response.text


async def test_regions_are_listed_in_display_order(client: AsyncClient) -> None:
    items = (await client.get("/api/v1/regions")).json()["items"]
    assert len(items) == 16
    assert items[0] == {"code": "seoul", "name": "서울특별시", "short_name": "서울"}
    assert items[-1]["code"] == "jeju"


async def test_unknown_path_and_method_use_error_envelope(client: AsyncClient) -> None:
    assert_error(await client.get("/api/v1/nope"), 404, "NOT_FOUND")
    response = await client.post("/api/v1/regions")
    assert_error(response, 405, "METHOD_NOT_ALLOWED")
    assert response.headers["allow"] == "GET"


async def test_validation_error_does_not_echo_input(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/probe")
    async def probe(count: int) -> int:
        return count

    async with local_client(app) as client:
        response = await client.get("/probe", params={"count": "private-text"})
    assert_error(response, 422, "VALIDATION_ERROR")
    assert "query.count" in response.text
    assert "private-text" not in response.text


async def test_unhandled_error_hides_details(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("internal detail")

    async with local_client(app) as client:
        response = await client.get("/boom")
    assert_error(response, 500, "INTERNAL_ERROR")
    assert "internal detail" not in response.text


@pytest.mark.parametrize(
    ("supplied", "kept"), [("trace-12345678", True), ("bad id\twith spaces", False), ("x", False)]
)
async def test_request_id_is_kept_only_when_safe(
    client: AsyncClient, supplied: str, kept: bool
) -> None:
    response = await client.get("/api/v1/health", headers={"X-Request-ID": supplied})
    assert (response.headers["x-request-id"] == supplied) is kept


def test_log_lines_are_json() -> None:
    record = logging.LogRecord("shuttleone", logging.INFO, "", 0, "요청", None, None)
    record.fields = {"status": 200}
    entry = json.loads(JsonFormatter().format(record))
    assert entry["message"] == "요청"
    assert entry["status"] == 200
    assert entry["timestamp"].endswith("+00:00")
