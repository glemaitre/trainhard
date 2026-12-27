"""store sign-up names and email verification on users

Revision ID: 4a0f508fb7e3
Revises: 66d23314dc47
Create Date: 2026-12-27 09:57:40.098291
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4a0f508fb7e3"
down_revision: str | Sequence[str] | None = "66d23314dc47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("first_name", sa.String(length=120)))
    op.add_column("users", sa.Column("last_name", sa.String(length=120)))
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "email_verified")
    op.drop_column("users", "last_name")
    op.drop_column("users", "first_name")
