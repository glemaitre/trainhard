"""add athlete lab tests

Revision ID: b0d069657ae8
Revises: fb67a160e3d3
Create Date: 2026-12-30 15:02:08.527713
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "b0d069657ae8"
down_revision: str | Sequence[str] | None = "fb67a160e3d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "athlete_lab_tests",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", UUID(as_uuid=True), nullable=False),
        sa.Column("tested_on", sa.Date(), nullable=False),
        sa.Column("test_type", sa.String(length=24), nullable=False),
        sa.Column("protocol", sa.String(length=64), nullable=True),
        sa.Column("stages", JSONB(), nullable=False),
        sa.Column("sprint_power_watts", sa.Float(), nullable=True),
        sa.Column("sprint_duration_s", sa.Float(), nullable=True),
        sa.Column("sprint_delta_lactate_mmol_l", sa.Float(), nullable=True),
        sa.Column("vo2_max_ml_min", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "test_type IN ('lactate_step', 'cpet')",
            name="athlete_lab_test_type",
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_athlete_lab_tests_athlete_id",
        "athlete_lab_tests",
        ["athlete_id"],
        unique=False,
    )
    op.create_index(
        "ix_athlete_lab_tests_lookup",
        "athlete_lab_tests",
        ["athlete_id", "test_type", "tested_on"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_athlete_lab_tests_lookup", table_name="athlete_lab_tests")
    op.drop_index("ix_athlete_lab_tests_athlete_id", table_name="athlete_lab_tests")
    op.drop_table("athlete_lab_tests")
