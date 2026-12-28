"""What the collectors of shops share: which pages to read, and how to store prices.

Personal use only. Images, descriptions and reviews are not kept.
"""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.collectors.base import TransientFetchError
from app.collectors.http import ResponseRejected, SourceClient, UnexpectedFormat
from app.collectors.pipeline import Counts, Sleep, run_logged
from app.modules.products.alerts import check_alerts
from app.modules.products.matching import assign_products
from app.modules.products.models import Listing, Offer, PricePoint, ProductCategory
from app.modules.sources.models import CollectionRun, Source

logger = logging.getLogger("shuttleone.collector")
INTERVAL_SECONDS = 3.0
# About twenty minutes of slow requests. What does not fit waits for the next run.
MAX_PAGES_PER_RUN = 300
REFRESH_AFTER = timedelta(hours=20)
MIN_SHARE_OF_LIST = 0.9
MIN_SHARE_OF_KNOWN = 0.5


@dataclass(frozen=True)
class ListedItem:
    """One entry of a shop's list."""

    external_id: str
    category: ProductCategory
    title: str
    price: int
    sold_out: bool


@dataclass(frozen=True)
class Option:
    """One combination the shop sells: option name to chosen value."""

    choices: tuple[tuple[str, str], ...]
    price: int
    in_stock: bool


@dataclass(frozen=True)
class ProductPage:
    title: str
    brand: str | None
    list_price: int | None
    shipping_fee: int | None
    free_shipping_from: int | None
    options: Sequence[Option] = field(default_factory=tuple)


@dataclass(frozen=True)
class Shop:
    source_code: str
    fetch_list: Callable[[SourceClient], Awaitable[list[ListedItem]]]
    product_url: Callable[[str], str]
    parse_product: Callable[[bytes], ProductPage]


_TRADE_IN = re.compile("보상")
STRING_CHOICE = re.compile("스트링|거트|줄")
# How tight the string is, a free gift and a second grip do not make another racket.
_EXTRA = re.compile(r"텐션|장력|사은품|그립(?!\s*(?:사이즈|두께|굵기))")
WITHOUT = re.compile("라켓만|안함|없이|없음|미작업")


def is_extra(name: str) -> bool:
    return bool(_EXTRA.search(name))


def sellable(options: Iterable[Option], category: str) -> dict[tuple[str, bool | None], Option]:
    """The options worth comparing, by label and whether the racket comes strung.

    Trade-in prices need an old racket, so they are left out. Which string and how tight does not
    make another racket: the cheapest one that can be bought stands for all of them.
    """
    found: dict[tuple[str, bool | None], Option] = {}
    for option in options:
        strung: bool | None = None
        kept = []
        usable = True
        for name, value in option.choices:
            if _TRADE_IN.search(name) or _TRADE_IN.search(value):
                usable &= bool(WITHOUT.search(value))
            elif category == ProductCategory.RACKET and is_extra(name):
                continue
            elif category == ProductCategory.RACKET and STRING_CHOICE.search(name):
                strung = not WITHOUT.search(value)
                # The string is chosen and paid for separately, so this is not the full price.
                usable &= "추가옵션" not in value
            else:
                kept.append(value)
        if not usable or option.price <= 0:
            continue
        key = (" / ".join(kept)[:300], strung)
        best = found.get(key)
        if best is None or (not option.in_stock, option.price) < (not best.in_stock, best.price):
            found[key] = option
    return found


async def collect_shop(
    session: AsyncSession,
    shop: Shop,
    client: SourceClient | None = None,
    *,
    sleep: Sleep = asyncio.sleep,
    now: datetime | None = None,
    max_pages: int = MAX_PAGES_PER_RUN,
) -> CollectionRun:
    """Reads the lists, then the product pages that are new, changed or longest unread."""
    now = now or datetime.now(UTC)

    async def work(source: Source) -> tuple[Counts, int]:
        web = client or SourceClient(
            source.allowlisted_hosts, sleep=sleep, interval=INTERVAL_SECONDS
        )
        async with web as http:
            items = await shop.fetch_list(http)
            waiting = await _store_list(session, shop, source.id, items, now)
            counts = Counts()
            for listing in waiting[:max_pages]:
                try:
                    page = shop.parse_product(await http.get(listing.url))
                    outcome = await _store_page(session, listing, page, now)
                except TransientFetchError:
                    # The shop is struggling. Keep what there is and leave it alone until later.
                    counts.failed += 1
                    break
                except (UnexpectedFormat, ResponseRejected, ValueError, KeyError) as exc:
                    counts.failed += 1
                    fields = {"source": shop.source_code, "error": type(exc).__name__}
                    logger.warning("product rejected", extra={"fields": fields})
                else:
                    setattr(counts, outcome, getattr(counts, outcome) + 1)
        if counts.failed and not (counts.created or counts.updated or counts.unchanged):
            raise UnexpectedFormat("no product could be read")
        await session.flush()
        await assign_products(session, source.id)
        if hits := await check_alerts(session, now):
            logger.info("target prices reached", extra={"fields": {"hits": hits}})
        return counts, http.retries

    return await run_logged(session, shop.source_code, work)


