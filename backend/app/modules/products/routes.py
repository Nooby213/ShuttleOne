from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.config import Environment, Settings, get_settings
from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse
from app.modules.products import queries
from app.modules.products.matching import brand_name
from app.modules.products.models import Offer, Product, ProductCategory
from app.modules.products.schemas import (
    BrandCount,
    OfferRead,
    PriceHistory,
    PricePointRead,
    PriceSeries,
    ProductDetail,
    ProductFilter,
    ProductPageRead,
    ProductSummary,
    VariantRead,
)
from app.modules.tournaments.routes import SyntheticDep

router = APIRouter(prefix="/products", tags=["products"])


def get_view(
    synthetic: SyntheticDep, settings: Annotated[Settings, Depends(get_settings)]
) -> queries.View:
    return queries.View(
        now=datetime.now(UTC),
        synthetic=synthetic,
        personal=settings.environment in (Environment.LOCAL, Environment.TEST),
    )


ViewDep = Annotated[queries.View, Depends(get_view)]


def _mode(view: queries.View) -> Literal["DEMO", "LIVE"]:
    return "DEMO" if view.synthetic else "LIVE"


@router.get(
    "",
    summary="상품 목록",
    description="가격은 정해진 주기로 모은 것이며, 요청할 때 쇼핑몰에 접속하지 않는다.",
    responses={422: {"model": ErrorResponse}},
)
async def list_products(
    session: SessionDep, view: ViewDep, filters: Annotated[ProductFilter, Query()]
) -> ProductPageRead:
    rows, total, brands = await queries.list_products(session, filters, view)
    return ProductPageRead(
        items=[
            ProductSummary(
                id=row.id,
                name=row.name,
                category=ProductCategory(row.category),
                data_mode=_mode(view),
                shop_count=row.shops,
                lowest_total=row.lowest,
            )
            for row in rows
        ],
        total=total,
        brands=[
            BrandCount(code=row.brand, name=brand_name(row.brand), count=row.products)
            for row in brands
        ],
    )


async def _load(
    session: SessionDep, view: queries.View, product_id: UUID
) -> tuple[Product, list[Offer]]:
    product = await queries.get_product(session, product_id, view)
    offers = list(await queries.get_offers(session, product_id, view)) if product else []
    if product is None or not offers:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "상품을 찾을 수 없습니다.")
    return product, offers


def _variants(offers: list[Offer], now: datetime) -> list[VariantRead]:
    """Only offers with the same stated options share a lowest price."""
    grips: dict[str | None, set[str]] = {}
    for offer in offers:
        if offer.grip_size:
            grips.setdefault(offer.weight_class, set()).add(offer.grip_size)

    def grip(offer: Offer) -> str | None:
        # Many shops do not name the grip. It only separates offers when there are two to choose
        # from. Otherwise it would keep every shop that names it out of the comparison.
        return offer.grip_size if len(grips.get(offer.weight_class, ())) > 1 else None

    groups: dict[tuple[str, str, str, str], list[Offer]] = {}
    for offer in offers:
        key = (offer.weight_class, grip(offer), offer.pack, offer.strung)
        # Unknown options come last.
        order = ["~" if value is None else str(value) for value in key]
        groups.setdefault((order[0], order[1], order[2], order[3]), []).append(offer)
    variants = []
    for _, group in sorted(groups.items()):
        rows = [_offer(offer, now) for offer in group]
        usable = [row for row in rows if row.total and row.in_stock and not row.stale]
        # The only price is not the lowest one: there is nothing to compare it with.
        if len({row.shop for row in usable}) > 1:
            lowest = min(row.total or 0 for row in usable)
            for row in usable:
                row.lowest = row.total == lowest
        rows.sort(
            key=lambda row: (not row.lowest, not row.in_stock, row.stale, row.total or row.price)
        )
        variants.append(
            VariantRead(
                weight_class=group[0].weight_class,
                grip_size=grip(group[0]),
                pack=group[0].pack,
                strung=group[0].strung,
                offers=rows,
            )
        )
    return variants


def _offer(offer: Offer, now: datetime) -> OfferRead:
    listing = offer.listing
    fee = queries.shipping(offer.price, listing.shipping_fee, listing.free_shipping_from)
    return OfferRead(
        id=offer.id,
        shop=listing.source.name,
        title=listing.title,
        url=listing.url,
        option_label=offer.option_label,
        color=offer.color,
        price=offer.price,
        # Some shops state a price before discount that is not higher.
        list_price=listing.list_price
        if listing.list_price and listing.list_price > offer.price
        else None,
        shipping_fee=fee,
        total=None if fee is None else offer.price + fee,
        in_stock=offer.in_stock,
        stale=offer.observed_at < now - queries.STALE_AFTER,
        lowest=False,
        observed_at=offer.observed_at,
    )


@router.get(
    "/{product_id}",
    summary="상품의 옵션별 가격",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_product(product_id: UUID, session: SessionDep, view: ViewDep) -> ProductDetail:
    product, offers = await _load(session, view, product_id)
    return ProductDetail(
        id=product.id,
        name=product.name,
        category=ProductCategory(product.category),
        data_mode=_mode(view),
        variants=_variants(offers, view.now),
    )


@router.get(
    "/{product_id}/prices",
    summary="상품의 가격 변동",
    description="실제로 확인한 가격만 담는다. 사이의 값을 추정하지 않는다.",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def get_prices(product_id: UUID, session: SessionDep, view: ViewDep) -> PriceHistory:
    _, offers = await _load(session, view, product_id)
    history = await queries.get_history(session, offers)
    return PriceHistory(
        items=[
            PriceSeries(
                offer_id=offer.id,
                last_observed_at=offer.observed_at,
                points=[
                    PricePointRead(
                        observed_at=point.observed_at, price=point.price, in_stock=point.in_stock
                    )
                    for point in history[offer.id]
                ],
            )
            for offer in offers
        ]
    )
