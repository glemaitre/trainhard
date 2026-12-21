"""add pkce code verifier to oauth states

Revision ID: b78b45f708a9
Revises: 86cc23c38a9d
Create Date: 2026-12-21 22:56:17.497760
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b78b45f708a9"
down_revision: str | Sequence[str] | None = "86cc23c38a9d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable: rows written before PKCE existed stay readable, and the callback
    # rejects a state without a verifier instead of exchanging the code without one.
    op.add_column("auth_oauth_states", sa.Column("code_verifier", sa.String(length=128)))


def downgrade() -> None:
    op.drop_column("auth_oauth_states", "code_verifier")
