"""Add session environment and rewrite prescription step ends.

Revision ID: c2a9e4b71f08
Revises: 713da51541c1
Create Date: 2026-08-24 23:10:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c2a9e4b71f08"
down_revision: str | Sequence[str] | None = "713da51541c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _migrate_node(node: dict[str, Any]) -> dict[str, Any]:
    if node.get("type") == "repeat":
        return {**node, "nodes": [_migrate_node(child) for child in node.get("nodes") or []]}
    if "end" in node:
        return node
    duration_s = node.get("duration_s")
    migrated = {key: value for key, value in node.items() if key != "duration_s"}
    if duration_s is not None:
        migrated["end"] = {"kind": "time", "duration_s": duration_s}
    migrated.setdefault("power_end", None)
    migrated.setdefault("hr", None)
    return migrated


def _migrate_prescription(value: Any) -> Any:
    if not isinstance(value, dict) or "nodes" not in value:
        return value
    return {**value, "nodes": [_migrate_node(node) for node in value.get("nodes") or []]}


def _downgrade_node(node: dict[str, Any]) -> dict[str, Any]:
    if node.get("type") == "repeat":
        return {**node, "nodes": [_downgrade_node(child) for child in node.get("nodes") or []]}
    end = node.get("end") or {}
    duration_s = end.get("duration_s") or end.get("expected_duration_s") or 1
    downgraded = {
        key: value for key, value in node.items() if key not in {"end", "power_end", "hr"}
    }
    downgraded["duration_s"] = duration_s
    return downgraded


def _downgrade_prescription(value: Any) -> Any:
    if not isinstance(value, dict) or "nodes" not in value:
        return value
    return {**value, "nodes": [_downgrade_node(node) for node in value.get("nodes") or []]}


def upgrade() -> None:
    op.add_column(
        "workout_session_templates",
        sa.Column(
            "environment",
            sa.String(length=16),
            server_default="unspecified",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "workout_session_template_environment",
        "workout_session_templates",
        "environment IN ('indoor', 'outdoor', 'unspecified')",
    )

    bind = op.get_bind()
    templates = sa.table(
        "workout_session_templates",
        sa.column("id", sa.String),
        sa.column("prescription", postgresql.JSONB),
    )
    for row_id, prescription in bind.execute(sa.select(templates.c.id, templates.c.prescription)):
        bind.execute(
            templates.update()
            .where(templates.c.id == row_id)
            .values(prescription=_migrate_prescription(prescription))
        )

    planned = sa.table(
        "planned_workouts",
        sa.column("id", sa.BigInteger),
        sa.column("params", sa.JSON),
    )
    for row_id, params in bind.execute(sa.select(planned.c.id, planned.c.params)):
        if not isinstance(params, dict):
            continue
        snapshot = params.get("snapshot")
        if not isinstance(snapshot, dict):
            continue
        source = snapshot.get("source_prescription")
        if source is None:
            continue
        snapshot = {**snapshot, "source_prescription": _migrate_prescription(source)}
        bind.execute(
            planned.update()
            .where(planned.c.id == row_id)
            .values(params={**params, "snapshot": snapshot})
        )


def downgrade() -> None:
    bind = op.get_bind()
    templates = sa.table(
        "workout_session_templates",
        sa.column("id", sa.String),
        sa.column("prescription", postgresql.JSONB),
    )
    for row_id, prescription in bind.execute(sa.select(templates.c.id, templates.c.prescription)):
        bind.execute(
            templates.update()
            .where(templates.c.id == row_id)
            .values(prescription=_downgrade_prescription(prescription))
        )

    planned = sa.table(
        "planned_workouts",
        sa.column("id", sa.BigInteger),
        sa.column("params", sa.JSON),
    )
    for row_id, params in bind.execute(sa.select(planned.c.id, planned.c.params)):
        if not isinstance(params, dict):
            continue
        snapshot = params.get("snapshot")
        if not isinstance(snapshot, dict):
            continue
        source = snapshot.get("source_prescription")
        if source is None:
            continue
        snapshot = {**snapshot, "source_prescription": _downgrade_prescription(source)}
        bind.execute(
            planned.update()
            .where(planned.c.id == row_id)
            .values(params={**params, "snapshot": snapshot})
        )

    op.drop_constraint(
        "workout_session_template_environment",
        "workout_session_templates",
        type_="check",
    )
    op.drop_column("workout_session_templates", "environment")
