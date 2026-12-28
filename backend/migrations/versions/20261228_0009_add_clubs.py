"""add clubs"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "clubs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clubs")),
    )
    op.create_table(
        "club_members",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("club_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=20), nullable=False),
        sa.Column("grade", sa.String(length=10), nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "grade IN ('S', 'A', 'B', 'C', 'D', 'BEGINNER')",
            name=op.f("ck_club_members_grade_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["club_id"],
            ["clubs.id"],
            name=op.f("fk_club_members_club_id_clubs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_club_members")),
    )
    op.create_index(
        "uq_club_members_active_name",
        "club_members",
        ["club_id", "name"],
        unique=True,
        postgresql_where=sa.text("left_at IS NULL"),
    )
    op.create_table(
        "club_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("club_id", sa.Uuid(), nullable=False),
        sa.Column("held_on", sa.Date(), nullable=False),
        sa.Column("venue", sa.String(length=100), nullable=True),
        sa.Column("target_points", sa.Integer(), nullable=False),
        sa.Column("point_cap", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "point_cap > target_points AND point_cap <= 60",
            name=op.f("ck_club_sessions_point_cap_range"),
        ),
        sa.CheckConstraint(
            "target_points BETWEEN 5 AND 50", name=op.f("ck_club_sessions_target_points_range")
        ),
        sa.ForeignKeyConstraint(
            ["club_id"],
            ["clubs.id"],
            name=op.f("fk_club_sessions_club_id_clubs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_club_sessions")),
    )
    op.create_index(
        "ix_club_sessions_club_id_held_on", "club_sessions", ["club_id", "held_on"], unique=False
    )
    op.create_table(
        "club_draws",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("session_version", sa.Integer(), nullable=False),
        sa.Column("algorithm", sa.String(length=20), nullable=False),
        sa.Column("seed", sa.BigInteger(), nullable=False),
        sa.Column("from_round", sa.Integer(), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED')", name=op.f("ck_club_draws_status_valid")
        ),
        sa.CheckConstraint("from_round >= 1", name=op.f("ck_club_draws_from_round_positive")),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["club_sessions.id"],
            name=op.f("fk_club_draws_session_id_club_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_club_draws")),
    )
    op.create_index(
        "uq_club_draws_one_draft",
        "club_draws",
        ["session_id"],
        unique=True,
        postgresql_where=sa.text("status = 'DRAFT'"),
    )
    op.create_table(
        "club_participants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("member_id", sa.Uuid(), nullable=True),
        sa.Column("guest_name", sa.String(length=20), nullable=True),
        sa.Column("guest_grade", sa.String(length=10), nullable=True),
        sa.Column("present", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "guest_grade IN ('S', 'A', 'B', 'C', 'D', 'BEGINNER')",
            name=op.f("ck_club_participants_guest_grade_valid"),
        ),
        sa.CheckConstraint(
            "num_nonnulls(member_id, guest_name) = 1",
            name=op.f("ck_club_participants_member_or_guest"),
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["club_members.id"],
            name=op.f("fk_club_participants_member_id_club_members"),
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["club_sessions.id"],
            name=op.f("fk_club_participants_session_id_club_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_club_participants")),
        sa.UniqueConstraint(
            "session_id", "guest_name", name=op.f("uq_club_participants_guest_name")
        ),
        sa.UniqueConstraint(
            "session_id", "member_id", name=op.f("uq_club_participants_session_id")
        ),
    )
    op.create_table(
        "club_matches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("draw_id", sa.Uuid(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("court", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("score_a", sa.Integer(), nullable=True),
        sa.Column("score_b", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "CASE WHEN status = 'FINISHED' THEN score_a >= 0 AND score_b >= 0 AND score_a <> score_b AND num_nulls(score_a, score_b) = 0 ELSE num_nonnulls(score_a, score_b) = 0 END",
            name=op.f("ck_club_matches_score_only_when_finished"),
        ),
        sa.CheckConstraint(
            "status IN ('SCHEDULED', 'FINISHED', 'CANCELLED')",
            name=op.f("ck_club_matches_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["draw_id"],
            ["club_draws.id"],
            name=op.f("fk_club_matches_draw_id_club_draws"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["club_sessions.id"],
            name=op.f("fk_club_matches_session_id_club_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_club_matches")),
        sa.UniqueConstraint("id", "session_id", "round", name=op.f("uq_club_matches_id")),
        sa.UniqueConstraint(
            "session_id", "round", "court", name=op.f("uq_club_matches_session_id")
        ),
    )
    op.create_table(
        "club_match_players",
        sa.Column("match_id", sa.Uuid(), nullable=False),
        sa.Column("side", sa.String(length=1), nullable=False),
        sa.Column("seat", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("side IN ('A', 'B')", name=op.f("ck_club_match_players_side_valid")),
        sa.CheckConstraint("seat IN (1, 2)", name=op.f("ck_club_match_players_seat_valid")),
        sa.ForeignKeyConstraint(
            ["match_id", "session_id", "round"],
            ["club_matches.id", "club_matches.session_id", "club_matches.round"],
            name=op.f("fk_club_match_players_match_id_club_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["club_participants.id"],
            name=op.f("fk_club_match_players_participant_id_club_participants"),
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.PrimaryKeyConstraint("match_id", "side", "seat", name=op.f("pk_club_match_players")),
        sa.UniqueConstraint(
            "participant_id", "round", name=op.f("uq_club_match_players_participant_id")
        ),
    )
    op.create_table(
        "club_score_events",
        sa.Column("match_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("score_a", sa.Integer(), nullable=True),
        sa.Column("score_b", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("actor", sa.String(length=60), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('SCHEDULED', 'FINISHED', 'CANCELLED')",
            name=op.f("ck_club_score_events_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["club_matches.id"],
            name=op.f("fk_club_score_events_match_id_club_matches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("match_id", "version", name=op.f("pk_club_score_events")),
    )


def downgrade() -> None:
    op.drop_table("club_score_events")
    op.drop_table("club_match_players")
    op.drop_table("club_matches")
    op.drop_table("club_participants")
    op.drop_index(
        "uq_club_draws_one_draft",
        table_name="club_draws",
        postgresql_where=sa.text("status = 'DRAFT'"),
    )
    op.drop_table("club_draws")
    op.drop_index("ix_club_sessions_club_id_held_on", table_name="club_sessions")
    op.drop_table("club_sessions")
    op.drop_index(
        "uq_club_members_active_name",
        table_name="club_members",
        postgresql_where=sa.text("left_at IS NULL"),
    )
    op.drop_table("club_members")
    op.drop_table("clubs")
