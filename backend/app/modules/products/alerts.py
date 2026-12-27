"""Target prices: when one is reached, and that it is reported only once."""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.products import queries
from app.modules.products.models import PriceAlert, PriceAlertHit, Product
from app.modules.products.schemas import OfferRead, VariantKey, VariantRead
from app.modules.products.variants import build_variants


def find_variant(
    variants: Iterable[VariantRead], wanted: PriceAlert | VariantKey
) -> VariantRead | None:
    def key(item: PriceAlert | VariantKey | VariantRead) -> tuple[str | bool | None, ...]:
        return item.weight_class, item.grip_size, item.pack, item.strung

    return next((variant for variant in variants if key(variant) == key(wanted)), None)


def best_offer(variant: VariantRead | None) -> OfferRead | None:
    """The cheapest offer that can really be bought for a known price today."""
    usable = [
        offer
        for offer in (variant.offers if variant else [])
        if offer.total is not None and offer.in_stock and not offer.stale
    ]
    return min(usable, key=lambda offer: offer.total or 0, default=None)


async def current_variant(
    session: AsyncSession, alert: PriceAlert, view: queries.View
) -> VariantRead | None:
    offers = list(await queries.get_offers(session, alert.product_id, view))
    return find_variant(build_variants(offers, view.now), alert)


async def check_alerts(
    session: AsyncSession, now: datetime, *, synthetic: bool = False, only: UUID | None = None
) -> int:
    """Records a hit for every target that was reached or beaten since the last check.

    Safe to repeat: the same or a higher price is not reported again until the price has been above
    the target, or nothing could be bought, in between. The caller commits.
    """
    # Alerts exist only on the owner's machine, where personal sources may be shown.
    view = queries.View(now=now, synthetic=synthetic, personal=True)
    # Two shops can finish at once. The lock makes the second one see what the first reported.
    statement = (
        select(PriceAlert)
        .join(Product)
        .where(Product.is_synthetic.is_(synthetic))
        .order_by(PriceAlert.id)
        .with_for_update(of=PriceAlert)
        .execution_options(populate_existing=True)
    )
    if only:
        statement = statement.where(PriceAlert.id == only)
    hits = 0
    for alert in (await session.scalars(statement)).all():
        variant = await current_variant(session, alert, view)
        best = best_offer(variant)
        if best is None or best.total is None or best.total > alert.target_price:
            # Prices that are only old say nothing about today, so they do not end anything.
            if variant is None or any(not offer.stale for offer in variant.offers):
                alert.notified_total = None
        elif alert.notified_total is None or best.total < alert.notified_total:
            alert.notified_total = best.total
            session.add(
                PriceAlertHit(alert_id=alert.id, offer_id=best.id, total=best.total, reached_at=now)
            )
            hits += 1
    await session.flush()
    return hits
