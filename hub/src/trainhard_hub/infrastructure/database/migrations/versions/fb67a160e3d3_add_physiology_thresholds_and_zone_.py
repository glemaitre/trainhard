"""add physiology thresholds and zone references

Revision ID: fb67a160e3d3
Revises: 58cf42cc352b
Create Date: 2026-12-29 18:04:35.117779
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "fb67a160e3d3"
down_revision: str | Sequence[str] | None = "58cf42cc352b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "athletes",
        sa.Column(
            "power_zone_reference",
            sa.String(length=16),
            server_default="esie",
            nullable=False,
        ),
    )
    op.add_column(
        "athletes",
        sa.Column(
            "hr_zone_reference",
            sa.String(length=16),
            server_default="esie",
            nullable=False,
        ),
    )
    op.add_column("athletes", sa.Column("lthr_bpm", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("lthr_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("lt1_watts", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("lt1_watts_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("lt1_hr_bpm", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("lt1_hr_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("lt2_watts", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("lt2_watts_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("lt2_hr_bpm", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("lt2_hr_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("vt1_watts", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("vt1_watts_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("vt1_hr_bpm", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("vt1_hr_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("vt2_watts", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("vt2_watts_source", sa.String(length=32), nullable=True))
    op.add_column("athletes", sa.Column("vt2_hr_bpm", sa.Float(), nullable=True))
    op.add_column("athletes", sa.Column("vt2_hr_source", sa.String(length=32), nullable=True))
    op.create_check_constraint(
        "athlete_power_zone_reference",
        "athletes",
        "power_zone_reference IN ('coggan', 'esie', 'lactate', 'ventilatory')",
    )
    op.create_check_constraint(
        "athlete_hr_zone_reference",
        "athletes",
        "hr_zone_reference IN ('esie', 'coggan', 'lactate', 'ventilatory')",
    )
    op.drop_constraint("threshold_event_metric", "athlete_threshold_events", type_="check")
    op.create_check_constraint(
        "threshold_event_metric",
        "athlete_threshold_events",
        "metric IN ('ftp', 'map', 'hr_max', 'weight_kg', 'lthr', 'lt1_watts', 'lt1_hr', "
        "'lt2_watts', 'lt2_hr', 'vt1_watts', 'vt1_hr', 'vt2_watts', 'vt2_hr')",
    )


def downgrade() -> None:
    # Physiology history cannot survive the narrower constraint; downgrade drops it.
    op.execute(
        "DELETE FROM athlete_threshold_events WHERE metric IN ('lthr', 'lt1_watts', 'lt1_hr', "
        "'lt2_watts', 'lt2_hr', 'vt1_watts', 'vt1_hr', 'vt2_watts', 'vt2_hr')"
    )
    op.drop_constraint("threshold_event_metric", "athlete_threshold_events", type_="check")
    op.create_check_constraint(
        "threshold_event_metric",
        "athlete_threshold_events",
        "metric IN ('ftp', 'map', 'hr_max', 'weight_kg')",
    )
    op.drop_constraint("athlete_power_zone_reference", "athletes", type_="check")
    op.drop_constraint("athlete_hr_zone_reference", "athletes", type_="check")
    op.drop_column("athletes", "vt2_hr_source")
    op.drop_column("athletes", "vt2_hr_bpm")
    op.drop_column("athletes", "vt2_watts_source")
    op.drop_column("athletes", "vt2_watts")
    op.drop_column("athletes", "vt1_hr_source")
    op.drop_column("athletes", "vt1_hr_bpm")
    op.drop_column("athletes", "vt1_watts_source")
    op.drop_column("athletes", "vt1_watts")
    op.drop_column("athletes", "lt2_hr_source")
    op.drop_column("athletes", "lt2_hr_bpm")
    op.drop_column("athletes", "lt2_watts_source")
    op.drop_column("athletes", "lt2_watts")
    op.drop_column("athletes", "lt1_hr_source")
    op.drop_column("athletes", "lt1_hr_bpm")
    op.drop_column("athletes", "lt1_watts_source")
    op.drop_column("athletes", "lt1_watts")
    op.drop_column("athletes", "lthr_source")
    op.drop_column("athletes", "lthr_bpm")
    op.drop_column("athletes", "hr_zone_reference")
    op.drop_column("athletes", "power_zone_reference")
