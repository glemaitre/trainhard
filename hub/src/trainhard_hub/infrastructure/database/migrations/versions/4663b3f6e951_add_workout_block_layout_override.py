"""Add workout block layout override.

A completed ride had nowhere to keep a prescribed layout of its own: the steps
were resolved from the linked plan snapshot or the catalog template. This column
holds a per-ride override so the layout can be tweaked without rewriting either.

Revision ID: 4663b3f6e951
Revises: 8b297e78bce7
Create Date: 2026-08-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4663b3f6e951"
down_revision: str | Sequence[str] | None = "8b297e78bce7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workouts",
        sa.Column("block_layout", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("workouts", "block_layout")
