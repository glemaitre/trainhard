"""Align an expanded block layout to a ride's 1 Hz power (and cadence)."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Literal

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard.analytics import (
    GAP_FILL_S,
    WindowSummary,
    align_elastic_segments,
    align_series,
    build_1hz_altitude_series,
    build_1hz_cadence_series,
    build_1hz_distance_series,
    build_1hz_hr_series,
    build_1hz_power_series,
    series_from_segments,
    summarize_windows,
)

from trainhard_hub.domain.athletes.service import threshold_event_effective_on
from trainhard_hub.domain.planning.resolve import resolved_template_id
from trainhard_hub.domain.planning.snapshot import parse_planned_snapshot
from trainhard_hub.domain.workouts.templates import (
    BlockLayout,
    BlockLayoutRepeat,
    BlockLayoutStep,
    CadenceTarget,
    ExpandedBlockLayoutStep,
    TimeEnd,
    expand_block_layout,
    parse_block_layout,
)
from trainhard_hub.domain.workouts.track import parse_activity_in_process
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideDetectedLap,
    Workout,
    WorkoutFile,
    WorkoutSessionTemplate,
)

ALIGNER_VERSION = 2
MIN_ELASTIC_STEP_S: int = 300
SIGMA_OVER_MAP: float = 0.075
AlignMode = Literal["rigid", "elastic"]


@dataclass(frozen=True)
class DetectedInterval:
    """A summarized ride window with the prescribed step group it came from."""

    summary: WindowSummary
    step_group: int | None


@dataclass(frozen=True)
class LayoutMatch:
    """Result of placing a block layout on a ride."""

    offset: int
    score: float
    matched: bool
    mode: AlignMode
    bounds: tuple[int, ...] | None = None
    terminal_bounds: tuple[int, ...] | None = None
    terminal_score: float | None = None


def rasterize_expanded_steps(
    steps: list[ExpandedBlockLayoutStep],
) -> tuple[np.ndarray, np.ndarray]:
    """Turn expanded steps into 1 Hz expected power and cadence series."""
    durations = [step.duration_s for step in steps]
    power = [step.resolved_watts if step.resolved_watts is not None else np.nan for step in steps]
    power_end = [
        step.resolved_watts_end if step.resolved_watts_end is not None else np.nan for step in steps
    ]
    cadence = [_cadence_rpm(step.cadence) for step in steps]
    return (
        series_from_segments(durations, power, power_end),
        series_from_segments(durations, cadence),
    )


def source_layout_for_workout(
    session: Session, workout: Workout
) -> tuple[BlockLayout | None, float | None, float | None]:
    """Source layout and the thresholds it expands with: override, plan, catalog."""
    plan = workout.fulfilling_plan
    override = _parse_layout(workout.block_layout)
    if override is not None:
        if plan is not None:
            return override, plan.ftp_used, plan.map_used
        return override, *_thresholds_on_day(session, workout)

    if plan is not None:
        snapshot = parse_planned_snapshot(plan.params)
        if snapshot is not None:
            return snapshot.source_block_layout, plan.ftp_used, plan.map_used

    template_id = resolved_template_id(workout)
    if not template_id:
        return None, None, None
    catalog = session.get(WorkoutSessionTemplate, template_id)
    if catalog is None or catalog.archived_at is not None:
        return None, None, None
    layout = _parse_layout(catalog.block_layout)
    if layout is None:
        return None, None, None
    return layout, *_thresholds_on_day(session, workout)


def expanded_steps_for_workout(session: Session, workout: Workout) -> list[ExpandedBlockLayoutStep]:
    """Prescribed steps for a ride: override, linked snapshot, else catalog.

    The plan froze its steps against a total duration, so its own expansion is
    used verbatim rather than re-expanded here (no ride-length fill).
    """
    if workout.block_layout is None:
        frozen = _frozen_snapshot_steps(workout)
        if frozen:
            return frozen
    layout, ftp_watts, map_watts = source_layout_for_workout(session, workout)
    if layout is None:
        return []
    try:
        return expand_block_layout(layout, ftp_watts=ftp_watts, map_watts=map_watts)
    except ValueError:
        return []


def _frozen_snapshot_steps(workout: Workout) -> list[ExpandedBlockLayoutStep]:
    plan = workout.fulfilling_plan
    if plan is None:
        return []
    snapshot = parse_planned_snapshot(plan.params)
    if snapshot is None:
        return []
    steps: list[ExpandedBlockLayoutStep] = []
    for raw in snapshot.block_layout:
        try:
            steps.append(ExpandedBlockLayoutStep.model_validate(raw))
        except Exception:
            continue
    return steps


def _parse_layout(raw: dict[str, Any] | None) -> BlockLayout | None:
    if raw is None:
        return None
    try:
        return parse_block_layout(raw)
    except ValueError:
        return None


def _thresholds_on_day(session: Session, workout: Workout) -> tuple[float | None, float | None]:
    athlete = session.get(Athlete, workout.athlete_id)
    return _thresholds(session, athlete, workout.workout_day or date.today())


def structured_steps_for_workout(
    session: Session, workout: Workout
) -> list[ExpandedBlockLayoutStep]:
    """Expanded steps that come from layout nodes, excluding fill padding."""
    steps = expanded_steps_for_workout(session, workout)
    layout, _, _ = source_layout_for_workout(session, workout)
    if layout is None:
        return steps
    count = _flatten_step_count(layout.nodes)
    return steps[: min(count, len(steps))]


def _alignment_steps(steps: list[ExpandedBlockLayoutStep]) -> list[ExpandedBlockLayoutStep]:
    """Steps placed by correlation.

    A measurement interval is already an absolute window on the ride, so it
    must not lengthen the template that is slid through the activity.
    """
    return [step for step in steps if step.measurement_interval is None]


def _watt_levels(steps: list[ExpandedBlockLayoutStep]) -> set[float]:
    """Distinct resolved watt levels, counting both ends of a ramp."""
    levels: set[float] = set()
    for step in steps:
        for watts in (step.resolved_watts, step.resolved_watts_end):
            if watts is not None and math.isfinite(watts):
                levels.add(round(watts, 1))
    return levels


def uses_elastic_alignment(steps: list[ExpandedBlockLayoutStep]) -> bool:
    """True for long multi-level blocks (critical / supra-critical / rhythm)."""
    if len(steps) < 2:
        return False
    if any(step.duration_s < MIN_ELASTIC_STEP_S for step in steps):
        return False
    watts = {
        round(step.resolved_watts, 1)
        for step in steps
        if step.resolved_watts is not None and math.isfinite(step.resolved_watts)
    }
    return len(watts) >= 2


def _flatten_step_count(nodes: list[Any]) -> int:
    total = 0
    for node in nodes:
        if isinstance(node, BlockLayoutRepeat):
            total += node.count * _flatten_step_count(node.nodes)
        else:
            total += 1
    return total


def align_workout_layout(
    session: Session,
    workout: Workout,
    records: list[dict[str, Any]],
    start_time: Any,
) -> LayoutMatch:
    """Match the prescribed layout inside parsed activity records."""
    unmatched = LayoutMatch(offset=0, score=float("nan"), matched=False, mode="rigid")
    steps = _alignment_steps(expanded_steps_for_workout(session, workout))
    if not steps:
        return unmatched
    structured = _alignment_steps(structured_steps_for_workout(session, workout))
    observed_power = build_1hz_power_series(
        records, start_time, fill_value=None, gap_fill_s=GAP_FILL_S
    )
    observed_cadence = build_1hz_cadence_series(records, start_time)
    length = max(observed_power.size, observed_cadence.size)
    if length == 0:
        return unmatched
    power = _pad_nan(observed_power, length)
    if len(_watt_levels(steps)) == 1:
        # A single-level prescription rasterizes to a constant, and correlation
        # against a constant is undefined. There is no lag to search for, so the
        # steps simply start with the ride.
        return LayoutMatch(offset=0, score=float("nan"), matched=True, mode="rigid")

    rigid = _rigid_match(steps, power, observed_cadence, length)
    candidates = [(rigid, steps)]
    if uses_elastic_alignment(structured):
        _, _, map_watts = source_layout_for_workout(session, workout)
        candidates.append((_elastic_match(structured, power, map_watts), structured))
    matched = [candidate for candidate in candidates if candidate[0].matched]
    if not matched:
        return candidates[0][0]
    if len(matched) == 1:
        return _apply_terminal_extension(matched[0][0])
    selected = _select_alignment(power, _pad_nan(observed_cadence, length), matched)
    return _apply_terminal_extension(selected)


def _rigid_match(
    steps: list[ExpandedBlockLayoutStep],
    power: np.ndarray,
    observed_cadence: np.ndarray,
    length: int,
) -> LayoutMatch:
    expected_power, expected_cadence = rasterize_expanded_steps(steps)
    fit = align_series(
        power,
        expected_power,
        observed_aux=_pad_nan(observed_cadence, length) if observed_cadence.size else None,
        template_aux=expected_cadence if np.isfinite(expected_cadence).any() else None,
    )
    return LayoutMatch(
        offset=fit.offset,
        score=fit.score,
        matched=fit.matched,
        mode="rigid",
    )


def _elastic_match(
    structured: list[ExpandedBlockLayoutStep],
    power: np.ndarray,
    map_watts: float | None,
) -> LayoutMatch:
    durations = [step.duration_s for step in structured]
    targets = [
        step.resolved_watts if step.resolved_watts is not None else np.nan for step in structured
    ]
    sigma = SIGMA_OVER_MAP * map_watts if map_watts else None
    fit = align_elastic_segments(power, durations, targets, sigma=sigma)
    unextended_bounds = fit.unextended_bounds if fit.unextended_bounds is not None else fit.bounds
    unextended_score = fit.unextended_score if fit.unextended_score is not None else fit.score
    has_terminal_candidate = fit.matched and fit.unextended_bounds is not None
    return LayoutMatch(
        offset=fit.offset,
        score=unextended_score,
        matched=fit.matched,
        mode="elastic",
        bounds=tuple(int(v) for v in unextended_bounds.tolist()) if fit.matched else None,
        terminal_bounds=(
            tuple(int(v) for v in fit.bounds.tolist()) if has_terminal_candidate else None
        ),
        terminal_score=fit.score if has_terminal_candidate else None,
    )


def _apply_terminal_extension(match: LayoutMatch) -> LayoutMatch:
    if match.mode != "elastic" or match.terminal_bounds is None or match.terminal_score is None:
        return match
    return replace(
        match,
        bounds=match.terminal_bounds,
        score=match.terminal_score,
        terminal_bounds=None,
        terminal_score=None,
    )


def _candidate_bounds(match: LayoutMatch, steps: list[ExpandedBlockLayoutStep]) -> np.ndarray:
    if match.mode == "elastic" and match.bounds is not None:
        return np.asarray(match.bounds, dtype=np.int64)
    durations = np.asarray([step.duration_s for step in steps], dtype=np.int64)
    return np.concatenate(
        [np.asarray([match.offset], dtype=np.int64), match.offset + np.cumsum(durations)]
    )


def _selection_prediction(
    observed: np.ndarray,
    match: LayoutMatch,
    steps: list[ExpandedBlockLayoutStep],
    window_start: int,
    window_end: int,
    channel: Literal["power", "cadence"] = "power",
) -> np.ndarray:
    """Predict a common window, using local observed means outside the fit."""
    observed = observed[window_start:window_end]
    bounds = _candidate_bounds(match, steps)
    size = window_end - window_start
    prediction = np.full(size, np.nan, dtype=np.float64)
    covered = np.zeros(size, dtype=bool)
    for start, end, step in zip(bounds[:-1], bounds[1:], steps, strict=False):
        left = max(window_start, int(start)) - window_start
        right = min(window_end, int(end)) - window_start
        if right <= left:
            continue
        covered[left:right] = True
        length = int(end - start)
        if channel == "cadence":
            values = np.full(length, _cadence_rpm(step.cadence), dtype=np.float64)
        else:
            watts = step.resolved_watts
            if watts is None or not math.isfinite(watts):
                continue
            if (
                match.mode == "rigid"
                and step.resolved_watts_end is not None
                and math.isfinite(step.resolved_watts_end)
            ):
                values = np.linspace(watts, step.resolved_watts_end, length, dtype=np.float64)
            else:
                values = np.full(length, watts, dtype=np.float64)
        value_start = left + window_start - int(start)
        value_end = right + window_start - int(start)
        prediction[left:right] = values[value_start:value_end]

    finite_observed = np.isfinite(observed)
    global_mean = float(np.mean(observed[finite_observed])) if finite_observed.any() else 0.0
    # Each unmatched contiguous region gets its own local mean. It receives no
    # target-fit credit, while a target extended into that region incurs error.
    index = 0
    while index < size:
        if covered[index]:
            index += 1
            continue
        end = index + 1
        while end < size and not covered[end]:
            end += 1
        local = observed[index:end]
        local = local[np.isfinite(local)]
        prediction[index:end] = float(np.mean(local)) if local.size else global_mean
        index = end
    prediction[~np.isfinite(prediction)] = global_mean
    return prediction


def _select_alignment(
    power: np.ndarray,
    cadence: np.ndarray,
    candidates: list[tuple[LayoutMatch, list[ExpandedBlockLayoutStep]]],
) -> LayoutMatch:
    """Choose by normalized paired channel error over the union of prescribed spans."""
    bounds = [_candidate_bounds(match, steps) for match, steps in candidates]
    window_start = max(0, min(int(values[0]) for values in bounds))
    window_end = min(power.size, max(int(values[-1]) for values in bounds))
    if window_end <= window_start:
        return candidates[0][0]

    channels = [(power, "power")]
    cadence_levels = {_cadence_rpm(step.cadence) for _, steps in candidates for step in steps}
    if len({level for level in cadence_levels if math.isfinite(level)}) >= 2:
        channels.append((cadence, "cadence"))
    difference_sum = np.zeros(window_end - window_start, dtype=np.float64)
    difference_count = np.zeros(window_end - window_start, dtype=np.int64)
    for series, channel in channels:
        observed = series[window_start:window_end]
        predictions = [
            _selection_prediction(series, match, steps, window_start, window_end, channel=channel)
            for match, steps in candidates
        ]
        valid = np.isfinite(observed)
        for prediction in predictions:
            valid &= np.isfinite(prediction)
        if valid.sum() < 2:
            continue
        variance = float(np.var(observed[valid]))
        if variance <= 1e-12:
            continue
        losses = [(observed[valid] - prediction[valid]) ** 2 for prediction in predictions]
        difference_sum[valid] += (losses[0] - losses[1]) / variance
        difference_count[valid] += 1

    valid = difference_count > 0
    if valid.sum() < 2:
        return candidates[0][0]
    difference = difference_sum[valid] / difference_count[valid]
    improvement = float(np.mean(difference))
    # Each channel's squared error is divided by its observed variance before
    # per-sample averaging. The per-sample SE is a deliberately small near-tie
    # preference, not a significance test: autocorrelated power makes it understate
    # uncertainty.
    standard_error = float(np.std(difference, ddof=1) / np.sqrt(difference.size))
    if improvement > standard_error:
        return candidates[1][0]
    return candidates[0][0]


def step_group_ids(steps: list[ExpandedBlockLayoutStep]) -> list[int]:
    """Ids shared by identical prescribed steps, numbered by first appearance.

    Expanding a repeat copies its body, so every effort of ``3x(1min, 2min)``
    keeps the id of the first one and can be drawn in the same colour.
    """
    seen: dict[str, int] = {}
    return [seen.setdefault(step.model_dump_json(), len(seen)) for step in steps]


def detected_interval_summaries(
    session: Session,
    workout: Workout,
    records: list[dict[str, Any]],
    start_time: Any,
    alignment: LayoutMatch,
) -> list[DetectedInterval]:
    """Summarize 1 Hz samples on each prescribed step after a successful match."""
    if not alignment.matched:
        return []
    steps = _alignment_steps(expanded_steps_for_workout(session, workout))
    if not steps:
        return []
    series = {
        "power": build_1hz_power_series(
            records, start_time, fill_value=None, gap_fill_s=GAP_FILL_S
        ),
        "hr": build_1hz_hr_series(records, start_time),
        "cadence": build_1hz_cadence_series(records, start_time),
        "distance_m": build_1hz_distance_series(records, start_time),
        "altitude_m": build_1hz_altitude_series(records, start_time),
    }
    ride_length = max((values.size for values in series.values()), default=0)
    windows: list[tuple[int, int]] = []
    groups: list[int | None] = []
    if alignment.mode == "elastic" and alignment.bounds is not None and len(alignment.bounds) >= 2:
        structured = _alignment_steps(structured_steps_for_workout(session, workout))
        bounds = alignment.bounds
        cursor = bounds[0]
        if cursor > 0:
            windows.append((0, cursor))
            groups.append(None)
        for start, end, group in zip(
            bounds[:-1], bounds[1:], step_group_ids(structured), strict=False
        ):
            windows.append((start, end))
            groups.append(group)
        cursor = bounds[-1]
    else:
        cursor = alignment.offset
        if cursor > 0:
            windows.append((0, cursor))
            groups.append(None)
        for step, group in zip(steps, step_group_ids(steps), strict=True):
            end = cursor + step.duration_s
            windows.append((cursor, end))
            groups.append(group)
            cursor = end
    if cursor < ride_length:
        windows.append((cursor, ride_length))
        groups.append(None)

    # Windows start at distinct, non-negative seconds, so their start survives
    # the clipping `summarize_windows` applies before it drops empty ones.
    group_by_start = {
        float(start): group for (start, _), group in zip(windows, groups, strict=True)
    }
    return [
        DetectedInterval(summary=summary, step_group=group_by_start.get(summary.start_s))
        for summary in summarize_windows(windows, **series)
    ]


def layout_fingerprint(
    workout_file_id: int | None,
    steps: list[ExpandedBlockLayoutStep],
    default_power: float | None = None,
    align_mode: AlignMode = "rigid",
) -> str:
    payload = {
        "aligner_version": ALIGNER_VERSION,
        "file": workout_file_id,
        "steps": [step.model_dump(mode="json") for step in steps],
        "default_power": default_power,
        "align_mode": align_mode,
    }
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def _workout_layout_fingerprint(
    session: Session, workout: Workout, ride: Ride
) -> tuple[str, float | None]:
    steps = _alignment_steps(expanded_steps_for_workout(session, workout))
    default_power = default_power_for_workout(session, workout)
    structured = _alignment_steps(structured_steps_for_workout(session, workout))
    align_mode: AlignMode = "elastic" if uses_elastic_alignment(structured) else "rigid"
    fingerprint = layout_fingerprint(
        ride.workout_file_id, steps, default_power, align_mode=align_mode
    )
    return fingerprint, default_power


def layout_fingerprint_is_current(session: Session, workout: Workout, ride: Ride) -> bool:
    """Check the alignment cache key without reading the workout file."""
    fingerprint, _ = _workout_layout_fingerprint(session, workout, ride)
    return ride.layout_matched is not None and ride.layout_fingerprint == fingerprint


def persist_detected_intervals(
    session: Session,
    workout: Workout,
    records: list[dict[str, Any]],
    start_time: Any,
    *,
    ride: Ride | None = None,
) -> Ride | None:
    """Align and store detected windows on the ride; no-op when fingerprint is current."""
    if ride is None:
        ride = session.scalar(
            select(Ride).where(Ride.workout_id == workout.workout_id).order_by(Ride.id)
        )
    if ride is None:
        return None
    fingerprint, default_power = _workout_layout_fingerprint(session, workout, ride)
    if ride.layout_matched is not None and ride.layout_fingerprint == fingerprint:
        return ride

    alignment = align_workout_layout(session, workout, records, start_time)
    detected = detected_interval_summaries(session, workout, records, start_time, alignment)
    score = alignment.score if math.isfinite(alignment.score) else None
    ride.layout_fingerprint = fingerprint
    ride.layout_matched = alignment.matched
    ride.layout_offset_s = alignment.offset if alignment.matched else 0
    # Kept even when unmatched so a weak fit is distinguishable from a layout
    # that was never aligned.
    ride.layout_match_score = score
    ride.layout_default_power_watts = default_power if alignment.matched else None
    ride.detected_laps.clear()
    # The unit of work inserts before it deletes, so the replacement rows would
    # collide with the old ones on (ride_id, lap_index) without this flush.
    session.flush()
    for index, row in enumerate(detected):
        ride.detected_laps.append(
            RideDetectedLap(
                lap_index=index,
                start_t=row.summary.start_s,
                end_t=row.summary.end_s,
                step_group=row.step_group,
                total_elapsed_time_s=row.summary.total_elapsed_time_s,
                total_distance_m=row.summary.total_distance_m,
                avg_heart_rate=row.summary.avg_heart_rate,
                max_heart_rate=row.summary.max_heart_rate,
                avg_power=row.summary.avg_power,
                max_power=row.summary.max_power,
                normalized_power=row.summary.normalized_power,
                avg_cadence=row.summary.avg_cadence,
                avg_speed_mps=row.summary.avg_speed_mps,
                total_ascent_m=row.summary.total_ascent_m,
            )
        )
    return ride


def persist_detected_intervals_from_file(session: Session, workout: Workout) -> Ride | None:
    """Parse the stored activity blob only when the alignment fingerprint changed."""
    wf = session.scalar(
        select(WorkoutFile)
        .where(WorkoutFile.workout_id == workout.workout_id)
        .order_by(WorkoutFile.id)
    )
    if wf is None:
        return None
    ride = session.scalar(select(Ride).where(Ride.workout_file_id == wf.id))
    if ride is None:
        ride = session.scalar(
            select(Ride).where(Ride.workout_id == workout.workout_id).order_by(Ride.id)
        )
    if ride is not None and layout_fingerprint_is_current(session, workout, ride):
        return ride

    from trainhard_hub.infrastructure.storage import get_fit_storage

    try:
        data = get_fit_storage().get(wf)
    except FileNotFoundError:
        return None
    parsed = parse_activity_in_process(data)
    if ride is None:
        from trainhard_hub.domain.ingest.sync import store_parsed_ride

        return store_parsed_ride(session, workout.workout_id, wf.id, parsed)
    return persist_detected_intervals(
        session, workout, parsed.records, parsed.start_time, ride=ride
    )


def default_power_for_workout(session: Session, workout: Workout) -> float | None:
    """Resolve the layout's default power with the thresholds it expands with."""
    layout, ftp_watts, map_watts = source_layout_for_workout(session, workout)
    if layout is None or layout.default_power is None:
        return None
    default_only = layout.model_copy(
        update={
            "nodes": [
                BlockLayoutStep(
                    end=TimeEnd(duration_s=1),
                    power=layout.default_power,
                )
            ]
        }
    )
    try:
        return expand_block_layout(
            default_only,
            ftp_watts=ftp_watts,
            map_watts=map_watts,
        )[0].resolved_watts
    except ValueError:
        return None


def _cadence_rpm(cadence: CadenceTarget | None) -> float:
    if cadence is None:
        return float("nan")
    if cadence.target is not None:
        return float(cadence.target)
    if cadence.min is not None and cadence.max is not None:
        return 0.5 * (cadence.min + cadence.max)
    if cadence.min is not None:
        return float(cadence.min)
    if cadence.max is not None:
        return float(cadence.max)
    return float("nan")


def _thresholds(
    session: Session, athlete: Athlete | None, on: date
) -> tuple[float | None, float | None]:
    if athlete is None:
        return None, None
    return (
        _threshold_value(session, athlete, "ftp", on),
        _threshold_value(session, athlete, "map", on),
    )


def _threshold_value(
    session: Session, athlete: Athlete, metric: Literal["ftp", "map"], on: date
) -> float | None:
    event = threshold_event_effective_on(session, athlete.id, metric, on)
    if event is not None and event.value is not None:
        return float(event.value)
    cached = athlete.ftp_watts if metric == "ftp" else athlete.map_watts
    return float(cached) if cached is not None else None


def _pad_nan(values: np.ndarray, length: int) -> np.ndarray:
    if values.size == length:
        return values
    out = np.full(length, np.nan, dtype=np.float64)
    out[: values.size] = values
    return out
