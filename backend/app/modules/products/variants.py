"""Groups the offers of a product by option, so that only equal ones are compared."""

from datetime import datetime

from app.modules.products import queries
from app.modules.products.models import Offer
from app.modules.products.schemas import OfferRead, VariantRead


def build_variants(offers: list[Offer], now: datetime) -> list[VariantRead]:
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
