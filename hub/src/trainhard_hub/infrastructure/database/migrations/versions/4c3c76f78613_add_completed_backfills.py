"""add completed backfills

Revision ID: 4c3c76f78613
Revises: 1bfec86c4e1f
Create Date: 2026-12-25 19:06:00.504420
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4c3c76f78613"
down_revision: str | Sequence[str] | None = "1bfec86c4e1f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "backfills",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column(
            "completed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("name"),
    )


def downgrade() -> None:
    op.drop_table("backfills")
