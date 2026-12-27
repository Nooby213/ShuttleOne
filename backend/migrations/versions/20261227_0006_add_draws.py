"""add draws"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "draws",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tournament_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_key", sa.String(length=80), nullable=False),
        sa.Column("discipline", sa.String(length=20), nullable=True),
        sa.Column("discipline_label", sa.String(length=60), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("team_count", sa.Integer(), nullable=True),
        sa.Column("complete", sa.Boolean(), nullable=False),
        sa.Column("origin_url", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "discipline IN ('MS', 'WS', 'MD', 'WD', 'XD')", name=op.f("ck_draws_discipline_valid")
        ),
        sa.CheckConstraint("origin_url ~ '^https?://'", name=op.f("ck_draws_origin_url_http")),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name=op.f("fk_draws_source_id_sources")
        ),
        sa.ForeignKeyConstraint(
            ["tournament_id"],
            ["tournaments.id"],
            name=op.f("fk_draws_tournament_id_tournaments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_draws")),
        sa.UniqueConstraint(
            "tournament_id", "source_id", "source_key", name=op.f("uq_draws_tournament_id")
        ),
    )
    op.create_table(
        "draw_entries",
        sa.Column("draw_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("club", sa.String(length=200), nullable=False),
        sa.Column("number", sa.Integer(), nullable=True),
        sa.Column("placement", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["draw_id"],
            ["draws.id"],
            name=op.f("fk_draw_entries_draw_id_draws"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("draw_id", "position", name=op.f("pk_draw_entries")),
    )
    op.create_table(
        "draw_matches",
        sa.Column("draw_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("stage", sa.String(length=20), nullable=False),
        sa.Column("group_label", sa.String(length=40), nullable=True),
        sa.Column("round_label", sa.String(length=40), nullable=False),
        sa.Column("round_order", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("winner", sa.String(length=1), nullable=True),
        sa.Column("entry_a", sa.Integer(), nullable=True),
        sa.Column("entry_b", sa.Integer(), nullable=True),
        sa.Column("placeholder_a", sa.String(length=60), nullable=True),
        sa.Column("placeholder_b", sa.String(length=60), nullable=True),
        sa.Column(
            "scores_a",
            postgresql.ARRAY(sa.INTEGER()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "scores_b",
            postgresql.ARRAY(sa.INTEGER()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("venue", sa.String(length=200), nullable=True),
        sa.Column("court_label", sa.String(length=60), nullable=True),
        sa.CheckConstraint(
            "stage IN ('GROUP', 'KNOCKOUT')", name=op.f("ck_draw_matches_stage_valid")
        ),
        sa.CheckConstraint(
            "status IN ('SCHEDULED', 'IN_PROGRESS', 'FINISHED', 'BYE')",
            name=op.f("ck_draw_matches_status_valid"),
        ),
        sa.CheckConstraint("winner IN ('A', 'B')", name=op.f("ck_draw_matches_winner_valid")),
        sa.CheckConstraint(
            "winner IS NULL OR status = 'FINISHED'",
            name=op.f("ck_draw_matches_winner_only_when_finished"),
        ),
        sa.CheckConstraint(
            "cardinality(scores_a) = cardinality(scores_b)",
            name=op.f("ck_draw_matches_scores_paired"),
        ),
        sa.ForeignKeyConstraint(
            ["draw_id", "entry_a"],
            ["draw_entries.draw_id", "draw_entries.position"],
            name="fk_draw_matches_entry_a_draw_entries",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["draw_id", "entry_b"],
            ["draw_entries.draw_id", "draw_entries.position"],
            name="fk_draw_matches_entry_b_draw_entries",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["draw_id"],
            ["draws.id"],
            name=op.f("fk_draw_matches_draw_id_draws"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("draw_id", "position", name=op.f("pk_draw_matches")),
    )
    op.create_index("ix_draw_matches_scheduled_at", "draw_matches", ["scheduled_at"], unique=False)
    op.create_table(
        "draw_standings",
        sa.Column("draw_id", sa.Uuid(), nullable=False),
        sa.Column("group_order", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("group_label", sa.String(length=40), nullable=False),
        sa.Column("is_final", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("entry", sa.Integer(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("won", sa.Integer(), nullable=False),
        sa.Column("lost", sa.Integer(), nullable=False),
        sa.Column("points_for", sa.Integer(), nullable=False),
        sa.Column("points_against", sa.Integer(), nullable=False),
        sa.Column("advanced", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["draw_id", "entry"],
            ["draw_entries.draw_id", "draw_entries.position"],
            name=op.f("fk_draw_standings_draw_id_draw_entries"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["draw_id"],
            ["draws.id"],
            name=op.f("fk_draw_standings_draw_id_draws"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "draw_id", "group_order", "position", name=op.f("pk_draw_standings")
        ),
    )


def downgrade() -> None:
    op.drop_table("draw_standings")
    op.drop_index("ix_draw_matches_scheduled_at", table_name="draw_matches")
    op.drop_table("draw_matches")
    op.drop_table("draw_entries")
    op.drop_table("draws")
