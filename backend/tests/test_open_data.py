"""The portal is played by a fake. Every number here is invented; no test touches the network."""

from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import TransientFetchError
from app.collectors.http import HostNotAllowed, ResponseRejected, SourceClient
from app.collectors.open_data import SOURCE_CODE, collect_registrations
from app.collectors.pipeline import SourceNotAllowed
from app.modules.players.models import AthleteStatistic
from app.modules.regions.models import Region
from app.modules.sources.models import CollectionRun, DatasetRelease, Source

HEADER = "경기인구분,연도,시도,종목,남자,여자,계"
ROWS = [
    "선수,2026,광주,배드민턴,3,2,5",
    "선수,2026,전남,배드민턴,4,4,8",
    "선수,2026,시도없음,배드민턴,1,0,1",
    "지도자,2026,서울,배드민턴,1,1,2",
    "선수,2026,서울,배구,9,9,18",
]


class Portal:
    def __init__(self) -> None:
        self.modified = "2026-10-22"
        self.header = HEADER
        self.rows = list(ROWS)
        self.captcha = False
        self.failures = 0
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.failures:
            self.failures -= 1
            raise httpx.ReadError("reset")
        path = request.url.path
        self.paths.append(path)
        answers: dict[str, Callable[[], httpx.Response]] = {
            "/catalog/15175270/fileData.json": lambda: httpx.Response(
                200, json={"dateModified": self.modified}
            ),
            "/data/15175270/fileData.do": lambda: httpx.Response(
                200, text="fileDetailObj.fn_fileDataDown('15175270', 'uddi:0a-1b', '','1', '1')"
            ),
            "/tcs/dss/selectFileDataDownload.do": lambda: httpx.Response(
                200,
                json={
                    "atchFileId": "FILE_1",
                    "fileDetailSn": 1,
                    "dataSetFileDetailInfo": {"dataNm": "통계"},
                },
            ),
            "/cmm/cmm/check-limit.json": lambda: httpx.Response(
                200, json={"needCaptcha": self.captcha}
            ),
            "/cmm/cmm/fileDownload.do": lambda: httpx.Response(
                200, content="\r\n".join([self.header, *self.rows]).encode("cp949")
            ),
        }
        return answers[path]()

    @property
    def downloads(self) -> int:
        return self.paths.count("/cmm/cmm/fileDownload.do")


async def no_sleep(_: float) -> None:
    pass


def client_for(handler: Any, hosts: list[str] | None = None) -> SourceClient:
    return SourceClient(
        hosts or ["www.data.go.kr"], sleep=no_sleep, transport=httpx.MockTransport(handler)
    )


async def run(session: AsyncSession, portal: Portal) -> CollectionRun:
    return await collect_registrations(session, client_for(portal))


def counts(run: CollectionRun) -> tuple[str, int, int, int, int]:
    return run.status, run.created, run.updated, run.unchanged, run.failed


async def total(session: AsyncSession) -> int:
    return await session.scalar(select(func.sum(AthleteStatistic.person_count))) or 0


async def test_only_badminton_is_stored_with_its_original_region(session: AsyncSession) -> None:
    assert counts(await run(session, Portal())) == ("SUCCEEDED", 4, 0, 0, 0)
    found = await session.execute(
        select(AthleteStatistic.region_label, Region.code)
        .outerjoin(Region, Region.id == AthleteStatistic.region_id)
        .where(AthleteStatistic.category == "PLAYER")
        .order_by(AthleteStatistic.region_label)
    )
    assert [tuple(row) for row in found] == [
        ("광주", "jeonnam-gwangju"),
        ("시도없음", None),
        ("전남", "jeonnam-gwangju"),
    ]


async def test_an_unchanged_date_downloads_nothing(session: AsyncSession) -> None:
    portal = Portal()
    await run(session, portal)
    assert counts(await run(session, portal)) == ("SUCCEEDED", 0, 0, 4, 0)
    assert portal.downloads == 1


async def test_a_new_date_with_the_same_file_changes_nothing(session: AsyncSession) -> None:
    portal = Portal()
    await run(session, portal)
    portal.modified = "2026-11-01"
    assert counts(await run(session, portal)) == ("SUCCEEDED", 0, 0, 4, 0)
    assert counts(await run(session, portal)) == ("SUCCEEDED", 0, 0, 4, 0)
    assert portal.downloads == 2
    assert await session.scalar(select(func.count()).select_from(DatasetRelease)) == 1


async def test_a_new_release_updates_only_what_changed(session: AsyncSession) -> None:
    portal = Portal()
    await run(session, portal)
    portal.modified = "2027-10-22"
    portal.rows[0] = "선수,2026,광주,배드민턴,5,2,7"
    portal.rows.append("선수,2027,광주,배드민턴,1,1,2")
    assert counts(await run(session, portal)) == ("SUCCEEDED", 1, 1, 3, 0)
    assert await total(session) == 16 + 2 + 2


@pytest.mark.parametrize("change", ["columns", "captcha", "shrunk", "gone"])
async def test_a_surprise_fails_and_keeps_the_stored_numbers(
    session: AsyncSession, change: str
) -> None:
    portal = Portal()
    await run(session, portal)
    portal.modified = "2027-10-22"
    if change == "columns":
        portal.header = HEADER.replace("시도", "종별")
    elif change == "captcha":
        portal.captcha = True
    elif change == "shrunk":
        portal.rows = ROWS[:2]
    else:
        portal.rows = ROWS[4:]
    failed = await run(session, portal)
    assert counts(failed) == ("FAILED", 0, 0, 0, 0)
    assert failed.error_class == ("CaptchaRequired" if change == "captcha" else "UnexpectedFormat")
    assert portal.downloads == (1 if change == "captcha" else 2)
    assert await total(session) == 16


async def test_untrustworthy_rows_are_counted_and_left_out(session: AsyncSession) -> None:
    portal = Portal()
    portal.rows += [
        "선수,2025,서울,배드민턴,3,3,7",
        "선수,2025,평양,배드민턴,1,1,2",
        "선수,2026,광주,배드민턴,9,9,18",
        "심판,2025,서울,배드민턴,1,1,2",
        "선수,2025,부산,배드민턴,,1,1",
    ]
    assert counts(await run(session, portal)) == ("PARTIAL", 4, 0, 0, 5)
    assert await total(session) == 16


async def test_a_dropped_connection_is_tried_again(session: AsyncSession) -> None:
    portal = Portal()
    portal.failures = 2
    retried = await run(session, portal)
    assert (retried.status, retried.retries) == ("SUCCEEDED", 2)


async def test_a_disabled_source_is_never_contacted(session: AsyncSession) -> None:
    await session.execute(update(Source).where(Source.code == SOURCE_CODE).values(enabled=False))
    portal = Portal()
    with pytest.raises(SourceNotAllowed):
        await run(session, portal)
    assert portal.paths == []


async def test_client_stays_on_allowed_hosts_and_gives_up_on_refusals() -> None:
    requests: list[httpx.Request] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        status = {"/moved": 302, "/busy": 503}.get(request.url.path, 403)
        return httpx.Response(status, headers={"Location": "https://evil.example/"})

    async with client_for(refuse) as client:
        for url in ("https://evil.example/", "http://www.data.go.kr/"):
            with pytest.raises(HostNotAllowed):
                await client.get(url)
        assert requests == []
        for path in ("moved", "forbidden"):
            with pytest.raises(ResponseRejected):
                await client.get(f"https://www.data.go.kr/{path}")
        assert len(requests) == 2
        with pytest.raises(TransientFetchError):
            await client.get("https://www.data.go.kr/busy")
        assert len(requests) == 5
