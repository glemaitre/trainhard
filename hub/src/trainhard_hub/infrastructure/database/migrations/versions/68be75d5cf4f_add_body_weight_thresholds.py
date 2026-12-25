"""add body weight thresholds

Revision ID: 68be75d5cf4f
Revises: 09252b634f89
Create Date: 2026-12-25 21:31:45.525058
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "68be75d5cf4f"
down_revision: str | Sequence[str] | None = "09252b634f89"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("athletes", sa.Column("weight_kg", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("weight_source", sa.String(length=32), nullable=True))
    op.drop_constraint("threshold_event_metric", "athlete_threshold_events", type_="check")
    op.create_check_constraint(
        "threshold_event_metric",
        "athlete_threshold_events",
        "metric IN ('ftp', 'map', 'hr_max', 'weight_kg')",
    )


def downgrade() -> None:
    # Weight history cannot survive the narrower constraint; downgrade drops it.
    op.execute("DELETE FROM athlete_threshold_events WHERE metric = 'weight_kg'")
    op.drop_constraint("threshold_event_metric", "athlete_threshold_events", type_="check")
    op.create_check_constraint(
        "threshold_event_metric",
        "athlete_threshold_events",
        "metric IN ('ftp', 'map', 'hr_max')",
    )
    op.drop_column("athletes", "weight_source")
    op.drop_column("athletes", "weight_kg")
