"""create regions and sources"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "regions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("short_name", sa.String(length=20), nullable=False),
        sa.Column("province_code", sa.String(length=10), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["regions.id"], name=op.f("fk_regions_parent_id_regions")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_regions")),
        sa.UniqueConstraint("code", name=op.f("uq_regions_code")),
    )
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("access_mode", sa.String(length=20), server_default="UNKNOWN", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "policy_status", sa.String(length=20), server_default="NOT_CHECKED", nullable=False
        ),
        sa.Column(
            "capabilities",
            postgresql.ARRAY(sa.String(length=40)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "allowlisted_hosts",
            postgresql.ARRAY(sa.String(length=255)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("poll_interval_seconds", sa.Integer(), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "NOT enabled OR policy_status = 'APPROVED'",
            name=op.f("ck_sources_enabled_needs_approval"),
        ),
        sa.CheckConstraint(
            "access_mode IN ('UNKNOWN', 'API', 'FEED', 'FILE', 'HTML', 'MANUAL')",
            name=op.f("ck_sources_access_mode_valid"),
        ),
        sa.CheckConstraint(
            "policy_status IN ('NOT_CHECKED', 'REQUESTED', 'APPROVED', 'REJECTED', 'EXPIRED')",
            name=op.f("ck_sources_policy_status_valid"),
        ),
        sa.CheckConstraint(
            "poll_interval_seconds IS NULL OR poll_interval_seconds > 0",
            name=op.f("ck_sources_poll_interval_positive"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sources")),
        sa.UniqueConstraint("code", name=op.f("uq_sources_code")),
    )


def downgrade() -> None:
    op.drop_table("sources")
    op.drop_table("regions")
