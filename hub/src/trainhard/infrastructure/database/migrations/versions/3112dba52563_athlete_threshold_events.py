"""Add date-effective athlete threshold events.

Revision ID: 3112dba52563
Revises: d4c8f1a92e37
Create Date: 2026-08-24 10:46:51.694953
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "3112dba52563"
down_revision: str | Sequence[str] | None = "d4c8f1a92e37"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "athlete_threshold_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("metric", sa.String(length=16), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=True),
        sa.Column("effective_on", sa.Date(), nullable=False),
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
            "metric IN ('ftp', 'map', 'hr_max')",
            name="threshold_event_metric",
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "athlete_id",
            "metric",
            "effective_on",
            name="uq_athlete_threshold_event_date",
        ),
    )
    op.create_index(
        "ix_athlete_threshold_events_lookup",
        "athlete_threshold_events",
        ["athlete_id", "metric", "effective_on"],
    )

    for metric, value_column, source_column in (
        ("ftp", "ftp_watts", "ftp_source"),
        ("map", "map_watts", "map_source"),
        ("hr_max", "hr_max_bpm", "hr_source"),
    ):
        op.execute(
            sa.text(
                f"""
                INSERT INTO athlete_threshold_events (
                    athlete_id,
                    metric,
                    value,
                    source,
                    effective_on,
                    created_at,
                    updated_at
                )
                SELECT
                    id,
                    :metric,
                    {value_column},
                    {source_column},
                    COALESCE(CAST(thresholds_updated_at AS date), CURRENT_DATE),
                    COALESCE(thresholds_updated_at, CURRENT_TIMESTAMP),
                    COALESCE(thresholds_updated_at, CURRENT_TIMESTAMP)
                FROM athletes
                WHERE {value_column} IS NOT NULL OR {source_column} IS NOT NULL
                """
            ).bindparams(metric=metric)
        )


def downgrade() -> None:
    op.drop_index(
        "ix_athlete_threshold_events_lookup",
        table_name="athlete_threshold_events",
    )
    op.drop_table("athlete_threshold_events")
