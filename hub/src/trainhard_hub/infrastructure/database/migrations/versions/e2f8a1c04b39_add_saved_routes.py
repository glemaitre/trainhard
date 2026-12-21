"""Add athlete saved routes library.

Revision ID: e2f8a1c04b39
Revises: c64a890da788
Create Date: 2026-08-31 23:35:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

revision: str = "e2f8a1c04b39"
down_revision: str | Sequence[str] | None = "c64a890da788"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "saved_routes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("geometry", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("geometry_hash", sa.String(length=64), nullable=False),
        sa.Column("distance_m", sa.Float(), nullable=False),
        sa.Column("ascent_m", sa.Float(), nullable=False),
        sa.Column("descent_m", sa.Float(), nullable=False),
        sa.Column("south", sa.Float(), nullable=False),
        sa.Column("west", sa.Float(), nullable=False),
        sa.Column("north", sa.Float(), nullable=False),
        sa.Column("east", sa.Float(), nullable=False),
        sa.Column("centroid_lat", sa.Float(), nullable=False),
        sa.Column("centroid_lng", sa.Float(), nullable=False),
        sa.Column("preview_points", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("athlete_id", "geometry_hash", name="uq_saved_routes_athlete_hash"),
    )
    op.create_index(op.f("ix_saved_routes_athlete_id"), "saved_routes", ["athlete_id"], unique=False)

    from trainhard_hub.domain.planning.saved_route import upsert_from_planned
    from trainhard_hub.infrastructure.database.models import PlannedWorkout

    bind = op.get_bind()
    with Session(bind=bind) as session:
        rows = session.scalars(
            sa.select(PlannedWorkout).where(PlannedWorkout.planned_route.isnot(None))
        ).all()
        for row in rows:
            upsert_from_planned(session, row)
        session.commit()


def downgrade() -> None:
    op.drop_index(op.f("ix_saved_routes_athlete_id"), table_name="saved_routes")
    op.drop_table("saved_routes")
