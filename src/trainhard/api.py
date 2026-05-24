"""FastAPI service that exposes the local Postgres data to the Vue frontend."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from trainhard.auth import (
    accessible_athlete_ids,
    athlete_display_name,
    get_current_active_user,
    require_athlete_access,
)
from trainhard.config import Settings
from trainhard.db import get_engine, session_scope
from trainhard.ingest import refresh_athlete_settings, sync_athlete_window
from trainhard.models import (
    Athlete,
    PlannedWorkout,
    Ride,
    RideLap,
    RidePowerCurve,
    User,
    Workout,
    WorkoutFile,
)
from trainhard.pmc import (
    ATL_TAU_DEFAULT,
    CTL_TAU_DEFAULT,
    compute_pmc,
)
from trainhard.power_curve import (
    aggregate_histograms,
    compute_ftp,
    compute_map,
    enforce_monotonic_decreasing,
    percentiles_from_hist,
)
from trainhard.routers import auth as auth_router
from trainhard.routers import invitations as invitations_router
from trainhard.routers import users as users_router
from trainhard.workout_templates import (
    TEMPLATES as WORKOUT_TEMPLATES,
    estimate_tss,
    get_template,
)


def _athlete_ftp_from_settings(ath: Athlete | None) -> float | None:
    """Pull FTP from the TrainingPeaks-synced powerZones, mirroring the
    frontend's "TrainingPeaks zones" source option in the zones picker."""
    if ath is None or not ath.settings:
        return None
    groups = ath.settings.get("powerZones") or []
    if not groups:
        return None
    # Mirror the frontend's defaultGroup helper: workoutTypeId 0 → first.
    default = next(
        (g for g in groups if (g.get("workoutTypeId") or 0) == 0),
        groups[0],
    )
    threshold = default.get("threshold")
    if isinstance(threshold, (int, float)) and threshold > 0:
        return float(threshold)
    return None


def _athlete_display_name(ath: Athlete | None) -> str | None:
    return athlete_display_name(ath)


def _require_workout_access(
    session, workout_id: int, user: User
) -> Workout:
    w = session.get(Workout, workout_id)
    if w is None:
        raise HTTPException(status_code=404, detail="Workout not found")
    require_athlete_access(session, w.athlete_id, user)
    return w


# --- Schemas ------------------------------------------------------------------


class AthleteOut(BaseModel):
    athlete_id: uuid.UUID
    tp_athlete_id: int | None = None
    first_name: str | None
    last_name: str | None
    email: str | None
    workout_count: int


class AthleteDetailOut(BaseModel):
    athlete_id: uuid.UUID
    tp_athlete_id: int | None = None
    first_name: str | None
    last_name: str | None
    email: str | None
    workout_count: int
    settings: dict[str, Any] | None
    settings_synced_at: datetime | None
    last_workout_synced_at: datetime | None


class AthleteEditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    tp_athlete_id: int | None | Literal["unchanged"] = "unchanged"
    settings_patch: dict[str, Any] | None = None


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
    athlete_id: uuid.UUID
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
    athlete_id: uuid.UUID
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
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    ride_count: int
    excluded_outliers: int
    exclude_outliers: bool
    points: list[PowerCurvePoint]


class MapFitPoint(BaseModel):
    duration_s: int
    max_power: float


class MapCandidatePoint(BaseModel):
    duration_s: int
    max_power: float
    status: Literal["above", "in_band", "below"]


class MapOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    ride_count: int
    # Regression PO = slope * ln(t_min) + intercept (W)
    slope: float | None
    intercept: float | None
    r_squared: float | None
    residual_sd: float | None
    fit_points: list[MapFitPoint]
    candidates: list[MapCandidatePoint]
    map_power: float | None
    map_duration_s: int | None
    fit_min_s: int
    fit_max_s: int
    candidate_min_s: int
    candidate_max_s: int


class CpTwoParamOut(BaseModel):
    cp: float
    w_prime_j: float
    r_squared: float


class CpThreeParamOut(BaseModel):
    cp: float
    w_prime_j: float
    k_s: float
    r_squared: float


class FtpFitPoint(BaseModel):
    duration_s: int
    max_power: float


class FtpOut(BaseModel):
    athlete_id: uuid.UUID
    start: date | None
    end: date | None
    period: str | None
    ride_count: int
    fit_points: list[FtpFitPoint]
    # Each method may be missing if the input doesn't support it.
    ftp_20min: float | None
    ftp_60min: float | None
    cp2: CpTwoParamOut | None
    ftp_cp2: float | None
    cp3: CpThreeParamOut | None
    ftp_cp3: float | None
    fit_min_s: int
    fit_max_s: int
    # Echoed from compute_ftp so the frontend can label the curve.
    cp_to_ftp_ratio: float


