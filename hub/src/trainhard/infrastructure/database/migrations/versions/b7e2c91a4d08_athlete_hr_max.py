"""Store HRmax on athletes and per-ride mean-max HR curves.

Revision ID: b7e2c91a4d08
Revises: c9e4a1b7d203
Create Date: 2026-08-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e2c91a4d08"
down_revision: str | Sequence[str] | None = "c9e4a1b7d203"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("athletes", sa.Column("hr_max_bpm", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("hr_source", sa.String(length=32), nullable=True))
    op.create_table(
        "ride_hr_curve",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ride_id", sa.BigInteger(), nullable=False),
        sa.Column("workout_id", sa.BigInteger(), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False),
        sa.Column("max_hr", sa.Float(), nullable=False),
        sa.Column("samples_count", sa.Integer(), nullable=False),
        sa.Column("histogram", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workout_id"], ["workouts.workout_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ride_id", "duration_s"),
    )
    op.create_index(op.f("ix_ride_hr_curve_ride_id"), "ride_hr_curve", ["ride_id"], unique=False)
    op.create_index(
        op.f("ix_ride_hr_curve_workout_id"), "ride_hr_curve", ["workout_id"], unique=False
    )
    op.create_index(
        op.f("ix_ride_hr_curve_duration_s"), "ride_hr_curve", ["duration_s"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ride_hr_curve_duration_s"), table_name="ride_hr_curve")
    op.drop_index(op.f("ix_ride_hr_curve_workout_id"), table_name="ride_hr_curve")
    op.drop_index(op.f("ix_ride_hr_curve_ride_id"), table_name="ride_hr_curve")
    op.drop_table("ride_hr_curve")
    op.drop_column("athletes", "hr_source")
    op.drop_column("athletes", "hr_max_bpm")
