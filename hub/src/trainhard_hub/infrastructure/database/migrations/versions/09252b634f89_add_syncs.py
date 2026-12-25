"""add syncs and pending plan matches

Revision ID: 09252b634f89
Revises: 4824a7f760c9
Create Date: 2026-12-25 13:55:37.501369
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "09252b634f89"
down_revision: str | Sequence[str] | None = "4824a7f760c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "syncs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("current", sa.Integer(), nullable=True),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'done', 'error', 'interrupted')", name="sync_status"
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_syncs_athlete_id"), "syncs", ["athlete_id"], unique=False)
    op.create_index(op.f("ix_syncs_status"), "syncs", ["status"], unique=False)
    op.add_column(
        "workouts",
        sa.Column("plan_match_pending", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("workouts", "plan_match_pending")
    op.drop_index(op.f("ix_syncs_status"), table_name="syncs")
    op.drop_index(op.f("ix_syncs_athlete_id"), table_name="syncs")
    op.drop_table("syncs")
