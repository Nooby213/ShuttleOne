"""Invented products and prices for demo mode."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import KST
from app.modules.products.matching import assign_products
from app.modules.products.models import Listing, Offer, PricePoint, ProductCategory
from app.modules.sources.models import Source

SHOPS = ("demo-shop-a", "demo-shop-b")
# Title, category, option, strung, price at each shop (None: not sold there).
CATALOG: tuple[
    tuple[str, ProductCategory, str, bool | None, tuple[int | None, int | None]], ...
] = (
    ("스매시 88 프로 선수용", ProductCategory.RACKET, "4U", False, (219_000, 205_000)),
    ("스매시 88 프로 선수용", ProductCategory.RACKET, "3U", False, (219_000, 229_000)),
    ("스매시 88 게임", ProductCategory.RACKET, "4U 블루", False, (119_000, 124_000)),
    ("드롭 70 가벼운", ProductCategory.RACKET, "5U", True, (89_000, None)),
    ("드롭 70 라이트", ProductCategory.RACKET, "", None, (None, 79_000)),
    ("랠리 65 스트링", ProductCategory.STRING, "10m", None, (9_000, 8_500)),
    ("랠리 65 스트링", ProductCategory.STRING, "200m", None, (125_000, 119_000)),
    ("페더 300 셔틀콕", ProductCategory.SHUTTLECOCK, "1타 12개입", None, (28_000, 29_500)),
)
# Days ago and the price then, as a percentage of today's.
CHANGES = (((90, 100), (55, 92), (30, 100)), ((90, 108), (70, 100), (40, 95), (12, 100)))


async def load_prices(session: AsyncSession, today: date) -> None:
    now = datetime.combine(today, time(0), KST)
    for number, code in enumerate(SHOPS):
        source_id = (await session.scalars(select(Source.id).where(Source.code == code))).one()
        await session.execute(delete(Listing).where(Listing.source_id == source_id))
        listings: dict[str, Listing] = {}
        for title, category, option, strung, prices in CATALOG:
            price = prices[number]
            if price is None:
                continue
            listing = listings.get(title)
            if listing is None:
                listing = Listing(
                    source_id=source_id,
                    external_id=str(len(listings) + 1),
                    category=category,
                    title=f"[데모] {title}",
                    url=f"https://demo.invalid/{code}/{len(listings) + 1}",
                    shown_price=price,
                    shown_sold_out=False,
                    brand_label="[데모]",
                    list_price=price * 5 // 4 // 1000 * 1000,
                    # One of the shops does not say what shipping costs, as happens in reality.
                    shipping_fee=3_000 if number else None,
                    free_shipping_from=50_000,
                    observed_at=now,
                )
                listings[title] = listing
            offer = Offer(
                option_label=option, strung=strung, price=price, in_stock=True, observed_at=now
            )
            listing.offers.append(offer)
            session.add(listing)
            await session.flush()
            session.add_all(
                PricePoint(
                    offer_id=offer.id,
                    observed_at=now - timedelta(days=days),
                    price=price * percent // 100_000 * 1000,
                    in_stock=True,
                )
                for days, percent in CHANGES[number]
            )
        await session.flush()
        await assign_products(session, source_id, synthetic=True)
