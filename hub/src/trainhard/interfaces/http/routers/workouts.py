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
    WorkoutFile,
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
    _athlete_display_name,
    _require_workout_access,
)

router = APIRouter()

@router.get("/api/workouts/{workout_id}", response_model=WorkoutDetailOut)
def workout_detail(
    workout_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkoutDetailOut:
    w = _require_workout_access(session, workout_id, current_user)
    ath = session.get(Athlete, w.athlete_id)
    ride_row = session.scalar(
        select(Ride).where(Ride.workout_id == workout_id)
    )
    ride_out: RideOut | None = None
    if ride_row is not None:
        laps = session.scalars(
            select(RideLap)
            .where(RideLap.ride_id == ride_row.id)
            .order_by(RideLap.lap_index)
        ).all()
        ride_out = RideOut(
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
    return WorkoutDetailOut(
        workout_id=w.workout_id,
        athlete_id=w.athlete_id,
        athlete_name=_athlete_display_name(ath),
        workout_day=w.workout_day,
        title=w.title,
        description=w.description,
        sport=w.sport,
        completed=w.completed,
        coach_comments=w.coach_comments,
        athlete_comments=w.athlete_comments,
        total_time_planned_h=w.total_time_planned_h,
        distance_planned_m=w.distance_planned_m,
        tss_planned=w.tss_planned,
        if_planned=w.if_planned,
        total_time_actual_h=w.total_time_actual_h,
        distance_actual_m=w.distance_actual_m,
        tss_actual=w.tss_actual,
        if_actual=w.if_actual,
        avg_hr=w.avg_hr,
        max_hr=w.max_hr,
        avg_power=w.avg_power,
        max_power=w.max_power,
        normalized_power=w.normalized_power,
        avg_cadence=w.avg_cadence,
        elevation_gain_m=w.elevation_gain_m,
        energy_kj=w.energy_kj,
        ride=ride_out,
    )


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
        select(WorkoutFile)
        .where(WorkoutFile.workout_id == workout_id)
        .order_by(WorkoutFile.id)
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
    available = [
        m for m in candidates if any(p.get(m) is not None for p in parsed.points)
    ]
    return TrackOut(
        points=[TrackPoint(**p) for p in parsed.points],
        laps=[TrackLap(**lp) for lp in parsed.laps],
        has_gps=parsed.has_gps,
        bounds=TrackBounds(**parsed.bounds) if parsed.bounds else None,
        available_metrics=available,
    )
