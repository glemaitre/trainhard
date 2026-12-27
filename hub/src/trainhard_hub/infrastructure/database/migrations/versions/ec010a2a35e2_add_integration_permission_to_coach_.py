"""add integration permission to coach links and invitations

Revision ID: ec010a2a35e2
Revises: 70ef806a9614
Create Date: 2026-12-27 14:53:10.935702
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ec010a2a35e2"
down_revision: str | Sequence[str] | None = "70ef806a9614"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "coach_athletes",
        sa.Column(
            "can_manage_integrations",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "coach_athletes",
        sa.Column("integrations_requested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "invitations",
        sa.Column(
            "can_manage_integrations",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    # Existing links keep today's behavior: every linked coach can manage integrations.
    op.execute("UPDATE coach_athletes SET can_manage_integrations = true")


def downgrade() -> None:
    op.drop_column("invitations", "can_manage_integrations")
    op.drop_column("coach_athletes", "integrations_requested_at")
    op.drop_column("coach_athletes", "can_manage_integrations")