async def _store_list(
    session: AsyncSession, shop: Shop, source_id: UUID, items: list[ListedItem], now: datetime
) -> list[Listing]:
    """Updates the listings and returns those whose page should be read, most urgent first."""
    known = {
        listing.external_id: listing
        for listing in await session.scalars(
            select(Listing)
            .where(Listing.source_id == source_id)
            .options(selectinload(Listing.offers))
        )
    }
    listed = {item.external_id: item for item in items}
    active = sum(listing.delisted_at is None for listing in known.values())
    if len(listed) < active * MIN_SHARE_OF_KNOWN:
        raise UnexpectedFormat("too few products")
    for external_id, listing in known.items():
        if external_id not in listed and listing.delisted_at is None:
            listing.delisted_at = now

    urgent, stale = [], []
    for item in listed.values():
        listing = known.get(item.external_id) or Listing(
            source_id=source_id, external_id=item.external_id, offers=[]
        )
        session.add(listing)
        shown = (listing.title, listing.shown_price, listing.shown_sold_out)
        changed = shown != (item.title, item.price, item.sold_out) or listing.delisted_at
        if listing.observed_at is None or changed:
            urgent.append(listing)
        elif listing.observed_at <= now - REFRESH_AFTER:
            stale.append(listing)
        if listing.observed_at is not None and changed:
            # Even if this run ends first, the next one still sees that the page is out of date.
            listing.observed_at = min(listing.observed_at, now - REFRESH_AFTER)
        listing.category = item.category
        listing.title = item.title
        listing.url = shop.product_url(item.external_id)
        listing.shown_price = item.price
        listing.shown_sold_out = item.sold_out
        listing.delisted_at = None
    stale.sort(key=lambda listing: listing.observed_at or now)
    return urgent + stale


async def _store_page(
    session: AsyncSession, listing: Listing, page: ProductPage, now: datetime
) -> str:
    options = sellable(page.options, listing.category)
    if not options:
        raise UnexpectedFormat("no option with a price")
    outcome = "unchanged" if listing.observed_at else "created"
    listing.brand_label = page.brand
    listing.list_price = page.list_price
    listing.shipping_fee = page.shipping_fee
    listing.free_shipping_from = page.free_shipping_from
    listing.observed_at = now

    known = {(offer.option_label, offer.strung): offer for offer in listing.offers}
    for key, offer in known.items():
        if key not in options and offer.removed_at is None:
            offer.removed_at = now
            outcome = "updated"
    points = []
    for key, option in options.items():
        before = None
        if key in known:
            offer = known[key]
            before = (offer.price, offer.in_stock, offer.removed_at)
        else:
            offer = Offer(id=uuid4(), option_label=key[0], strung=key[1])
            listing.offers.append(offer)
        offer.price, offer.in_stock = option.price, option.in_stock
        offer.observed_at, offer.removed_at = now, None
        if before != (option.price, option.in_stock, None):
            points.append(
                PricePoint(
                    offer_id=offer.id,
                    observed_at=now,
                    price=option.price,
                    in_stock=option.in_stock,
                )
            )
            if outcome == "unchanged":
                outcome = "updated"
    await session.flush()
    session.add_all(points)
    return outcome


def won(value: str) -> int:
    """ "259,000원" to 259000."""
    found = re.search(r"\d[\d,]*", value)
    if found is None:
        raise UnexpectedFormat("price")
    return int(found[0].replace(",", ""))
