"""add cached track to rides

Revision ID: 1bfec86c4e1f
Revises: 4824a7f760c9
Create Date: 2026-12-25 13:56:30.256968
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1bfec86c4e1f"
down_revision: str | Sequence[str] | None = "4824a7f760c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("rides", sa.Column("track", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("rides", "track")
