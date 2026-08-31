"""Add planned route to planned workouts.

Revision ID: c64a890da788
Revises: 4663b3f6e951
Create Date: 2026-08-31 19:13:04.785743
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c64a890da788"
down_revision: str | Sequence[str] | None = "4663b3f6e951"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "planned_workouts",
        sa.Column("planned_route", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("planned_workouts", "planned_route")
