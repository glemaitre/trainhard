"""Power curve, MAP, FTP, PMC, HRmax."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Annotated, Any, Literal

import numpy as np
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from trainhard.analytics import (
    ATL_TAU_DEFAULT,
    CP_TO_FTP_RATIO,
    CTL_TAU_DEFAULT,
    HR_BIN_CENTERS,
    HR_BIN_WIDTH_BPM,
    HR_NBINS,
    WORK_STEP_KJ,
    CapacityProfile,
    aggregate_histograms,
    compute_ftp,
    compute_map,
    compute_pmc,
    enforce_monotonic_decreasing,
    outlier_fences,
    outlier_rides,
    percentiles_from_hist,
)

from trainhard_hub.domain.athletes import physiology as physiology_service
from trainhard_hub.domain.athletes.service import weights_on
from trainhard_hub.domain.exceptions import DomainError
from trainhard_hub.domain.identity.service import require_athlete_access
from trainhard_hub.infrastructure.database.models import (
    PlannedWorkout,
    RideHrCurve,
    RidePowerCurve,
    RidePowerCurveAfterWork,
    User,
    Workout,
)
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    CapacityProfileOut,
    CpThreeParamOut,
    CpTwoParamOut,
    DurabilityCurvePointOut,
    DurabilityCurveSeriesOut,
    DurabilityFtp,
    DurabilityLevel,
    DurabilityMap,
    DurabilityOut,
    DurabilityPoint,
    FtpFitPoint,
    FtpOut,
    HrCurveOut,
    HrCurvePoint,
    HrDistributionOut,
    HrMaxOut,
    HrMaxWindowOut,
    LabTestOut,
    MapCandidatePoint,
    MapFitPoint,
    MapOut,
    PhysiologyModelOut,
    PmcOut,
    PmcPointOut,
    PowerCurveOut,
    PowerCurvePoint,
    PowerDecompositionPointOut,
    RidePowerCurveOut,
    RidePowerCurvePoint,
    _require_workout_access,
    _resolve_period,
)

router = APIRouter()

# The 1-second curve point holds the raw 1 Hz sample histogram, so its bin
# counts are seconds spent at that heart rate.
HR_DISTRIBUTION_DURATION_S = 1


def _history_fences(session: Session, athlete_id: uuid.UUID) -> dict[int, float]:
    """Outlier fences over every ride we hold for the athlete.

    Deliberately unfiltered by the requested window: the same ride must be
    judged the same way in every window, otherwise a longer window can report
    a lower peak than a shorter one nested inside it.
    """
    stmt = (
        select(RidePowerCurve.duration_s, RidePowerCurve.max_power)
        .join(Workout, RidePowerCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    return outlier_fences([(d, mp) for d, mp in session.execute(stmt).all()])


def _hr_history_fences(session: Session, athlete_id: uuid.UUID) -> dict[int, float]:
    stmt = (
        select(RideHrCurve.duration_s, RideHrCurve.max_hr)
        .join(Workout, RideHrCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    return outlier_fences([(d, hr) for d, hr in session.execute(stmt).all()])


def _drop_outlier_rides(
    rows: list[tuple[Any, ...]], fences: dict[int, float] | None
) -> tuple[list[tuple[Any, ...]], int]:
    """Filter ``(ride_id, duration_s, histogram, peak, ...)`` rows by ride."""
    if fences is None:
        return rows, 0
    excluded_ride_ids = outlier_rides(
        [(ride_id, duration_s, peak) for ride_id, duration_s, _histogram, peak, *_ in rows],
        fences,
    )
    kept_rows = [row for row in rows if row[0] not in excluded_ride_ids]
    return kept_rows, len(rows) - len(kept_rows)


def _require_weights(
    session: Session,
    athlete_id: uuid.UUID,
    days: set[date | None],
) -> dict[date, float | None]:
    day_set = {day for day in days if day is not None}
    lookup_day = date.today()
    weights = weights_on(session, athlete_id, day_set or {lookup_day})
    if not day_set and weights.get(lookup_day) is None:
        raise DomainError(
            "per_kg=true requires at least one usable weight_kg event",
            status_code=422,
        )
    if any(day is None or weights.get(day) is None for day in days):
        raise DomainError(
            "per_kg=true requires a workout day and weight_kg value for every ride",
            status_code=422,
        )
    return weights


def _power_rows_for_aggregation(
    rows: list[tuple[Any, ...]],
    fences: dict[int, float] | None,
    weights: dict[date, float | None] | None,
) -> tuple[list[tuple[Any, ...]], int]:
    kept_rows, excluded_count = _drop_outlier_rides(rows, fences)
    if weights is None:
        return kept_rows, excluded_count
    return [
        (
            ride_id,
            duration_s,
            histogram,
            float(max_power) / weights[day],
            samples_count,
            workout_id,
            day,
        )
        for ride_id, duration_s, histogram, max_power, samples_count, workout_id, day in kept_rows
    ], excluded_count


def _prepared_power_rows(
    session: Session,
    athlete_id: uuid.UUID,
    start: date | None,
    end: date | None,
    exclude_outliers: bool,
) -> tuple[list[tuple[int, float]], int, int]:
    """Load, filter, and aggregate fresh MMP points for physiology fits."""
    statement = (
        select(
            RidePowerCurve.ride_id,
            RidePowerCurve.duration_s,
            RidePowerCurve.histogram,
            RidePowerCurve.max_power,
            RidePowerCurve.samples_count,
            RidePowerCurve.workout_id,
            Workout.workout_day,
        )
        .join(Workout, RidePowerCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if start is not None:
        statement = statement.where(Workout.workout_day >= start)
    if end is not None:
        statement = statement.where(Workout.workout_day <= end)
    rows = list(session.execute(statement).all())
    ride_ids = {row[5] for row in rows}
    rows, excluded = _power_rows_for_aggregation(
        rows,
        _history_fences(session, athlete_id) if exclude_outliers else None,
        None,
    )
    aggregated, _ = aggregate_histograms(
        [(row[1], row[2], row[3], row[4], row[6]) for row in rows],
        fences=None,
    )
    points = sorted(
        (int(duration), float(entry["max_power"]))
        for duration, entry in aggregated.items()
        if duration > 0 and np.isfinite(entry["max_power"]) and entry["max_power"] > 0
    )
    return points, len(ride_ids), excluded


def _validate_effort(
    after_kj: int | None,
    after_kj_per_kg: float | None,
) -> None:
    if after_kj is not None and after_kj_per_kg is not None:
        raise DomainError("after_kj and after_kj_per_kg cannot both be set", status_code=422)


def _ftp_fields(est: Any) -> dict[str, Any]:
    """Serialize an FTP estimate into the shared response fields."""
    return {
        "fit_points": [FtpFitPoint(duration_s=d, max_power=p) for d, p in est.fit_points],
        "ftp_20min": est.ftp_20min,
        "ftp_60min": est.ftp_60min,
        "cp2": (
            CpTwoParamOut(
                cp=est.cp2.cp,
                w_prime_j=est.cp2.w_prime_j,
                r_squared=est.cp2.r_squared,
            )
            if est.cp2
            else None
        ),
        "ftp_cp2": est.ftp_cp2,
        "cp3": (
            CpThreeParamOut(
                cp=est.cp3.cp,
                w_prime_j=est.cp3.w_prime_j,
                k_s=est.cp3.k_s,
                r_squared=est.cp3.r_squared,
            )
            if est.cp3
            else None
        ),
        "ftp_cp3": est.ftp_cp3,
        "fit_min_s": est.fit_min_s,
        "fit_max_s": est.fit_max_s,
        "cp_to_ftp_ratio": CP_TO_FTP_RATIO,
    }


def _map_fields(est: Any) -> dict[str, Any]:
    """Serialize a MAP estimate into the shared response fields."""
    return {
        "slope": est.slope,
        "intercept": est.intercept,
        "r_squared": est.r_squared,
        "residual_sd": est.residual_sd,
        "fit_points": [MapFitPoint(duration_s=d, max_power=p) for d, p in est.fit_points],
        "candidates": [
            MapCandidatePoint(
                duration_s=c.duration_s,
                max_power=c.max_power,
                status=c.status,  # type: ignore[arg-type]
            )
            for c in est.candidates
        ],
        "map_power": est.map_power,
        "map_duration_s": est.map_duration_s,
        "fit_min_s": est.fit_min_s,
        "fit_max_s": est.fit_max_s,
        "candidate_min_s": est.candidate_min_s,
        "candidate_max_s": est.candidate_max_s,
    }


def _effort_active(after_kj: int | None, after_kj_per_kg: float | None) -> bool:
    return bool(after_kj) or bool(after_kj_per_kg)


def _load_after_work_rows(
    session: Session,
    athlete_id: uuid.UUID,
    start: date | None,
    end: date | None,
) -> list[tuple[Any, ...]]:
    stmt = (
        select(
            RidePowerCurveAfterWork.ride_id,
            RidePowerCurveAfterWork.duration_s,
            RidePowerCurveAfterWork.max_power_by_step,
            RidePowerCurveAfterWork.workout_id,
            Workout.workout_day,
        )
        .join(Workout, RidePowerCurveAfterWork.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if start is not None:
        stmt = stmt.where(Workout.workout_day >= start)
    if end is not None:
        stmt = stmt.where(Workout.workout_day <= end)
    rows = list(session.execute(stmt).all())

    fresh_stmt = (
        select(
            RidePowerCurve.ride_id,
            RidePowerCurve.duration_s,
            RidePowerCurve.max_power,
            RidePowerCurve.workout_id,
            Workout.workout_day,
        )
        .join(Workout, RidePowerCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if start is not None:
        fresh_stmt = fresh_stmt.where(Workout.workout_day >= start)
    if end is not None:
        fresh_stmt = fresh_stmt.where(Workout.workout_day <= end)
    existing = {(row[0], row[1]) for row in rows}
    # A one-item fresh series fills level zero without inventing positive-effort data.
    rows.extend(
        (ride_id, duration_s, [max_power], workout_id, day)
        for ride_id, duration_s, max_power, workout_id, day in session.execute(fresh_stmt).all()
        if (ride_id, duration_s) not in existing
    )
    return rows


def _history_outlier_ride_ids(session: Session, athlete_id: uuid.UUID) -> set[Any]:
    """Rides flagged by fresh-curve watt fences over the whole history."""
    stmt = (
        select(
            RidePowerCurve.ride_id,
            RidePowerCurve.duration_s,
            RidePowerCurve.max_power,
        )
        .join(Workout, RidePowerCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    rows = list(session.execute(stmt).all())
    fences = outlier_fences([(d, mp) for _rid, d, mp in rows])
    return outlier_rides([(rid, d, mp) for rid, d, mp in rows], fences)


def _level_step_index(level: float, work_unit: str, weight: float | None) -> int:
    work_kj = float(level) if work_unit == "kj" else float(level) * float(weight)
    return int(round(work_kj / WORK_STEP_KJ))


def _aggregate_after_work_level(
    rows: list[tuple[Any, ...]],
    *,
    work_unit: str,
    level: float,
    weights: dict[date, float | None] | None,
    per_kg: bool,
) -> tuple[dict[int, dict[str, Any]], set[int]]:
    by_dur: dict[int, dict[str, Any]] = {}
    contributing_rides: set[int] = set()
    for ride_id, duration_s, values, _workout_id, day in rows:
        weight = weights.get(day) if weights is not None else None
        index = _level_step_index(level, work_unit, weight)
        if index < 0 or index >= len(values):
            continue
        power = float(values[index])
        if per_kg:
            power /= float(weight)
        entry = by_dur.setdefault(
            duration_s, {"max_power": None, "best_day": None, "ride_count": 0}
        )
        entry["ride_count"] += 1
        if entry["max_power"] is None or power > entry["max_power"]:
            entry["max_power"] = power
            entry["best_day"] = day
        contributing_rides.add(ride_id)
    return by_dur, contributing_rides


def _window_max_work(
    rows: list[tuple[Any, ...]],
    work_unit: str,
    weights: dict[date, float | None] | None,
) -> float:
    by_ride: dict[int, float] = {}
    day_by_ride: dict[int, date | None] = {}
    for ride_id, _duration_s, values, _workout_id, day in rows:
        work_kj = max(len(values) - 1, 0) * WORK_STEP_KJ
        by_ride[ride_id] = max(by_ride.get(ride_id, 0.0), float(work_kj))
        day_by_ride[ride_id] = day
    if not by_ride:
        return 0.0
    if work_unit == "kj":
        return max(by_ride.values())
    assert weights is not None
    return max(
        work_kj / float(weights[day_by_ride[ride_id]]) for ride_id, work_kj in by_ride.items()
    )


def _load_after_work_lengths(
    session: Session,
    athlete_id: uuid.UUID,
    excluded_ride_ids: set[Any],
) -> list[tuple[Any, ...]]:
    stmt = (
        select(
            Workout.workout_day,
            func.json_array_length(RidePowerCurveAfterWork.max_power_by_step),
        )
        .join(Workout, RidePowerCurveAfterWork.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if excluded_ride_ids:
        stmt = stmt.where(RidePowerCurveAfterWork.ride_id.notin_(excluded_ride_ids))
    return list(session.execute(stmt).all())


def _max_work_from_lengths(
    rows: list[tuple[Any, ...]],
    work_unit: str,
    weights: dict[date, float | None] | None,
) -> float:
    if not rows:
        return 0.0
    if work_unit == "kj":
        return float(max(max(length - 1, 0) * WORK_STEP_KJ for _day, length in rows))
    assert weights is not None
    return max(max(length - 1, 0) * WORK_STEP_KJ / float(weights[day]) for day, length in rows)


def _prepared_after_work(
    session: Session,
    athlete_id: uuid.UUID,
    start: date | None,
    end: date | None,
    exclude_outliers: bool,
) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]], set[int], int, set[Any]]:
    rows = _load_after_work_rows(session, athlete_id, start, end)
    ride_ids = {row[3] for row in rows}
    flagged = _history_outlier_ride_ids(session, athlete_id) if exclude_outliers else set()
    kept = [row for row in rows if row[0] not in flagged]
    return rows, kept, ride_ids, len(rows) - len(kept), flagged


def _after_work_for_capacity(
    session: Session,
    athlete_id: uuid.UUID,
    start: date | None,
    end: date | None,
    exclude_outliers: bool,
    weight_kg: float | None,
) -> dict[float, tuple[list[float], list[float]]] | None:
    """Aggregate after-work curves in kJ/kg without requiring them for a fit."""
    if weight_kg is None or weight_kg <= 0:
        return None
    rows, kept, _ride_ids, _excluded, _flagged = _prepared_after_work(
        session, athlete_id, start, end, exclude_outliers
    )
    if not kept:
        return None
    try:
        weights = _require_weights(session, athlete_id, {row[4] for row in rows})
    except DomainError:
        return None
    max_work = _window_max_work(kept, "kj_per_kg", weights)
    curves: dict[float, tuple[list[float], list[float]]] = {}
    for level in np.arange(0.0, min(float(max_work), 30.0) + 1e-9, 5.0):
        aggregated, _ = _aggregate_after_work_level(
            kept,
            work_unit="kj_per_kg",
            level=float(level),
            weights=weights,
            per_kg=False,
        )
        points = sorted(
            (int(duration), float(entry["max_power"]))
            for duration, entry in aggregated.items()
            if entry["max_power"] is not None
        )
        if len(points) >= 3:
            curves[float(level)] = (
                [duration for duration, _power in points],
                [power for _duration, power in points],
            )
    return curves or None


def _capacity_model_for_window(
    session: Session,
    athlete_id: uuid.UUID,
    *,
    start: date | None,
    end: date | None,
    period: str | None,
    exclude_outliers: bool,
) -> tuple[PhysiologyModelOut, CapacityProfile | None]:
    """Build the shared athlete/workout capacity response and library profile."""
    effective_on = end or date.today()
    weight_kg = physiology_service.resolve_weight_kg(session, athlete_id, effective_on)
    thresholds, threshold_warnings = physiology_service.threshold_priors_on(
        session, athlete_id, effective_on
    )
    lactate_row = physiology_service.latest_lab_test_on(
        session, athlete_id, "lactate_step", effective_on
    )
    cpet_row = physiology_service.latest_lab_test_on(session, athlete_id, "cpet", effective_on)
    active_rows = [row for row in (lactate_row, cpet_row) if row is not None]
    active_lab_tests = [LabTestOut.model_validate(row) for row in active_rows]
    points, ride_count, _excluded = _prepared_power_rows(
        session, athlete_id, start, end, exclude_outliers
    )
    observed_points = [
        FtpFitPoint(duration_s=duration, max_power=power) for duration, power in points
    ]
    if len(points) < 3:
        return (
            PhysiologyModelOut(
                athlete_id=athlete_id,
                start=start,
                end=end,
                period=period,
                ride_count=ride_count,
                weight_kg=weight_kg,
                available=False,
                profile=None,
                observed_points=observed_points,
                active_lab_tests=active_lab_tests,
                warnings=[
                    *threshold_warnings,
                    "At least 3 power-curve durations are needed to fit the capacity model.",
                ],
            ),
            None,
        )

    after_work = _after_work_for_capacity(
        session, athlete_id, start, end, exclude_outliers, weight_kg
    )
    try:
        data = physiology_service.build_capacity_profile(
            [duration for duration, _power in points],
            [power for _duration, power in points],
            weight_kg=weight_kg,
            after_work_curves=after_work,
            thresholds=thresholds,
            lactate_test=(
                physiology_service.to_lactate_step_test(lactate_row)
                if lactate_row is not None
                else None
            ),
            cpet_test=physiology_service.to_cpet_test(cpet_row) if cpet_row is not None else None,
        )
    except ValueError as exc:
        raise DomainError(str(exc), status_code=422) from exc
    response = PhysiologyModelOut(
        athlete_id=athlete_id,
        start=start,
        end=end,
        period=period,
        ride_count=ride_count,
        weight_kg=data.profile.weight_kg,
        available=True,
        profile=CapacityProfileOut.model_validate(data.profile),
        observed_points=[
            FtpFitPoint(duration_s=duration, max_power=power)
            for duration, power in data.observed_points
        ],
        decomposition=[
            PowerDecompositionPointOut.model_validate(point) for point in data.decomposition
        ],
        durability_curves=[
            DurabilityCurveSeriesOut(
                work_kj_kg=curve.work_kj_kg,
                points=[DurabilityCurvePointOut.model_validate(point) for point in curve.points],
            )
            for curve in data.durability_curves
        ],
        active_lab_tests=active_lab_tests,
        warnings=[*threshold_warnings, *data.profile.warnings],
    )
    return response, data.profile


@router.get("/api/athletes/{athlete_id}/physiology-model", response_model=PhysiologyModelOut)
def athlete_physiology_model(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(default=None),
    exclude_outliers: bool = Query(default=True),
) -> PhysiologyModelOut:
    resolved_start, resolved_end = _resolve_period(period, start, end)
    require_athlete_access(session, athlete_id, current_user)
    response, _profile = _capacity_model_for_window(
        session,
        athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        exclude_outliers=exclude_outliers,
    )
    return response


def _athlete_power_curve_after_work(
    session: Session,
    athlete_id: uuid.UUID,
    *,
    resolved_start: date | None,
    resolved_end: date | None,
    period: str | None,
    exclude_outliers: bool,
    per_kg: bool,
    after_kj: int | None,
    after_kj_per_kg: float | None,
) -> PowerCurveOut:
    work_unit = "kj_per_kg" if after_kj_per_kg is not None else "kj"
    level = float(after_kj_per_kg if after_kj_per_kg is not None else after_kj)
    rows, kept, ride_ids, excluded_count, flagged = _prepared_after_work(
        session, athlete_id, resolved_start, resolved_end, exclude_outliers
    )
    history_lengths = _load_after_work_lengths(session, athlete_id, flagged)
    weights = None
    if per_kg or work_unit == "kj_per_kg":
        window_days = {row[4] for row in rows}
        history_days = {row[0] for row in history_lengths} if work_unit == "kj_per_kg" else set()
        weights = _require_weights(session, athlete_id, window_days | history_days)
    agg, _ = _aggregate_after_work_level(
        kept, work_unit=work_unit, level=level, weights=weights, per_kg=per_kg
    )
    points = [
        PowerCurvePoint(
            duration_s=duration_s,
            max_power=entry["max_power"],
            p50=None,
            p90=None,
            p95=None,
            p99=None,
            best_day=entry["best_day"],
            samples_count=0,
            ride_count=entry["ride_count"],
        )
        for duration_s, entry in sorted(agg.items())
    ]
    return PowerCurveOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        ride_count=len(ride_ids),
        excluded_outliers=excluded_count,
        exclude_outliers=exclude_outliers,
        per_kg=per_kg,
        points=points,
        max_work=_window_max_work(kept, work_unit, weights),
        history_max_work=_max_work_from_lengths(history_lengths, work_unit, weights),
    )


def _hr_max_for_range(
    session: Session,
    athlete_id: uuid.UUID,
    start: date | None,
    end: date,
) -> HrMaxWindowOut:
    stmt = (
        select(Workout.workout_id, Workout.workout_day, Workout.max_hr)
        .where(Workout.athlete_id == athlete_id)
        .where(Workout.max_hr.is_not(None))
        .where(Workout.workout_day <= end)
    )
    if start is not None:
        stmt = stmt.where(Workout.workout_day >= start)
    rows = session.execute(stmt).all()
    if not rows:
        return HrMaxWindowOut(
            start=start or end,
            end=end,
            hr_max=None,
            workout_count=0,
            best_workout_id=None,
            best_day=None,
        )
    best_wid, best_day, best_hr = max(rows, key=lambda x: (float(x[2]), x[1]))
    return HrMaxWindowOut(
        start=start or min(d for _wid, d, _hr in rows),
        end=end,
        hr_max=float(best_hr),
        workout_count=len(rows),
        best_workout_id=int(best_wid),
        best_day=best_day,
    )


@router.get("/api/athletes/{athlete_id}/hr-max", response_model=HrMaxOut)
def athlete_hr_max(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window for the extra `observed` slot — "
        "overrides start/end when set. The 3m/6m/1y periods are always returned.",
    ),
) -> HrMaxOut:
    """HRmax over the last 3 months / 6 months / 1 year.

    Picks the highest ``Workout.max_hr`` in each window; ties broken by
    most recent date. When ``period`` / ``start`` / ``end`` are given, also
    fills ``observed`` for that window.
    """
    today = date.today()
    windows: dict[str, date] = {
        "3m": today - timedelta(days=90),
        "6m": today - timedelta(days=180),
        "1y": today - timedelta(days=365),
    }
    require_athlete_access(session, athlete_id, current_user)
    rows = session.execute(
        select(
            Workout.workout_id,
            Workout.workout_day,
            Workout.max_hr,
        )
        .where(Workout.athlete_id == athlete_id)
        .where(Workout.workout_day >= windows["1y"])
        .where(Workout.workout_day <= today)
        .where(Workout.max_hr.is_not(None))
        .order_by(Workout.workout_day)
    ).all()

    def stats_since(start_day: date) -> HrMaxWindowOut:
        filtered = [(wid, d, hr) for wid, d, hr in rows if d >= start_day]
        if not filtered:
            return HrMaxWindowOut(
                start=start_day,
                end=today,
                hr_max=None,
                workout_count=0,
                best_workout_id=None,
                best_day=None,
            )
        best_wid, best_day, best_hr = max(filtered, key=lambda x: (float(x[2]), x[1]))
        return HrMaxWindowOut(
            start=start_day,
            end=today,
            hr_max=float(best_hr),
            workout_count=len(filtered),
            best_workout_id=int(best_wid),
            best_day=best_day,
        )

    observed = None
    if period is not None or start is not None or end is not None:
        resolved_start, resolved_end = _resolve_period(period, start, end)
        observed = _hr_max_for_range(session, athlete_id, resolved_start, resolved_end or today)

    return HrMaxOut(
        athlete_id=athlete_id,
        periods={key: stats_since(start_day) for key, start_day in windows.items()},
        observed=observed,
    )


@router.get(
    "/api/athletes/{athlete_id}/power-curve",
    response_model=PowerCurveOut,
    response_model_exclude_unset=True,
)
def athlete_power_curve(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window — overrides start/end when set.",
    ),
    exclude_outliers: bool = Query(
        default=True,
        description="Tukey-fence filter rides with an outlying peak at any duration "
        "against the athlete's whole history. "
        "Default ON.",
    ),
    per_kg: bool = Query(
        default=False,
        description="Divide each ride by its day's body weight before aggregation.",
    ),
    after_kj: int | None = Query(
        default=None,
        ge=0,
        multiple_of=WORK_STEP_KJ,
        description=(
            f"Keep only windows that start after this many kJ (multiple of {WORK_STEP_KJ})."
        ),
    ),
    after_kj_per_kg: float | None = Query(
        default=None,
        ge=0,
        le=1000,
        allow_inf_nan=False,
        description="Keep only windows that start after this many kJ/kg of ride-day weight.",
    ),
) -> PowerCurveOut:
    resolved_start, resolved_end = _resolve_period(period, start, end)

    require_athlete_access(session, athlete_id, current_user)
    _validate_effort(after_kj, after_kj_per_kg)
    if _effort_active(after_kj, after_kj_per_kg):
        return _athlete_power_curve_after_work(
            session,
            athlete_id,
            resolved_start=resolved_start,
            resolved_end=resolved_end,
            period=period,
            exclude_outliers=exclude_outliers,
            per_kg=per_kg,
            after_kj=after_kj,
            after_kj_per_kg=after_kj_per_kg,
        )
    stmt = (
        select(
            RidePowerCurve.ride_id,
            RidePowerCurve.duration_s,
            RidePowerCurve.histogram,
            RidePowerCurve.max_power,
            RidePowerCurve.samples_count,
            RidePowerCurve.workout_id,
            Workout.workout_day,
        )
        .join(Workout, RidePowerCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if resolved_start is not None:
        stmt = stmt.where(Workout.workout_day >= resolved_start)
    if resolved_end is not None:
        stmt = stmt.where(Workout.workout_day <= resolved_end)
    rows = session.execute(stmt).all()
    work_unit = "kj_per_kg" if after_kj_per_kg is not None else "kj"
    _aw_rows, aw_kept, _aw_ride_ids, _aw_excluded, flagged = _prepared_after_work(
        session, athlete_id, resolved_start, resolved_end, exclude_outliers
    )
    history_lengths = _load_after_work_lengths(session, athlete_id, flagged)
    weights = None
    if per_kg or work_unit == "kj_per_kg":
        # History days outside the window still size history_max_work in kJ/kg.
        weights = _require_weights(
            session,
            athlete_id,
            {row[6] for row in rows} | {row[0] for row in history_lengths},
        )
    work_weights = weights
    max_work = _window_max_work(aw_kept, work_unit, work_weights)
    history_max_work = _max_work_from_lengths(history_lengths, work_unit, work_weights)

    if not rows:
        return PowerCurveOut(
            athlete_id=athlete_id,
            start=resolved_start,
            end=resolved_end,
            period=period,
            ride_count=0,
            excluded_outliers=0,
            exclude_outliers=exclude_outliers,
            per_kg=per_kg,
            points=[],
            max_work=max_work,
            history_max_work=history_max_work,
        )

    ride_ids = {wid for _rid, _d, _h, _mp, _sc, wid, _day in rows}
    rows, excluded_count = _power_rows_for_aggregation(
        rows,
        _history_fences(session, athlete_id) if exclude_outliers else None,
        weights,
    )
    agg, _ = aggregate_histograms(
        [(d, h, mp, sc, day) for _rid, d, h, mp, sc, _wid, day in rows],
        fences=None,
    )

    sorted_durations = sorted(agg.keys())
    raw_p50 = [None] * len(sorted_durations)
    raw_p90 = [None] * len(sorted_durations)
    raw_p95 = [None] * len(sorted_durations)
    raw_p99 = [None] * len(sorted_durations)
    if not per_kg:
        for i, d in enumerate(sorted_durations):
            p50, p90, p95, p99 = percentiles_from_hist(
                agg[d]["histogram"], (0.50, 0.90, 0.95, 0.99)
            )
            raw_p50[i], raw_p90[i], raw_p95[i], raw_p99[i] = p50, p90, p95, p99

    def _cap(series: list[float | None]) -> list[float | None]:
        # Apply monotonicity only over the non-null prefix.
        filled = [v if v is not None else 0.0 for v in series]
        capped = enforce_monotonic_decreasing(filled)
        return [c if s is not None else None for c, s in zip(capped, series, strict=False)]

    capped_p50 = _cap(raw_p50)
    capped_p90 = _cap(raw_p90)
    capped_p95 = _cap(raw_p95)
    capped_p99 = _cap(raw_p99)

    points: list[PowerCurvePoint] = []
    for i, d in enumerate(sorted_durations):
        entry = agg[d]
        points.append(
            PowerCurvePoint(
                duration_s=d,
                max_power=entry["max_power"],
                p50=capped_p50[i],
                p90=capped_p90[i],
                p95=capped_p95[i],
                p99=capped_p99[i],
                best_day=entry["best_day"],
                samples_count=entry["samples_count"],
                ride_count=entry["ride_count"],
            )
        )

    return PowerCurveOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        ride_count=len(ride_ids),
        excluded_outliers=excluded_count,
        exclude_outliers=exclude_outliers,
        per_kg=per_kg,
        points=points,
        max_work=max_work,
        history_max_work=history_max_work,
    )


@router.get(
    "/api/athletes/{athlete_id}/durability",
    response_model=DurabilityOut,
)
def athlete_durability(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window — overrides start/end when set.",
    ),
    work_unit: Literal["kj", "kj_per_kg"] = Query(
        default="kj",
        description="Effort levels every 500 kJ or every 5 kJ/kg.",
    ),
    per_kg: bool = Query(
        default=False,
        description="Divide each ride by its day's body weight before aggregation.",
    ),
    exclude_outliers: bool = Query(
        default=True,
        description="Drop rides flagged by fresh-curve watt fences over the whole history.",
    ),
) -> DurabilityOut:
    resolved_start, resolved_end = _resolve_period(period, start, end)
    require_athlete_access(session, athlete_id, current_user)
    rows, kept, ride_ids, excluded_count, _flagged = _prepared_after_work(
        session, athlete_id, resolved_start, resolved_end, exclude_outliers
    )
    weights = None
    if per_kg or work_unit == "kj_per_kg":
        weights = _require_weights(session, athlete_id, {row[4] for row in rows})
    max_work = _window_max_work(kept, work_unit, weights)
    step = 500.0 if work_unit == "kj" else 5.0
    levels = [index * step for index in range(int(max_work // step) + 1)]
    durability_levels: list[DurabilityLevel] = []
    for level in levels:
        agg, contributing_rides = _aggregate_after_work_level(
            kept, work_unit=work_unit, level=level, weights=weights, per_kg=per_kg
        )
        curve_points = sorted(
            (
                DurabilityPoint(
                    duration_s=duration_s,
                    max_power=entry["max_power"],
                    best_day=entry["best_day"],
                )
                for duration_s, entry in agg.items()
            ),
            key=lambda point: point.duration_s,
        )
        fit_points = [(point.duration_s, point.max_power) for point in curve_points]
        ftp_est = compute_ftp(fit_points)
        map_est = compute_map(fit_points)
        durability_levels.append(
            DurabilityLevel(
                after=float(level),
                ride_count=len(contributing_rides),
                points=curve_points,
                ftp=DurabilityFtp(**_ftp_fields(ftp_est)),
                map=DurabilityMap(**_map_fields(map_est)) if map_est is not None else None,
            )
        )
    return DurabilityOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        work_unit=work_unit,
        per_kg=per_kg,
        exclude_outliers=exclude_outliers,
        excluded_outliers=excluded_count,
        ride_count=len(ride_ids),
        max_work=max_work,
        levels=durability_levels,
    )


@router.get("/api/athletes/{athlete_id}/hr-curve", response_model=HrCurveOut)
def athlete_hr_curve(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window — overrides start/end when set.",
    ),
    exclude_outliers: bool = Query(
        default=True,
        description="Tukey-fence filter rides with an outlying peak at any duration "
        "against the athlete's whole history. Default ON.",
    ),
) -> HrCurveOut:
    resolved_start, resolved_end = _resolve_period(period, start, end)
    require_athlete_access(session, athlete_id, current_user)
    stmt = (
        select(
            RideHrCurve.ride_id,
            RideHrCurve.duration_s,
            RideHrCurve.histogram,
            RideHrCurve.max_hr,
            RideHrCurve.samples_count,
            RideHrCurve.workout_id,
            Workout.workout_day,
        )
        .join(Workout, RideHrCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if resolved_start is not None:
        stmt = stmt.where(Workout.workout_day >= resolved_start)
    if resolved_end is not None:
        stmt = stmt.where(Workout.workout_day <= resolved_end)
    rows = session.execute(stmt).all()

    if not rows:
        return HrCurveOut(
            athlete_id=athlete_id,
            start=resolved_start,
            end=resolved_end,
            period=period,
            ride_count=0,
            excluded_outliers=0,
            exclude_outliers=exclude_outliers,
            points=[],
        )

    ride_ids = {wid for _rid, _d, _h, _mh, _sc, wid, _day in rows}
    rows, excluded_count = _drop_outlier_rides(
        rows, _hr_history_fences(session, athlete_id) if exclude_outliers else None
    )
    agg, _ = aggregate_histograms(
        [(d, h, mh, sc, day) for _rid, d, h, mh, sc, _wid, day in rows],
        fences=None,
        n_bins=HR_NBINS,
    )
    sorted_durations = sorted(agg.keys())
    raw_max = [agg[d]["max_power"] for d in sorted_durations]
    raw_p50: list[float | None] = [None] * len(sorted_durations)
    raw_p90: list[float | None] = [None] * len(sorted_durations)
    raw_p95: list[float | None] = [None] * len(sorted_durations)
    raw_p99: list[float | None] = [None] * len(sorted_durations)
    for i, d in enumerate(sorted_durations):
        p50, p90, p95, p99 = percentiles_from_hist(
            agg[d]["histogram"],
            (0.50, 0.90, 0.95, 0.99),
            centers=HR_BIN_CENTERS,
            n_bins=HR_NBINS,
        )
        raw_p50[i], raw_p90[i], raw_p95[i], raw_p99[i] = p50, p90, p95, p99

    capped_max = enforce_monotonic_decreasing(raw_max)

    def _cap(series: list[float | None]) -> list[float | None]:
        filled = [v if v is not None else 0.0 for v in series]
        capped = enforce_monotonic_decreasing(filled)
        return [c if s is not None else None for c, s in zip(capped, series, strict=False)]

    capped_p50 = _cap(raw_p50)
    capped_p90 = _cap(raw_p90)
    capped_p95 = _cap(raw_p95)
    capped_p99 = _cap(raw_p99)
    best_days = [agg[d]["best_day"] for d in sorted_durations]
    for i in range(1, len(best_days)):
        if capped_max[i] != raw_max[i]:
            best_days[i] = best_days[i - 1]

    points = [
        HrCurvePoint(
            duration_s=d,
            max_hr=capped_max[i],
            p50=capped_p50[i],
            p90=capped_p90[i],
            p95=capped_p95[i],
            p99=capped_p99[i],
            best_day=best_days[i],
            samples_count=agg[d]["samples_count"],
            ride_count=agg[d]["ride_count"],
        )
        for i, d in enumerate(sorted_durations)
    ]
    return HrCurveOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        ride_count=len(ride_ids),
        excluded_outliers=excluded_count,
        exclude_outliers=exclude_outliers,
        points=points,
    )


@router.get("/api/athletes/{athlete_id}/hr-distribution", response_model=HrDistributionOut)
def athlete_hr_distribution(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window — overrides start/end when set.",
    ),
) -> HrDistributionOut:
    """Seconds spent at each heart rate over the window.

    The 1-second point of each ride's stored curve is the raw 1 Hz sample
    histogram, so its bin counts are seconds. Summing them across rides
    gives time-at-heart-rate, which the UI folds into zones.
    """
    resolved_start, resolved_end = _resolve_period(period, start, end)
    require_athlete_access(session, athlete_id, current_user)
    stmt = (
        select(RideHrCurve.histogram, RideHrCurve.workout_id)
        .join(Workout, RideHrCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
        .where(RideHrCurve.duration_s == HR_DISTRIBUTION_DURATION_S)
    )
    if resolved_start is not None:
        stmt = stmt.where(Workout.workout_day >= resolved_start)
    if resolved_end is not None:
        stmt = stmt.where(Workout.workout_day <= resolved_end)
    rows = session.execute(stmt).all()

    seconds = [0] * HR_NBINS
    for histogram, _wid in rows:
        for i in range(min(HR_NBINS, len(histogram))):
            seconds[i] += int(histogram[i])

    return HrDistributionOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        ride_count=len({wid for _h, wid in rows}),
        bin_width_bpm=HR_BIN_WIDTH_BPM,
        total_seconds=sum(seconds),
        seconds_per_bpm=seconds,
    )


@router.get(
    "/api/athletes/{athlete_id}/map",
    response_model=MapOut,
)
def athlete_map(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window — overrides start/end when set.",
    ),
    exclude_outliers: bool = Query(default=True),
    per_kg: bool = Query(default=False),
) -> MapOut:
    """Maximal Aerobic Power per Pinot & Grappe (J Sci Cycling, 2014).

    Aggregates the best mean-maximal power per duration over the period
    (max-of-max across rides, Tukey-filtered when ``exclude_outliers``),
    then fits the log-linear regression on 10 min-4 h and walks
    candidates 3-7 min for the deflection point. With ``per_kg``, each ride is
    normalized by its day's weight first and all power outputs are W/kg.
    """
    resolved_start, resolved_end = _resolve_period(period, start, end)

    require_athlete_access(session, athlete_id, current_user)
    stmt = (
        select(
            RidePowerCurve.ride_id,
            RidePowerCurve.duration_s,
            RidePowerCurve.histogram,
            RidePowerCurve.max_power,
            RidePowerCurve.samples_count,
            RidePowerCurve.workout_id,
            Workout.workout_day,
        )
        .join(Workout, RidePowerCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if resolved_start is not None:
        stmt = stmt.where(Workout.workout_day >= resolved_start)
    if resolved_end is not None:
        stmt = stmt.where(Workout.workout_day <= resolved_end)
    rows = session.execute(stmt).all()
    weights = _require_weights(session, athlete_id, {row[6] for row in rows}) if per_kg else None

    empty = MapOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        per_kg=per_kg,
        ride_count=0,
        slope=None,
        intercept=None,
        r_squared=None,
        residual_sd=None,
        fit_points=[],
        candidates=[],
        map_power=None,
        map_duration_s=None,
        fit_min_s=600,
        fit_max_s=14400,
        candidate_min_s=180,
        candidate_max_s=420,
    )

    if not rows:
        return empty

    ride_ids = {wid for _rid, _d, _h, _mp, _sc, wid, _day in rows}
    rows, _ = _power_rows_for_aggregation(
        rows,
        _history_fences(session, athlete_id) if exclude_outliers else None,
        weights,
    )
    agg, _ = aggregate_histograms(
        [(d, h, mp, sc, day) for _rid, d, h, mp, sc, _wid, day in rows],
        fences=None,
    )

    # Best mean-maximal power per duration — max-of-max across the
    # (outlier-filtered) rides in the window.
    points = [(d, float(entry["max_power"])) for d, entry in agg.items()]
    est = compute_map(points)

    if est is None:
        return MapOut(**{**empty.model_dump(), "ride_count": len(ride_ids)})

    return MapOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        per_kg=per_kg,
        ride_count=len(ride_ids),
        **_map_fields(est),
    )


@router.get(
    "/api/athletes/{athlete_id}/ftp",
    response_model=FtpOut,
)
def athlete_ftp(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window — overrides start/end when set.",
    ),
    exclude_outliers: bool = Query(default=True),
    per_kg: bool = Query(default=False),
) -> FtpOut:
    """FTP via four methods: 20-min × 0.95, 60-min direct, 2-param CP,
    3-param Morton CP. CP estimates are scaled by 0.96 to give FTP. With
    ``per_kg``, powers are W/kg and CP W' is J/kg.
    """

    resolved_start, resolved_end = _resolve_period(period, start, end)

    require_athlete_access(session, athlete_id, current_user)
    stmt = (
        select(
            RidePowerCurve.ride_id,
            RidePowerCurve.duration_s,
            RidePowerCurve.histogram,
            RidePowerCurve.max_power,
            RidePowerCurve.samples_count,
            RidePowerCurve.workout_id,
            Workout.workout_day,
        )
        .join(Workout, RidePowerCurve.workout_id == Workout.workout_id)
        .where(Workout.athlete_id == athlete_id)
    )
    if resolved_start is not None:
        stmt = stmt.where(Workout.workout_day >= resolved_start)
    if resolved_end is not None:
        stmt = stmt.where(Workout.workout_day <= resolved_end)
    rows = session.execute(stmt).all()
    weights = _require_weights(session, athlete_id, {row[6] for row in rows}) if per_kg else None

    ride_ids: set[int] = set()
    points: list[tuple[int, float]] = []
    if rows:
        ride_ids = {wid for _rid, _d, _h, _mp, _sc, wid, _day in rows}
        rows, _ = _power_rows_for_aggregation(
            rows,
            _history_fences(session, athlete_id) if exclude_outliers else None,
            weights,
        )
        agg, _ = aggregate_histograms(
            [(d, h, mp, sc, day) for _rid, d, h, mp, sc, _wid, day in rows],
            fences=None,
        )
        points = [(d, float(entry["max_power"])) for d, entry in agg.items()]

    est = compute_ftp(points)

    return FtpOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        per_kg=per_kg,
        ride_count=len(ride_ids),
        **_ftp_fields(est),
    )


@router.get("/api/athletes/{athlete_id}/pmc", response_model=PmcOut)
def athlete_pmc(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
    period: Literal["3m", "6m", "1y", "all"] | None = Query(
        default=None,
        description="Shortcut window — overrides start/end when set.",
    ),
    tau_ctl: int = Query(
        default=CTL_TAU_DEFAULT,
        ge=1,
        le=180,
        description="CTL ('fitness') time constant in days.",
    ),
    tau_atl: int = Query(
        default=ATL_TAU_DEFAULT,
        ge=1,
        le=60,
        description="ATL ('fatigue') time constant in days.",
    ),
    forecast_days: int = Query(
        default=7,
        ge=0,
        le=60,
        description="Days past today to extrapolate with zero TSS — "
        "shows how CTL/ATL/TSB evolve assuming no further training.",
    ),
    include_planned: bool = Query(
        default=False,
        description="Fold trainhard-planned workouts from today onward into "
        "the curve so it reflects the plan rather than zero TSS.",
    ),
) -> PmcOut:
    resolved_start, resolved_end = _resolve_period(period, start, end)
    today = date.today()
    forecast_start = today + timedelta(days=1) if forecast_days > 0 else None

    require_athlete_access(session, athlete_id, current_user)
    rows = session.execute(
        select(
            Workout.workout_day,
            Workout.completed,
            Workout.tss_actual,
            Workout.tss_planned,
        )
        .where(Workout.athlete_id == athlete_id)
        .where(Workout.workout_day.is_not(None))
    ).all()
    planned_rows: list[tuple[date | None, float | None, int | None]] = []
    if include_planned:
        planned_rows = list(
            session.execute(
                select(
                    PlannedWorkout.planned_day,
                    PlannedWorkout.estimated_tss,
                    PlannedWorkout.completed_workout_id,
                ).where(PlannedWorkout.athlete_id == athlete_id)
            ).all()
        )

    # Completed workouts use only the canonical actual TSS. Incomplete
    # workouts may contribute their planned TSS. Sum same-day workouts
    # (e.g. AM/PM bricks). Forecast days (today+1 → today+N) take their TSS
    # from planned workouts when include_planned is on, and are zero otherwise
    # so the curve shows the recovery baseline.
    daily_tss: dict[date, float] = {}
    counted_workout_days: set[date] = set()
    ride_count = 0
    for day, completed, actual, planned in rows:
        if day is None:
            continue
        if forecast_start is not None and day >= forecast_start:
            continue
        tss = actual if actual is not None else (None if completed else planned)
        if tss is None:
            continue
        daily_tss[day] = daily_tss.get(day, 0.0) + float(tss)
        counted_workout_days.add(day)
        ride_count += 1

    # When include_planned is on, trainhard PlannedWorkouts from today onward
    # replace the implicit zero. Past days are left to the actual TSS that
    # already covers them, and a day whose workout TSS was counted keeps that
    # value rather than stacking the plan on top of it.
    for day, tss, completed_id in planned_rows:
        if day is None or tss is None or completed_id is not None:
            continue
        if day < today or day in counted_workout_days:
            continue
        daily_tss[day] = daily_tss.get(day, 0.0) + float(tss)

    if not daily_tss:
        return PmcOut(
            athlete_id=athlete_id,
            start=resolved_start,
            end=resolved_end,
            period=period,
            tau_ctl=tau_ctl,
            tau_atl=tau_atl,
            ride_count=0,
            forecast_start=forecast_start,
            forecast_days=forecast_days,
            points=[],
        )

    earliest = min(daily_tss.keys())
    latest = max(daily_tss.keys())

    # Compute from the earliest TSS sample to give CTL/ATL the longest
    # possible warm-up; slice to the requested window afterwards.
    actual_start = resolved_start or earliest
    forecast_end = today + timedelta(days=forecast_days) if forecast_days > 0 else today
    actual_end = resolved_end or max(latest, today)
    if forecast_days > 0:
        actual_end = max(actual_end, forecast_end)

    all_points = compute_pmc(
        daily_tss,
        start=earliest,
        end=actual_end,
        tau_ctl=tau_ctl,
        tau_atl=tau_atl,
    )
    windowed = [p for p in all_points if actual_start <= p.day <= actual_end]

    return PmcOut(
        athlete_id=athlete_id,
        start=actual_start,
        end=actual_end,
        period=period,
        tau_ctl=tau_ctl,
        tau_atl=tau_atl,
        ride_count=ride_count,
        forecast_start=forecast_start,
        forecast_days=forecast_days,
        points=[
            PmcPointOut(day=p.day, tss=p.tss, ctl=p.ctl, atl=p.atl, tsb=p.tsb) for p in windowed
        ],
    )


@router.get(
    "/api/workouts/{workout_id}/power-curve",
    response_model=RidePowerCurveOut,
    response_model_exclude_unset=True,
)
def workout_power_curve(
    workout_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    after_kj: int | None = Query(
        default=None,
        ge=0,
        multiple_of=WORK_STEP_KJ,
        description=(
            f"Keep only windows that start after this many kJ (multiple of {WORK_STEP_KJ})."
        ),
    ),
    after_kj_per_kg: float | None = Query(
        default=None,
        ge=0,
        le=1000,
        allow_inf_nan=False,
        description="Keep only windows that start after this many kJ/kg of ride-day weight.",
    ),
) -> RidePowerCurveOut:
    w = _require_workout_access(session, workout_id, current_user)
    _validate_effort(after_kj, after_kj_per_kg)
    if _effort_active(after_kj, after_kj_per_kg):
        work_unit = "kj_per_kg" if after_kj_per_kg is not None else "kj"
        level = float(after_kj_per_kg if after_kj_per_kg is not None else after_kj)
        weights = None
        if work_unit == "kj_per_kg":
            weights = _require_weights(session, w.athlete_id, {w.workout_day})
        rows = session.execute(
            select(
                RidePowerCurveAfterWork.duration_s,
                RidePowerCurveAfterWork.max_power_by_step,
            )
            .where(RidePowerCurveAfterWork.workout_id == workout_id)
            .order_by(RidePowerCurveAfterWork.duration_s)
        ).all()
        weight = weights.get(w.workout_day) if weights is not None else None
        index = _level_step_index(level, work_unit, weight)
        points = [
            RidePowerCurvePoint(
                duration_s=int(d),
                max_power=float(values[index]),
                samples_count=0,
            )
            for d, values in rows
            if 0 <= index < len(values)
        ]
        max_kj = max((max(len(values) - 1, 0) * WORK_STEP_KJ for _d, values in rows), default=0)
        total_work = float(max_kj) if work_unit == "kj" else float(max_kj) / float(weight)
        return RidePowerCurveOut(
            workout_id=workout_id,
            athlete_id=w.athlete_id,
            points=points,
            total_work=total_work,
        )
    rows = session.execute(
        select(
            RidePowerCurve.duration_s,
            RidePowerCurve.max_power,
            RidePowerCurve.samples_count,
        )
        .where(RidePowerCurve.workout_id == workout_id)
        .order_by(RidePowerCurve.duration_s)
    ).all()
    work_unit = "kj_per_kg" if after_kj_per_kg is not None else "kj"
    lengths = session.execute(
        select(func.json_array_length(RidePowerCurveAfterWork.max_power_by_step)).where(
            RidePowerCurveAfterWork.workout_id == workout_id
        )
    ).all()
    max_kj = max((max(int(n) - 1, 0) * WORK_STEP_KJ for (n,) in lengths), default=0)
    if work_unit == "kj_per_kg":
        weight = _require_weights(session, w.athlete_id, {w.workout_day}).get(w.workout_day)
        total_work = float(max_kj) / float(weight)
    else:
        total_work = float(max_kj)

    return RidePowerCurveOut(
        workout_id=workout_id,
        athlete_id=w.athlete_id,
        points=[
            RidePowerCurvePoint(
                duration_s=int(d),
                max_power=float(mp),
                samples_count=int(sc),
            )
            for d, mp, sc in rows
        ],
        total_work=total_work,
    )
