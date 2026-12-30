"""Workout detail, track, and ride power curve."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from trainhard.analytics import build_1hz_power_series

from trainhard_hub.domain.athletes import physiology as physiology_service
from trainhard_hub.domain.athletes.service import weights_on
from trainhard_hub.domain.planning.resolve import resolved_template_id
from trainhard_hub.domain.workouts.align import (
    layout_fingerprint_is_current,
    persist_detected_intervals,
    persist_detected_intervals_from_file,
    source_layout_for_workout,
)
from trainhard_hub.domain.workouts.track import (
    DEFAULT_TRACK_MAX_POINTS,
    build_track_data,
    parse_activity_in_process,
)
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideDetectedLap,
    RideLap,
    User,
    Workout,
    WorkoutFile,
    WorkoutSessionTemplate,
)
from trainhard_hub.infrastructure.storage import FitFileStorage
from trainhard_hub.interfaces.http.deps import (
    get_current_active_user,
    get_fit_storage,
    get_session,
)
from trainhard_hub.interfaces.http.routers.analytics import _capacity_model_for_window
from trainhard_hub.interfaces.http.schemas import (
    DomainWorkOut,
    LapOut,
    RideOut,
    RideWPrimeBalanceOut,
    TrackBounds,
    TrackLap,
    TrackOut,
    TrackPoint,
    WorkoutDetailOut,
    WorkoutPatchIn,
    WPrimeBalancePointOut,
    _athlete_display_name,
    _require_workout_access,
)

router = APIRouter()


def _detected_lap_out(row: RideDetectedLap) -> LapOut:
    return LapOut(
        lap_index=row.lap_index,
        start_t=row.start_t,
        end_t=row.end_t,
        step_group=row.step_group,
        total_elapsed_time_s=row.total_elapsed_time_s,
        total_distance_m=row.total_distance_m,
        avg_heart_rate=row.avg_heart_rate,
        max_heart_rate=row.max_heart_rate,
        avg_power=row.avg_power,
        max_power=row.max_power,
        normalized_power=row.normalized_power,
        avg_cadence=row.avg_cadence,
        avg_speed_mps=row.avg_speed_mps,
        total_ascent_m=row.total_ascent_m,
    )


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
    return resolved_template_id(workout)


def _planned_workout_id(workout: Workout) -> int | None:
    plan = workout.fulfilling_plan
    return plan.id if plan is not None else None


def _workout_detail_out(session: Session, workout: Workout) -> WorkoutDetailOut:
    ath = session.get(Athlete, workout.athlete_id)
    template_id = _resolved_template_id(workout)
    catalog = session.get(WorkoutSessionTemplate, template_id) if template_id else None
    block_layout, _, _ = source_layout_for_workout(session, workout)
    weight_kg = (
        weights_on(session, workout.athlete_id, [workout.workout_day]).get(workout.workout_day)
        if workout.workout_day is not None
        else None
    )
    return WorkoutDetailOut(
        workout_id=workout.workout_id,
        athlete_id=workout.athlete_id,
        athlete_name=_athlete_display_name(ath),
        workout_day=workout.workout_day,
        weight_kg=weight_kg,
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
        block_layout=block_layout,
        block_layout_overridden=workout.block_layout is not None,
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
        # Adopting another ride type adopts its prescription, so a stale override
        # is dropped unless this request sends a layout of its own. Clearing the
        # ride type keeps the override: nothing would be left to align against.
        switching_catalog = template_id is not None and template_id != w.template_id
        if switching_catalog and "block_layout" not in body.model_fields_set:
            w.block_layout = None
        w.template_id = template_id
    if "block_layout" in body.model_fields_set:
        w.block_layout = (
            body.block_layout.model_dump(mode="json", exclude_none=True)
            if body.block_layout is not None
            else None
        )
    session.flush()
    if body.model_fields_set & {"template_id", "block_layout"}:
        persist_detected_intervals_from_file(session, w)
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
    storage: Annotated[FitFileStorage, Depends(get_fit_storage)],
    max_points: Annotated[int, Query(ge=1, le=10_000)] = DEFAULT_TRACK_MAX_POINTS,
) -> TrackOut:
    workout = _require_workout_access(session, workout_id, current_user)
    wf = session.scalar(
        select(WorkoutFile).where(WorkoutFile.workout_id == workout_id).order_by(WorkoutFile.id)
    )
    if wf is None:
        raise HTTPException(
            status_code=404,
            detail="No FIT file recorded for this workout.",
        )
    ride = session.scalar(select(Ride).where(Ride.workout_file_id == wf.id)) or session.scalar(
        select(Ride).where(Ride.workout_id == workout_id).order_by(Ride.id)
    )

    track_data: dict[str, Any] | None = None
    if (
        max_points == DEFAULT_TRACK_MAX_POINTS
        and ride is not None
        and ride.workout_file_id == wf.id
        and ride.track is not None
        and layout_fingerprint_is_current(session, workout, ride)
    ):
        track_data = ride.track

    if track_data is None:
        try:
            data = storage.get(wf)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=410,
                detail="FIT file content is missing for this workout.",
            ) from exc

        parsed = parse_activity_in_process(data)
        if ride is None:
            from trainhard_hub.domain.ingest.sync import store_parsed_ride

            ride = store_parsed_ride(session, workout_id, wf.id, parsed)
        else:
            persist_detected_intervals(
                session, workout, parsed.records, parsed.start_time, ride=ride
            )
            if ride.workout_file_id == wf.id and ride.track is None:
                ride.track = build_track_data(parsed)
        track_data = (
            ride.track
            if max_points == DEFAULT_TRACK_MAX_POINTS and ride.workout_file_id == wf.id
            else build_track_data(parsed, max_points=max_points)
        )

    assert ride is not None
    assert track_data is not None
    detected = session.scalars(
        select(RideDetectedLap)
        .where(RideDetectedLap.ride_id == ride.id)
        .order_by(RideDetectedLap.lap_index)
    ).all()

    return TrackOut(
        points=[TrackPoint(**p) for p in track_data["points"]],
        laps=[TrackLap(**lp) for lp in track_data["laps"]],
        has_gps=track_data["has_gps"],
        bounds=TrackBounds(**track_data["bounds"]) if track_data["bounds"] else None,
        available_metrics=track_data["available_metrics"],
        layout_offset_s=ride.layout_offset_s,
        layout_match_score=ride.layout_match_score,
        layout_matched=bool(ride.layout_matched),
        layout_default_power_watts=ride.layout_default_power_watts,
        detected_laps=[_detected_lap_out(row) for row in detected],
    )


def _workout_power_series(
    session: Session,
    workout: Workout,
    ride: Ride | None,
    storage: FitFileStorage,
) -> np.ndarray:
    """Read cached power first, parsing a workout file only on a cache miss."""
    if ride is not None and ride.track is not None:
        return physiology_service.power_from_track(ride.track)
    workout_file = session.scalar(
        select(WorkoutFile)
        .where(WorkoutFile.workout_id == workout.workout_id)
        .order_by(WorkoutFile.id)
    )
    if workout_file is None:
        return np.array([], dtype=np.float64)
    try:
        data = storage.get(workout_file)
    except FileNotFoundError:
        return np.array([], dtype=np.float64)
    parsed = parse_activity_in_process(data)
    return build_1hz_power_series(parsed.records, parsed.start_time)


def _unavailable_w_prime(workout: Workout, warnings: list[str]) -> RideWPrimeBalanceOut:
    return RideWPrimeBalanceOut(
        workout_id=workout.workout_id,
        athlete_id=workout.athlete_id,
        available=False,
        warnings=warnings,
    )


@router.get("/api/workouts/{workout_id}/w-prime-balance", response_model=RideWPrimeBalanceOut)
def workout_w_prime_balance(
    workout_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    storage: Annotated[FitFileStorage, Depends(get_fit_storage)],
    max_points: int = Query(default=500, ge=50, le=2000),
) -> RideWPrimeBalanceOut:
    workout = _require_workout_access(session, workout_id, current_user)
    ride = session.scalar(select(Ride).where(Ride.workout_id == workout_id).order_by(Ride.id))
    power = _workout_power_series(session, workout, ride, storage)
    if power.size == 0:
        return _unavailable_w_prime(workout, ["No power data is available for this workout."])

    end = (
        workout.workout_day
        or session.scalar(
            select(func.max(Workout.workout_day)).where(Workout.athlete_id == workout.athlete_id)
        )
        or date.today()
    )
    response, profile = _capacity_model_for_window(
        session,
        workout.athlete_id,
        start=end - timedelta(days=365),
        end=end,
        period=None,
        exclude_outliers=True,
    )
    if profile is None:
        return _unavailable_w_prime(workout, response.warnings)
    summary = physiology_service.compute_ride_w_prime_summary(power, profile, max_points=max_points)
    return RideWPrimeBalanceOut(
        workout_id=workout.workout_id,
        athlete_id=workout.athlete_id,
        available=True,
        calibration_level=profile.calibration_level,
        domain_work=DomainWorkOut.model_validate(summary.domain_work),
        points=[WPrimeBalancePointOut.model_validate(point) for point in summary.points],
        matches_burned=summary.matches_burned,
        initial_w_prime_kj=summary.initial_w_prime_kj,
        min_w_prime_bal_kj=summary.min_w_prime_bal_kj,
        cho_g=summary.cho_g,
        warnings=response.warnings,
    )
