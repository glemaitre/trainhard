"""Add stored MAP/FTP columns on athletes.

Revision ID: c9e4a1b7d203
Revises: f47c7f6a7762
Create Date: 2026-08-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9e4a1b7d203"
down_revision: str | Sequence[str] | None = "f47c7f6a7762"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("athletes", sa.Column("ftp_watts", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("map_watts", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("ftp_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("map_source", sa.String(length=32), nullable=True))
    op.add_column(
        "athletes",
        sa.Column("thresholds_updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("athletes", "thresholds_updated_at")
    op.drop_column("athletes", "map_source")
    op.drop_column("athletes", "ftp_source")
    op.drop_column("athletes", "map_watts")
    op.drop_column("athletes", "ftp_watts")
