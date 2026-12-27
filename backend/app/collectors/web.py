"""What the collectors of provider pages share."""

from collections.abc import Awaitable, Callable, Iterable

from bs4 import BeautifulSoup, Tag
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import NormalizedTournament, RawItem
from app.collectors.http import SourceClient, UnexpectedFormat
from app.collectors.pipeline import Counts, Sleep, run_logged, store_all
from app.modules.sources.models import CollectionRun, Source


async def collect_pages(
    session: AsyncSession,
    source_code: str,
    fetch: Callable[[SourceClient], Awaitable[list[RawItem]]],
    normalize: Callable[[RawItem], NormalizedTournament],
    client: SourceClient | None,
    sleep: Sleep,
) -> CollectionRun:
    async def work(source: Source) -> tuple[Counts, int]:
        async with client or SourceClient(source.allowlisted_hosts, sleep=sleep) as http:
            items = await fetch(http)
        counts = await store_all(session, source_code, normalize, source.id, items)
        if items and counts.failed == len(items):
            raise UnexpectedFormat("no item could be read")
        return counts, http.retries

    return await run_logged(session, source_code, work)


def soup(content: bytes) -> BeautifulSoup:
    return BeautifulSoup(content, "html.parser")


def text(tag: Tag | None) -> str:
    """The visible text with single spaces, or an empty string."""
    return " ".join(tag.get_text(" ").split()) if tag else ""


def texts(tags: Iterable[Tag]) -> list[str]:
    return [text(tag) for tag in tags]