class TemplateSegmentOut(BaseModel):
    duration_s: int
    pct_ftp: float
    label: str


class WorkoutTemplateOut(BaseModel):
    template_id: str
    name: str
    tradition: str
    category: str
    description: str
    segments: list[TemplateSegmentOut]
    duration_h: float
    intensity_factor: float
    tss: float


class PlannedWorkoutCreateIn(BaseModel):
    planned_day: date
    template_id: str
    notes: str | None = None


class PlannedWorkoutOut(BaseModel):
    id: int
    athlete_id: uuid.UUID
    planned_day: date
    template_id: str
    estimated_tss: float
    estimated_duration_h: float
    estimated_if: float
    ftp_used: float | None
    notes: str | None
    created_at: datetime
    # Denormalised template metadata so the calendar doesn't have to cross-
    # reference. `None` if the slug no longer matches any template.
    template_name: str | None
    template_tradition: str | None
    template_category: str | None


class HrMaxWindowOut(BaseModel):
    start: date
    end: date
    hr_max: float | None
    workout_count: int
    best_workout_id: int | None
    best_day: date | None


class HrMaxOut(BaseModel):
    athlete_id: uuid.UUID
    # Keyed by '3m' / '6m' / '1y' — matches the periods the UI shows.
    periods: dict[str, HrMaxWindowOut]


class PmcPointOut(BaseModel):
    day: date
    tss: float
    ctl: float
    atl: float
    tsb: float


