"""consent based invitations

Revision ID: c328231c5201
Revises: 4a0f508fb7e3
Create Date: 2026-12-27 11:06:16.433256
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c328231c5201"
down_revision: str | Sequence[str] | None = "4a0f508fb7e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A coaching request has no workspace until the athlete accepts it.
    op.alter_column("invitations", "athlete_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("invitations", sa.Column("declined_at", sa.DateTime(timezone=True)))
    op.drop_column("auth_oauth_states", "invitation_token_hash")


def downgrade() -> None:
    op.add_column(
        "auth_oauth_states", sa.Column("invitation_token_hash", sa.String(length=64))
    )
    op.drop_column("invitations", "declined_at")
    # The old schema cannot store an invitation without a workspace, so delete
    # those unaccepted coaching requests explicitly instead of failing the NOT NULL.
    op.execute("DELETE FROM invitations WHERE athlete_id IS NULL")
    op.alter_column("invitations", "athlete_id", existing_type=sa.Uuid(), nullable=False)
