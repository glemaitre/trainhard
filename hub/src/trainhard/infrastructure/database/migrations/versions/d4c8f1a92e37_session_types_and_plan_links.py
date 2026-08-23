"""Session types and planned-workout links to completed rides.

Revision ID: d4c8f1a92e37
Revises: b7e2c91a4d08
Create Date: 2026-08-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4c8f1a92e37"
down_revision: str | Sequence[str] | None = "b7e2c91a4d08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "session_types",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_template_id", sa.String(length=80), nullable=True),
        sa.Column("estimated_duration_h", sa.Float(), nullable=False),
        sa.Column("estimated_distance_m", sa.Float(), nullable=True),
        sa.Column("estimated_tss", sa.Float(), nullable=False),
        sa.Column("estimated_if", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_session_types_athlete_id"), "session_types", ["athlete_id"])
    op.add_column("planned_workouts", sa.Column("session_type_id", sa.BigInteger(), nullable=True))
    op.add_column(
        "planned_workouts", sa.Column("completed_workout_id", sa.BigInteger(), nullable=True)
    )
    op.add_column("planned_workouts", sa.Column("estimated_distance_m", sa.Float(), nullable=True))
    op.alter_column("planned_workouts", "template_id", existing_type=sa.String(length=80), nullable=True)
    op.create_index(op.f("ix_planned_workouts_session_type_id"), "planned_workouts", ["session_type_id"])
    op.create_foreign_key(
        "fk_planned_workouts_session_type_id",
        "planned_workouts",
        "session_types",
        ["session_type_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_planned_workouts_completed_workout_id",
        "planned_workouts",
        "workouts",
        ["completed_workout_id"],
        ["workout_id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_planned_workouts_completed_workout_id",
        "planned_workouts",
        ["completed_workout_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_planned_workouts_completed_workout_id", "planned_workouts", type_="unique")
    op.drop_constraint("fk_planned_workouts_completed_workout_id", "planned_workouts", type_="foreignkey")
    op.drop_constraint("fk_planned_workouts_session_type_id", "planned_workouts", type_="foreignkey")
    op.drop_index(op.f("ix_planned_workouts_session_type_id"), table_name="planned_workouts")
    op.alter_column("planned_workouts", "template_id", existing_type=sa.String(length=80), nullable=False)
    op.drop_column("planned_workouts", "estimated_distance_m")
    op.drop_column("planned_workouts", "completed_workout_id")
    op.drop_column("planned_workouts", "session_type_id")
    op.drop_index(op.f("ix_session_types_athlete_id"), table_name="session_types")
    op.drop_table("session_types")
