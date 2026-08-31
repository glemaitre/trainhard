"""Workout block layouts and TSS estimation.

Legacy in-code templates remain for old planned rows. New catalog entries use
typed step/repeat block layouts with native FTP, MAP, watt, and cadence targets.
Planned TSS is derived from the resolved segment power profile using the
standard Coggan formula::

    NP    = (Σ t_i · p_i^4 / Σ t_i)^(1/4)         (4th-power mean, %FTP units)
    IF    = NP / FTP
    TSS   = (Σ t_i / 3600) · IF² · 100

Legacy templates speak in %FTP; persisted Grappe block layouts retain %MAP and
are resolved against the athlete's date-effective thresholds when planned.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
        category="Recovery",
        description="Active recovery ride, <50% MAP. Spinning, no force on the pedals.",
        segments=(TemplateSegment(60 * 60, _pct_ftp_from_pct_map(0.45), "Steady I1"),),
    ),
    WorkoutTemplate(
        template_id="grappe-i2-endurance-180",
        name="I2 · Fundamental Endurance 3 h",
        category="Endurance",
        description="Long aerobic ride, 50-65% MAP. Conversation easy throughout.",
        segments=(TemplateSegment(180 * 60, _pct_ftp_from_pct_map(0.58), "Steady I2"),),
    ),
    WorkoutTemplate(
        template_id="grappe-i3-tempo-60",
        name="I3 · Tempo 60 min",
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
        category="Threshold",
        description="Classic 4×10' threshold (75-85% MAP) with 5' rest.",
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
        category="Tempo",
        description="3×12' at 91% FTP, 5' rest. The classic high-return aerobic block.",
        segments=(
            WARMUP_55,
            *_intervals(3, work_s=12 * 60, work_pct=0.91, rest_s=5 * 60, rest_pct=0.55),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="coggan-the-2x20",
        name="Threshold · 2 × 20 min",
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
        category="Threshold",
        description=(
            "3×8' alternating 30 s @ 105% / 30 s @ 95% FTP, 5' rest. "
            "Approximated as steady 100% FTP for TSS."
        ),
        segments=(
            WARMUP_55,
            *_intervals(3, work_s=8 * 60, work_pct=1.00, rest_s=5 * 60, rest_pct=0.55),
            COOLDOWN_55,
        ),
    ),
    WorkoutTemplate(
        template_id="coggan-vo2-6x3",
        name="VO₂max · 6 × 3 min",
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


PowerBasis = Literal["ftp", "map", "watts", "free"]
TemplateGroup = Literal["endurance", "sprint", "power_interval", "cadence_force"]
SessionEnvironment = Literal["indoor", "outdoor", "unspecified"]
_GROUP_ORDER: dict[str, int] = {
    "endurance": 0,
    "power_interval": 1,
    "cadence_force": 2,
    "sprint": 3,
}
_CATALOG_FAMILY_PREFIXES: tuple[str, ...] = (
    "recovery",
    "base",
    "critical",
    "supra",
    "rhythm",
    "anaerobic",
    "maximal",
    "lactate",
)


def catalog_family_rank(name: str) -> int:
    lowered = name.casefold()
    for index, prefix in enumerate(_CATALOG_FAMILY_PREFIXES):
        if lowered.startswith(prefix):
            return index
    return len(_CATALOG_FAMILY_PREFIXES)


def catalog_sort_key(
    name: str,
    group: str,
    duration_s: int,
    tss: float,
) -> tuple[int, int, int, float, str]:
    """Recovery → base → critical → supra-critical → rhythm, then duration, then TSS."""

    return (
        _GROUP_ORDER.get(group, len(_GROUP_ORDER)),
        catalog_family_rank(name),
        duration_s,
        tss,
        name.casefold(),
    )


# Outdoor distance steps without an expected duration use this speed for TSS.
ASSUMED_SPEED_MPS = 7.5


class PowerTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    basis: PowerBasis
    value: float | None = Field(default=None, gt=0)

    @model_validator(mode="before")
    @classmethod
    def collapse_legacy_band(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        migrated = {key: value for key, value in data.items() if key not in {"min", "max"}}
        if migrated.get("value") is None:
            lo, hi = data.get("min"), data.get("max")
            if lo is not None and hi is not None:
                migrated["value"] = (lo + hi) / 2
            elif lo is not None:
                migrated["value"] = lo
            elif hi is not None:
                migrated["value"] = hi
        return migrated

    @model_validator(mode="after")
    def validate_value(self) -> PowerTarget:
        if self.basis == "free":
            if self.value is not None:
                raise ValueError("free power targets cannot have a value")
            return self
        if self.value is None:
            raise ValueError(f"{self.basis} power targets require a value")
        return self

    def midpoint(self) -> float | None:
        if self.basis == "free":
            return None
        return self.value


class CadenceTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: int | None = Field(default=None, gt=0)
    min: int | None = Field(default=None, gt=0)
    max: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_range(self) -> CadenceTarget:
        if self.target is None and self.min is None and self.max is None:
            raise ValueError("cadence target requires target, min, or max")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("cadence min cannot exceed max")
        return self


class HeartRateTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: int | None = Field(default=None, gt=0)
    min: int | None = Field(default=None, gt=0)
    max: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_range(self) -> HeartRateTarget:
        if self.target is None and self.min is None and self.max is None:
            raise ValueError("heart-rate target requires target, min, or max")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("heart-rate min cannot exceed max")
        return self


class TimeEnd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["time"] = "time"
    duration_s: int = Field(gt=0)


class DistanceEnd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["distance"] = "distance"
    distance_m: float = Field(gt=0)
    expected_duration_s: int | None = Field(default=None, gt=0)


class OpenEnd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["open"] = "open"


StepEnd = Annotated[TimeEnd | DistanceEnd | OpenEnd, Field(discriminator="kind")]


class MeasurementInterval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_t: float = Field(ge=0)
    end_t: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_order(self) -> MeasurementInterval:
        if self.end_t <= self.start_t:
            raise ValueError("measurement interval end must follow its start")
        return self


class BlockLayoutStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["step"] = "step"
    end: StepEnd
    power: PowerTarget
    power_end: PowerTarget | None = None
    cadence: CadenceTarget | None = None
    hr: HeartRateTarget | None = None
    measurement_interval: MeasurementInterval | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_fields(cls, data: Any) -> Any:
        """Stored layouts may still carry a free-text `label` or a bare
        `duration_s`; step names are now derived from the power zone."""

        if not isinstance(data, dict):
            return data
        migrated = {key: value for key, value in data.items() if key != "label"}
        duration_s = migrated.pop("duration_s", None)
        if "end" not in migrated and duration_s is not None:
            migrated["end"] = {"kind": "time", "duration_s": duration_s}
        return migrated


class BlockLayoutRepeat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["repeat"] = "repeat"
    count: int = Field(gt=0)
    nodes: list[BlockLayoutNode] = Field(min_length=1)


BlockLayoutNode = Annotated[
    BlockLayoutStep | BlockLayoutRepeat,
    Field(discriminator="type"),
]
BlockLayoutRepeat.model_rebuild()


def _remove_free_power_nodes(nodes: Any) -> list[Any]:
    if not isinstance(nodes, list):
        return nodes
    measurable: list[Any] = []
    for node in nodes:
        if not isinstance(node, dict):
            measurable.append(node)
        elif node.get("type") == "repeat":
            children = _remove_free_power_nodes(node.get("nodes", []))
            if children:
                measurable.append({**node, "nodes": children})
        elif not isinstance(node.get("power"), dict) or node["power"].get("basis") != "free":
            measurable.append(node)
    return measurable


class BlockLayout(BaseModel):
    """Ordered workout nodes plus optional duration-extension behavior."""

    model_config = ConfigDict(extra="forbid")

    nodes: list[BlockLayoutNode]
    duration_behavior: Literal["fill"] = "fill"
    default_power: PowerTarget | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_remaining_target(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        remaining = data.get("remaining_target")
        migrated = {key: value for key, value in data.items() if key != "remaining_target"}
        if "default_power" not in migrated and remaining is not None:
            migrated["default_power"] = remaining
        migrated["duration_behavior"] = "fill"
        default_power = migrated.get("default_power")
        if default_power is None or (
            isinstance(default_power, dict) and default_power.get("basis") == "free"
        ):
            migrated["default_power"] = {"basis": "map", "value": 0.575}
        migrated["nodes"] = _remove_free_power_nodes(migrated.get("nodes", []))
        return migrated

    @model_validator(mode="after")
    def validate_fill_target(self) -> BlockLayout:
        if self.default_power is None or self.default_power.basis == "free":
            raise ValueError("block layouts require a measurable default_power")
        return self


class ExpandedBlockLayoutStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duration_s: int
    end: StepEnd
    power: PowerTarget
    power_end: PowerTarget | None = None
    resolved_watts: float | None
    resolved_watts_end: float | None = None
    resolved_watts_min: float | None = None
    resolved_watts_max: float | None = None
    pct_ftp: float
    cadence: CadenceTarget | None = None
    hr: HeartRateTarget | None = None
    measurement_interval: MeasurementInterval | None = None


@dataclass(frozen=True)
class BlockLayoutEstimate:
    duration_s: int
    intensity_factor: float
    tss: float


def parse_block_layout(value: dict[str, Any]) -> BlockLayout:
    return BlockLayout.model_validate(value)


def nominal_duration_s(step: BlockLayoutStep) -> int:
    end = step.end
    if isinstance(end, TimeEnd):
        return end.duration_s
    if isinstance(end, DistanceEnd):
        if end.expected_duration_s is not None:
            return end.expected_duration_s
        return max(1, round(end.distance_m / ASSUMED_SPEED_MPS))
    return 0


def _flatten_nodes(nodes: list[BlockLayoutNode]) -> list[BlockLayoutStep]:
    flattened: list[BlockLayoutStep] = []
    for node in nodes:
        if isinstance(node, BlockLayoutStep):
            flattened.append(node)
        else:
            children = _flatten_nodes(node.nodes)
            for _ in range(node.count):
                flattened.extend(child.model_copy(deep=True) for child in children)
    return flattened


def _resolve_power(
    target: PowerTarget,
    *,
    ftp_watts: float | None,
    map_watts: float | None,
    require_ftp_for_watts: bool = False,
) -> tuple[float | None, float, float | None, float | None]:
    """Return watts, %FTP, and the same watt bounds used by compliance."""

    if target.basis == "free":
        return None, 0.0, None, None
    midpoint = target.midpoint()
    assert midpoint is not None

    def as_watts_and_pct(raw: float) -> tuple[float | None, float]:
        if target.basis == "ftp":
            return (ftp_watts * raw if ftp_watts is not None else None, raw)
        if target.basis == "map":
            resolved = map_watts * raw if map_watts is not None else None
            pct_ftp = (
                resolved / ftp_watts
                if resolved is not None and ftp_watts is not None
                else raw / FTP_OVER_MAP
            )
            return resolved, pct_ftp
        if ftp_watts is None:
            if require_ftp_for_watts:
                raise ValueError("absolute watt targets require an FTP")
            return raw, 0.0
        return raw, raw / ftp_watts

    resolved, pct_ftp = as_watts_and_pct(midpoint)
    return resolved, pct_ftp, resolved, resolved


def _timed_copy(step: BlockLayoutStep, duration_s: int) -> BlockLayoutStep:
    end = step.end
    if isinstance(end, TimeEnd):
        new_end: StepEnd = TimeEnd(duration_s=duration_s)
    elif isinstance(end, DistanceEnd):
        new_end = end.model_copy(update={"expected_duration_s": duration_s})
    else:
        new_end = TimeEnd(duration_s=duration_s)
    return step.model_copy(update={"end": new_end}, deep=True)


def _prepare_source(
    steps: list[BlockLayoutStep],
    total_duration_s: int | None,
) -> tuple[list[BlockLayoutStep], int]:
    known = sum(nominal_duration_s(step) for step in steps if not isinstance(step.end, OpenEnd))
    opens = [index for index, step in enumerate(steps) if isinstance(step.end, OpenEnd)]
    if total_duration_s is None and not opens:
        return steps, known
    if total_duration_s is None and known == 0:
        raise ValueError("open steps require an explicit total duration")
    target = total_duration_s if total_duration_s is not None else known
    leftover = max(0, target - known)
    prepared: list[BlockLayoutStep] = []
    if opens and leftover > 0:
        base, extra = divmod(leftover, len(opens))
        open_durations = {
            index: base + (1 if rank < extra else 0) for rank, index in enumerate(opens)
        }
    else:
        open_durations = {}
    for index, step in enumerate(steps):
        if isinstance(step.end, OpenEnd):
            duration_s = open_durations.get(index, 0)
            if duration_s <= 0:
                continue
            prepared.append(_timed_copy(step, duration_s))
        else:
            prepared.append(step)
    prepared_known = sum(nominal_duration_s(step) for step in prepared)
    return prepared, (total_duration_s if total_duration_s is not None else prepared_known)


def expand_block_layout(
    block_layout: BlockLayout,
    *,
    ftp_watts: float | None = None,
    map_watts: float | None = None,
    total_duration_s: int | None = None,
    require_ftp_for_watts: bool = False,
) -> list[ExpandedBlockLayoutStep]:
    """Expand repeats and apply a deterministic total-duration override."""

    flattened = _flatten_nodes(block_layout.nodes)
    source, target_duration = _prepare_source(flattened, total_duration_s)
    if target_duration <= 0:
        if not source:
            return []
        raise ValueError("total duration must be positive")

    selected: list[BlockLayoutStep] = []
    remaining = target_duration
    index = 0
    while remaining > 0:
        if index >= len(source):
            assert block_layout.default_power is not None
            selected.append(
                BlockLayoutStep(
                    end=TimeEnd(duration_s=remaining),
                    power=block_layout.default_power,
                )
            )
            remaining = 0
            break
        step = source[index]
        duration_s = min(nominal_duration_s(step), remaining)
        selected.append(_timed_copy(step, duration_s))
        remaining -= duration_s
        index += 1

    expanded: list[ExpandedBlockLayoutStep] = []
    for step in selected:
        resolved_watts, pct_ftp, watts_min, watts_max = _resolve_power(
            step.power,
            ftp_watts=ftp_watts,
            map_watts=map_watts,
            require_ftp_for_watts=require_ftp_for_watts,
        )
        resolved_end = None
        if step.power_end is not None:
            resolved_end, end_pct, end_min, end_max = _resolve_power(
                step.power_end,
                ftp_watts=ftp_watts,
                map_watts=map_watts,
                require_ftp_for_watts=require_ftp_for_watts,
            )
            pct_ftp = (pct_ftp + end_pct) / 2
            watts_min = (
                min(v for v in (watts_min, end_min) if v is not None)
                if (watts_min is not None or end_min is not None)
                else None
            )
            watts_max = (
                max(v for v in (watts_max, end_max) if v is not None)
                if (watts_max is not None or end_max is not None)
                else None
            )
        expanded.append(
            ExpandedBlockLayoutStep(
                duration_s=nominal_duration_s(step),
                end=step.end,
                power=step.power,
                power_end=step.power_end,
                resolved_watts=resolved_watts,
                resolved_watts_end=resolved_end,
                resolved_watts_min=watts_min,
                resolved_watts_max=watts_max,
                pct_ftp=pct_ftp,
                cadence=step.cadence,
                hr=step.hr,
                measurement_interval=step.measurement_interval,
            )
        )
    return expanded


def estimate_block_layout(steps: list[ExpandedBlockLayoutStep]) -> BlockLayoutEstimate:
    total_s = sum(step.duration_s for step in steps)
    if total_s == 0:
        return BlockLayoutEstimate(0, 0.0, 0.0)
    fourth_sum = sum(step.duration_s * step.pct_ftp**4 for step in steps)
    intensity_factor = (fourth_sum / total_s) ** 0.25
    return BlockLayoutEstimate(
        duration_s=total_s,
        intensity_factor=intensity_factor,
        tss=(total_s / 3600) * intensity_factor**2 * 100,
    )
