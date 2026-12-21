"""Seed the built-in workout session catalog.

Revision ID: 9b31c0d7a54e
Revises: 385988e7ce05
Create Date: 2026-08-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert

revision: str = "9b31c0d7a54e"
down_revision: str | Sequence[str] | None = "385988e7ce05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

templates = sa.table(
    "workout_session_templates",
    sa.column("id", sa.String),
    sa.column("name", sa.String),
    sa.column("group", sa.String),
    sa.column("description", sa.Text),
    sa.column("environment", sa.String),
    sa.column("default_duration_s", sa.Integer),
    sa.column("default_distance_m", sa.Float),
    sa.column("block_layout", postgresql.JSONB),
)


def _map_step(duration_s: int, pct_map: float, *, cadence: int | None = 90) -> dict:
    return {
        "hr": None,
        "end": {"kind": "time", "duration_s": duration_s},
        "type": "step",
        "power": {"basis": "map", "value": pct_map},
        "cadence": None
        if cadence is None
        else {"max": None, "min": None, "target": cadence},
        "power_end": None,
    }


_I2_FILL = 0.575
_ATP_INTERVAL = [
    _map_step(600, 0.8, cadence=None),
    _map_step(300, _I2_FILL, cadence=None),
]
_MAP_INTERVAL = [
    _map_step(60, 1.0, cadence=None),
    _map_step(240, 0.7, cadence=None),
]
_MAP_SET = {"type": "repeat", "count": 9, "nodes": _MAP_INTERVAL}
_LACTATE_BLOCK = [
    _map_step(1800, _I2_FILL, cadence=None),
    _map_step(1200, 0.7, cadence=None),
    _map_step(600, 0.8, cadence=None),
    _map_step(180, 1.0, cadence=None),
    _map_step(20, 1.3, cadence=None),
]
_CRITICAL_HOUR = [_map_step(1800, 0.57), _map_step(1200, 0.7), _map_step(600, 0.8)]
_BASE_DESCRIPTION = (
    "Develop aerobic efficiency, energy reserves, and fatigue resistance. "
    "Ride a rolling course at a stable low intensity; conversation should "
    "remain easy and fatigue should stay low. Recovery: 1 to 4 h."
)
_CRITICAL_DESCRIPTION = (
    "Build the ability to sustain race-specific workload and a high base "
    "endurance level. Each hour is 30 min I2 (57% MAP), 20 min I3 (70% MAP), "
    "and 10 min I4 (80% MAP), held without accumulating excessive fatigue. "
    "Recovery: 24 to 48 h."
)
_RHYTHM_DESCRIPTION = (
    "Learn to follow changes in pace and maintain efficiency during "
    "repeated I2/I3 variations. Keep pedalling smooth. Recovery: 6 to 12 h."
)
_RHYTHM_STEADY_DESCRIPTION = (
    "Learn to hold a stable I3 rhythm after an easy I2 start. Keep pedalling "
    "smooth and finish in I2. Recovery: 6 to 12 h."
)
_I2_15 = _map_step(900, 0.57)
_RHYTHM_INTERVAL = [_map_step(900, 0.57), _map_step(900, 0.7)]

TEMPLATES: list[dict] = [
    {
        "id": "grappe-session-01",
        "name": "Recovery",
        "group": "endurance",
        "description": "Restore physical and mental freshness after competition or a heavy "
        "training block. Ride a flat route in a small gear, stay relaxed in I1, "
        "and keep the legs spinning freely. Recovery: immediate.",
        "environment": "unspecified",
        "default_duration_s": 3600,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [
                {
                    "hr": None,
                    "end": {"kind": "time", "duration_s": 3600},
                    "type": "step",
                    "power": {"basis": "map", "value": 0.45},
                    "cadence": {"max": None, "min": None, "target": 90},
                    "power_end": None,
                }
            ],
            "remaining_target": {"basis": "map", "value": 0.45},
            "duration_behavior": "repeat",
        },
    },
    {
        "id": "grappe-session-03",
        "name": "Base Endurance - Short",
        "group": "endurance",
        "description": _BASE_DESCRIPTION,
        "environment": "unspecified",
        "default_duration_s": 7200,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [_map_step(7200, 0.57)],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-16",
        "name": "Base Endurance - Long",
        "group": "endurance",
        "description": _BASE_DESCRIPTION,
        "environment": "unspecified",
        "default_duration_s": 10800,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [_map_step(10800, 0.57)],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-04",
        "name": "Critical Endurance - Short",
        "group": "endurance",
        "description": _CRITICAL_DESCRIPTION,
        "environment": "unspecified",
        "default_duration_s": 7200,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [{"type": "repeat", "count": 2, "nodes": _CRITICAL_HOUR}],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-17",
        "name": "Critical Endurance - Long",
        "group": "endurance",
        "description": _CRITICAL_DESCRIPTION,
        "environment": "unspecified",
        "default_duration_s": 10800,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [{"type": "repeat", "count": 3, "nodes": _CRITICAL_HOUR}],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-05",
        "name": "Supra-critical Endurance",
        "group": "endurance",
        "description": "Prepare for exceptionally long or demanding events by stacking four "
        "hours of the critical endurance block (30 min I2, 20 min I3, 10 min "
        "I4). Keep feeding and hydration disciplined and avoid an intensity "
        "drift late in the ride. Recovery: 48 to 72 h.",
        "environment": "unspecified",
        "default_duration_s": 14400,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [{"type": "repeat", "count": 4, "nodes": _CRITICAL_HOUR}],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-06",
        "name": "Rhythm Interval - Short",
        "group": "endurance",
        "description": _RHYTHM_DESCRIPTION,
        "environment": "unspecified",
        "default_duration_s": 5400,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [
                _I2_15,
                {"type": "repeat", "count": 2, "nodes": _RHYTHM_INTERVAL},
                _I2_15,
            ],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-18",
        "name": "Rhythm - Short",
        "group": "endurance",
        "description": _RHYTHM_STEADY_DESCRIPTION,
        "environment": "unspecified",
        "default_duration_s": 5400,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [_I2_15, _map_step(3600, 0.7), _I2_15],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-19",
        "name": "Rhythm - Long",
        "group": "endurance",
        "description": _RHYTHM_STEADY_DESCRIPTION,
        "environment": "unspecified",
        "default_duration_s": 7200,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [_I2_15, _map_step(5400, 0.7), _I2_15],
            "remaining_target": {"basis": "map", "value": 0.57},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-07",
        "name": "Anaerobic Threshold Power",
        "group": "power_interval",
        "description": "Raise sustainable threshold power and resistance to fatigue. Hold a "
        "controlled I4 effort with regular breathing and stable technique; the "
        "last repetition should be demanding but repeatable. Recovery: 6 to 12 "
        "h.",
        "environment": "unspecified",
        "default_duration_s": 3600,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [{"type": "repeat", "count": 4, "nodes": _ATP_INTERVAL}],
            "remaining_target": {"basis": "map", "value": _I2_FILL},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-08",
        "name": "Maximal Aerobic Power — Short",
        "group": "power_interval",
        "description": "Develop maximal aerobic power with short I5 efforts and I3 recoveries. "
        "Keep power even across every repetition and stop before technique "
        "deteriorates. Recovery: 12 to 24 h.",
        "environment": "unspecified",
        "default_duration_s": 2700,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [_MAP_SET],
            "remaining_target": {"basis": "map", "value": _I2_FILL},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-09",
        "name": "Maximal Aerobic Power — Long",
        "group": "power_interval",
        "description": "Develop maximal aerobic power by repeating the short MAP set twice, "
        "with 20 min I2 between sets. Keep the final effort close to the first. "
        "Recovery: 12 to 36 h.",
        "environment": "unspecified",
        "default_duration_s": 6600,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [
                _MAP_SET,
                _map_step(1200, _I2_FILL, cadence=None),
                _MAP_SET,
            ],
            "remaining_target": {"basis": "map", "value": _I2_FILL},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-10",
        "name": "Lactate Tolerance",
        "group": "power_interval",
        "description": "Improve tolerance of severe acidosis by repeating a climb through I2, "
        "I3, I4, and I5 into a short I6 effort three times. Keep technique sound "
        "as intensity rises. Recovery: 12 to 24 h.",
        "environment": "unspecified",
        "default_duration_s": 11400,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [{"type": "repeat", "count": 3, "nodes": _LACTATE_BLOCK}],
            "remaining_target": {"basis": "map", "value": _I2_FILL},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-11",
        "name": "Submaximal Strength",
        "group": "cadence_force",
        "description": "Develop force endurance while keeping the cardiovascular load "
        "controlled. Stay seated with a stable torso, use a large gear, and "
        "apply pressure through the complete pedal stroke. Recovery: 12 to 24 "
        "h.",
        "environment": "unspecified",
        "default_duration_s": 5700,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [
                _map_step(1200, _I2_FILL),
                {
                    "type": "repeat",
                    "count": 6,
                    "nodes": [
                        _map_step(300, 0.7, cadence=45),
                        _map_step(300, _I2_FILL, cadence=100),
                    ],
                },
                _map_step(900, _I2_FILL),
            ],
            "remaining_target": {"basis": "map", "value": _I2_FILL},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-12",
        "name": "Maximal Strength",
        "group": "sprint",
        "description": "Develop maximal force and improve recruitment of fast motor units. "
        "Accelerate from very low cadence in a large gear for less than ten "
        "seconds, with complete recovery between efforts. Recovery: 12 to 24 h.",
        "environment": "unspecified",
        "default_duration_s": 4864,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [
                {
                    "hr": None,
                    "end": {"kind": "time", "duration_s": 1500},
                    "type": "step",
                    "power": {"basis": "map", "value": 0.45},
                    "cadence": {"max": None, "min": None, "target": 90},
                    "power_end": None,
                },
                {
                    "type": "repeat",
                    "count": 8,
                    "nodes": [
                        {
                            "hr": None,
                            "end": {"kind": "time", "duration_s": 8},
                            "type": "step",
                            "power": {"basis": "map", "value": 2.0},
                            "cadence": {"max": None, "min": None, "target": 50},
                            "power_end": None,
                        },
                        {
                            "hr": None,
                            "end": {"kind": "time", "duration_s": 300},
                            "type": "step",
                            "power": {"basis": "map", "value": 0.45},
                            "cadence": {"max": None, "min": None, "target": 90},
                            "power_end": None,
                        },
                    ],
                },
                {
                    "hr": None,
                    "end": {"kind": "time", "duration_s": 900},
                    "type": "step",
                    "power": {"basis": "map", "value": 0.45},
                    "cadence": {"max": None, "min": None, "target": 90},
                    "power_end": None,
                },
            ],
            "remaining_target": {"basis": "map", "value": 0.45},
            "duration_behavior": "fill",
        },
    },
    {
        "id": "grappe-session-13",
        "name": "Velocity",
        "group": "cadence_force",
        "description": "Improve coordination and economy at high cadence without bouncing in "
        "the saddle. Use a small gear and increase cadence progressively while "
        "keeping the upper body relaxed. Recovery: 6 to 12 h.",
        "environment": "unspecified",
        "default_duration_s": 5700,
        "default_distance_m": None,
        "block_layout": {
            "nodes": [
                _map_step(1200, _I2_FILL),
                {
                    "type": "repeat",
                    "count": 6,
                    "nodes": [
                        _map_step(300, 0.7, cadence=110),
                        _map_step(300, _I2_FILL, cadence=90),
                    ],
                },
                _map_step(900, _I2_FILL),
            ],
            "remaining_target": {"basis": "map", "value": _I2_FILL},
            "duration_behavior": "fill",
        },
    },
]


_DROPPED_TEMPLATE_IDS = ("grappe-session-02", "grappe-session-14", "grappe-session-15")


def upgrade() -> None:
    op.execute(templates.delete().where(templates.c.id.in_(_DROPPED_TEMPLATE_IDS)))
    # Databases created before the catalog moved into this revision already hold the rows.
    op.execute(insert(templates).values(TEMPLATES).on_conflict_do_nothing(index_elements=["id"]))


def downgrade() -> None:
    op.execute(templates.delete().where(templates.c.id.in_([t["id"] for t in TEMPLATES])))
