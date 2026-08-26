"""Rename prescription fields to block_layout.

Revision ID: 69016592e240
Revises: 12fa61a50a45
Create Date: 2026-08-26 15:57:26.275149
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "69016592e240"
down_revision: str | Sequence[str] | None = "12fa61a50a45"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rewrite_snapshot(snapshot: dict[str, Any], *, forward: bool) -> dict[str, Any]:
    out = dict(snapshot)
    if forward:
        if "source_prescription" in out:
            out["source_block_layout"] = out.pop("source_prescription")
        if "prescription" in out:
            out["block_layout"] = out.pop("prescription")
    else:
        if "source_block_layout" in out:
            out["source_prescription"] = out.pop("source_block_layout")
        if "block_layout" in out:
            out["prescription"] = out.pop("block_layout")
    return out


def _rewrite_planned(*, forward: bool) -> None:
    bind = op.get_bind()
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
        rewritten = _rewrite_snapshot(snapshot, forward=forward)
        if rewritten == snapshot:
            continue
        bind.execute(
            planned.update()
            .where(planned.c.id == row_id)
            .values(params={**params, "snapshot": rewritten})
        )


def upgrade() -> None:
    op.alter_column(
        "workout_session_templates",
        "prescription",
        new_column_name="block_layout",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        existing_nullable=False,
    )
    _rewrite_planned(forward=True)


def downgrade() -> None:
    _rewrite_planned(forward=False)
    op.alter_column(
        "workout_session_templates",
        "block_layout",
        new_column_name="prescription",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        existing_nullable=False,
    )
