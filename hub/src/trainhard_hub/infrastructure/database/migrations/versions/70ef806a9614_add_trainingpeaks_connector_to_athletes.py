"""add trainingpeaks connector to athletes

Revision ID: 70ef806a9614
Revises: c328231c5201
Create Date: 2026-12-27 12:40:09.395110
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "70ef806a9614"
down_revision: str | Sequence[str] | None = "c328231c5201"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "athletes",
        sa.Column("tp_connected_by_user_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_athletes_tp_connected_by_user_id_users",
        "athletes",
        "users",
        ["tp_connected_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.execute(
        """
        UPDATE athletes AS a
        SET tp_connected_by_user_id = (
            SELECT ca.coach_user_id
            FROM coach_athletes AS ca
            JOIN users AS u ON u.id = ca.coach_user_id
            WHERE ca.athlete_id = a.id
              AND u.tp_cookie_encrypted IS NOT NULL
            ORDER BY u.tp_cookie_last_used_at DESC NULLS LAST,
                     u.tp_cookie_set_at DESC NULLS LAST,
                     u.id ASC
            LIMIT 1
        )
        WHERE a.tp_athlete_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_athletes_tp_connected_by_user_id_users",
        "athletes",
        type_="foreignkey",
    )
    op.drop_column("athletes", "tp_connected_by_user_id")
