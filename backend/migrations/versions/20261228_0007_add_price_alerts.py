"""add price alerts"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "price_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("weight_class", sa.String(length=10), nullable=True),
        sa.Column("grip_size", sa.String(length=10), nullable=True),
        sa.Column("pack", sa.String(length=40), nullable=True),
        sa.Column("strung", sa.Boolean(), nullable=True),
        sa.Column("target_price", sa.Integer(), nullable=False),
        sa.Column("notified_total", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("target_price > 0", name=op.f("ck_price_alerts_target_price_positive")),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_price_alerts_product_id_products")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_alerts")),
        sa.UniqueConstraint(
            "product_id",
            "weight_class",
            "grip_size",
            "pack",
            "strung",
            name=op.f("uq_price_alerts_variant"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_table(
        "price_alert_hits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("offer_id", sa.Uuid(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("reached_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["alert_id"],
            ["price_alerts.id"],
            name=op.f("fk_price_alert_hits_alert_id_price_alerts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["offer_id"],
            ["offers.id"],
            name=op.f("fk_price_alert_hits_offer_id_offers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_alert_hits")),
    )
    op.create_index("ix_price_alert_hits_alert_id", "price_alert_hits", ["alert_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_price_alert_hits_alert_id", table_name="price_alert_hits")
    op.drop_table("price_alert_hits")
    op.drop_table("price_alerts")
