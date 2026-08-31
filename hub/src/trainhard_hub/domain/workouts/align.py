"""Align an expanded block layout to a ride's 1 Hz power (and cadence)."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard.analytics import (
    GAP_FILL_S,
    SeriesAlignment,
    WindowSummary,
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
    BlockLayoutStep,
    CadenceTarget,
    ExpandedBlockLayoutStep,
    TimeEnd,
    expand_block_layout,
    parse_block_layout,
)
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideDetectedLap,
    Workout,
    WorkoutFile,
    WorkoutSessionTemplate,
)


@dataclass(frozen=True)
class DetectedInterval:
    """A summarized ride window with the prescribed step group it came from."""

    summary: WindowSummary
    step_group: int | None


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


def align_workout_layout(
    session: Session,
    workout: Workout,
    records: list[dict[str, Any]],
    start_time: Any,
) -> SeriesAlignment:
    """Match the prescribed layout inside parsed activity records."""
    unmatched = SeriesAlignment(offset=0, score=float("nan"), matched=False)
    steps = expanded_steps_for_workout(session, workout)
    if not steps:
        return unmatched
    expected_power, expected_cadence = rasterize_expanded_steps(steps)
    observed_power = build_1hz_power_series(
        records, start_time, fill_value=None, gap_fill_s=GAP_FILL_S
    )
    observed_cadence = build_1hz_cadence_series(records, start_time)
    length = max(observed_power.size, observed_cadence.size)
    if length == 0:
        return unmatched
    return align_series(
        _pad_nan(observed_power, length),
        expected_power,
        observed_aux=_pad_nan(observed_cadence, length) if observed_cadence.size else None,
        template_aux=expected_cadence if np.isfinite(expected_cadence).any() else None,
    )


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
    alignment: SeriesAlignment,
) -> list[DetectedInterval]:
    """Summarize 1 Hz samples on each prescribed step after a successful match."""
    if not alignment.matched:
        return []
    steps = expanded_steps_for_workout(session, workout)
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
) -> str:
    payload = {
        "file": workout_file_id,
        "steps": [step.model_dump(mode="json") for step in steps],
        "default_power": default_power,
    }
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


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
    steps = expanded_steps_for_workout(session, workout)
    default_power = default_power_for_workout(session, workout)
    fingerprint = layout_fingerprint(ride.workout_file_id, steps, default_power)
    if ride.layout_matched is not None and ride.layout_fingerprint == fingerprint:
        return ride

    alignment = align_workout_layout(session, workout, records, start_time)
    detected = detected_interval_summaries(session, workout, records, start_time, alignment)
    score = alignment.score if math.isfinite(alignment.score) else None
    ride.layout_fingerprint = fingerprint
    ride.layout_matched = alignment.matched
    ride.layout_offset_s = alignment.offset if alignment.matched else 0
    ride.layout_match_score = score if alignment.matched else None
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
    """Parse the stored activity blob and persist detected windows when a file exists."""
    wf = session.scalar(
        select(WorkoutFile)
        .where(WorkoutFile.workout_id == workout.workout_id)
        .order_by(WorkoutFile.id)
    )
    if wf is None:
        return None
    from trainhard.io import parse_activity_from_bytes

    from trainhard_hub.infrastructure.storage import get_fit_storage

    try:
        data = get_fit_storage().get(wf)
    except FileNotFoundError:
        return None
    parsed = parse_activity_from_bytes(data)
    ride = session.scalar(select(Ride).where(Ride.workout_file_id == wf.id))
    if ride is None:
        ride = session.scalar(
            select(Ride).where(Ride.workout_id == workout.workout_id).order_by(Ride.id)
        )
    if ride is None:
        from trainhard_hub.domain.ingest.sync import _store_ride

        _store_ride(session, workout.workout_id, wf.id, parsed)
        return session.scalar(select(Ride).where(Ride.workout_file_id == wf.id))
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
