"""add products and prices"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("brand", sa.String(length=60), nullable=False),
        sa.Column("model_key", sa.String(length=200), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(
            "category IN ('RACKET', 'STRING', 'SHUTTLECOCK')",
            name=op.f("ck_products_category_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint(
            "is_synthetic", "category", "brand", "model_key", name=op.f("uq_products_is_synthetic")
        ),
    )
    op.create_table(
        "listings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("external_id", sa.String(length=40), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("shown_price", sa.Integer(), nullable=False),
        sa.Column("shown_sold_out", sa.Boolean(), nullable=False),
        sa.Column("brand_label", sa.String(length=100), nullable=True),
        sa.Column("list_price", sa.Integer(), nullable=True),
        sa.Column("shipping_fee", sa.Integer(), nullable=True),
        sa.Column("free_shipping_from", sa.Integer(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delisted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "category IN ('RACKET', 'STRING', 'SHUTTLECOCK')",
            name=op.f("ck_listings_category_valid"),
        ),
        sa.CheckConstraint("url ~ '^https?://'", name=op.f("ck_listings_url_http")),
        sa.CheckConstraint("shown_price >= 0", name=op.f("ck_listings_shown_price_not_negative")),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name=op.f("fk_listings_source_id_sources")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_listings")),
        sa.UniqueConstraint("source_id", "external_id", name=op.f("uq_listings_source_id")),
    )
    op.create_table(
        "offers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("option_label", sa.String(length=300), nullable=False),
        sa.Column("strung", sa.Boolean(), nullable=True),
        sa.Column("weight_class", sa.String(length=10), nullable=True),
        sa.Column("grip_size", sa.String(length=10), nullable=True),
        sa.Column("pack", sa.String(length=40), nullable=True),
        sa.Column("color", sa.String(length=100), nullable=True),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("in_stock", sa.Boolean(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("price > 0", name=op.f("ck_offers_price_positive")),
        sa.ForeignKeyConstraint(
            ["listing_id"],
            ["listings.id"],
            name=op.f("fk_offers_listing_id_listings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_offers_product_id_products")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_offers")),
        sa.UniqueConstraint(
            "listing_id",
            "option_label",
            "strung",
            name=op.f("uq_offers_listing_id"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index("ix_offers_product_id", "offers", ["product_id"], unique=False)
    op.create_table(
        "price_history",
        sa.Column("offer_id", sa.Uuid(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("in_stock", sa.Boolean(), nullable=False),
        sa.CheckConstraint("price > 0", name=op.f("ck_price_history_price_positive")),
        sa.ForeignKeyConstraint(
            ["offer_id"],
            ["offers.id"],
            name=op.f("fk_price_history_offer_id_offers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("offer_id", "observed_at", name=op.f("pk_price_history")),
    )


def downgrade() -> None:
    op.drop_table("price_history")
    op.drop_index("ix_offers_product_id", table_name="offers")
    op.drop_table("offers")
    op.drop_table("listings")
    op.drop_table("products")
