"""create tournaments"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("external_id", sa.String(length=200), nullable=False),
        sa.Column("origin_url", sa.Text(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "entity_type IN ('TOURNAMENT')", name=op.f("ck_source_records_entity_type_valid")
        ),
        sa.CheckConstraint(
            "origin_url ~ '^https?://'", name=op.f("ck_source_records_origin_url_http")
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name=op.f("fk_source_records_source_id_sources")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_records")),
        sa.UniqueConstraint(
            "source_id", "entity_type", "external_id", name=op.f("uq_source_records_source_id")
        ),
    )
    op.create_table(
        "tournaments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False),
        sa.Column("tournament_type", sa.String(length=20), nullable=True),
        sa.Column("region_id", sa.Uuid(), nullable=True),
        sa.Column("organizer", sa.String(length=200), nullable=True),
        sa.Column("venue", sa.String(length=200), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(length=40), server_default="Asia/Seoul", nullable=False),
        sa.Column("registration_open_on", sa.Date(), nullable=True),
        sa.Column("registration_close_on", sa.Date(), nullable=True),
        sa.Column("status_override", sa.String(length=20), nullable=True),
        sa.Column("registration_status_override", sa.String(length=20), nullable=True),
        sa.Column("rules_url", sa.Text(), nullable=True),
        sa.Column("canonical_url", sa.Text(), nullable=True),
        sa.Column(
            "capabilities",
            postgresql.ARRAY(sa.String(length=40)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "NOT is_synthetic OR starts_with(title, '[데모] ')",
            name=op.f("ck_tournaments_synthetic_is_labelled"),
        ),
        sa.CheckConstraint(
            "canonical_url ~ '^https?://'", name=op.f("ck_tournaments_canonical_url_http")
        ),
        sa.CheckConstraint(
            "registration_status_override IN ('NOT_OPEN', 'OPEN', 'CLOSED', 'UNKNOWN')",
            name=op.f("ck_tournaments_registration_status_valid"),
        ),
        sa.CheckConstraint("rules_url ~ '^https?://'", name=op.f("ck_tournaments_rules_url_http")),
        sa.CheckConstraint(
            "status_override IN ('UPCOMING', 'ONGOING', 'FINISHED', 'CANCELLED', 'UNKNOWN')",
            name=op.f("ck_tournaments_status_valid"),
        ),
        sa.CheckConstraint(
            "tournament_type IN ('AMATEUR', 'ELITE')",
            name=op.f("ck_tournaments_tournament_type_valid"),
        ),
        sa.CheckConstraint(
            "registration_open_on <= registration_close_on",
            name=op.f("ck_tournaments_registration_dates_ordered"),
        ),
        sa.CheckConstraint("start_date <= end_date", name=op.f("ck_tournaments_dates_ordered")),
        sa.ForeignKeyConstraint(
            ["region_id"], ["regions.id"], name=op.f("fk_tournaments_region_id_regions")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tournaments")),
    )
    op.create_index(
        "ix_tournaments_region_id_start_date",
        "tournaments",
        ["region_id", "start_date"],
        unique=False,
    )
    op.create_index(
        "ix_tournaments_start_date_id", "tournaments", ["start_date", "id"], unique=False
    )
    op.create_table(
        "divisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tournament_id", sa.Uuid(), nullable=False),
        sa.Column("discipline", sa.String(length=20), nullable=True),
        sa.Column("discipline_label", sa.String(length=60), nullable=False),
        sa.Column("age_group", sa.String(length=60), nullable=True),
        sa.Column("grade", sa.String(length=20), nullable=True),
        sa.Column("grade_label", sa.String(length=60), nullable=True),
        sa.Column("eligibility_text", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "discipline IN ('MS', 'WS', 'MD', 'WD', 'XD')",
            name=op.f("ck_divisions_discipline_valid"),
        ),
        sa.CheckConstraint(
            "grade IN ('S', 'A', 'B', 'C', 'D', 'BEGINNER')", name=op.f("ck_divisions_grade_valid")
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_divisions_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_divisions")),
    )
    op.create_index("ix_divisions_tournament_id", "divisions", ["tournament_id"], unique=False)
    op.create_table(
        "tournament_sources",
        sa.Column("source_record_id", sa.Uuid(), nullable=False),
        sa.Column("tournament_id", sa.Uuid(), nullable=False),
        sa.Column("priority", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["source_records.id"],
            name=op.f("fk_tournament_sources_source_record_id_source_records"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_tournament_sources_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("source_record_id", name=op.f("pk_tournament_sources")),
    )
    op.create_index(
        "ix_tournament_sources_tournament_id", "tournament_sources", ["tournament_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_tournament_sources_tournament_id", table_name="tournament_sources")
    op.drop_table("tournament_sources")
    op.drop_index("ix_divisions_tournament_id", table_name="divisions")
    op.drop_table("divisions")
    op.drop_index("ix_tournaments_start_date_id", table_name="tournaments")
    op.drop_index("ix_tournaments_region_id_start_date", table_name="tournaments")
    op.drop_table("tournaments")
    op.drop_table("source_records")
