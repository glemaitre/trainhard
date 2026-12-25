"""add unique API key hash index

Revision ID: acac2791fe2b
Revises: 09252b634f89
Create Date: 2026-12-25 20:10:27.179417
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "acac2791fe2b"
down_revision: str | Sequence[str] | None = "09252b634f89"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        op.f("ix_user_api_keys_key_hash"),
        "user_api_keys",
        ["key_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_user_api_keys_key_hash"), table_name="user_api_keys")
