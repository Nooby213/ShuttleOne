from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, one_of
from app.modules.sources.models import Source


class ProductCategory(StrEnum):
    RACKET = "RACKET"
    STRING = "STRING"
    SHUTTLECOCK = "SHUTTLECOCK"


class Product(Base):
    """One model of one brand. Shops write names differently, so the key decides, not the name."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("is_synthetic", "category", "brand", "model_key"),
        CheckConstraint(one_of("category", ProductCategory), name="category_valid"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    category: Mapped[str] = mapped_column(String(20))
    brand: Mapped[str] = mapped_column(String(60))
    model_key: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(200))
    is_synthetic: Mapped[bool] = mapped_column(server_default=false())

    offers: Mapped[list["Offer"]] = relationship(back_populates="product")


class Listing(Base):
    """A product page at one shop."""

    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id"),
        CheckConstraint(one_of("category", ProductCategory), name="category_valid"),
        CheckConstraint("url ~ '^https?://'", name="url_http"),
        CheckConstraint("shown_price >= 0", name="shown_price_not_negative"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"))
    external_id: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(Text)
    # What the shop's list showed last. A difference here is why a page is read again soon.
    shown_price: Mapped[int]
    shown_sold_out: Mapped[bool]
    brand_label: Mapped[str | None] = mapped_column(String(100))
    # The price before discount, as the shop states it.
    list_price: Mapped[int | None]
    # Null when the shop does not say on the page.
    shipping_fee: Mapped[int | None]
    free_shipping_from: Mapped[int | None]
    # When the product page itself was read. Null until then, and the listing has no offers yet.
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set while the shop's list no longer contains it.
    delisted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    source: Mapped[Source] = relationship()
    offers: Mapped[list["Offer"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan"
    )


class Offer(Base):
    """One option of a listing that can be bought, at its own price."""

    __tablename__ = "offers"
    __table_args__ = (
        UniqueConstraint(
            "listing_id", "option_label", "strung", postgresql_nulls_not_distinct=True
        ),
        CheckConstraint("price > 0", name="price_positive"),
        Index("ix_offers_product_id", "product_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    listing_id: Mapped[UUID] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    # Null only until the matching has run.
    product_id: Mapped[UUID | None] = mapped_column(ForeignKey("products.id"))
    # As the shop wrote it, without choices that do not make another product. Can be empty.
    option_label: Mapped[str] = mapped_column(String(300))
    # Rackets: whether the price includes stringing. Null when the shop does not say.
    strung: Mapped[bool | None]
    # Read from the title and the option. Null means not stated, never "the usual one".
    weight_class: Mapped[str | None] = mapped_column(String(10))
    grip_size: Mapped[str | None] = mapped_column(String(10))
    pack: Mapped[str | None] = mapped_column(String(40))
    color: Mapped[str | None] = mapped_column(String(100))
    price: Mapped[int]
    in_stock: Mapped[bool]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Set while the shop no longer offers this option.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    listing: Mapped[Listing] = relationship(back_populates="offers")
    product: Mapped[Product | None] = relationship(back_populates="offers")


class PricePoint(Base):
    """A price or stock status that differed from the one seen before. Only real observations."""

    __tablename__ = "price_history"
    __table_args__ = (CheckConstraint("price > 0", name="price_positive"),)

    offer_id: Mapped[UUID] = mapped_column(
        ForeignKey("offers.id", ondelete="CASCADE"), primary_key=True
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    price: Mapped[int]
    in_stock: Mapped[bool]


class PriceAlert(Base):
    """A price the owner waits for, on one variant of a product.

    There are no accounts yet, so there is one owner: whoever runs this copy. The options are those
    of the variant when it was chosen. Null means "not stated" here too, never "any".
    """

    __tablename__ = "price_alerts"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "weight_class",
            "grip_size",
            "pack",
            "strung",
            name="uq_price_alerts_variant",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("target_price > 0", name="target_price_positive"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"))
    weight_class: Mapped[str | None] = mapped_column(String(10))
    grip_size: Mapped[str | None] = mapped_column(String(10))
    pack: Mapped[str | None] = mapped_column(String(40))
    strung: Mapped[bool | None]
    # Compared with the price including shipping.
    target_price: Mapped[int]
    # The lowest price already reported since the target was reached. Null while it is not reached.
    notified_total: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship()


class PriceAlertHit(Base):
    """One notification: an offer that could be bought at the target price or less."""

    __tablename__ = "price_alert_hits"
    __table_args__ = (Index("ix_price_alert_hits_alert_id", "alert_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    alert_id: Mapped[UUID] = mapped_column(ForeignKey("price_alerts.id", ondelete="CASCADE"))
    offer_id: Mapped[UUID] = mapped_column(ForeignKey("offers.id", ondelete="CASCADE"))
    total: Mapped[int]
    reached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
