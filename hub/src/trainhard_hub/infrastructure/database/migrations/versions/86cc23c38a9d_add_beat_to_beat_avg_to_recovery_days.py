"""add beat_to_beat_avg to recovery days

Revision ID: 86cc23c38a9d
Revises: b4e91c7a2d08
Create Date: 2026-09-03 23:40:22.423283
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "86cc23c38a9d"
down_revision: str | Sequence[str] | None = "b4e91c7a2d08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("athlete_recovery_days", sa.Column("beat_to_beat_avg", sa.Float(), nullable=True))
    op.execute(
        """
        UPDATE athlete_recovery_days
        SET beat_to_beat_avg = CAST(
            raw #>> '{nightly_recharge,beat_to_beat_avg}' AS double precision
        )
        WHERE raw #>> '{nightly_recharge,beat_to_beat_avg}' IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_column("athlete_recovery_days", "beat_to_beat_avg")
