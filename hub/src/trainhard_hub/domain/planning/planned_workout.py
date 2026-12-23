"""Create planned workouts and link them to completed rides."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trainhard_hub.domain.athletes.service import threshold_event_effective_on
from trainhard_hub.domain.exceptions import ConflictError, DomainError, NotFoundError
from trainhard_hub.domain.planning.route import PlannedRoute
from trainhard_hub.domain.planning.saved_route import upsert_from_planned
from trainhard_hub.domain.planning.snapshot import build_snapshot
from trainhard_hub.domain.workouts.align import persist_detected_intervals_from_file
from trainhard_hub.domain.workouts.templates import BlockLayout, TemplateGroup
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    PlannedWorkout,
    Workout,
    WorkoutSessionTemplate,
)


def _athlete_ftp_from_settings(athlete: Athlete | None) -> float | None:
    """Canonical FTP: stored `ftp_watts`, then TrainingPeaks powerZones.threshold."""
    if athlete is None:
        return None
    if isinstance(athlete.ftp_watts, (int, float)) and athlete.ftp_watts > 0:
        return float(athlete.ftp_watts)
    if not athlete.settings:
        return None
    groups = athlete.settings.get("powerZones") or []
    if not groups:
        return None
    # Mirror the frontend's defaultGroup helper: workoutTypeId 0 → first.
    default = next(
        (group for group in groups if (group.get("workoutTypeId") or 0) == 0),
        groups[0],
    )
    threshold = default.get("threshold")
    if isinstance(threshold, (int, float)) and threshold > 0:
        return float(threshold)
    return None


def _threshold_value(
    session: Session,
    athlete: Athlete,
    metric: Literal["ftp", "map"],
    on: date,
) -> float | None:
    event = threshold_event_effective_on(session, athlete.id, metric, on)
    if event is not None and event.value is not None:
        return float(event.value)
    if metric == "ftp":
        return _athlete_ftp_from_settings(athlete)
    return float(athlete.map_watts) if athlete.map_watts is not None else None


def apply_snapshot(
    session: Session,
    athlete: Athlete,
    planned_day: date,
    template: WorkoutSessionTemplate | None,
    *,
    block_layout: BlockLayout | None = None,
    name: str | None = None,
    group: TemplateGroup | None = None,
    total_duration_s: int | None = None,
    distance_m: float | None = None,
    ftp_watts: float | None = None,
    map_watts: float | None = None,
) -> tuple[dict, float, float, float, float | None, float | None, float | None]:
    built = build_snapshot(
        template,
        block_layout=block_layout,
        name=name,
        group=group,
        total_duration_s=total_duration_s,
        distance_m=distance_m,
        ftp_watts=(
            ftp_watts
            if ftp_watts is not None
            else _threshold_value(session, athlete, "ftp", planned_day)
        ),
        map_watts=(
            map_watts
            if map_watts is not None
            else _threshold_value(session, athlete, "map", planned_day)
        ),
    )
    return (
        built.params,
        built.estimated_tss,
        built.estimated_duration_h,
        built.estimated_if,
        built.estimated_distance_m,
        built.ftp_used,
        built.map_used,
    )


def create_planned_workout(
    session: Session,
    athlete: Athlete,
    planned_day: date,
    *,
    template_id: str | None = None,
    block_layout: BlockLayout | None = None,
    name: str | None = None,
    group: TemplateGroup | None = None,
    total_duration_s: int | None = None,
    distance_m: float | None = None,
    notes: str | None = None,
    planned_route: PlannedRoute | None = None,
    planned_id: int | None = None,
    ftp_watts: float | None = None,
    map_watts: float | None = None,
) -> PlannedWorkout:
    template: WorkoutSessionTemplate | None = None
    if template_id:
        template = session.get(WorkoutSessionTemplate, template_id)
        if template is None or template.archived_at is not None:
            raise DomainError(f"Unknown template_id {template_id!r}")
    params, tss, duration_h, intensity, distance, ftp_used, map_used = apply_snapshot(
        session,
        athlete,
        planned_day,
        template,
        block_layout=block_layout,
        name=name,
        group=None if template is not None else group or "endurance",
        total_duration_s=total_duration_s,
        distance_m=distance_m,
        ftp_watts=ftp_watts,
        map_watts=map_watts,
    )
    row = PlannedWorkout(
        id=planned_id,
        athlete_id=athlete.id,
        planned_day=planned_day,
        template_id=template_id,
        params=params,
        planned_route=(
            planned_route.model_dump(mode="json", exclude_none=True)
            if planned_route is not None
            else None
        ),
        estimated_tss=tss,
        estimated_duration_h=duration_h,
        estimated_distance_m=distance,
        estimated_if=intensity,
        ftp_used=ftp_used,
        map_used=map_used,
        notes=notes if notes is not None else (template.description or None if template else None),
    )
    session.add(row)
    session.flush()
    upsert_from_planned(session, row)
    session.flush()
    return row


def link_planned_workout(
    session: Session,
    athlete_id: uuid.UUID,
    planned_id: int,
    workout_id: int,
) -> PlannedWorkout:
    row = session.get(PlannedWorkout, planned_id)
    if row is None or row.athlete_id != athlete_id:
        raise NotFoundError("Planned workout not found")
    workout = session.get(Workout, workout_id)
    if workout is None or workout.athlete_id != athlete_id:
        raise DomainError("Workout not found")
    if workout.workout_day != row.planned_day:
        raise DomainError("Workout and planned session must be on the same calendar day")
    if row.completed_workout_id is not None and row.completed_workout_id != workout_id:
        raise ConflictError("Unlink the completed workout before linking another")
    if row.completed_workout_id == workout_id:
        return row
    taken = session.scalar(
        select(PlannedWorkout.id).where(
            PlannedWorkout.completed_workout_id == workout_id,
            PlannedWorkout.id != planned_id,
        )
    )
    if taken is not None:
        raise ConflictError("Workout is already linked to a plan")
    row.completed_workout_id = workout_id
    try:
        session.flush()
    except IntegrityError as exc:
        raise ConflictError("Workout is already linked to a plan") from exc
    session.expire(workout, ["fulfilling_plan"])
    persist_detected_intervals_from_file(session, workout)
    return row
