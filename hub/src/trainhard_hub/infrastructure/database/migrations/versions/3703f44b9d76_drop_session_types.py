"""Convert leftover session-type plans to snapshots, then drop session_types.

Downgrade recreates an empty ``session_types`` table and column; athlete
custom types and snapshot reverse-mapping are not restored.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence

import sqlalchemy as sa
from alembic import op
from trainhard_hub.domain.workouts.templates import (
    estimate_block_layout,
    expand_block_layout,
    parse_block_layout,
)

revision: str = "3703f44b9d76"
down_revision: str | Sequence[str] | None = "9b31c0d7a54e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic")


def _snapshot_from_session_type(row: Mapping[str, object]) -> dict | None:
    template_id = row["template_id"] or row["source_template_id"]
    template = row["block_layout"]
    if not isinstance(template, dict):
        log.warning(
            "planned workout %s has no catalog block_layout; leaving params unchanged",
            row["plan_id"],
        )
        return None
    source = parse_block_layout(template)
    duration_s = None
    if row["default_duration_s"] is not None:
        duration_s = int(row["default_duration_s"])
    elif row["estimated_duration_h"] is not None:
        duration_s = int(round(float(row["estimated_duration_h"]) * 3600))
    steps = expand_block_layout(
        source,
        ftp_watts=row["ftp_used"],
        map_watts=row["map_used"],
        total_duration_s=duration_s,
    )
    expanded = [step.model_dump(mode="json", exclude_none=True) for step in steps]
    metadata_duration = estimate_block_layout(steps).duration_s
    distance_m = row["estimated_distance_m"]
    if distance_m is None:
        distance_m = row["default_distance_m"]
    return {
        "snapshot": {
            "name": row["session_name"] or row["template_name"] or "Planned session",
            "source_block_layout": source.model_dump(mode="json", exclude_none=True),
            "block_layout": expanded,
            "metadata": {
                "template_id": template_id,
                "group": row["group"],
                "description": row["description"] or "",
                "environment": row["environment"] or "unspecified",
                "total_duration_s": metadata_duration,
                "distance_m": distance_m,
            },
        }
    }


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            """
            SELECT
                pw.id AS plan_id,
                pw.template_id,
                pw.params,
                pw.estimated_duration_h,
                pw.estimated_distance_m,
                pw.ftp_used,
                pw.map_used,
                st.name AS session_name,
                st.source_template_id,
                wst.block_layout,
                wst."group",
                wst.description,
                wst.environment,
                wst.default_duration_s,
                wst.default_distance_m,
                wst.name AS template_name
            FROM planned_workouts pw
            JOIN session_types st ON st.id = pw.session_type_id
            LEFT JOIN workout_session_templates wst
                ON wst.id = COALESCE(pw.template_id, st.source_template_id)
            """
        )
    ).mappings()
    for row in rows:
        template_id = row["template_id"] or row["source_template_id"]
        params = row["params"]
        snapshot = (params or {}).get("snapshot") if isinstance(params, dict) else None
        if not snapshot:
            converted = _snapshot_from_session_type(row)
            if converted is None:
                bind.execute(
                    sa.text(
                        """
                        UPDATE planned_workouts
                        SET template_id = :template_id
                        WHERE id = :plan_id
                        """
                    ),
                    {"template_id": template_id, "plan_id": row["plan_id"]},
                )
                continue
            params = converted
        bind.execute(
            sa.text(
                """
                UPDATE planned_workouts
                SET template_id = :template_id, params = CAST(:params AS json)
                WHERE id = :plan_id
                """
            ),
            {
                "template_id": template_id,
                "params": json.dumps(params),
                "plan_id": row["plan_id"],
            },
        )

    inspector = sa.inspect(bind)
    for fk in inspector.get_foreign_keys("planned_workouts"):
        if "session_type_id" in fk.get("constrained_columns", []):
            op.drop_constraint(fk["name"], "planned_workouts", type_="foreignkey")
    op.drop_index(op.f("ix_planned_workouts_session_type_id"), table_name="planned_workouts")
    op.drop_column("planned_workouts", "session_type_id")
    op.drop_index(op.f("ix_session_types_athlete_id"), table_name="session_types")
    op.drop_table("session_types")


def downgrade() -> None:
    """Recreate the empty table/column; snapshot data is not converted back."""
    op.create_table(
        "session_types",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("athlete_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_template_id", sa.String(length=80), nullable=True),
        sa.Column("estimated_duration_h", sa.Float(), nullable=False),
        sa.Column("estimated_distance_m", sa.Float(), nullable=True),
        sa.Column("estimated_tss", sa.Float(), nullable=False),
        sa.Column("estimated_if", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["athlete_id"], ["athletes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_session_types_athlete_id"), "session_types", ["athlete_id"], unique=False
    )
    op.add_column(
        "planned_workouts",
        sa.Column("session_type_id", sa.BigInteger(), nullable=True),
    )
    op.create_index(
        op.f("ix_planned_workouts_session_type_id"),
        "planned_workouts",
        ["session_type_id"],
        unique=False,
    )
    op.create_foreign_key(
        "planned_workouts_session_type_id_fkey",
        "planned_workouts",
        "session_types",
        ["session_type_id"],
        ["id"],
        ondelete="SET NULL",
    )
