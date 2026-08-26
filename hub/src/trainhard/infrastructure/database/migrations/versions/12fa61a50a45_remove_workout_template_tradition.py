"""remove workout template tradition

Revision ID: 12fa61a50a45
Revises: c2a9e4b71f08
Create Date: 2026-08-24 23:38:26.684618
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "12fa61a50a45"
down_revision: str | Sequence[str] | None = "c2a9e4b71f08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE planned_workouts
        SET params = jsonb_set(
            params::jsonb,
            '{snapshot,metadata}',
            (params::jsonb #> '{snapshot,metadata}') - 'tradition'
        )::json
        WHERE (params::jsonb #> '{snapshot,metadata}') ? 'tradition'
        """
    )
    op.drop_column("workout_session_templates", "tradition")


def downgrade() -> None:
    op.add_column(
        "workout_session_templates",
        sa.Column("tradition", sa.String(length=80), nullable=True),
    )
