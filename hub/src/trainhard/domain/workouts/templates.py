"""Coach-style workout templates and TSS estimator.

Each template is a fixed sequence of segments (warmup, intervals, rest,
cooldown) at a constant %FTP. Planned TSS is derived from the segment power
profile using the standard Coggan formula::

    NP    = (Σ t_i · p_i^4 / Σ t_i)^(1/4)         (4th-power mean, %FTP units)
    IF    = NP / FTP
    TSS   = (Σ t_i / 3600) · IF² · 100

Templates speak in %FTP regardless of tradition (Grappe-style PMA targets are
pre-converted using FTP ≈ 0.79 · MAP). Re-anchoring at read time lets a
single FTP source drive both Grappe- and Coggan-flavoured plans.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


# Conversion factor when expressing %MAP intensities in %FTP space. Matches
# `MAP_FROM_FTP_RATIO` in the frontend (FTP ≈ 79% of MAP).
FTP_OVER_MAP: float = 0.79


@dataclass(frozen=True)
class TemplateSegment:
    duration_s: int
    # Fraction of FTP (0.55 = 55% FTP). Held constant for the segment's
    # duration in the planning model.
    pct_ftp: float
    label: str


Tradition = Literal["Grappe ESIE", "Coggan"]
Category = Literal[
    "Recovery",
    "Endurance",
    "Tempo",
    "Threshold",
    "VO2max",
    "Anaerobic",
    "Sprint",
]


@dataclass(frozen=True)
class WorkoutTemplate:
    template_id: str
    name: str
    tradition: Tradition
    category: Category
    description: str
    segments: tuple[TemplateSegment, ...]


def _pct_ftp_from_pct_map(pct_map: float) -> float:
    """Convert a Grappe-style %MAP target to %FTP space (FTP ≈ 0.79 · MAP)."""
    return pct_map / FTP_OVER_MAP


WARMUP_50 = TemplateSegment(duration_s=15 * 60, pct_ftp=0.50, label="Warmup")
WARMUP_55 = TemplateSegment(duration_s=15 * 60, pct_ftp=0.55, label="Warmup")
COOLDOWN_50 = TemplateSegment(duration_s=10 * 60, pct_ftp=0.50, label="Cooldown")
COOLDOWN_55 = TemplateSegment(duration_s=10 * 60, pct_ftp=0.55, label="Cooldown")


def _intervals(
    n: int,
    work_s: int,
    work_pct: float,
    rest_s: int,
    rest_pct: float,
) -> list[TemplateSegment]:
    out: list[TemplateSegment] = []
    for i in range(n):
        out.append(TemplateSegment(work_s, work_pct, f"Interval {i + 1}"))
        # The final rest is dropped — it's the cooldown's job.
        if i < n - 1:
            out.append(TemplateSegment(rest_s, rest_pct, f"Rest {i + 1}"))
    return out


TEMPLATES: tuple[WorkoutTemplate, ...] = (
    # ---- Grappe ESIE ----------------------------------------------------
    WorkoutTemplate(
        template_id="grappe-i1-recovery-60",
        name="I1 · Recovery 60 min",
        tradition="Grappe ESIE",
        category="Recovery",
        description="Active recovery ride, <50% MAP. Spinning, no force on the pedals.",
        segments=(
            TemplateSegment(60 * 60, _pct_ftp_from_pct_map(0.45), "Steady I1"),
        ),
    ),
    WorkoutTemplate(
        template_id="grappe-i2-endurance-180",
        name="I2 · Fundamental Endurance 3 h",
        tradition="Grappe ESIE",
        category="Endurance",
        description="Long aerobic ride, 50-65% MAP. Conversation easy throughout.",
        segments=(
            TemplateSegment(180 * 60, _pct_ftp_from_pct_map(0.58), "Steady I2"),
        ),
    ),
    WorkoutTemplate(
        template_id="grappe-i3-tempo-60",
        name="I3 · Tempo 60 min",
        tradition="Grappe ESIE",
        category="Tempo",
        description="Sustained tempo, 65-75% MAP. Breathing becomes deliberate.",
        segments=(
            WARMUP_55,
            TemplateSegment(60 * 60, _pct_ftp_from_pct_map(0.70), "Steady I3"),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="grappe-i4-4x10",
        name="I4 · 4 × 10 min Threshold",
        tradition="Grappe ESIE",
        category="Threshold",
        description="Classic 4×10' threshold (75-85% MAP) with 5' rest. SV2 work.",
        segments=(
            WARMUP_55,
            *_intervals(
                4,
                work_s=10 * 60,
                work_pct=_pct_ftp_from_pct_map(0.80),
                rest_s=5 * 60,
                rest_pct=0.55,
            ),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="grappe-i5-5x5",
        name="I5 · 5 × 5 min VO₂max",
        tradition="Grappe ESIE",
        category="VO2max",
        description="PMA intervals (85-100% MAP) with equal-duration rest.",
        segments=(
            WARMUP_55,
            *_intervals(
                5,
                work_s=5 * 60,
                work_pct=_pct_ftp_from_pct_map(0.95),
                rest_s=5 * 60,
                rest_pct=0.50,
            ),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="grappe-i6-5x1",
        name="I6 · 5 × 1 min Anaerobic",
        tradition="Grappe ESIE",
        category="Anaerobic",
        description="Capacité anaérobie, 100-180% MAP. 4' rest between reps.",
        segments=(
            WARMUP_55,
            *_intervals(
                5,
                work_s=60,
                work_pct=_pct_ftp_from_pct_map(1.30),
                rest_s=4 * 60,
                rest_pct=0.50,
            ),
            COOLDOWN_50,
        ),
    ),
    WorkoutTemplate(
        template_id="grappe-i7-10x10s",
        name="I7 · 10 × 10 s Sprints",
        tradition="Grappe ESIE",
        category="Sprint",
        description="Maximal sprints, >180% MAP. 2' rest. Neuromuscular focus.",
        segments=(
            WARMUP_55,
            *_intervals(
                10,
                work_s=10,
                work_pct=_pct_ftp_from_pct_map(2.30),
                rest_s=2 * 60,
                rest_pct=0.50,
            ),
            COOLDOWN_50,
        ),
    ),
    # ---- Coggan / Allen --------------------------------------------------
    WorkoutTemplate(
        template_id="coggan-ss-3x12",
        name="Sweet Spot · 3 × 12 min",
        tradition="Coggan",
        category="Tempo",
        description="3×12' at 91% FTP, 5' rest. The classic high-return aerobic block.",
        segments=(
            WARMUP_55,
            *_intervals(3, work_s=12 * 60, work_pct=0.91, rest_s=5 * 60, rest_pct=0.55),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="coggan-thr-2x20",
        name="Threshold · 2 × 20 min",
        tradition="Coggan",
        category="Threshold",
        description="2×20' at 100% FTP, 8' rest. Lactate threshold benchmark.",
        segments=(
            WARMUP_55,
            *_intervals(2, work_s=20 * 60, work_pct=1.00, rest_s=8 * 60, rest_pct=0.55),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="coggan-ou-3x8",
        name="Over-Unders · 3 × 8 min",
        tradition="Coggan",
        category="Threshold",
        description="3×8' alternating 30 s @ 105% / 30 s @ 95% FTP, 5' rest. Approximated as steady 100% FTP for TSS.",
        segments=(
            WARMUP_55,
            *_intervals(3, work_s=8 * 60, work_pct=1.00, rest_s=5 * 60, rest_pct=0.55),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="coggan-vo2-6x3",
        name="VO₂max · 6 × 3 min",
        tradition="Coggan",
        category="VO2max",
        description="6×3' at 120% FTP, 3' rest. Aerobic capacity.",
        segments=(
            WARMUP_55,
            *_intervals(6, work_s=3 * 60, work_pct=1.20, rest_s=3 * 60, rest_pct=0.50),
            COOLDOWN_50,
        ),
    ),
    WorkoutTemplate(
        template_id="coggan-ana-5x2",
        name="Anaerobic · 5 × 2 min",
        tradition="Coggan",
        category="Anaerobic",
        description="5×2' at 135% FTP, 4' rest. W' / anaerobic capacity.",
        segments=(
            WARMUP_55,
            *_intervals(5, work_s=2 * 60, work_pct=1.35, rest_s=4 * 60, rest_pct=0.50),
            COOLDOWN_50,
        ),
    ),
)


_TEMPLATES_BY_ID: dict[str, WorkoutTemplate] = {t.template_id: t for t in TEMPLATES}


def get_template(template_id: str) -> WorkoutTemplate | None:
    return _TEMPLATES_BY_ID.get(template_id)


@dataclass(frozen=True)
class TssEstimate:
    duration_h: float
    np_pct_ftp: float
    if_: float
    tss: float


def estimate_tss(segments: tuple[TemplateSegment, ...] | list[TemplateSegment]) -> TssEstimate:
    """Coggan TSS from a sequence of fixed-intensity segments.

    Computed in %FTP space — no absolute FTP needed at this stage, just the
    intensity profile. IF == NP/FTP since p_i are already normalized.
    """
    total_s = sum(s.duration_s for s in segments)
    if total_s == 0:
        return TssEstimate(0.0, 0.0, 0.0, 0.0)
    fourth_sum = sum(s.duration_s * (s.pct_ftp**4) for s in segments)
    np_pct_ftp = (fourth_sum / total_s) ** 0.25
    if_ = np_pct_ftp
    duration_h = total_s / 3600.0
    tss = duration_h * (if_**2) * 100.0
    return TssEstimate(
        duration_h=duration_h,
        np_pct_ftp=np_pct_ftp,
        if_=if_,
        tss=tss,
    )
