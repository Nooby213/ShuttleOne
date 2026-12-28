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
    PriceHistory,
    PricePointRead,
    PriceSeries,
    ProductDetail,
    ProductFilter,
    ProductPageRead,
    ProductSummary,
)
from app.modules.products.variants import build_variants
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
        variants=build_variants(offers, view.now),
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
