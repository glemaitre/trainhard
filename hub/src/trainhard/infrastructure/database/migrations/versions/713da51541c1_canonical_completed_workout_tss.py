"""Backfill the canonical completed-workout TSS.

Revision ID: 713da51541c1
Revises: ab336f9c47e7
Create Date: 2026-08-24 22:49:54.226111
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "713da51541c1"
down_revision: str | Sequence[str] | None = "ab336f9c47e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE workouts AS workout
        SET tss_actual = ride.tss
        FROM (
            SELECT workout_id, MAX(training_stress_score) AS tss
            FROM rides
            WHERE training_stress_score IS NOT NULL
            GROUP BY workout_id
        ) AS ride
        WHERE workout.workout_id = ride.workout_id
          AND workout.tss_actual IS NULL
        """
    )


def downgrade() -> None:
    # Existing values cannot be distinguished from values filled by this migration.
    pass
