"""Start the threshold and MAP interval sessions on their easy step.

Anaerobic Threshold Power and both Maximal Aerobic Power sessions used to open
on the hard step (I4 / I5) and close on the easy one. The repeats now run easy
first, so each session eases in and finishes on the hard effort.

Revision ID: 83ab772946d8
Revises: 3703f44b9d76
Create Date: 2026-08-30
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "83ab772946d8"
down_revision: str | Sequence[str] | None = "3703f44b9d76"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_I2_FILL = 0.575


def _map_step(duration_s: int, pct_map: float) -> dict:
    return {
        "hr": None,
        "end": {"kind": "time", "duration_s": duration_s},
        "type": "step",
        "power": {"basis": "map", "value": pct_map},
        "cadence": None,
        "power_end": None,
    }


def _layouts(*, easy_first: bool) -> dict[str, dict]:
    atp_interval = [_map_step(300, _I2_FILL), _map_step(600, 0.8)]
    map_interval = [_map_step(240, 0.7), _map_step(60, 1.0)]
    if not easy_first:
        atp_interval.reverse()
        map_interval.reverse()
    map_set = {"type": "repeat", "count": 9, "nodes": map_interval}
    fill = {
        "remaining_target": {"basis": "map", "value": _I2_FILL},
        "duration_behavior": "fill",
    }
    return {
        "grappe-session-07": {
            "nodes": [{"type": "repeat", "count": 4, "nodes": atp_interval}],
            **fill,
        },
        "grappe-session-08": {"nodes": [map_set], **fill},
        "grappe-session-09": {
            "nodes": [map_set, _map_step(1200, _I2_FILL), map_set],
            **fill,
        },
    }


def _apply(layouts: dict[str, dict]) -> None:
    bind = op.get_bind()
    for template_id, block_layout in layouts.items():
        bind.execute(
            sa.text(
                """
                UPDATE workout_session_templates
                SET block_layout = CAST(:block_layout AS jsonb)
                WHERE id = :template_id
                """
            ),
            {"block_layout": json.dumps(block_layout), "template_id": template_id},
        )


def upgrade() -> None:
    _apply(_layouts(easy_first=True))


def downgrade() -> None:
    _apply(_layouts(easy_first=False))
