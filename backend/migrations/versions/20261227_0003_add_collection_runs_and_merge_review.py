"""add collection runs and merge review"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("target", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_table(
        "collection_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unchanged", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("retries", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_class", sa.String(length=100), nullable=True),
        sa.CheckConstraint(
            "status IN ('RUNNING', 'SUCCEEDED', 'PARTIAL', 'FAILED', 'SKIPPED')",
            name=op.f("ck_collection_runs_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name=op.f("fk_collection_runs_source_id_sources")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collection_runs")),
    )
    op.create_index(
        "ix_collection_runs_source_id_started_at",
        "collection_runs",
        ["source_id", "started_at"],
        unique=False,
    )
    op.create_table(
        "merge_candidates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("first_id", sa.Uuid(), nullable=False),
        sa.Column("second_id", sa.Uuid(), nullable=False),
        sa.Column("title_similarity", sa.Integer(), nullable=False),
        sa.Column("same_venue", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="PENDING", nullable=False),
        sa.Column("merged_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED')",
            name=op.f("ck_merge_candidates_status_valid"),
        ),
        sa.CheckConstraint("first_id < second_id", name=op.f("ck_merge_candidates_pair_ordered")),
        sa.ForeignKeyConstraint(
            ["first_id"],
            ["tournaments.id"],
            name=op.f("fk_merge_candidates_first_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["merged_id"],
            ["tournaments.id"],
            name=op.f("fk_merge_candidates_merged_id_tournaments"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["second_id"],
            ["tournaments.id"],
            name=op.f("fk_merge_candidates_second_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merge_candidates")),
        sa.UniqueConstraint("first_id", "second_id", name=op.f("uq_merge_candidates_first_id")),
    )
    op.add_column("source_records", sa.Column("content_hash", sa.String(length=64), nullable=True))
    op.add_column("tournaments", sa.Column("merged_into_id", sa.Uuid(), nullable=True))
    op.create_index(
        "ix_tournaments_merged_into_id", "tournaments", ["merged_into_id"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_tournaments_merged_into_id_tournaments"),
        "tournaments",
        "tournaments",
        ["merged_into_id"],
        ["id"],
        ondelete="SET NULL",
    )
    # Autogenerate does not see check constraints added to an existing table.
    op.create_check_constraint(
        op.f("ck_tournaments_not_merged_into_itself"), "tournaments", "merged_into_id <> id"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_tournaments_not_merged_into_itself"), "tournaments", type_="check")
    op.drop_constraint(
        op.f("fk_tournaments_merged_into_id_tournaments"), "tournaments", type_="foreignkey"
    )
    op.drop_index("ix_tournaments_merged_into_id", table_name="tournaments")
    op.drop_column("tournaments", "merged_into_id")
    op.drop_column("source_records", "content_hash")
    op.drop_table("merge_candidates")
    op.drop_index("ix_collection_runs_source_id_started_at", table_name="collection_runs")
    op.drop_table("collection_runs")
    op.drop_table("audit_logs")
