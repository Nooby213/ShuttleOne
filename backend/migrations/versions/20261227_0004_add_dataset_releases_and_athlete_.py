"""add dataset releases and athlete statistics"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dataset_releases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("modified_on", sa.Date(), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name=op.f("fk_dataset_releases_source_id_sources")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_releases")),
        sa.UniqueConstraint("source_id", "file_sha256", name=op.f("uq_dataset_releases_source_id")),
    )
    op.create_table(
        "athlete_statistics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("sport", sa.String(length=40), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("region_label", sa.String(length=40), nullable=False),
        sa.Column("region_id", sa.Uuid(), nullable=True),
        sa.Column("male_count", sa.Integer(), nullable=False),
        sa.Column("female_count", sa.Integer(), nullable=False),
        sa.Column("person_count", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "category IN ('PLAYER', 'COACH')", name=op.f("ck_athlete_statistics_category_valid")
        ),
        sa.CheckConstraint(
            "male_count >= 0 AND female_count >= 0 AND person_count = male_count + female_count",
            name=op.f("ck_athlete_statistics_counts_add_up"),
        ),
        sa.ForeignKeyConstraint(
            ["region_id"], ["regions.id"], name=op.f("fk_athlete_statistics_region_id_regions")
        ),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["dataset_releases.id"],
            name=op.f("fk_athlete_statistics_release_id_dataset_releases"),
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name=op.f("fk_athlete_statistics_source_id_sources")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_athlete_statistics")),
        sa.UniqueConstraint(
            "source_id",
            "sport",
            "category",
            "year",
            "region_label",
            name=op.f("uq_athlete_statistics_source_id"),
        ),
    )
    op.add_column("sources", sa.Column("policy_url", sa.Text(), nullable=True))
    op.add_column("sources", sa.Column("policy_checked_on", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("sources", "policy_checked_on")
    op.drop_column("sources", "policy_url")
    op.drop_table("athlete_statistics")
    op.drop_table("dataset_releases")
