"""add tp cookie rejected at to users

Revision ID: 585a9c70c4c2
Revises: ec010a2a35e2
Create Date: 2026-12-27 19:44:59.453611
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "585a9c70c4c2"
down_revision: str | Sequence[str] | None = "ec010a2a35e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("tp_cookie_rejected_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "tp_cookie_rejected_at")
