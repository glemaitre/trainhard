"""workout template_id

Revision ID: 2139468f44dd
Revises: 69016592e240
Create Date: 2026-08-27 15:29:27.230249
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2139468f44dd"
down_revision: str | Sequence[str] | None = "69016592e240"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("workouts", sa.Column("template_id", sa.String(length=80), nullable=True))


def downgrade() -> None:
    op.drop_column("workouts", "template_id")
