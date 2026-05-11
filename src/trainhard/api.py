"""FastAPI service that exposes the local Postgres data to the Vue frontend."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select

from trainhard.config import Settings
from trainhard.db import get_engine, session_scope
from trainhard.ingest import refresh_athlete_settings, sync_athlete_window
from trainhard.models import Athlete, Ride, RideLap, RidePowerCurve, Workout, WorkoutFile
from trainhard.pmc import (
    ATL_TAU_DEFAULT,
    CTL_TAU_DEFAULT,
    compute_pmc,
)
from trainhard.power_curve import (
    aggregate_histograms,
    enforce_monotonic_decreasing,
    percentiles_from_hist,
)


def _athlete_display_name(ath: Athlete | None) -> str | None:
    if ath is None:
        return None
    parts = [p for p in (ath.first_name, ath.last_name) if p]
    return " ".join(parts) if parts else None


# --- Schemas ------------------------------------------------------------------


class AthleteOut(BaseModel):
    athlete_id: int
    first_name: str | None
    last_name: str | None
    email: str | None
    workout_count: int


class AthleteDetailOut(BaseModel):
    athlete_id: int
    first_name: str | None
    last_name: str | None
    email: str | None
    workout_count: int
    settings: dict[str, Any] | None
    settings_synced_at: datetime | None
    last_workout_synced_at: datetime | None


class WorkoutSummaryOut(BaseModel):
    workout_id: int
    workout_day: date | None
    title: str | None
    sport: str | None
    completed: bool | None
    total_time_planned_h: float | None
    total_time_actual_h: float | None
    distance_planned_m: float | None
    distance_actual_m: float | None
    tss_planned: float | None
    tss_actual: float | None
    elevation_gain_m: float | None
    has_file: bool


class LapOut(BaseModel):
    lap_index: int
    total_elapsed_time_s: float | None
    total_distance_m: float | None
    avg_heart_rate: float | None
    max_heart_rate: float | None
    avg_power: float | None
    max_power: float | None
    normalized_power: float | None
    avg_cadence: float | None
    avg_speed_mps: float | None
    total_ascent_m: float | None


class RideOut(BaseModel):
    sport: str | None
    sub_sport: str | None
    start_time: datetime | None
    total_elapsed_time_s: float | None
    total_distance_m: float | None
    avg_speed_mps: float | None
    max_speed_mps: float | None
    avg_heart_rate: float | None
    max_heart_rate: float | None
    avg_power: float | None
    max_power: float | None
    normalized_power: float | None
    avg_cadence: float | None
    total_ascent_m: float | None
    total_descent_m: float | None
    total_calories_kcal: float | None
    training_stress_score: float | None
    intensity_factor: float | None
    laps: list[LapOut]


class WorkoutDetailOut(BaseModel):
    workout_id: int
    athlete_id: int
    athlete_name: str | None
    workout_day: date | None
    title: str | None
    description: str | None
    sport: str | None
    completed: bool | None
    coach_comments: str | None
    athlete_comments: str | None

    # planned
    total_time_planned_h: float | None
    distance_planned_m: float | None
    tss_planned: float | None
    if_planned: float | None

    # actual (from TP)
    total_time_actual_h: float | None
    distance_actual_m: float | None
    tss_actual: float | None
    if_actual: float | None
    avg_hr: float | None
    max_hr: float | None
    avg_power: float | None
    max_power: float | None
    normalized_power: float | None
    avg_cadence: float | None
    elevation_gain_m: float | None
    energy_kj: float | None

    ride: RideOut | None


class TrackPoint(BaseModel):
    t: float | None
    d: float | None
    lat: float | None
    lng: float | None
    alt: float | None
    speed: float | None
    power: float | None
    hr: float | None
    cadence: float | None
    temp: float | None


class TrackLap(BaseModel):
    index: int
    start_t: float | None
    end_t: float | None
    duration_s: float | None
    distance_m: float | None


class TrackBounds(BaseModel):
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float


class TrackOut(BaseModel):
    points: list[TrackPoint]
    laps: list[TrackLap]
    has_gps: bool
    bounds: TrackBounds | None
    available_metrics: list[str]


class RidePowerCurvePoint(BaseModel):
    duration_s: int
    max_power: float
    samples_count: int


class RidePowerCurveOut(BaseModel):
    workout_id: int
    athlete_id: int
    points: list[RidePowerCurvePoint]


class PowerCurvePoint(BaseModel):
    duration_s: int
    max_power: float
    p50: float | None
    p90: float | None
    p95: float | None
    p99: float | None
    samples_count: int
    ride_count: int


class PowerCurveOut(BaseModel):
    athlete_id: int
    start: date | None
    end: date | None
    period: str | None
    ride_count: int
    excluded_outliers: int
    exclude_outliers: bool
    points: list[PowerCurvePoint]


class PmcPointOut(BaseModel):
    day: date
    tss: float
    ctl: float
    atl: float
    tsb: float


class PmcOut(BaseModel):
    athlete_id: int
    start: date | None
    end: date | None
    period: str | None
    tau_ctl: int
    tau_atl: int
    ride_count: int
    # First date that is purely extrapolated (zero TSS input). None when
    # forecast_days == 0.
    forecast_start: date | None
    forecast_days: int
    points: list[PmcPointOut]


def _resolve_period(
    period: str | None,
    start: date | None,
    end: date | None,
) -> tuple[date | None, date | None]:
    """Apply a `period` shortcut, overriding any provided start/end."""
    if period is None:
        return start, end
    today = date.today()
    if period == "3m":
        return today - timedelta(days=90), today
    if period == "6m":
        return today - timedelta(days=180), today
    if period == "1y":
        return today - timedelta(days=365), today
    if period == "all":
        return None, None
    raise HTTPException(
        status_code=400,
        detail=f"Unknown period '{period}'. Use 3m / 6m / 1y / all.",
    )


# --- App ----------------------------------------------------------------------


def create_app() -> FastAPI:
    api = FastAPI(title="trainhard", version="0.1.0")
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @api.on_event("startup")
    def _warm_engine() -> None:
        get_engine()

    @api.get("/api/athletes", response_model=list[AthleteOut])
    def list_athletes() -> list[AthleteOut]:
        with session_scope() as session:
            rows = session.execute(
                select(
                    Athlete.athlete_id,
                    Athlete.first_name,
                    Athlete.last_name,
                    Athlete.email,
                    func.count(Workout.workout_id),
                )
                .outerjoin(Workout, Workout.athlete_id == Athlete.athlete_id)
                .group_by(Athlete.athlete_id)
                .order_by(Athlete.last_name, Athlete.first_name)
            ).all()
            return [
                AthleteOut(
                    athlete_id=aid,
                    first_name=first,
                    last_name=last,
                    email=email,
                    workout_count=int(count or 0),
                )
                for aid, first, last, email, count in rows
            ]

    @api.get("/api/athletes/{athlete_id}", response_model=AthleteDetailOut)
    def athlete_detail(athlete_id: int) -> AthleteDetailOut:
        with session_scope() as session:
            row = session.get(Athlete, athlete_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Athlete not found")
            workout_count = session.scalar(
                select(func.count(Workout.workout_id))
                .where(Workout.athlete_id == athlete_id)
            ) or 0
            last_workout_synced_at = session.scalar(
                select(func.max(Workout.synced_at)).where(
                    Workout.athlete_id == athlete_id
                )
            )
            return AthleteDetailOut(
                athlete_id=row.athlete_id,
                first_name=row.first_name,
                last_name=row.last_name,
                email=row.email,
                workout_count=int(workout_count),
                settings=row.settings,
                settings_synced_at=row.settings_synced_at,
                last_workout_synced_at=last_workout_synced_at,
            )

    def _require_cookie_settings() -> Settings:
        try:
            return Settings.load(require_cookie=True)
        except RuntimeError as e:
            raise HTTPException(
                status_code=503,
                detail=str(e),
            ) from e

    @api.post("/api/athletes/{athlete_id}/refresh-settings")
    async def athlete_refresh_settings(athlete_id: int) -> dict[str, int]:
        """Re-fetch FTP/zones settings from TrainingPeaks (no workout download)."""
        cfg = _require_cookie_settings()
        try:
            return await refresh_athlete_settings(
                cfg.tp_auth_cookie, athlete_id=athlete_id
            )
        except RuntimeError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @api.post("/api/athletes/{athlete_id}/sync")
    async def athlete_sync(
        athlete_id: int,
        start: date | None = Query(default=None),
        end: date | None = Query(default=None),
    ) -> dict[str, int]:
        """Download workouts + FIT files for a date window (default: last 90 days)."""
        cfg = _require_cookie_settings()
        today = date.today()
        end_d = end if end is not None else today
        start_d = start if start is not None else end_d - timedelta(days=90)
        if end_d < start_d:
            raise HTTPException(
                status_code=400,
                detail="end must be >= start",
            )
        try:
            return await sync_athlete_window(
                cookie=cfg.tp_auth_cookie,
                athlete_id=athlete_id,
                athlete_name=None,
                start=start_d,
                end=end_d,
                settings=cfg,
            )
        except RuntimeError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @api.get(
        "/api/athletes/{athlete_id}/workouts",
        response_model=list[WorkoutSummaryOut],
    )
    def athlete_workouts(
        athlete_id: int,
        start: date | None = None,
        end: date | None = None,
    ) -> list[WorkoutSummaryOut]:
        with session_scope() as session:
            stmt = select(Workout).where(Workout.athlete_id == athlete_id)
            if start is not None:
                stmt = stmt.where(Workout.workout_day >= start)
            if end is not None:
                stmt = stmt.where(Workout.workout_day <= end)
            stmt = stmt.order_by(Workout.workout_day)
            rows = session.scalars(stmt).all()
            file_workout_ids: set[int] = set(
                session.scalars(
                    select(WorkoutFile.workout_id).where(
                        WorkoutFile.workout_id.in_([w.workout_id for w in rows] or [-1])
                    )
                ).all()
            )
            return [
                WorkoutSummaryOut(
                    workout_id=w.workout_id,
                    workout_day=w.workout_day,
                    title=w.title,
                    sport=w.sport,
                    completed=w.completed,
                    total_time_planned_h=w.total_time_planned_h,
                    total_time_actual_h=w.total_time_actual_h,
                    distance_planned_m=w.distance_planned_m,
                    distance_actual_m=w.distance_actual_m,
                    tss_planned=w.tss_planned,
                    tss_actual=w.tss_actual,
                    elevation_gain_m=w.elevation_gain_m,
                    has_file=w.workout_id in file_workout_ids,
                )
                for w in rows
            ]

    @api.get("/api/workouts/{workout_id}", response_model=WorkoutDetailOut)
    def workout_detail(workout_id: int) -> WorkoutDetailOut:
        with session_scope() as session:
            w = session.get(Workout, workout_id)
            if w is None:
                raise HTTPException(status_code=404, detail="Workout not found")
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

    @api.get(
        "/api/athletes/{athlete_id}/power-curve", response_model=PowerCurveOut
    )
    def athlete_power_curve(
        athlete_id: int,
        start: date | None = None,
        end: date | None = None,
        period: Literal["3m", "6m", "1y", "all"] | None = Query(
            default=None,
            description="Shortcut window — overrides start/end when set.",
        ),
        exclude_outliers: bool = Query(
            default=True,
            description="Tukey-fence filter rides whose per-duration peak is "
            "an outlier (sensor spikes). Default ON.",
        ),
    ) -> PowerCurveOut:
        resolved_start, resolved_end = _resolve_period(period, start, end)

        with session_scope() as session:
            stmt = (
                select(
                    RidePowerCurve.duration_s,
                    RidePowerCurve.histogram,
                    RidePowerCurve.max_power,
                    RidePowerCurve.samples_count,
                    RidePowerCurve.workout_id,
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
            return PowerCurveOut(
                athlete_id=athlete_id,
                start=resolved_start,
                end=resolved_end,
                period=period,
                ride_count=0,
                excluded_outliers=0,
                exclude_outliers=exclude_outliers,
                points=[],
            )

        agg, excluded = aggregate_histograms(
            [(d, h, mp, sc) for d, h, mp, sc, _wid in rows],
            exclude_outliers=exclude_outliers,
        )
        ride_ids = {wid for *_, wid in rows}

        sorted_durations = sorted(agg.keys())
        raw_max = [agg[d]["max_power"] for d in sorted_durations]
        raw_p50 = [None] * len(sorted_durations)
        raw_p90 = [None] * len(sorted_durations)
        raw_p95 = [None] * len(sorted_durations)
        raw_p99 = [None] * len(sorted_durations)
        for i, d in enumerate(sorted_durations):
            p50, p90, p95, p99 = percentiles_from_hist(
                agg[d]["histogram"], (0.50, 0.90, 0.95, 0.99)
            )
            raw_p50[i], raw_p90[i], raw_p95[i], raw_p99[i] = p50, p90, p95, p99

        # Power-duration curves are non-increasing in t. Cap any violations
        # caused by residual sensor noise.
        capped_max = enforce_monotonic_decreasing(raw_max)

        def _cap(series: list[float | None]) -> list[float | None]:
            # Apply monotonicity only over the non-null prefix.
            filled = [v if v is not None else 0.0 for v in series]
            capped = enforce_monotonic_decreasing(filled)
            return [c if s is not None else None for c, s in zip(capped, series)]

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
                    max_power=capped_max[i],
                    p50=capped_p50[i],
                    p90=capped_p90[i],
                    p95=capped_p95[i],
                    p99=capped_p99[i],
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
            excluded_outliers=sum(excluded.values()),
            exclude_outliers=exclude_outliers,
            points=points,
        )

    @api.get("/api/athletes/{athlete_id}/pmc", response_model=PmcOut)
    def athlete_pmc(
        athlete_id: int,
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
    ) -> PmcOut:
        resolved_start, resolved_end = _resolve_period(period, start, end)
        today = date.today()
        forecast_start = (
            today + timedelta(days=1) if forecast_days > 0 else None
        )

        with session_scope() as session:
            rows = session.execute(
                select(
                    Workout.workout_day,
                    Workout.tss_actual,
                    Workout.tss_planned,
                )
                .where(Workout.athlete_id == athlete_id)
                .where(Workout.workout_day.is_not(None))
            ).all()

        # Prefer actual TSS; fall back to planned (so future planned workouts
        # still project a fatigue/fitness curve). Sum TSS across same-day
        # workouts (e.g. AM/PM bricks). Forecast days (today+1 → today+N)
        # are explicitly set to zero TSS regardless of planned data — they
        # show the "no-input recovery" baseline.
        daily_tss: dict[date, float] = {}
        ride_count = 0
        for day, actual, planned in rows:
            if day is None:
                continue
            if forecast_start is not None and day >= forecast_start:
                continue
            tss = actual if actual is not None else planned
            if tss is None:
                continue
            daily_tss[day] = daily_tss.get(day, 0.0) + float(tss)
            ride_count += 1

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
        forecast_end = (
            today + timedelta(days=forecast_days) if forecast_days > 0 else today
        )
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
                PmcPointOut(
                    day=p.day, tss=p.tss, ctl=p.ctl, atl=p.atl, tsb=p.tsb
                )
                for p in windowed
            ],
        )

    @api.get(
        "/api/workouts/{workout_id}/power-curve",
        response_model=RidePowerCurveOut,
    )
    def workout_power_curve(workout_id: int) -> RidePowerCurveOut:
        with session_scope() as session:
            w = session.get(Workout, workout_id)
            if w is None:
                raise HTTPException(status_code=404, detail="Workout not found")
            rows = session.execute(
                select(
                    RidePowerCurve.duration_s,
                    RidePowerCurve.max_power,
                    RidePowerCurve.samples_count,
                )
                .where(RidePowerCurve.workout_id == workout_id)
                .order_by(RidePowerCurve.duration_s)
            ).all()

        capped_max = enforce_monotonic_decreasing([float(mp) for _, mp, _ in rows])

        return RidePowerCurveOut(
            workout_id=workout_id,
            athlete_id=w.athlete_id,
            points=[
                RidePowerCurvePoint(
                    duration_s=int(d),
                    max_power=capped_max[i],
                    samples_count=int(sc),
                )
                for i, (d, _mp, sc) in enumerate(rows)
            ],
        )

    @api.get("/api/workouts/{workout_id}/track", response_model=TrackOut)
    def workout_track(workout_id: int, max_points: int = 2000) -> TrackOut:
        from pathlib import Path

        from trainhard.fit import parse_track

        with session_scope() as session:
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
        file_path = Path(wf.file_path)
        if not file_path.exists():
            raise HTTPException(
                status_code=410,
                detail=f"FIT file is missing from disk: {file_path}",
            )

        parsed = parse_track(file_path, max_points=max_points)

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

    return api


app = create_app()


def serve(host: str = "127.0.0.1", port: int = 8000, reload: bool = False) -> None:
    import uvicorn

    uvicorn.run(
        "trainhard.api:app" if reload else app,
        host=host,
        port=port,
        reload=reload,
    )
