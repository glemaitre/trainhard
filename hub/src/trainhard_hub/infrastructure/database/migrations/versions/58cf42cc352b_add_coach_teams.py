"""add coach teams

Revision ID: 58cf42cc352b
Revises: 585a9c70c4c2
Create Date: 2026-12-29 11:39:41.565367
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "58cf42cc352b"
down_revision: str | Sequence[str] | None = "585a9c70c4c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "coach_teams",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("coach_user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("color", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["coach_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_coach_teams_coach_user_id",
        "coach_teams",
        ["coach_user_id"],
        unique=False,
    )
    op.create_index(
        "uq_coach_teams_coach_name",
        "coach_teams",
        ["coach_user_id", sa.text("lower(name)")],
        unique=True,
    )
    op.create_table(
        "coach_team_members",
        sa.Column("coach_user_id", sa.Uuid(), nullable=False),
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["coach_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["coach_teams.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("coach_user_id", "athlete_id"),
    )
    op.create_index(
        "ix_coach_team_members_team_id",
        "coach_team_members",
        ["team_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_coach_team_members_team_id", table_name="coach_team_members")
    op.drop_table("coach_team_members")
    op.drop_index("uq_coach_teams_coach_name", table_name="coach_teams")
    op.drop_index("ix_coach_teams_coach_user_id", table_name="coach_teams")
    op.drop_table("coach_teams")
