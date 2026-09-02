"""add polar credentials and recovery days

Revision ID: b4e91c7a2d08
Revises: ea489bd6eb38
Create Date: 2026-09-01 23:10:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b4e91c7a2d08"
down_revision: str | Sequence[str] | None = "ea489bd6eb38"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("athletes", sa.Column("polar_user_id", sa.BigInteger(), nullable=True))
    op.add_column("athletes", sa.Column("polar_access_token_encrypted", sa.Text(), nullable=True))
    op.add_column(
        "athletes",
        sa.Column("polar_token_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "athletes",
        sa.Column("polar_connected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "athletes",
        sa.Column("polar_last_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(op.f("ix_athletes_polar_user_id"), "athletes", ["polar_user_id"], unique=True)

    op.create_table(
        "polar_oauth_states",
        sa.Column("state", sa.String(length=128), nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("state"),
    )
    op.create_index(
        op.f("ix_polar_oauth_states_athlete_id"),
        "polar_oauth_states",
        ["athlete_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_polar_oauth_states_user_id"),
        "polar_oauth_states",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_polar_oauth_states_expires_at"),
        "polar_oauth_states",
        ["expires_at"],
        unique=False,
    )

    op.create_table(
        "athlete_recovery_days",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=32), server_default="polar", nullable=False),
        sa.Column("sleep_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sleep_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sleep_duration_s", sa.Integer(), nullable=True),
        sa.Column("sleep_score", sa.Float(), nullable=True),
        sa.Column("light_sleep_s", sa.Integer(), nullable=True),
        sa.Column("deep_sleep_s", sa.Integer(), nullable=True),
        sa.Column("rem_sleep_s", sa.Integer(), nullable=True),
        sa.Column("hypnogram", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("nightly_recharge_status", sa.Integer(), nullable=True),
        sa.Column("ans_charge", sa.Float(), nullable=True),
        sa.Column("hrv_avg", sa.Float(), nullable=True),
        sa.Column("overnight_hr_avg", sa.Float(), nullable=True),
        sa.Column("breathing_rate_avg", sa.Float(), nullable=True),
        sa.Column("steps", sa.Integer(), nullable=True),
        sa.Column("calories", sa.Integer(), nullable=True),
        sa.Column("active_duration_s", sa.Integer(), nullable=True),
        sa.Column("daily_activity_score", sa.Float(), nullable=True),
        sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("athlete_id", "date", name="uq_athlete_recovery_days_athlete_date"),
    )
    op.create_index(
        op.f("ix_athlete_recovery_days_athlete_id"),
        "athlete_recovery_days",
        ["athlete_id"],
        unique=False,
    )
    op.create_index(
        "ix_athlete_recovery_days_lookup",
        "athlete_recovery_days",
        ["athlete_id", "date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_athlete_recovery_days_lookup", table_name="athlete_recovery_days")
    op.drop_index(op.f("ix_athlete_recovery_days_athlete_id"), table_name="athlete_recovery_days")
    op.drop_table("athlete_recovery_days")
    op.drop_index(op.f("ix_polar_oauth_states_expires_at"), table_name="polar_oauth_states")
    op.drop_index(op.f("ix_polar_oauth_states_user_id"), table_name="polar_oauth_states")
    op.drop_index(op.f("ix_polar_oauth_states_athlete_id"), table_name="polar_oauth_states")
    op.drop_table("polar_oauth_states")
    op.drop_index(op.f("ix_athletes_polar_user_id"), table_name="athletes")
    op.drop_column("athletes", "polar_last_synced_at")
    op.drop_column("athletes", "polar_connected_at")
    op.drop_column("athletes", "polar_token_expires_at")
    op.drop_column("athletes", "polar_access_token_encrypted")
    op.drop_column("athletes", "polar_user_id")
