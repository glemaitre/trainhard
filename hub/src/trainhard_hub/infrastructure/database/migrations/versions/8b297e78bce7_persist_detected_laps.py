"""Store layout alignment and detected interval windows on each ride.

Revision ID: 8b297e78bce7
Revises: 83ab772946d8
Create Date: 2026-08-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8b297e78bce7"
down_revision: str | Sequence[str] | None = "83ab772946d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rides",
        sa.Column("layout_offset_s", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("rides", sa.Column("layout_match_score", sa.Float(), nullable=True))
    op.add_column("rides", sa.Column("layout_matched", sa.Boolean(), nullable=True))
    op.add_column("rides", sa.Column("layout_default_power_watts", sa.Float(), nullable=True))
    op.add_column("rides", sa.Column("layout_fingerprint", sa.String(length=64), nullable=True))
    op.create_table(
        "ride_detected_laps",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("ride_id", sa.BigInteger(), nullable=False),
        sa.Column("lap_index", sa.Integer(), nullable=False),
        sa.Column("start_t", sa.Float(), nullable=True),
        sa.Column("end_t", sa.Float(), nullable=True),
        sa.Column("step_group", sa.Integer(), nullable=True),
        sa.Column("total_elapsed_time_s", sa.Float(), nullable=True),
        sa.Column("total_distance_m", sa.Float(), nullable=True),
        sa.Column("avg_heart_rate", sa.Float(), nullable=True),
        sa.Column("max_heart_rate", sa.Float(), nullable=True),
        sa.Column("avg_power", sa.Float(), nullable=True),
        sa.Column("max_power", sa.Float(), nullable=True),
        sa.Column("normalized_power", sa.Float(), nullable=True),
        sa.Column("avg_cadence", sa.Float(), nullable=True),
        sa.Column("avg_speed_mps", sa.Float(), nullable=True),
        sa.Column("total_ascent_m", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ride_id", "lap_index"),
    )
    op.create_index(
        op.f("ix_ride_detected_laps_ride_id"), "ride_detected_laps", ["ride_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ride_detected_laps_ride_id"), table_name="ride_detected_laps")
    op.drop_table("ride_detected_laps")
    op.drop_column("rides", "layout_fingerprint")
    op.drop_column("rides", "layout_default_power_watts")
    op.drop_column("rides", "layout_matched")
    op.drop_column("rides", "layout_match_score")
    op.drop_column("rides", "layout_offset_s")
