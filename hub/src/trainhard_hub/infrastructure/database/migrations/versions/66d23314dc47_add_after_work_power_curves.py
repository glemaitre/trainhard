"""add after-work power curves

Revision ID: 66d23314dc47
Revises: 68be75d5cf4f
Create Date: 2026-12-26 13:14:05.923874
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "66d23314dc47"
down_revision: str | Sequence[str] | None = "68be75d5cf4f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ride_power_curve_after_work",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ride_id", sa.BigInteger(), nullable=False),
        sa.Column("workout_id", sa.BigInteger(), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False),
        sa.Column("max_power_by_step", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workout_id"], ["workouts.workout_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ride_id", "duration_s"),
    )
    op.create_index(
        op.f("ix_ride_power_curve_after_work_duration_s"),
        "ride_power_curve_after_work",
        ["duration_s"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ride_power_curve_after_work_ride_id"),
        "ride_power_curve_after_work",
        ["ride_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ride_power_curve_after_work_workout_id"),
        "ride_power_curve_after_work",
        ["workout_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_ride_power_curve_after_work_workout_id"),
        table_name="ride_power_curve_after_work",
    )
    op.drop_index(
        op.f("ix_ride_power_curve_after_work_ride_id"),
        table_name="ride_power_curve_after_work",
    )
    op.drop_index(
        op.f("ix_ride_power_curve_after_work_duration_s"),
        table_name="ride_power_curve_after_work",
    )
    op.drop_table("ride_power_curve_after_work")