class PmcOut(BaseModel):
    athlete_id: uuid.UUID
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
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )
    api.include_router(auth_router.router)
    api.include_router(users_router.router)
    api.include_router(invitations_router.router)

    @api.on_event("startup")
    def _warm_engine() -> None:
        get_engine()

    @api.get("/api/athletes", response_model=list[AthleteOut])
    def list_athletes(
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> list[AthleteOut]:
        with session_scope() as session:
            allowed = accessible_athlete_ids(session, current_user)
            if not allowed:
                return []
            rows = session.execute(
                select(
                    Athlete.id,
                    Athlete.tp_athlete_id,
                    Athlete.first_name,
                    Athlete.last_name,
                    Athlete.email,
                    func.count(Workout.workout_id),
                )
                .outerjoin(Workout, Workout.athlete_id == Athlete.id)
                .where(Athlete.id.in_(allowed))
                .group_by(Athlete.id)
                .order_by(Athlete.last_name, Athlete.first_name)
            ).all()
            return [
                AthleteOut(
                    athlete_id=aid,
                    tp_athlete_id=tp_id,
                    first_name=first,
                    last_name=last,
                    email=email,
                    workout_count=int(count or 0),
                )
                for aid, tp_id, first, last, email, count in rows
            ]

    @api.get("/api/athletes/{athlete_id}", response_model=AthleteDetailOut)
    def athlete_detail(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> AthleteDetailOut:
        with session_scope() as session:
            row = require_athlete_access(session, athlete_id, current_user)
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
                athlete_id=row.id,
                tp_athlete_id=row.tp_athlete_id,
                first_name=row.first_name,
                last_name=row.last_name,
                email=row.email,
                workout_count=int(workout_count),
                settings=row.settings,
                settings_synced_at=row.settings_synced_at,
                last_workout_synced_at=last_workout_synced_at,
            )

    def _athlete_detail_out(session, row: Athlete) -> AthleteDetailOut:
        workout_count = session.scalar(
            select(func.count(Workout.workout_id)).where(
                Workout.athlete_id == row.id
            )
        ) or 0
        last_workout_synced_at = session.scalar(
            select(func.max(Workout.synced_at)).where(
                Workout.athlete_id == row.id
            )
        )
        return AthleteDetailOut(
            athlete_id=row.id,
            tp_athlete_id=row.tp_athlete_id,
            first_name=row.first_name,
            last_name=row.last_name,
            email=row.email,
            workout_count=int(workout_count),
            settings=row.settings,
            settings_synced_at=row.settings_synced_at,
            last_workout_synced_at=last_workout_synced_at,
        )

    @api.patch("/api/athletes/{athlete_id}", response_model=AthleteDetailOut)
    def edit_athlete(
        athlete_id: uuid.UUID,
        body: AthleteEditIn,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> AthleteDetailOut:
        with session_scope() as session:
            row = require_athlete_access(session, athlete_id, current_user)
            fields = body.model_fields_set

            if "first_name" in fields:
                row.first_name = body.first_name
            if "last_name" in fields:
                row.last_name = body.last_name
            if "email" in fields:
                row.email = body.email

            if "tp_athlete_id" in fields and body.tp_athlete_id != "unchanged":
                new_tp_id = body.tp_athlete_id
                if new_tp_id is not None:
                    taken = session.scalar(
                        select(Athlete.id).where(
                            Athlete.tp_athlete_id == new_tp_id,
                            Athlete.id != athlete_id,
                        )
                    )
                    if taken is not None:
                        raise HTTPException(
                            status_code=409,
                            detail=(
                                "That TrainingPeaks athlete id is already linked "
                                "to another workspace."
                            ),
                        )
                row.tp_athlete_id = new_tp_id

            if body.settings_patch is not None:
                row.settings = {**(row.settings or {}), **body.settings_patch}

            session.add(row)
            try:
                session.flush()
            except IntegrityError as exc:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "That TrainingPeaks athlete id is already linked "
                        "to another workspace."
                    ),
                ) from exc

            session.refresh(row)
            return _athlete_detail_out(session, row)

    @api.get("/api/athletes/{athlete_id}/activity-years", response_model=list[int])
    def athlete_activity_years(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> list[int]:
        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
            year_expr = func.extract("year", Workout.workout_day)
            rows = session.execute(
                select(year_expr)
                .where(Workout.athlete_id == athlete_id)
                .where(Workout.workout_day.is_not(None))
                .distinct()
                .order_by(year_expr.desc())
            ).all()
            return [int(y) for (y,) in rows]

    @api.get("/api/athletes/{athlete_id}/hr-max", response_model=HrMaxOut)
    def athlete_hr_max(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> HrMaxOut:
        """HRmax over the last 3 months / 6 months / 1 year.

        Picks the highest ``Workout.max_hr`` in each window; ties broken by
        most recent date. One query for the longest window, filtered in
        Python for the shorter ones.
        """
        today = date.today()
        windows: dict[str, date] = {
            "3m": today - timedelta(days=90),
            "6m": today - timedelta(days=180),
            "1y": today - timedelta(days=365),
        }
        with session_scope() as session:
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

        def stats_since(start: date) -> HrMaxWindowOut:
            filtered = [(wid, d, hr) for wid, d, hr in rows if d >= start]
            if not filtered:
                return HrMaxWindowOut(
                    start=start,
                    end=today,
                    hr_max=None,
                    workout_count=0,
                    best_workout_id=None,
                    best_day=None,
                )
            best_wid, best_day, best_hr = max(
                filtered, key=lambda x: (float(x[2]), x[1])
            )
            return HrMaxWindowOut(
                start=start,
                end=today,
                hr_max=float(best_hr),
                workout_count=len(filtered),
                best_workout_id=int(best_wid),
                best_day=best_day,
            )

        return HrMaxOut(
            athlete_id=athlete_id,
            periods={key: stats_since(start) for key, start in windows.items()},
        )

    @api.get(
        "/api/workout-templates",
        response_model=list[WorkoutTemplateOut],
    )
    def list_workout_templates(
        _current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> list[WorkoutTemplateOut]:
        out: list[WorkoutTemplateOut] = []
        for t in WORKOUT_TEMPLATES:
            est = estimate_tss(t.segments)
            out.append(
                WorkoutTemplateOut(
                    template_id=t.template_id,
                    name=t.name,
                    tradition=t.tradition,
                    category=t.category,
                    description=t.description,
                    segments=[
                        TemplateSegmentOut(
                            duration_s=s.duration_s,
                            pct_ftp=s.pct_ftp,
                            label=s.label,
                        )
                        for s in t.segments
                    ],
                    duration_h=est.duration_h,
                    intensity_factor=est.if_,
                    tss=est.tss,
                )
            )
        return out

    def _planned_to_out(row: PlannedWorkout) -> PlannedWorkoutOut:
        tpl = get_template(row.template_id)
        return PlannedWorkoutOut(
            id=row.id,
            athlete_id=row.athlete_id,
            planned_day=row.planned_day,
            template_id=row.template_id,
            estimated_tss=row.estimated_tss,
            estimated_duration_h=row.estimated_duration_h,
            estimated_if=row.estimated_if,
            ftp_used=row.ftp_used,
            notes=row.notes,
            created_at=row.created_at,
            template_name=tpl.name if tpl else None,
            template_tradition=tpl.tradition if tpl else None,
            template_category=tpl.category if tpl else None,
        )

    @api.get(
        "/api/athletes/{athlete_id}/planned-workouts",
        response_model=list[PlannedWorkoutOut],
    )
    def list_planned_workouts(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
        start: date | None = None,
        end: date | None = None,
    ) -> list[PlannedWorkoutOut]:
        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
            stmt = (
                select(PlannedWorkout)
                .where(PlannedWorkout.athlete_id == athlete_id)
                .order_by(PlannedWorkout.planned_day, PlannedWorkout.id)
            )
            if start is not None:
                stmt = stmt.where(PlannedWorkout.planned_day >= start)
            if end is not None:
                stmt = stmt.where(PlannedWorkout.planned_day <= end)
            rows = session.scalars(stmt).all()
            return [_planned_to_out(r) for r in rows]

    @api.post(
        "/api/athletes/{athlete_id}/planned-workouts",
        response_model=PlannedWorkoutOut,
    )
    def create_planned_workout(
        athlete_id: uuid.UUID,
        body: PlannedWorkoutCreateIn,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> PlannedWorkoutOut:
        tpl = get_template(body.template_id)
        if tpl is None:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown template_id {body.template_id!r}",
            )
        with session_scope() as session:
            ath = require_athlete_access(session, athlete_id, current_user)
            est = estimate_tss(tpl.segments)
            row = PlannedWorkout(
                athlete_id=athlete_id,
                planned_day=body.planned_day,
                template_id=body.template_id,
                params=None,
                estimated_tss=est.tss,
                estimated_duration_h=est.duration_h,
                estimated_if=est.if_,
                ftp_used=_athlete_ftp_from_settings(ath),
                notes=body.notes,
            )
            session.add(row)
            session.flush()
            return _planned_to_out(row)

    @api.delete(
        "/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        status_code=204,
    )
    def delete_planned_workout(
        athlete_id: uuid.UUID,
        planned_id: int,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> None:
        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
            row = session.get(PlannedWorkout, planned_id)
            if row is None or row.athlete_id != athlete_id:
                raise HTTPException(status_code=404, detail="Planned workout not found")
            session.delete(row)

    def _require_cookie_settings() -> Settings:
        try:
            return Settings.load(require_cookie=True)
        except RuntimeError as e:
            raise HTTPException(
                status_code=503,
                detail=str(e),
            ) from e

    @api.post("/api/athletes/{athlete_id}/refresh-settings")
    async def athlete_refresh_settings(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> dict[str, int]:
        """Re-fetch FTP/zones settings from TrainingPeaks (no workout download)."""
        cfg = _require_cookie_settings()
        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
        try:
            return await refresh_athlete_settings(
                cfg.tp_auth_cookie, workspace_id=athlete_id
            )
        except RuntimeError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @api.post("/api/athletes/{athlete_id}/sync")
    async def athlete_sync(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
        start: date | None = Query(default=None),
        end: date | None = Query(default=None),
    ) -> dict[str, int]:
        """Download workouts + FIT files for a date window (default: last 90 days)."""
        cfg = _require_cookie_settings()
        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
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
                athlete_id=None,
                athlete_name=None,
                start=start_d,
                end=end_d,
                settings=cfg,
                workspace_id=athlete_id,
            )
        except RuntimeError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @api.get(
        "/api/athletes/{athlete_id}/workouts",
        response_model=list[WorkoutSummaryOut],
    )
    def athlete_workouts(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
        start: date | None = None,
        end: date | None = None,
    ) -> list[WorkoutSummaryOut]:
        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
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
    def workout_detail(
        workout_id: int,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> WorkoutDetailOut:
        with session_scope() as session:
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

    @api.get(
        "/api/athletes/{athlete_id}/power-curve", response_model=PowerCurveOut
    )
    def athlete_power_curve(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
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
            require_athlete_access(session, athlete_id, current_user)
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

    @api.get("/api/athletes/{athlete_id}/map", response_model=MapOut)
    def athlete_map(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
        start: date | None = None,
        end: date | None = None,
        period: Literal["3m", "6m", "1y", "all"] | None = Query(
            default=None,
            description="Shortcut window — overrides start/end when set.",
        ),
        exclude_outliers: bool = Query(default=True),
    ) -> MapOut:
        """Maximal Aerobic Power per Pinot & Grappe (J Sci Cycling, 2014).

        Aggregates the best mean-maximal power per duration over the period
        (max-of-max across rides, Tukey-filtered when ``exclude_outliers``),
        then fits the log-linear regression on 10 min-4 h and walks
        candidates 3-7 min for the deflection point.
        """
        resolved_start, resolved_end = _resolve_period(period, start, end)

        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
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

        empty = MapOut(
            athlete_id=athlete_id,
            start=resolved_start,
            end=resolved_end,
            period=period,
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

        agg, _ = aggregate_histograms(
            [(d, h, mp, sc) for d, h, mp, sc, _wid in rows],
            exclude_outliers=exclude_outliers,
        )
        ride_ids = {wid for *_, wid in rows}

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
            ride_count=len(ride_ids),
            slope=est.slope,
            intercept=est.intercept,
            r_squared=est.r_squared,
            residual_sd=est.residual_sd,
            fit_points=[
                MapFitPoint(duration_s=d, max_power=p) for d, p in est.fit_points
            ],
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

    @api.get("/api/athletes/{athlete_id}/ftp", response_model=FtpOut)
    def athlete_ftp(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
        start: date | None = None,
        end: date | None = None,
        period: Literal["3m", "6m", "1y", "all"] | None = Query(
            default=None,
            description="Shortcut window — overrides start/end when set.",
        ),
        exclude_outliers: bool = Query(default=True),
    ) -> FtpOut:
        """FTP via four methods: 20-min × 0.95, 60-min direct, 2-param CP,
        3-param Morton CP. CP estimates are scaled by 0.96 to give FTP.
        """
        from trainhard.power_curve import CP_TO_FTP_RATIO

        resolved_start, resolved_end = _resolve_period(period, start, end)

        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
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

        ride_ids: set[int] = set()
        points: list[tuple[int, float]] = []
        if rows:
            agg, _ = aggregate_histograms(
                [(d, h, mp, sc) for d, h, mp, sc, _wid in rows],
                exclude_outliers=exclude_outliers,
            )
            ride_ids = {wid for *_, wid in rows}
            points = [(d, float(entry["max_power"])) for d, entry in agg.items()]

        est = compute_ftp(points)

        return FtpOut(
            athlete_id=athlete_id,
            start=resolved_start,
            end=resolved_end,
            period=period,
            ride_count=len(ride_ids),
            fit_points=[
                FtpFitPoint(duration_s=d, max_power=p) for d, p in est.fit_points
            ],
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

    @api.get("/api/athletes/{athlete_id}/pmc", response_model=PmcOut)
    def athlete_pmc(
        athlete_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_active_user)],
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
            description="Fold trainhard-planned workouts into the forecast "
            "days so the curve reflects the plan rather than zero TSS.",
        ),
    ) -> PmcOut:
        resolved_start, resolved_end = _resolve_period(period, start, end)
        today = date.today()
        forecast_start = (
            today + timedelta(days=1) if forecast_days > 0 else None
        )

        with session_scope() as session:
            require_athlete_access(session, athlete_id, current_user)
            rows = session.execute(
                select(
                    Workout.workout_day,
                    Workout.tss_actual,
                    Workout.tss_planned,
                )
                .where(Workout.athlete_id == athlete_id)
                .where(Workout.workout_day.is_not(None))
            ).all()
            planned_rows: list[tuple[date, float]] = []
            if include_planned:
                planned_rows = list(
                    session.execute(
                        select(
                            PlannedWorkout.planned_day,
                            PlannedWorkout.estimated_tss,
                        ).where(PlannedWorkout.athlete_id == athlete_id)
                    ).all()
                )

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

        # When include_planned is on, trainhard PlannedWorkouts that fall on
        # forecast days replace the implicit zero — past PlannedWorkouts are
        # ignored since actual TSS already covers those days.
        planned_count = 0
        for day, tss in planned_rows:
            if day is None or tss is None:
                continue
            if forecast_start is not None and day >= forecast_start:
                daily_tss[day] = daily_tss.get(day, 0.0) + float(tss)
                planned_count += 1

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
    def workout_power_curve(
        workout_id: int,
        current_user: Annotated[User, Depends(get_current_active_user)],
    ) -> RidePowerCurveOut:
        with session_scope() as session:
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
    def workout_track(
        workout_id: int,
        current_user: Annotated[User, Depends(get_current_active_user)],
        max_points: int = 2000,
    ) -> TrackOut:
        from pathlib import Path

        from trainhard.fit import parse_track

        with session_scope() as session:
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
