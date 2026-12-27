from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Subquery, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.modules.products.matching import read_query
from app.modules.products.models import Listing, Offer, PricePoint, Product
from app.modules.products.schemas import ProductFilter
from app.modules.sources.models import Source, UsageScope

# After a week without a successful run a price is no longer today's price.
STALE_AFTER = timedelta(days=7)


@dataclass(frozen=True)
class View:
    """Which products a request may see, and when it was made."""

    now: datetime
    synthetic: bool
    # Prices collected for the owner's own use stay on the owner's machine.
    personal: bool


def shipping(price: int, fee: int | None, free_from: int | None) -> int | None:
    """What shipping costs for one item at this price. None when the shop does not say."""
    return 0 if free_from is not None and price >= free_from else fee


def _total() -> ColumnElement[int]:
    free = Offer.price >= Listing.free_shipping_from
    return case((free, Offer.price), else_=Offer.price + Listing.shipping_fee)


def _visible(view: View) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [
        Offer.removed_at.is_(None),
        Listing.delisted_at.is_(None),
    ]
    if not view.personal:
        conditions.append(Source.usage_scope != UsageScope.PERSONAL)
    return conditions


def _summaries(filters: ProductFilter, view: View) -> Subquery:
    """One row for each product that matches everything but the brand."""
    available = and_(Offer.in_stock, Offer.observed_at >= view.now - STALE_AFTER)
    shops = func.count(func.distinct(Listing.source_id)).filter(available)
    statement = (
        select(
            Product.id,
            Product.name,
            Product.category,
            Product.brand,
            shops.label("shops"),
            func.min(_total()).filter(available).label("lowest"),
        )
        .join(Offer, Offer.product_id == Product.id)
        .join(Listing, Listing.id == Offer.listing_id)
        .join(Source, Source.id == Listing.source_id)
        .where(Product.is_synthetic.is_(view.synthetic), *_visible(view))
        .group_by(Product.id)
    )
    if filters.min_shops > 1:
        statement = statement.having(shops >= filters.min_shops)
    if filters.category:
        statement = statement.where(Product.category == filters.category)
    if q := (filters.q or "").strip():
        # "88d 프로" also finds "88 D PRO", because the model is compared the way offers are.
        brand, model_key = read_query(q)
        by_model = []
        if brand:
            by_model.append(Product.brand == brand)
        if model_key:
            by_model.append(Product.model_key.contains(model_key, autoescape=True))
        by_name = Product.name.icontains(q, autoescape=True)
        statement = statement.where(or_(by_name, and_(*by_model)) if by_model else by_name)
    return statement.subquery()


async def list_products(
    session: AsyncSession, filters: ProductFilter, view: View
) -> tuple[Sequence[Any], int, Sequence[Any]]:
    """One page, the number of matches on all pages, and the matches for each brand."""
    every = _summaries(filters, view)
    brands = (
        await session.execute(
            select(every.c.brand, func.count().label("products"))
            .group_by(every.c.brand)
            .order_by(func.count().desc(), every.c.brand)
        )
    ).all()
    total = sum(row.products for row in brands if filters.brand in (None, row.brand))
    order: list[ColumnElement[Any]] = [every.c.name, every.c.id]
    if filters.sort == "price":
        order.insert(0, every.c.lowest.asc().nulls_last())
    elif filters.sort == "shops":
        order.insert(0, every.c.shops.desc())
    page = select(every).order_by(*order).limit(filters.limit)
    if filters.brand:
        page = page.where(every.c.brand == filters.brand)
    rows = (await session.execute(page.offset((filters.page - 1) * filters.limit))).all()
    return rows, total, brands


async def get_product(session: AsyncSession, product_id: UUID, view: View) -> Product | None:
    return await session.scalar(
        select(Product).where(Product.id == product_id, Product.is_synthetic.is_(view.synthetic))
    )


async def get_offers(session: AsyncSession, product_id: UUID, view: View) -> Sequence[Offer]:
    return (
        await session.scalars(
            select(Offer)
            .join(Offer.listing)
            .join(Listing.source)
            .where(Offer.product_id == product_id, *_visible(view))
            .options(joinedload(Offer.listing).selectinload(Listing.source))
            .order_by(Offer.price, Offer.id)
        )
    ).all()


async def get_history(
    session: AsyncSession, offers: Sequence[Offer]
) -> dict[UUID, list[PricePoint]]:
    points: dict[UUID, list[PricePoint]] = {offer.id: [] for offer in offers}
    for point in await session.scalars(
        select(PricePoint)
        .where(PricePoint.offer_id.in_(points))
        .order_by(PricePoint.offer_id, PricePoint.observed_at)
    ):
        points[point.offer_id].append(point)
    return points
