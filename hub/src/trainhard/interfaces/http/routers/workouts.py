"""Workout detail, track, and ride power curve."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard.infrastructure.database.models import (
    Athlete,
    Ride,
    RideLap,
    User,
    Workout,
    WorkoutFile,
    WorkoutSessionTemplate,
)
from trainhard.interfaces.http.deps import get_current_active_user, get_session
from trainhard.interfaces.http.schemas import (
    LapOut,
    RideOut,
    TrackBounds,
    TrackLap,
    TrackOut,
    TrackPoint,
    WorkoutDetailOut,
    WorkoutPatchIn,
    _athlete_display_name,
    _require_workout_access,
)

router = APIRouter()


def _ride_out(session: Session, workout_id: int) -> RideOut | None:
    ride_row = session.scalar(select(Ride).where(Ride.workout_id == workout_id))
    if ride_row is None:
        return None
    laps = session.scalars(
        select(RideLap).where(RideLap.ride_id == ride_row.id).order_by(RideLap.lap_index)
    ).all()
    return RideOut(
        sport=ride_row.sport,
        sub_sport=ride_row.sub_sport,
        start_time=ride_row.start_time,
        total_elapsed_time_s=ride_row.total_elapsed_time_s,
        total_distance_m=ride_row.total_distance_m,
        avg_speed_mps=ride_row.avg_speed_mps,
        max_speed_mps=ride_row.max_speed_mps,
        avg_heart_rate=ride_row.avg_heart_rate,
        max_heart_rate=ride_row.max_heart_rate,
        avg_power=ride_row.avg_power,
        max_power=ride_row.max_power,
        normalized_power=ride_row.normalized_power,
        avg_cadence=ride_row.avg_cadence,
        total_ascent_m=ride_row.total_ascent_m,
        total_descent_m=ride_row.total_descent_m,
        total_calories_kcal=ride_row.total_calories_kcal,
        training_stress_score=ride_row.training_stress_score,
        intensity_factor=ride_row.intensity_factor,
        laps=[
            LapOut(
                lap_index=lp.lap_index,
                total_elapsed_time_s=lp.total_elapsed_time_s,
                total_distance_m=lp.total_distance_m,
                avg_heart_rate=lp.avg_heart_rate,
                max_heart_rate=lp.max_heart_rate,
                avg_power=lp.avg_power,
                max_power=lp.max_power,
                normalized_power=lp.normalized_power,
                avg_cadence=lp.avg_cadence,
                avg_speed_mps=lp.avg_speed_mps,
                total_ascent_m=lp.total_ascent_m,
            )
            for lp in laps
        ],
    )


def _resolved_template_id(workout: Workout) -> str | None:
    plan = workout.fulfilling_plan
    if plan is not None:
        return plan.template_id
    return workout.template_id


def _planned_workout_id(workout: Workout) -> int | None:
    plan = workout.fulfilling_plan
    return plan.id if plan is not None else None


def _workout_detail_out(session: Session, workout: Workout) -> WorkoutDetailOut:
    ath = session.get(Athlete, workout.athlete_id)
    template_id = _resolved_template_id(workout)
    catalog = session.get(WorkoutSessionTemplate, template_id) if template_id else None
    return WorkoutDetailOut(
        workout_id=workout.workout_id,
        athlete_id=workout.athlete_id,
        athlete_name=_athlete_display_name(ath),
        workout_day=workout.workout_day,
        title=workout.title,
        description=workout.description,
        sport=workout.sport,
        completed=workout.completed,
        coach_comments=workout.coach_comments,
        athlete_comments=workout.athlete_comments,
        template_id=template_id,
        template_name=catalog.name if catalog is not None else None,
        template_group=catalog.group if catalog is not None else None,
        planned_workout_id=_planned_workout_id(workout),
        total_time_planned_h=workout.total_time_planned_h,
        distance_planned_m=workout.distance_planned_m,
        tss_planned=workout.tss_planned,
        if_planned=workout.if_planned,
        total_time_actual_h=workout.total_time_actual_h,
        distance_actual_m=workout.distance_actual_m,
        tss_actual=workout.tss_actual,
        if_actual=workout.if_actual,
        avg_hr=workout.avg_hr,
        max_hr=workout.max_hr,
        avg_power=workout.avg_power,
        max_power=workout.max_power,
        normalized_power=workout.normalized_power,
        avg_cadence=workout.avg_cadence,
        elevation_gain_m=workout.elevation_gain_m,
        energy_kj=workout.energy_kj,
        ride=_ride_out(session, workout.workout_id),
    )


@router.get("/api/workouts/{workout_id}", response_model=WorkoutDetailOut)
def workout_detail(
    workout_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkoutDetailOut:
    w = _require_workout_access(session, workout_id, current_user)
    return _workout_detail_out(session, w)


@router.patch("/api/workouts/{workout_id}", response_model=WorkoutDetailOut)
def patch_workout(
    workout_id: int,
    body: WorkoutPatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkoutDetailOut:
    w = _require_workout_access(session, workout_id, current_user)
    if "title" in body.model_fields_set:
        text = body.title.strip() if body.title else None
        w.title = text or None
    if "description" in body.model_fields_set:
        text = body.description.strip() if body.description else None
        w.description = text or None
    if "template_id" in body.model_fields_set:
        if w.fulfilling_plan is not None:
            raise HTTPException(
                status_code=409,
                detail="Linked workouts inherit ride type from the planned session",
            )
        template_id = body.template_id
        if template_id is not None:
            template = session.get(WorkoutSessionTemplate, template_id)
            if template is None or template.archived_at is not None:
                raise HTTPException(status_code=400, detail=f"Unknown template_id {template_id!r}")
        w.template_id = template_id
    session.flush()
    return _workout_detail_out(session, w)


@router.delete("/api/workouts/{workout_id}", status_code=204)
def delete_workout(
    workout_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    w = _require_workout_access(session, workout_id, current_user)
    session.delete(w)


@router.get("/api/workouts/{workout_id}/track", response_model=TrackOut)
def workout_track(
    workout_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    max_points: int = 2000,
) -> TrackOut:
    from trainhard.infrastructure.activity import parse_activity_track_from_bytes
    from trainhard.infrastructure.storage import get_fit_storage

    storage = get_fit_storage()
    _require_workout_access(session, workout_id, current_user)
    wf = session.scalar(
        select(WorkoutFile).where(WorkoutFile.workout_id == workout_id).order_by(WorkoutFile.id)
    )
    if wf is None:
        raise HTTPException(
            status_code=404,
            detail="No FIT file recorded for this workout.",
        )
    try:
        data = storage.get(wf)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=410,
            detail="FIT file content is missing for this workout.",
        ) from exc

    parsed = parse_activity_track_from_bytes(data, max_points=max_points)

    candidates = ("alt", "speed", "power", "hr", "cadence", "temp")
    available = [m for m in candidates if any(p.get(m) is not None for p in parsed.points)]
    return TrackOut(
        points=[TrackPoint(**p) for p in parsed.points],
        laps=[TrackLap(**lp) for lp in parsed.laps],
        has_gps=parsed.has_gps,
        bounds=TrackBounds(**parsed.bounds) if parsed.bounds else None,
        available_metrics=available,
    )
