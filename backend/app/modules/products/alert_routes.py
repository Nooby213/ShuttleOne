"""Target prices of the owner of this copy. Served like /admin, because there is no login yet."""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import SessionDep
from app.core.errors import AppError, ErrorResponse
from app.modules.admin.routes import require_local_caller
from app.modules.products import queries
from app.modules.products.alerts import best_offer, check_alerts, current_variant, find_variant
from app.modules.products.models import (
    Listing,
    Offer,
    PriceAlert,
    PriceAlertHit,
    Product,
    ProductCategory,
)
from app.modules.products.routes import ViewDep
from app.modules.products.schemas import (
    PriceAlertHitRead,
    PriceAlertList,
    PriceAlertRead,
    PriceAlertWrite,
    UnseenCount,
)
from app.modules.products.variants import build_variants
from app.modules.sources.models import Source

router = APIRouter(
    prefix="/price-alerts",
    tags=["price-alerts"],
    dependencies=[Depends(require_local_caller)],
    responses={403: {"model": ErrorResponse}},
)


async def _unseen(session: AsyncSession, alert_id: UUID) -> PriceAlertHitRead | None:
    row = (
        await session.execute(
            select(PriceAlertHit, Offer.option_label, Listing.url, Source.name)
            .join(Offer, Offer.id == PriceAlertHit.offer_id)
            .join(Listing, Listing.id == Offer.listing_id)
            .join(Source, Source.id == Listing.source_id)
            .where(PriceAlertHit.alert_id == alert_id, PriceAlertHit.seen_at.is_(None))
            .order_by(PriceAlertHit.reached_at.desc(), PriceAlertHit.total)
            .limit(1)
        )
    ).one_or_none()
    if row is None:
        return None
    hit, option_label, url, shop = row
    return PriceAlertHitRead(
        id=hit.id,
        total=hit.total,
        shop=shop,
        url=url,
        option_label=option_label,
        reached_at=hit.reached_at,
    )


async def _read(session: AsyncSession, alert: PriceAlert, view: queries.View) -> PriceAlertRead:
    variant = await current_variant(session, alert, view)
    return PriceAlertRead(
        id=alert.id,
        product_id=alert.product_id,
        product_name=alert.product.name,
        category=ProductCategory(alert.product.category),
        weight_class=alert.weight_class,
        grip_size=alert.grip_size,
        pack=alert.pack,
        strung=alert.strung,
        target_price=alert.target_price,
        sold=variant is not None,
        best=best_offer(variant),
        hit=await _unseen(session, alert.id),
    )


@router.get("", summary="목표 가격 목록")
async def list_alerts(session: SessionDep, view: ViewDep) -> PriceAlertList:
    alerts = await session.scalars(
        select(PriceAlert)
        .join(PriceAlert.product)
        .where(Product.is_synthetic.is_(view.synthetic))
        .options(joinedload(PriceAlert.product))
        .order_by(PriceAlert.created_at.desc(), PriceAlert.id)
    )
    return PriceAlertList(items=[await _read(session, alert, view) for alert in alerts.all()])


@router.get("/unseen", summary="확인하지 않은 알림 수")
async def count_unseen(session: SessionDep, view: ViewDep) -> UnseenCount:
    count = await session.scalar(
        select(func.count(func.distinct(PriceAlertHit.alert_id)))
        .join(PriceAlert, PriceAlert.id == PriceAlertHit.alert_id)
        .join(Product, Product.id == PriceAlert.product_id)
        .where(PriceAlertHit.seen_at.is_(None), Product.is_synthetic.is_(view.synthetic))
    )
    return UnseenCount(count=count or 0)


@router.put(
    "",
    summary="옵션 하나에 목표 가격 정하기",
    description="같은 옵션에 이미 있으면 가격만 바꾼다. 지금 가격이 목표 이하면 바로 알린다.",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def set_alert(body: PriceAlertWrite, session: SessionDep, view: ViewDep) -> PriceAlertRead:
    product = await queries.get_product(session, body.product_id, view)
    offers = list(await queries.get_offers(session, body.product_id, view)) if product else []
    if find_variant(build_variants(offers, view.now), body) is None:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "상품의 옵션을 찾을 수 없습니다.")
    values = body.model_dump()
    statement = insert(PriceAlert).values(**values)
    changed = PriceAlert.target_price != statement.excluded.target_price
    alert_id = (
        await session.execute(
            statement.on_conflict_do_update(
                constraint="uq_price_alerts_variant",
                set_={
                    "target_price": statement.excluded.target_price,
                    "notified_total": case((changed, None), else_=PriceAlert.notified_total),
                },
            ).returning(PriceAlert.id)
        )
    ).scalar_one()
    # What was reported for a higher target than this one no longer holds.
    await session.execute(
        update(PriceAlertHit)
        .where(
            PriceAlertHit.alert_id == alert_id,
            PriceAlertHit.seen_at.is_(None),
            PriceAlertHit.total > body.target_price,
        )
        .values(seen_at=datetime.now(UTC))
    )
    await check_alerts(session, view.now, synthetic=view.synthetic, only=alert_id)
    await session.commit()
    alert = await session.get_one(PriceAlert, alert_id, options=[joinedload(PriceAlert.product)])
    return await _read(session, alert, view)


@router.post(
    "/hits/{hit_id}/seen",
    status_code=204,
    summary="알림 확인",
    description="같은 목표 가격의 이전 알림도 함께 확인한 것으로 바꾼다.",
    responses={404: {"model": ErrorResponse}},
)
async def mark_seen(hit_id: UUID, session: SessionDep) -> None:
    hit = await session.get(PriceAlertHit, hit_id)
    if hit is None:
        raise AppError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "알림을 찾을 수 없습니다.")
    await session.execute(
        update(PriceAlertHit)
        .where(
            PriceAlertHit.alert_id == hit.alert_id,
            PriceAlertHit.seen_at.is_(None),
            # A newer one that arrived while the page was open stays unseen.
            PriceAlertHit.reached_at <= hit.reached_at,
        )
        .values(seen_at=datetime.now(UTC))
    )
    await session.commit()


@router.delete("/{alert_id}", status_code=204, summary="목표 가격 지우기")
async def delete_alert(alert_id: UUID, session: SessionDep) -> None:
    await session.execute(delete(PriceAlert).where(PriceAlert.id == alert_id))
    await session.commit()
