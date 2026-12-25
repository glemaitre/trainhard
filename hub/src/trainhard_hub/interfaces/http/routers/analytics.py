"""Power curve, MAP, FTP, PMC, HRmax."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard.analytics import (
    ATL_TAU_DEFAULT,
    CP_TO_FTP_RATIO,
    CTL_TAU_DEFAULT,
    HR_BIN_CENTERS,
    HR_BIN_WIDTH_BPM,
    HR_NBINS,
    aggregate_histograms,
    compute_ftp,
    compute_map,
    compute_pmc,
    enforce_monotonic_decreasing,
    outlier_fences,
    outlier_rides,
    percentiles_from_hist,
)

from trainhard_hub.domain.athletes.service import weights_on
from trainhard_hub.domain.exceptions import DomainError
from trainhard_hub.domain.identity.service import require_athlete_access
from trainhard_hub.infrastructure.database.models import (
    PlannedWorkout,
    RideHrCurve,
    RidePowerCurve,
    User,
    Workout,
)
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    CpThreeParamOut,
    CpTwoParamOut,
    FtpFitPoint,
    FtpOut,
    HrCurveOut,
    HrCurvePoint,
    HrDistributionOut,
    HrMaxOut,
    HrMaxWindowOut,
    MapCandidatePoint,
    MapFitPoint,
    MapOut,
    PmcOut,
    PmcPointOut,
    PowerCurveOut,
    PowerCurvePoint,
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


def _power_rows_for_aggregation(
    session: Session,
    athlete_id: uuid.UUID,
    rows: list[tuple[Any, ...]],
    fences: dict[int, float] | None,
    per_kg: bool,
) -> tuple[list[tuple[Any, ...]], int]:
    weights = None
    if per_kg:
        days = {row[6] for row in rows if row[6] is not None}
        lookup_day = date.today()
        lookup_days = days or {lookup_day}
        weights = weights_on(session, athlete_id, lookup_days)
        if any(row[6] is None or weights.get(row[6]) is None for row in rows) or (
            not rows and weights.get(lookup_day) is None
        ):
            raise DomainError(
                "per_kg=true requires a workout day and weight_kg value for every ride",
                status_code=422,
            )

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
    response_model_exclude_defaults=True,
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
) -> PowerCurveOut:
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

    if not rows:
        _power_rows_for_aggregation(session, athlete_id, rows, None, per_kg)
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
        )

    ride_ids = {wid for _rid, _d, _h, _mp, _sc, wid, _day in rows}
    rows, excluded_count = _power_rows_for_aggregation(
        session,
        athlete_id,
        rows,
        _history_fences(session, athlete_id) if exclude_outliers else None,
        per_kg,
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
    response_model_exclude_defaults=True,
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
        _power_rows_for_aggregation(session, athlete_id, rows, None, per_kg)
        return empty

    ride_ids = {wid for _rid, _d, _h, _mp, _sc, wid, _day in rows}
    rows, _ = _power_rows_for_aggregation(
        session,
        athlete_id,
        rows,
        _history_fences(session, athlete_id) if exclude_outliers else None,
        per_kg,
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
        slope=est.slope,
        intercept=est.intercept,
        r_squared=est.r_squared,
        residual_sd=est.residual_sd,
        fit_points=[MapFitPoint(duration_s=d, max_power=p) for d, p in est.fit_points],
        candidates=[
            MapCandidatePoint(
                duration_s=c.duration_s,
                max_power=c.max_power,
                status=c.status,  # type: ignore[arg-type]
            )
            for c in est.candidates
        ],
        map_power=est.map_power,
        map_duration_s=est.map_duration_s,
        fit_min_s=est.fit_min_s,
        fit_max_s=est.fit_max_s,
        candidate_min_s=est.candidate_min_s,
        candidate_max_s=est.candidate_max_s,
    )


@router.get(
    "/api/athletes/{athlete_id}/ftp",
    response_model=FtpOut,
    response_model_exclude_defaults=True,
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

    ride_ids: set[int] = set()
    points: list[tuple[int, float]] = []
    if rows:
        ride_ids = {wid for _rid, _d, _h, _mp, _sc, wid, _day in rows}
        rows, _ = _power_rows_for_aggregation(
            session,
            athlete_id,
            rows,
            _history_fences(session, athlete_id) if exclude_outliers else None,
            per_kg,
        )
        agg, _ = aggregate_histograms(
            [(d, h, mp, sc, day) for _rid, d, h, mp, sc, _wid, day in rows],
            fences=None,
        )
        points = [(d, float(entry["max_power"])) for d, entry in agg.items()]
    elif per_kg:
        _power_rows_for_aggregation(session, athlete_id, rows, None, True)

    est = compute_ftp(points)

    return FtpOut(
        athlete_id=athlete_id,
        start=resolved_start,
        end=resolved_end,
        period=period,
        per_kg=per_kg,
        ride_count=len(ride_ids),
        fit_points=[FtpFitPoint(duration_s=d, max_power=p) for d, p in est.fit_points],
        ftp_20min=est.ftp_20min,
        ftp_60min=est.ftp_60min,
        cp2=(
            CpTwoParamOut(
                cp=est.cp2.cp,
                w_prime_j=est.cp2.w_prime_j,
                r_squared=est.cp2.r_squared,
            )
            if est.cp2
            else None
        ),
        ftp_cp2=est.ftp_cp2,
        cp3=(
            CpThreeParamOut(
                cp=est.cp3.cp,
                w_prime_j=est.cp3.w_prime_j,
                k_s=est.cp3.k_s,
                r_squared=est.cp3.r_squared,
            )
            if est.cp3
            else None
        ),
        ftp_cp3=est.ftp_cp3,
        fit_min_s=est.fit_min_s,
        fit_max_s=est.fit_max_s,
        cp_to_ftp_ratio=CP_TO_FTP_RATIO,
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
)
def workout_power_curve(
    workout_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> RidePowerCurveOut:
    w = _require_workout_access(session, workout_id, current_user)
    rows = session.execute(
        select(
            RidePowerCurve.duration_s,
            RidePowerCurve.max_power,
            RidePowerCurve.samples_count,
        )
        .where(RidePowerCurve.workout_id == workout_id)
        .order_by(RidePowerCurve.duration_s)
    ).all()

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
    )
