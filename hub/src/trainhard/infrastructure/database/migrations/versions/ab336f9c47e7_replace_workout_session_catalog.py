"""Replace the built-in workout session catalog.

Revision ID: ab336f9c47e7
Revises: 0e61e602fff9
Create Date: 2026-08-24 18:25:04.543513
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ab336f9c47e7"
down_revision: str | Sequence[str] | None = "0e61e602fff9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RETIRED_TEMPLATE_IDS = (
    "grappe-i1-recovery-60",
    "grappe-i2-endurance-180",
    "grappe-i3-tempo-60",
    "grappe-i4-4x10",
    "grappe-i5-5x5",
    "grappe-i6-5x1",
    "grappe-i7-10x10s",
    "coggan-ss-3x12",
    "coggan-the-2x20",
    "coggan-ou-3x8",
    "coggan-vo2-6x3",
    "coggan-ana-5x2",
)

NEW_TEMPLATE_IDS = tuple(f"grappe-session-{number:02d}" for number in range(1, 16))

templates = sa.table(
    "workout_session_templates",
    sa.column("id", sa.String),
    sa.column("name", sa.String),
    sa.column("group", sa.String),
    sa.column("tradition", sa.String),
    sa.column("description", sa.Text),
    sa.column("default_duration_s", sa.Integer),
    sa.column("default_distance_m", sa.Float),
    sa.column("prescription", sa.JSON),
    sa.column("archived_at", sa.DateTime(timezone=True)),
)


def _power(value: float | None, basis: str = "map") -> dict:
    return {"basis": basis, "value": value}


def _cadence(
    target: int | None = None,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> dict:
    return {"target": target, "min": minimum, "max": maximum}


def _step(
    duration_s: int,
    value: float | None,
    label: str,
    *,
    basis: str = "map",
    cadence: dict | None = None,
) -> dict:
    step = {
        "type": "step",
        "duration_s": duration_s,
        "label": label,
        "power": _power(value, basis),
    }
    if cadence is not None:
        step["cadence"] = cadence
    return step


def _repeat(count: int, *nodes: dict) -> dict:
    return {"type": "repeat", "count": count, "nodes": list(nodes)}


def _prescription(
    nodes: list[dict],
    *,
    remaining_value: float | None = 0.45,
    remaining_basis: str = "map",
    behavior: str = "fill",
) -> dict:
    return {
        "nodes": nodes,
        "duration_behavior": behavior,
        "remaining_target": _power(remaining_value, remaining_basis),
    }


def _duration(nodes: list[dict]) -> int:
    total = 0
    for node in nodes:
        node_duration = node["duration_s"] if node["type"] == "step" else _duration(node["nodes"])
        total += node_duration * (node.get("count") or 1)
    return total


def _row(
    number: int,
    name: str,
    group: str,
    description: str,
    prescription: dict,
) -> dict:
    return {
        "id": f"grappe-session-{number:02d}",
        "name": name,
        "group": group,
        "tradition": "Grappe",
        "description": description,
        "default_duration_s": _duration(prescription["nodes"]),
        "default_distance_m": None,
        "prescription": prescription,
        "archived_at": None,
    }


def _seed_rows() -> list[dict]:
    i1 = 0.45
    i2 = 0.58
    i3 = 0.70
    i4 = 0.80
    i5 = 0.95
    i7 = 2.00
    return [
        _row(
            1,
            "Recovery",
            "endurance",
            "Restore physical and mental freshness after competition or a heavy "
            "training block. Ride a flat route in a small gear, stay relaxed in "
            "I1, and keep the legs spinning freely. Recovery: immediate.",
            _prescription(
                [_step(60 * 60, i1, "Easy recovery spin", cadence=_cadence(90))],
                remaining_value=i1,
                behavior="repeat",
            ),
        ),
        _row(
            2,
            "Unblocking / Openers",
            "sprint",
            "Wake up muscular reactivity and restore the sensations of intensity "
            "before competition. Complete the efforts seated, smoothly and with "
            "full recovery; finish feeling activated rather than tired. Recovery: 1 h.",
            _prescription(
                [
                    _step(20 * 60, i1, "Progressive warm-up", cadence=_cadence(90)),
                    _repeat(
                        4,
                        _step(10, i7, "Seated acceleration", cadence=_cadence(110)),
                        _step(5 * 60, i1, "Full recovery", cadence=_cadence(90)),
                    ),
                    _step(20 * 60, i1, "Easy finish", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            3,
            "Base Endurance",
            "endurance",
            "Develop aerobic efficiency, energy reserves, and fatigue resistance. "
            "Ride a rolling course at a stable low intensity; conversation should "
            "remain easy and fatigue should stay low. Recovery: 1 to 4 h.",
            _prescription(
                [
                    _step(15 * 60, i1, "Easy start", cadence=_cadence(90)),
                    _step(90 * 60, i2, "Steady base endurance", cadence=_cadence(90)),
                    _step(15 * 60, i1, "Easy finish", cadence=_cadence(90)),
                ],
                remaining_value=i2,
            ),
        ),
        _row(
            4,
            "Critical Endurance",
            "endurance",
            "Build the ability to sustain race-specific workload and a high base "
            "endurance level. Extend the ride progressively and include controlled "
            "I2/I3 work without accumulating excessive fatigue. Recovery: 24 to 48 h.",
            _prescription(
                [
                    _step(30 * 60, i1, "Endurance warm-up", cadence=_cadence(90)),
                    _repeat(
                        3,
                        _step(20 * 60, i2, "Sustained endurance", cadence=_cadence(90)),
                        _step(10 * 60, i3, "Tempo progression", cadence=_cadence(90)),
                    ),
                    _step(30 * 60, i2, "Endurance finish", cadence=_cadence(90)),
                ],
                remaining_value=i2,
            ),
        ),
        _row(
            5,
            "Supra-critical Endurance",
            "endurance",
            "Prepare for exceptionally long or demanding events by exceeding the "
            "usual duration at low-to-moderate intensity. Keep feeding and hydration "
            "disciplined and avoid an intensity drift late in the ride. Recovery: 48 to 72 h.",
            _prescription(
                [
                    _step(30 * 60, i1, "Easy opening", cadence=_cadence(90)),
                    _step(3 * 60 * 60, i2, "Long endurance block", cadence=_cadence(90)),
                    _step(30 * 60, i3, "Controlled late tempo", cadence=_cadence(90)),
                    _step(30 * 60, i1, "Easy return", cadence=_cadence(90)),
                ],
                remaining_value=i2,
            ),
        ),
        _row(
            6,
            "Rhythm",
            "power_interval",
            "Learn to follow changes in pace and maintain efficiency during repeated "
            "variations. Progress through I1, I2, and I3 in compact blocks while "
            "keeping pedalling smooth. Recovery: 6 to 12 h.",
            _prescription(
                [
                    _step(15 * 60, i1, "Warm-up", cadence=_cadence(90)),
                    _repeat(
                        4,
                        _step(5 * 60, i1, "Easy rhythm", cadence=_cadence(90)),
                        _step(5 * 60, i2, "Endurance rhythm", cadence=_cadence(95)),
                        _step(5 * 60, i3, "Tempo rhythm", cadence=_cadence(100)),
                    ),
                    _step(15 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            7,
            "Anaerobic Threshold Power",
            "power_interval",
            "Raise sustainable threshold power and resistance to fatigue. Hold a "
            "controlled I4 effort with regular breathing and stable technique; the "
            "last repetition should be demanding but repeatable. Recovery: 6 to 12 h.",
            _prescription(
                [
                    _step(20 * 60, i1, "Progressive warm-up", cadence=_cadence(90)),
                    _repeat(
                        4,
                        _step(10 * 60, i4, "Threshold effort", cadence=_cadence(90)),
                        _step(5 * 60, i1, "Recovery", cadence=_cadence(90)),
                    ),
                    _step(10 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            8,
            "Maximal Aerobic Power — Short",
            "power_interval",
            "Develop maximal aerobic power with short work periods and incomplete "
            "recoveries. Keep power and cadence even across every repetition and stop "
            "before technique deteriorates. Recovery: 12 to 24 h.",
            _prescription(
                [
                    _step(20 * 60, i1, "Progressive warm-up", cadence=_cadence(90)),
                    _repeat(
                        2,
                        _repeat(
                            9,
                            _step(60, i5, "MAP effort", cadence=_cadence(100)),
                            _step(60, i1, "Float recovery", cadence=_cadence(90)),
                        ),
                        _step(5 * 60, i1, "Set recovery", cadence=_cadence(90)),
                    ),
                    _step(10 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            9,
            "Maximal Aerobic Power — Long",
            "power_interval",
            "Develop maximal aerobic power through longer repetitions. Accumulate "
            "quality time near MAP while keeping the final effort close to the first. "
            "Recovery between repetitions is active. Recovery: 12 to 36 h.",
            _prescription(
                [
                    _step(20 * 60, i1, "Progressive warm-up", cadence=_cadence(90)),
                    _repeat(
                        2,
                        _repeat(
                            5,
                            _step(2 * 60, i5, "Long MAP effort", cadence=_cadence(100)),
                            _step(2 * 60, i1, "Active recovery", cadence=_cadence(90)),
                        ),
                        _step(8 * 60, i1, "Set recovery", cadence=_cadence(90)),
                    ),
                    _step(10 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            10,
            "Lactate Tolerance",
            "sprint",
            "Improve tolerance of severe acidosis and the ability to repeat intense "
            "efforts. Perform long sprints on a flat road or slight rise, then recover "
            "fully so every repetition remains technically sound. Recovery: 12 to 24 h.",
            _prescription(
                [
                    _step(25 * 60, i1, "Progressive warm-up", cadence=_cadence(90)),
                    _repeat(
                        8,
                        _step(20, i7, "Long maximal sprint", cadence=_cadence(110)),
                        _step(5 * 60, i1, "Full recovery", cadence=_cadence(90)),
                    ),
                    _step(15 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            11,
            "Submaximal Strength",
            "cadence_force",
            "Develop force endurance while keeping the cardiovascular load controlled. "
            "Stay seated with a stable torso, use a large gear, and apply pressure "
            "through the complete pedal stroke. Recovery: 12 to 24 h.",
            _prescription(
                [
                    _step(20 * 60, i1, "Warm-up", cadence=_cadence(90)),
                    _repeat(
                        4,
                        _step(5 * 60, i3, "Low-cadence force", cadence=_cadence(45)),
                        _step(5 * 60, i1, "High-cadence recovery", cadence=_cadence(100)),
                    ),
                    _step(15 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            12,
            "Maximal Strength",
            "cadence_force",
            "Develop maximal force and improve recruitment of fast motor units. "
            "Accelerate from very low cadence in a large gear for less than ten "
            "seconds, with complete recovery between efforts. Recovery: 12 to 24 h.",
            _prescription(
                [
                    _step(25 * 60, i1, "Warm-up", cadence=_cadence(90)),
                    _repeat(
                        8,
                        _step(8, i7, "Maximal force acceleration", cadence=_cadence(50)),
                        _step(5 * 60, i1, "Complete recovery", cadence=_cadence(90)),
                    ),
                    _step(15 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            13,
            "Velocity",
            "cadence_force",
            "Improve coordination and economy at high cadence without bouncing in the "
            "saddle. Use a small gear and increase cadence progressively while keeping "
            "the upper body relaxed. Recovery: 6 to 12 h.",
            _prescription(
                [
                    _step(15 * 60, i1, "Warm-up", cadence=_cadence(90)),
                    _repeat(
                        10,
                        _step(60, i2, "Fast spin", cadence=_cadence(120)),
                        _step(3 * 60, i1, "Easy spin", cadence=_cadence(90)),
                    ),
                    _step(15 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            14,
            "Pedaling Technique",
            "cadence_force",
            "Improve pedalling efficiency and coordination across different positions. "
            "Alternate seated technique drills, single-leg focus, and cadence changes "
            "on a flat or gently rolling route. Recovery: rapid.",
            _prescription(
                [
                    _step(15 * 60, i1, "Warm-up", cadence=_cadence(90)),
                    _repeat(
                        6,
                        _step(2 * 60, i1, "Left-leg focus", cadence=_cadence(85)),
                        _step(2 * 60, i1, "Right-leg focus", cadence=_cadence(85)),
                        _step(3 * 60, i2, "Smooth complete stroke", cadence=_cadence(100)),
                    ),
                    _step(15 * 60, i1, "Cooldown", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
        _row(
            15,
            "Time-trial Warm-up",
            "power_interval",
            "Prepare the cardiovascular, muscular, and technical systems immediately "
            "before a time trial. Progress cadence and intensity in short controlled "
            "steps, then finish with a brief opener and enough time to settle.",
            _prescription(
                [
                    _step(10 * 60, i1, "Easy spin", cadence=_cadence(90)),
                    _step(5 * 60, i2, "Build cadence", cadence=_cadence(100)),
                    _step(2 * 60, i3, "Fast cadence", cadence=_cadence(110)),
                    _step(5 * 60, i1, "Reset", cadence=_cadence(80)),
                    _step(5 * 60, i2, "Progressive build", cadence=_cadence(90)),
                    _step(5 * 60, i3, "Strong build", cadence=_cadence(100)),
                    _step(3 * 60, i4, "Threshold activation", cadence=_cadence(105)),
                    _step(60, i5, "MAP opener", cadence=_cadence(110)),
                    _step(5 * 60, i1, "Easy finish", cadence=_cadence(90)),
                ],
                remaining_value=i1,
            ),
        ),
    ]


def upgrade() -> None:
    op.execute(
        sa.update(templates)
        .where(templates.c.id.in_(RETIRED_TEMPLATE_IDS))
        .values(archived_at=sa.func.now())
    )
    op.bulk_insert(templates, _seed_rows())


def downgrade() -> None:
    op.execute(sa.delete(templates).where(templates.c.id.in_(NEW_TEMPLATE_IDS)))
    op.execute(
        sa.update(templates)
        .where(templates.c.id.in_(RETIRED_TEMPLATE_IDS))
        .values(archived_at=None)
    )
