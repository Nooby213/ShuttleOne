"""add personal sources and district statistics"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "district_statistics",
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("province_label", sa.String(length=20), nullable=False),
        sa.Column("district_label", sa.String(length=40), nullable=False),
        sa.Column("region_id", sa.Uuid(), nullable=True),
        sa.Column("player_count", sa.Integer(), nullable=False),
        sa.Column("male_count", sa.Integer(), nullable=False),
        sa.Column("female_count", sa.Integer(), nullable=False),
        sa.Column("age_counts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("club_count", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "player_count = male_count + female_count",
            name=op.f("ck_district_statistics_counts_add_up"),
        ),
        sa.ForeignKeyConstraint(
            ["region_id"], ["regions.id"], name=op.f("fk_district_statistics_region_id_regions")
        ),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["dataset_releases.id"],
            name=op.f("fk_district_statistics_release_id_dataset_releases"),
        ),
        sa.PrimaryKeyConstraint(
            "release_id", "province_label", "district_label", name=op.f("pk_district_statistics")
        ),
    )
    op.add_column(
        "sources",
        sa.Column("usage_scope", sa.String(length=20), server_default="OPEN", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_sources_usage_scope_valid"), "sources", "usage_scope IN ('OPEN', 'PERSONAL')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_sources_usage_scope_valid"), "sources")
    op.drop_column("sources", "usage_scope")
    op.drop_table("district_statistics")
