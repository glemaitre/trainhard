"""allow duplicate saved routes

Revision ID: ea489bd6eb38
Revises: e2f8a1c04b39
Create Date: 2026-09-01 00:12:00.211379
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "ea489bd6eb38"
down_revision: str | Sequence[str] | None = "e2f8a1c04b39"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_saved_routes_athlete_hash", "saved_routes", type_="unique")


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM saved_routes AS duplicate
        USING saved_routes AS original
        WHERE duplicate.athlete_id = original.athlete_id
          AND duplicate.geometry_hash = original.geometry_hash
          AND duplicate.id > original.id
        """
    )
    op.create_unique_constraint(
        "uq_saved_routes_athlete_hash",
        "saved_routes",
        ["athlete_id", "geometry_hash"],
    )
