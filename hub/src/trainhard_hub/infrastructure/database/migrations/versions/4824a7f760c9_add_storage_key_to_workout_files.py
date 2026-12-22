"""add storage_key to workout_files

Revision ID: 4824a7f760c9
Revises: b78b45f708a9
Create Date: 2026-12-22 14:39:42.900236

Downgrading drops storage_key, so every ``s3`` row becomes unreadable until a re-sync.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "4824a7f760c9"
down_revision: str | Sequence[str] | None = "b78b45f708a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("workout_files", sa.Column("storage_key", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("workout_files", "storage_key")
