"""Workout session templates and planned-workout MAP snapshots.

Revision ID: 0e61e602fff9
Revises: 3112dba52563
Create Date: 2026-08-24 16:49:00.340287
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0e61e602fff9"
down_revision: str | Sequence[str] | None = "3112dba52563"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _power(basis: str, value: float) -> dict:
    return {"basis": basis, "value": value}


def _step(duration_s: int, value: float, label: str, basis: str) -> dict:
    return {
        "type": "step",
        "duration_s": duration_s,
        "label": label,
        "power": _power(basis, value),
    }


def _intervals(
    count: int,
    work_s: int,
    work_value: float,
    rest_s: int,
    rest_value: float,
    basis: str,
) -> list[dict]:
    pair = {
        "type": "repeat",
        "count": count - 1,
        "nodes": [
            _step(work_s, work_value, "Interval", basis),
            _step(rest_s, rest_value, "Recovery", basis),
        ],
    }
    return [pair, _step(work_s, work_value, "Final interval", basis)]


def _prescription(
    nodes: list[dict],
    *,
    basis: str,
    remaining_value: float,
    behavior: str = "fill",
) -> dict:
    return {
        "nodes": nodes,
        "duration_behavior": behavior,
        "remaining_target": _power(basis, remaining_value),
    }


def _row(
    id_: str,
    name: str,
    group: str,
    tradition: str,
    description: str,
    prescription: dict,
) -> dict:
    def duration(nodes: list[dict]) -> int:
        total = 0
        for node in nodes:
            node_duration = (
                node["duration_s"] if node["type"] == "step" else duration(node["nodes"])
            )
            total += node_duration * (node.get("count") or 1)
        return total

    return {
        "id": id_,
        "name": name,
        "group": group,
        "tradition": tradition,
        "description": description,
        "default_duration_s": duration(prescription["nodes"]),
        "default_distance_m": None,
        "prescription": prescription,
    }


def _seed_rows() -> list[dict]:
    # Grappe targets stay in their native MAP space. Values such as 0.4345
    # preserve the previous 55% FTP warmup under FTP ~= 79% MAP.
    map_warmup_55 = _step(900, 0.4345, "Warmup", "map")
    map_cooldown_55 = _step(600, 0.4345, "Cooldown", "map")
    map_cooldown_50 = _step(600, 0.395, "Cooldown", "map")
    ftp_warmup_55 = _step(900, 0.55, "Warmup", "ftp")
    ftp_cooldown_55 = _step(600, 0.55, "Cooldown", "ftp")
    ftp_cooldown_50 = _step(600, 0.50, "Cooldown", "ftp")
    return [
        _row(
            "grappe-i1-recovery-60",
            "I1 · Recovery 60 min",
            "endurance",
            "Grappe ESIE",
            "Active recovery ride, <50% MAP. Spinning, no force on the pedals.",
            _prescription(
                [_step(3600, 0.45, "Steady I1", "map")],
                basis="map",
                remaining_value=0.45,
                behavior="repeat",
            ),
        ),
        _row(
            "grappe-i2-endurance-180",
            "I2 · Fundamental Endurance 3 h",
            "endurance",
            "Grappe ESIE",
            "Long aerobic ride, 50-65% MAP. Conversation easy throughout.",
            _prescription(
                [_step(10800, 0.58, "Steady I2", "map")],
                basis="map",
                remaining_value=0.58,
                behavior="repeat",
            ),
        ),
        _row(
            "grappe-i3-tempo-60",
            "I3 · Tempo 60 min",
            "endurance",
            "Grappe ESIE",
            "Sustained tempo, 65-75% MAP. Breathing becomes deliberate.",
            _prescription(
                [map_warmup_55, _step(3600, 0.70, "Steady I3", "map"), map_cooldown_55],
                basis="map",
                remaining_value=0.70,
            ),
        ),
        _row(
            "grappe-i4-4x10",
            "I4 · 4 × 10 min Threshold",
            "power_interval",
            "Grappe ESIE",
            "Classic 4×10' threshold (75-85% MAP) with 5' rest. SV2 work.",
            _prescription(
                [
                    map_warmup_55,
                    *_intervals(4, 600, 0.80, 300, 0.4345, "map"),
                    map_cooldown_55,
                ],
                basis="map",
                remaining_value=0.4345,
            ),
        ),
        _row(
            "grappe-i5-5x5",
            "I5 · 5 × 5 min VO₂max",
            "power_interval",
            "Grappe ESIE",
            "PMA intervals (85-100% MAP) with equal-duration rest.",
            _prescription(
                [
                    map_warmup_55,
                    *_intervals(5, 300, 0.95, 300, 0.395, "map"),
                    map_cooldown_55,
                ],
                basis="map",
                remaining_value=0.395,
            ),
        ),
        _row(
            "grappe-i6-5x1",
            "I6 · 5 × 1 min Anaerobic",
            "power_interval",
            "Grappe ESIE",
            "Capacité anaérobie, 100-180% MAP. 4' rest between reps.",
            _prescription(
                [
                    map_warmup_55,
                    *_intervals(5, 60, 1.30, 240, 0.395, "map"),
                    map_cooldown_50,
                ],
                basis="map",
                remaining_value=0.395,
            ),
        ),
        _row(
            "grappe-i7-10x10s",
            "I7 · 10 × 10 s Sprints",
            "sprint",
            "Grappe ESIE",
            "Maximal sprints, >180% MAP. 2' rest. Neuromuscular focus.",
            _prescription(
                [
                    map_warmup_55,
                    *_intervals(10, 10, 2.30, 120, 0.395, "map"),
                    map_cooldown_50,
                ],
                basis="map",
                remaining_value=0.395,
            ),
        ),
        _row(
            "coggan-ss-3x12",
            "Sweet Spot · 3 × 12 min",
            "power_interval",
            "Coggan",
            "3×12' at 91% FTP, 5' rest. The classic high-return aerobic block.",
            _prescription(
                [
                    ftp_warmup_55,
                    *_intervals(3, 720, 0.91, 300, 0.55, "ftp"),
                    ftp_cooldown_55,
                ],
                basis="ftp",
                remaining_value=0.55,
            ),
        ),
        _row(
            "coggan-the-2x20",
            "Threshold · 2 × 20 min",
            "power_interval",
            "Coggan",
            "2×20' at 100% FTP, 8' rest. Lactate threshold benchmark.",
            _prescription(
                [
                    ftp_warmup_55,
                    *_intervals(2, 1200, 1.00, 480, 0.55, "ftp"),
                    ftp_cooldown_55,
                ],
                basis="ftp",
                remaining_value=0.55,
            ),
        ),
        _row(
            "coggan-ou-3x8",
            "Over-Unders · 3 × 8 min",
            "power_interval",
            "Coggan",
            "3×8' alternating 30 s @ 105% / 30 s @ 95% FTP, 5' rest. "
            "Approximated as steady 100% FTP for TSS.",
            _prescription(
                [
                    ftp_warmup_55,
                    *_intervals(3, 480, 1.00, 300, 0.55, "ftp"),
                    ftp_cooldown_55,
                ],
                basis="ftp",
                remaining_value=0.55,
            ),
        ),
        _row(
            "coggan-vo2-6x3",
            "VO₂max · 6 × 3 min",
            "power_interval",
            "Coggan",
            "6×3' at 120% FTP, 3' rest. Aerobic capacity.",
            _prescription(
                [
                    ftp_warmup_55,
                    *_intervals(6, 180, 1.20, 180, 0.50, "ftp"),
                    ftp_cooldown_50,
                ],
                basis="ftp",
                remaining_value=0.50,
            ),
        ),
        _row(
            "coggan-ana-5x2",
            "Anaerobic · 5 × 2 min",
            "power_interval",
            "Coggan",
            "5×2' at 135% FTP, 4' rest. W' / anaerobic capacity.",
            _prescription(
                [
                    ftp_warmup_55,
                    *_intervals(5, 120, 1.35, 240, 0.50, "ftp"),
                    ftp_cooldown_50,
                ],
                basis="ftp",
                remaining_value=0.50,
            ),
        ),
    ]


def upgrade() -> None:
    templates = op.create_table(
        "workout_session_templates",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("group", sa.String(length=32), nullable=False),
        sa.Column("tradition", sa.String(length=80), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("default_duration_s", sa.Integer(), nullable=True),
        sa.Column("default_distance_m", sa.Float(), nullable=True),
        sa.Column("prescription", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
            "\"group\" IN ('endurance', 'sprint', 'power_interval', 'cadence_force')",
            name="workout_session_template_group",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_workout_session_templates_group"),
        "workout_session_templates",
        ["group"],
    )
    op.bulk_insert(templates, _seed_rows())
    op.add_column("planned_workouts", sa.Column("map_used", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("planned_workouts", "map_used")
    op.drop_index(
        op.f("ix_workout_session_templates_group"),
        table_name="workout_session_templates",
    )
    op.drop_table("workout_session_templates")
