"""Seed a local demo dataset with rides, planning, routes and recovery days.

The rows are deterministic for a given run date: every RNG seed comes from the
slot name and the row index, never from the clock. Ids come from reserved demo
ranges, so a re-run skips what the database already holds and only ``--reset``
refreshes the dates. Ride IF/TSS is computed at creation from the FTP effective
on that day; adding later threshold history does not rewrite existing rides.
"""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as time_of_day

import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from trainhard.analytics import build_1hz_power_series, normalized_power
from trainhard.io import parse_activity_from_bytes

from trainhard_hub.devtools.synthetic import ProfileName, RideProfile, generate_gpx
from trainhard_hub.domain.athletes.service import (
    ThresholdMetric,
    ThresholdUpdate,
    recompute_threshold_cache,
    upsert_threshold_events,
)
from trainhard_hub.domain.identity.service import (
    create_user_with_roles,
    create_workspace,
    get_user_by_email,
)
from trainhard_hub.domain.ingest.polar_sync import apply_activity, apply_recharge, apply_sleep
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.domain.planning.planned_workout import (
    create_planned_workout,
    link_planned_workout,
)
from trainhard_hub.domain.planning.route import PlannedRoute
from trainhard_hub.domain.planning.saved_route import create_saved_route
from trainhard_hub.domain.workouts.templates import expand_block_layout, parse_block_layout
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    AthleteRecoveryDay,
    AthleteThresholdEvent,
    CoachAthlete,
    CoachTeam,
    CoachTeamMember,
    PlannedWorkout,
    SavedRoute,
    User,
    Workout,
    WorkoutFile,
    WorkoutSessionTemplate,
)
from trainhard_hub.infrastructure.database.session import session_scope

log = logging.getLogger(__name__)

__all__ = [
    "DEMO_NAMESPACE",
    "DEMO_WORKOUT_ID_MIN",
    "DEV_USER_EMAIL",
    "DEV_USER_ID",
    "SeedSummary",
    "seed_demo_dataset",
]

# Fixed Keycloak identity from docker/keycloak/trainhard-realm.json.
DEV_USER_ID = uuid.UUID("dec0de00-1111-4222-8333-444455556666")
DEV_USER_EMAIL = "dev@trainhard.local"

# Namespace for the fixed demo-athlete ids; one constant so `--reset` can name them.
DEMO_NAMESPACE = uuid.UUID("3487b9ae-3e0a-4d5c-9f43-8da1f5c4b7e2")

# Reserved workout-id range. Real TrainingPeaks ids never reach it.
DEMO_WORKOUT_ID_MIN = 9_000_000_000
_DEMO_WORKOUT_ID_SPAN = 1_000_000
_DEMO_WORKOUT_ID_LIMIT = 10_000_000_000
_DEMO_ENTITY_ID_SPAN = 100_000_000
_DEMO_PLAN_ID_MIN = 9_100_000_000
_DEMO_ROUTE_ID_MIN = 9_200_000_000
_DEMO_RECOVERY_ID_MIN = 9_300_000_000
_DEMO_THRESHOLD_ID_MIN = 9_400_000_000

WINDOW_DAYS = 365
RECOVERY_DAYS = 90
_THRESHOLD_OFFSETS = (0, 91, 182, 273)
_WEIGHT_OFFSETS = (0, 182, 273)
_FUTURE_PLAN_OFFSETS = (1, 4, 7, 10, 14, 17, 21, 24, 28)
_METRICS: tuple[ThresholdMetric, ...] = ("ftp", "map", "hr_max")
_WEIGHT_EVENT_ID_OFFSET = len(_METRICS) * len(_THRESHOLD_OFFSETS)
LEAD_IN_S = 300
_COMMIT_EVERY = 50
# Valid for the FTP, MAP and HR sources the athlete endpoints accept (`schemas.py`).
_DEMO_SOURCE = "manual"
_SPORT = "Bike"
_NO_POWER_EVERY = 17
_NO_HR_EVERY = 23

_DEMO_TEAMS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("road-squad", "Road Squad", "#0ea5e9", ("anna", "bruno")),
    ("gravel-ultra", "Gravel & Ultra", "#10b981", ("chloe",)),
)


@dataclass(frozen=True)
class SeedSummary:
    """Rows the demo dataset holds after a seed run."""

    users: int
    athletes: int
    workouts: int
    files: int
    elapsed_s: float


@dataclass(frozen=True)
class _AthleteProfile:
    """One demo personality: thresholds, volume, and preferred ride types."""

    slot: str
    demo: bool
    first_name: str | None
    last_name: str | None
    ftp_watts: float
    map_watts: float
    hr_max_bpm: float
    weight_kg: float
    ride_count: int
    avg_ride_min: int
    mix: tuple[tuple[ProfileName, float], ...]
    interval_templates: tuple[str, ...]


_PROFILES: tuple[_AthleteProfile, ...] = (
    _AthleteProfile(
        slot="dev",
        demo=False,
        first_name=None,
        last_name=None,
        ftp_watts=250.0,
        map_watts=310.0,
        hr_max_bpm=186.0,
        weight_kg=72.0,
        ride_count=100,
        avg_ride_min=105,
        mix=(("endurance", 0.5), ("intervals", 0.25), ("recovery", 0.15), ("sprints", 0.1)),
        interval_templates=("grappe-session-07", "grappe-session-06", "grappe-session-12"),
    ),
    _AthleteProfile(
        slot="anna",
        demo=True,
        first_name="Anna",
        last_name="Weber",
        ftp_watts=265.0,
        map_watts=330.0,
        hr_max_bpm=190.0,
        weight_kg=65.0,
        ride_count=80,
        avg_ride_min=95,
        mix=(("endurance", 0.45), ("recovery", 0.25), ("intervals", 0.2), ("sprints", 0.1)),
        interval_templates=("grappe-session-07", "grappe-session-08", "grappe-session-11"),
    ),
    _AthleteProfile(
        slot="bruno",
        demo=True,
        first_name="Bruno",
        last_name="Costa",
        ftp_watts=305.0,
        map_watts=380.0,
        hr_max_bpm=180.0,
        weight_kg=82.0,
        ride_count=70,
        avg_ride_min=120,
        mix=(("endurance", 0.55), ("intervals", 0.3), ("recovery", 0.1), ("sprints", 0.05)),
        interval_templates=("grappe-session-09", "grappe-session-10", "grappe-session-07"),
    ),
    _AthleteProfile(
        slot="chloe",
        demo=True,
        first_name="Chloe",
        last_name="Dubois",
        ftp_watts=215.0,
        map_watts=265.0,
        hr_max_bpm=194.0,
        weight_kg=58.0,
        ride_count=50,
        avg_ride_min=85,
        mix=(("endurance", 0.4), ("recovery", 0.3), ("intervals", 0.2), ("sprints", 0.1)),
        interval_templates=("grappe-session-08", "grappe-session-13", "grappe-session-06"),
    ),
    _AthleteProfile(
        slot="diego",
        demo=True,
        first_name="Diego",
        last_name="Rossi",
        ftp_watts=240.0,
        map_watts=295.0,
        hr_max_bpm=184.0,
        weight_kg=76.0,
        ride_count=0,
        avg_ride_min=90,
        mix=(("endurance", 0.5), ("recovery", 0.25), ("intervals", 0.15), ("sprints", 0.1)),
        interval_templates=("grappe-session-07",),
    ),
)

_TITLES: dict[str, str] = {
    "endurance": "Endurance ride",
    "recovery": "Recovery ride",
    "sprints": "Sprint session",
}


@dataclass(frozen=True)
class _PlannedRide:
    profile: RideProfile
    start: datetime
    title: str
    template_id: str | None


def _seed(*parts: object) -> int:
    """Stable 64-bit seed derived from the parts; no wall clock anywhere."""
    digest = hashlib.sha256("|".join(str(part) for part in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big")


def demo_athlete_id(slot: str) -> uuid.UUID:
    """Fixed workspace id of one demo athlete, so `--reset` can name it."""
    return uuid.uuid5(DEMO_NAMESPACE, slot)


def demo_team_id(slug: str) -> uuid.UUID:
    return uuid.uuid5(DEMO_NAMESPACE, f"team:{slug}")


def _demo_profiles() -> tuple[_AthleteProfile, ...]:
    return tuple(profile for profile in _PROFILES if profile.demo)


def _demo_athlete_ids() -> list[uuid.UUID]:
    return [demo_athlete_id(profile.slot) for profile in _demo_profiles()]


def _window_start(run_date: date) -> date:
    return run_date - timedelta(days=WINDOW_DAYS - 1)


def _demo_row_id(minimum: int, slot_index: int, index: int) -> int:
    return minimum + slot_index * _DEMO_WORKOUT_ID_SPAN + index


def _threshold_history(session: Session, athlete_id: uuid.UUID) -> list[AthleteThresholdEvent]:
    return list(
        session.scalars(
            select(AthleteThresholdEvent).where(AthleteThresholdEvent.athlete_id == athlete_id)
        ).all()
    )


def _non_null_threshold_event(
    events: list[AthleteThresholdEvent], metric: ThresholdMetric, on: date
) -> AthleteThresholdEvent | None:
    eligible = [event for event in events if event.metric == metric and event.value is not None]
    preceding = [event for event in eligible if event.effective_on <= on]
    if preceding:
        return max(preceding, key=lambda event: (event.effective_on, event.id))
    return min(eligible, key=lambda event: (event.effective_on, event.id)) if eligible else None


def seed_demo_dataset(run_date: date, *, reset: bool = False) -> SeedSummary:
    """Create the demo workspaces, rides, plans, routes and recovery days.

    Parameters
    ----------
    run_date : datetime.date
        Last day of the seeded year. Tests pin it; the CLI passes today.
    reset : bool
        Delete the demo rows first, then seed again. S3 objects left behind are
        orphans that `trainhard files gc` collects.

    Raises
    ------
    RuntimeError
        The dev email or the fixed dev id already belongs to another account, so
        the demo dataset cannot be created without merging accounts.
    """
    started = time.perf_counter()
    with session_scope() as session:
        _check_dev_identity(session)
        user = _ensure_dev_user(session)
        dev_workspace_id = session.scalar(
            select(Athlete.id).where(Athlete.owner_user_id == user.id)
        )
        assert dev_workspace_id is not None
        _preflight_seed(session, run_date, dev_workspace_id, reset=reset)
    if reset:
        _reset_demo_rows()
    for index, profile in enumerate(_PROFILES):
        _seed_athlete(index, profile, run_date, dev_workspace_id)
    _ensure_demo_teams()
    with session_scope() as session:
        return _summary(session, elapsed_s=time.perf_counter() - started)


def _check_dev_identity(session: Session) -> None:
    """Refuse to touch the database when the demo identity would overwrite someone else."""
    by_email = get_user_by_email(session, DEV_USER_EMAIL)
    by_id = session.get(User, DEV_USER_ID)
    if by_email is not None and by_email.id != DEV_USER_ID:
        raise RuntimeError(
            f"{DEV_USER_EMAIL} already belongs to user {by_email.id}; refusing to merge it"
        )
    if by_id is not None and by_id.email != DEV_USER_EMAIL:
        raise RuntimeError(
            f"user id {DEV_USER_ID} already belongs to {by_id.email}; refusing to overwrite it"
        )


def _preflight_seed(
    session: Session,
    run_date: date,
    dev_workspace_id: uuid.UUID,
    *,
    reset: bool,
) -> None:
    """Check catalog and threshold inputs before reset deletes any rows."""
    window_start = _window_start(run_date)
    for profile in _PROFILES:
        if not _ride_days(profile, run_date):
            continue
        for template_id in set(profile.interval_templates):
            template = session.get(WorkoutSessionTemplate, template_id)
            if template is None or template.archived_at is not None:
                raise RuntimeError(f"catalog template {template_id!r} not found; run `db init`")
        if reset and profile.demo:
            # The whole workspace is recreated, including its threshold history.
            continue
        workspace_id = demo_athlete_id(profile.slot) if profile.demo else dev_workspace_id
        if session.get(Athlete, workspace_id) is None:
            continue
        events = _threshold_history(session, workspace_id)
        if reset:
            events = [
                event
                for event in events
                if not (
                    _DEMO_THRESHOLD_ID_MIN
                    <= event.id
                    < _DEMO_THRESHOLD_ID_MIN + _DEMO_ENTITY_ID_SPAN
                )
            ]
        occupied = {(event.metric, event.effective_on) for event in events}
        for metric in (*_METRICS, "weight_kg"):
            offsets = _WEIGHT_OFFSETS if metric == "weight_kg" else _THRESHOLD_OFFSETS
            if _non_null_threshold_event(events, metric, window_start) is not None:
                continue
            if all(
                (metric, window_start + timedelta(days=offset)) in occupied for offset in offsets
            ):
                raise RuntimeError(
                    f"no {metric} threshold for workspace {workspace_id}; "
                    "all demo dates are occupied by user events"
                )


def _reset_demo_rows() -> None:
    """Delete demo athletes and only the reserved demo rows in the dev workspace."""
    with session_scope() as session:
        session.execute(
            delete(CoachTeam).where(
                CoachTeam.id.in_([demo_team_id(team[0]) for team in _DEMO_TEAMS])
            )
        )
        session.execute(delete(Athlete).where(Athlete.id.in_(_demo_athlete_ids())))
        workspace_id = session.scalar(
            select(Athlete.id).where(Athlete.owner_user_id == DEV_USER_ID)
        )
        if workspace_id is None:
            return
        for model, minimum in (
            (PlannedWorkout, _DEMO_PLAN_ID_MIN),
            (SavedRoute, _DEMO_ROUTE_ID_MIN),
            (AthleteRecoveryDay, _DEMO_RECOVERY_ID_MIN),
        ):
            session.execute(
                delete(model).where(
                    model.athlete_id == workspace_id,
                    model.id >= minimum,
                    model.id < minimum + _DEMO_ENTITY_ID_SPAN,
                )
            )
        session.execute(
            delete(AthleteThresholdEvent).where(
                AthleteThresholdEvent.athlete_id == workspace_id,
                AthleteThresholdEvent.id >= _DEMO_THRESHOLD_ID_MIN,
                AthleteThresholdEvent.id < _DEMO_THRESHOLD_ID_MIN + _DEMO_ENTITY_ID_SPAN,
            )
        )
        session.execute(
            delete(Workout).where(
                Workout.athlete_id == workspace_id,
                Workout.workout_id >= DEMO_WORKOUT_ID_MIN,
                Workout.workout_id < _DEMO_WORKOUT_ID_LIMIT,
            )
        )
        athlete = session.get(Athlete, workspace_id)
        if athlete is not None:
            recompute_threshold_cache(session, athlete, {*_METRICS, "weight_kg"})
            athlete.thresholds_updated_at = datetime.now(UTC)
            session.add(athlete)


def _ensure_dev_user(session: Session) -> User:
    """Create the dev login or reuse it, always as coach and athlete."""
    user = get_user_by_email(session, DEV_USER_EMAIL)
    if user is None:
        user = create_user_with_roles(
            session, email=DEV_USER_EMAIL, role="both", user_id=DEV_USER_ID
        )
    if not (user.is_coach and user.is_athlete):
        user.is_coach = True
        user.is_athlete = True
        session.flush()
    if session.scalar(select(Athlete.id).where(Athlete.owner_user_id == user.id)) is None:
        create_workspace(session, owner_user_id=user.id)
    return user


def _seed_athlete(
    slot_index: int, profile: _AthleteProfile, run_date: date, dev_workspace_id: uuid.UUID
) -> None:
    """Seed one workspace, committing every `_COMMIT_EVERY` new rides."""
    days = _ride_days(profile, run_date)
    with session_scope() as session:
        workspace_id = _workspace_id(session, profile, dev_workspace_id)
        if not days:
            # The empty demo athlete exists for empty-state screens only.
            return
        athlete = session.get(Athlete, workspace_id)
        assert athlete is not None
        window_start = _window_start(run_date)
        _ensure_weights(session, athlete, profile, slot_index, window_start)
        _ensure_thresholds(session, athlete, profile, slot_index, window_start)
        base = DEMO_WORKOUT_ID_MIN + slot_index * _DEMO_WORKOUT_ID_SPAN
        # Only a workout that still holds a file counts as seeded: a workout left
        # behind without one is rebuilt, so a re-run completes it.
        seeded = set(
            session.scalars(
                select(Workout.workout_id)
                .join(WorkoutFile, WorkoutFile.workout_id == Workout.workout_id)
                .where(
                    Workout.athlete_id == athlete.id,
                    Workout.workout_id >= base,
                    Workout.workout_id < base + _DEMO_WORKOUT_ID_SPAN,
                )
            )
        )
        created = 0
        for index, day in enumerate(days):
            workout_id = base + index
            if workout_id in seeded:
                continue
            _create_ride(session, athlete, profile, workout_id, day, index)
            created += 1
            if created % _COMMIT_EVERY == 0:
                session.commit()
        routes = _ensure_saved_routes(session, athlete, profile, slot_index)
        _ensure_recovery_days(session, athlete, profile, slot_index, run_date)
        _ensure_planned_workouts(session, athlete, profile, slot_index, run_date, routes)


def _workspace_id(
    session: Session, profile: _AthleteProfile, dev_workspace_id: uuid.UUID
) -> uuid.UUID:
    """Resolve the profile's workspace, creating a demo athlete and coach link on demand."""
    if not profile.demo:
        return dev_workspace_id
    athlete_id = demo_athlete_id(profile.slot)
    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        athlete = Athlete(
            id=athlete_id,
            first_name=profile.first_name,
            last_name=profile.last_name,
            email=f"{profile.slot}@trainhard.local",
        )
        session.add(athlete)
        session.flush()
    if session.get(CoachAthlete, (DEV_USER_ID, athlete_id)) is None:
        session.add(
            CoachAthlete(
                coach_user_id=DEV_USER_ID,
                athlete_id=athlete_id,
                can_manage_integrations=True,
            )
        )
        session.flush()
    return athlete_id


def _ensure_demo_teams() -> None:
    """Create missing demo teams without restoring user-changed assignments."""
    with session_scope() as session:
        for slug, name, color, slots in _DEMO_TEAMS:
            team_id = demo_team_id(slug)
            if session.get(CoachTeam, team_id) is not None:
                continue
            name_taken = session.scalar(
                select(CoachTeam.id).where(
                    CoachTeam.coach_user_id == DEV_USER_ID,
                    func.lower(CoachTeam.name) == name.lower(),
                )
            )
            if name_taken is not None:
                continue
            session.add(CoachTeam(id=team_id, coach_user_id=DEV_USER_ID, name=name, color=color))
            session.flush()
            for slot in slots:
                athlete_id = demo_athlete_id(slot)
                if session.get(CoachTeamMember, (DEV_USER_ID, athlete_id)) is None:
                    session.add(
                        CoachTeamMember(
                            coach_user_id=DEV_USER_ID,
                            athlete_id=athlete_id,
                            team_id=team_id,
                        )
                    )
            session.flush()


def _ensure_thresholds(
    session: Session,
    athlete: Athlete,
    profile: _AthleteProfile,
    slot_index: int,
    effective_on: date,
) -> None:
    """Add four dated events per missing metric, preserving any user history."""
    wanted: dict[ThresholdMetric, float] = {
        "ftp": profile.ftp_watts,
        "map": profile.map_watts,
        "hr_max": profile.hr_max_bpm,
    }
    events = _threshold_history(session, athlete.id)
    missing = {
        metric: value
        for metric, value in wanted.items()
        if _non_null_threshold_event(events, metric, effective_on) is None
    }
    if not missing:
        # The per-metric rule also makes a later run date add nothing.
        return
    occupied = {(event.metric, event.effective_on) for event in events}
    for history_index, offset in enumerate(_THRESHOLD_OFFSETS):
        day = effective_on + timedelta(days=offset)
        updates: dict[ThresholdMetric, ThresholdUpdate] = {}
        event_ids: dict[ThresholdMetric, int] = {}
        for metric, value in missing.items():
            if (metric, day) in occupied:
                continue
            metric_index = _METRICS.index(metric)
            factor = (
                (1.0, 0.99, 1.02, 1.01)[history_index]
                if metric == "hr_max"
                else (1.0, 1.04, 0.98, 1.02)[history_index]
            )
            updates[metric] = {
                "value": round(value * factor, 1),
                "source": _DEMO_SOURCE,
            }
            event_ids[metric] = _demo_row_id(
                _DEMO_THRESHOLD_ID_MIN,
                slot_index,
                history_index * len(_METRICS) + metric_index,
            )
        if updates:
            upsert_threshold_events(
                session,
                athlete,
                day,
                updates,
                event_ids=event_ids,
            )


def _ensure_weights(
    session: Session,
    athlete: Athlete,
    profile: _AthleteProfile,
    slot_index: int,
    effective_on: date,
) -> None:
    """Add three dated weight events without changing the older event ids."""
    events = _threshold_history(session, athlete.id)
    if _non_null_threshold_event(events, "weight_kg", effective_on) is not None:
        return
    occupied = {(event.metric, event.effective_on) for event in events}
    for history_index, offset in enumerate(_WEIGHT_OFFSETS):
        day = effective_on + timedelta(days=offset)
        if ("weight_kg", day) in occupied:
            continue
        upsert_threshold_events(
            session,
            athlete,
            day,
            {
                "weight_kg": {
                    "value": round(profile.weight_kg * (1.0, 1.01, 0.99)[history_index], 1),
                    "source": _DEMO_SOURCE,
                }
            },
            event_ids={
                "weight_kg": _demo_row_id(
                    _DEMO_THRESHOLD_ID_MIN,
                    slot_index,
                    _WEIGHT_EVENT_ID_OFFSET + history_index,
                )
            },
        )


def _demo_route(slot_index: int, route_index: int) -> PlannedRoute:
    lat = 45.0 + slot_index * 0.25 + route_index * 0.05
    lng = 6.0 + slot_index * 0.20 + route_index * 0.04
    points = [
        {
            "lat": lat + index * 0.01,
            "lng": lng + index * 0.015,
            "distance_m": index * 750.0,
            "elevation_m": 400.0 + index * 25.0,
        }
        for index in range(4)
    ]
    return PlannedRoute.model_validate(
        {
            "version": 1,
            "waypoints": [{"lat": point["lat"], "lng": point["lng"]} for point in points],
            "points": points,
            "distance_m": 2250.0,
            "ascent_m": 75.0,
            "descent_m": 0.0,
        }
    )


def _ensure_saved_routes(
    session: Session,
    athlete: Athlete,
    profile: _AthleteProfile,
    slot_index: int,
) -> list[PlannedRoute]:
    routes = [_demo_route(slot_index, index) for index in range(3)]
    for index, route in enumerate(routes):
        route_id = _demo_row_id(_DEMO_ROUTE_ID_MIN, slot_index, index)
        if session.get(SavedRoute, route_id) is not None:
            continue
        row = create_saved_route(
            session,
            athlete.id,
            route,
            f"{profile.slot.title()} demo route {index + 1}",
        )
        row.id = route_id
        session.flush()
    return routes


def _ensure_recovery_days(
    session: Session,
    athlete: Athlete,
    profile: _AthleteProfile,
    slot_index: int,
    run_date: date,
) -> None:
    for index in range(RECOVERY_DAYS):
        row_id = _demo_row_id(_DEMO_RECOVERY_ID_MIN, slot_index, index)
        if session.get(AthleteRecoveryDay, row_id) is not None:
            continue
        day = run_date - timedelta(days=RECOVERY_DAYS - 1 - index)
        existing = session.scalar(
            select(AthleteRecoveryDay).where(
                AthleteRecoveryDay.athlete_id == athlete.id,
                AthleteRecoveryDay.date == day,
            )
        )
        if existing is not None:
            continue
        rng = np.random.default_rng(_seed(profile.slot, "recovery", index))
        start = datetime.combine(day, time_of_day(22, 0), tzinfo=UTC) + timedelta(
            minutes=int(rng.integers(0, 60))
        )
        end = start + timedelta(hours=int(rng.integers(6, 9)), minutes=int(rng.integers(0, 60)))
        night = {
            "date": day.isoformat(),
            "sleep_start_time": start.isoformat(),
            "sleep_end_time": end.isoformat(),
            "sleep_score": round(float(rng.uniform(55, 95)), 1),
            "light_sleep": int(rng.integers(10_000, 16_000)),
            "deep_sleep": int(rng.integers(3_000, 7_000)),
            "rem_sleep": int(rng.integers(4_000, 8_000)),
            "hypnogram": {"sample_interval_s": 300, "values": [1, 2, 3, 2, 1]},
            "heart_rate_samples": {"23:15": 54.0, "23:20": 52.0, "23:25": 51.0},
        }
        recharge = {
            "date": day.isoformat(),
            "nightly_recharge_status": int(rng.integers(1, 6)),
            "ans_charge": round(float(rng.uniform(-2.0, 4.0)), 2),
            "heart_rate_variability_avg": round(float(rng.uniform(35, 75)), 1),
            "beat_to_beat_avg": round(float(rng.uniform(750, 950)), 1),
            "heart_rate_avg": round(float(rng.uniform(45, 65)), 1),
            "breathing_rate_avg": round(float(rng.uniform(12, 18)), 1),
            "hrv_samples": {"23:40": 45.0, "23:45": 48.0, "23:50": 50.0},
            "breathing_samples": {"23:40": 13.4, "23:45": 13.2, "23:50": 13.1},
        }
        activity = {
            "date": day.isoformat(),
            "steps": int(rng.integers(2_000, 16_000)),
            "calories": int(rng.integers(1_200, 3_500)),
            "active_duration": f"PT{int(rng.integers(0, 4))}H{int(rng.integers(0, 60))}M",
            "daily_activity": round(float(rng.uniform(4, 10)), 1),
        }
        row = AthleteRecoveryDay(
            id=row_id,
            athlete_id=athlete.id,
            date=day,
            source="polar",
            raw={},
        )
        session.add(row)
        apply_sleep(row, night)
        apply_recharge(row, recharge)
        apply_activity(row, activity)


def _ensure_planned_workouts(
    session: Session,
    athlete: Athlete,
    profile: _AthleteProfile,
    slot_index: int,
    run_date: date,
    routes: list[PlannedRoute],
) -> None:
    base = DEMO_WORKOUT_ID_MIN + slot_index * _DEMO_WORKOUT_ID_SPAN
    interval_rides = session.execute(
        select(Workout.workout_id, Workout.workout_day, Workout.template_id)
        .where(
            Workout.athlete_id == athlete.id,
            Workout.workout_id >= base,
            Workout.workout_id < base + _DEMO_WORKOUT_ID_SPAN,
            Workout.workout_day.is_not(None),
            Workout.template_id.is_not(None),
        )
        .order_by(Workout.workout_id)
        .limit(2)
    ).all()
    for index, (workout_id, day, template_id) in enumerate(interval_rides):
        planned_id = _demo_row_id(_DEMO_PLAN_ID_MIN, slot_index, index)
        if session.get(PlannedWorkout, planned_id) is not None:
            continue
        taken = session.scalar(
            select(PlannedWorkout.id).where(PlannedWorkout.completed_workout_id == workout_id)
        )
        if taken is not None:
            continue
        assert day is not None and template_id is not None
        row = create_planned_workout(
            session,
            athlete,
            day,
            template_id=template_id,
            planned_id=planned_id,
            ftp_watts=_threshold_value(session, athlete.id, "ftp", day),
            map_watts=_threshold_value(session, athlete.id, "map", day),
        )
        link_planned_workout(session, athlete.id, row.id, workout_id)

    ride_days = set(_ride_days(profile, run_date))
    candidate = run_date - timedelta(days=27)
    unmatched = 0
    while unmatched < 2 and candidate <= run_date:
        if candidate not in ride_days:
            planned_id = _demo_row_id(_DEMO_PLAN_ID_MIN, slot_index, 100 + unmatched)
            if session.get(PlannedWorkout, planned_id) is None:
                create_planned_workout(
                    session,
                    athlete,
                    candidate,
                    template_id=profile.interval_templates[0],
                    planned_id=planned_id,
                    ftp_watts=_threshold_value(session, athlete.id, "ftp", candidate),
                    map_watts=_threshold_value(session, athlete.id, "map", candidate),
                )
            unmatched += 1
        candidate += timedelta(days=1)

    for index, offset in enumerate(_FUTURE_PLAN_OFFSETS):
        planned_id = _demo_row_id(_DEMO_PLAN_ID_MIN, slot_index, 200 + index)
        if session.get(PlannedWorkout, planned_id) is not None:
            continue
        day = run_date + timedelta(days=offset)
        create_planned_workout(
            session,
            athlete,
            day,
            template_id=profile.interval_templates[index % len(profile.interval_templates)],
            planned_route=routes[0] if index == 0 else None,
            planned_id=planned_id,
            ftp_watts=_threshold_value(session, athlete.id, "ftp", day),
            map_watts=_threshold_value(session, athlete.id, "map", day),
        )


def _ride_days(profile: _AthleteProfile, run_date: date) -> list[date]:
    """The profile's ride days inside the year ending on `run_date`, in order."""
    start = _window_start(run_date)
    rng = np.random.default_rng(_seed(profile.slot, "days"))
    chosen = rng.choice(WINDOW_DAYS, size=profile.ride_count, replace=False)
    return [start + timedelta(days=int(offset)) for offset in sorted(chosen)]


def _pick_profile(
    rng: np.random.Generator, mix: tuple[tuple[ProfileName, float], ...]
) -> ProfileName:
    names = [name for name, _ in mix]
    weights = np.array([weight for _, weight in mix], dtype=np.float64)
    return names[int(rng.choice(len(names), p=weights / weights.sum()))]


def _threshold_value(
    session: Session, athlete_id: uuid.UUID, metric: ThresholdMetric, on: date
) -> float:
    """The date-effective threshold the athlete's events hold, in watts or bpm."""
    event = _non_null_threshold_event(_threshold_history(session, athlete_id), metric, on)
    if event is None or event.value is None:
        raise RuntimeError(f"no {metric} threshold for workspace {athlete_id}")
    return event.value


def _planned_ride(
    session: Session,
    profile: _AthleteProfile,
    index: int,
    day: date,
    ftp_watts: float,
    map_watts: float,
) -> _PlannedRide:
    """The generator input, title and catalog link for demo ride `index`."""
    rng = np.random.default_rng(_seed(profile.slot, index, "ride"))
    name = _pick_profile(rng, profile.mix)
    start = datetime.combine(day, time_of_day(0, 0), tzinfo=UTC) + timedelta(
        hours=7 + int(rng.integers(0, 6)), minutes=int(rng.integers(0, 60))
    )
    if name == "intervals":
        choices = profile.interval_templates
        template_id = choices[int(rng.integers(0, len(choices)))]
        template = session.get(WorkoutSessionTemplate, template_id)
        if template is None:
            raise RuntimeError(f"catalog template {template_id!r} not found; run `db init`")
        layout = parse_block_layout(template.block_layout)
        steps = expand_block_layout(layout, ftp_watts=ftp_watts, map_watts=map_watts)
        return _PlannedRide(
            profile=RideProfile(
                name="intervals",
                duration_s=LEAD_IN_S + sum(step.duration_s for step in steps),
                ftp_watts=ftp_watts,
                map_watts=map_watts,
                block_layout=layout,
                lead_in_s=LEAD_IN_S,
                hr_max_bpm=profile.hr_max_bpm,
            ),
            start=start,
            title=template.name,
            template_id=template_id,
        )
    minutes = max(30, round(profile.avg_ride_min * float(rng.uniform(0.75, 1.25))))
    # The offsets keep index 0 of every athlete a ride with both sensors.
    return _PlannedRide(
        profile=RideProfile(
            name=name,
            duration_s=minutes * 60,
            ftp_watts=ftp_watts,
            map_watts=map_watts,
            include_power=(index + 1) % _NO_POWER_EVERY != 0,
            include_heart_rate=(index + 1) % _NO_HR_EVERY != 0,
            hr_max_bpm=profile.hr_max_bpm,
        ),
        start=start,
        title=_TITLES[name],
        template_id=None,
    )


def _create_ride(
    session: Session,
    athlete: Athlete,
    profile: _AthleteProfile,
    workout_id: int,
    day: date,
    index: int,
) -> None:
    """Generate one ride, store its file, and fill the workout's NP/IF/TSS."""
    existing = session.get(Workout, workout_id)
    if existing is not None:
        # Its file is gone, so its ride and curves would outlive the bytes.
        session.delete(existing)
        session.flush()
    ftp_watts = _threshold_value(session, athlete.id, "ftp", day)
    map_watts = _threshold_value(session, athlete.id, "map", day)
    planned = _planned_ride(session, profile, index, day, ftp_watts, map_watts)
    content = generate_gpx(planned.profile, start=planned.start, seed=_seed(profile.slot, index))
    workout = Workout(
        workout_id=workout_id,
        athlete_id=athlete.id,
        workout_day=day,
        title=planned.title,
        sport=_SPORT,
        completed=True,
        template_id=planned.template_id,
    )
    session.add(workout)
    session.flush()
    ride = store_activity_file(
        session,
        workout,
        file_id=f"demo-{workout_id}",
        file_name=f"demo-{workout_id}.gpx.gz",
        content=content,
        content_type="application/gpx+xml",
    )
    # GPX carries no NP/IF/TSS, so the PMC and TSS views need them computed here.
    if ride is None or not planned.profile.include_power or not ride.total_elapsed_time_s:
        return
    parsed = parse_activity_from_bytes(content)
    value = normalized_power(build_1hz_power_series(parsed.records, parsed.start_time))
    if value is None:
        return
    workout.normalized_power = value
    workout.if_actual = value / ftp_watts
    workout.tss_actual = (ride.total_elapsed_time_s / 3600.0) * workout.if_actual**2 * 100.0


def _summary(session: Session, *, elapsed_s: float) -> SeedSummary:
    """Count the demo rows the seed owns: the demo athletes and the dev workspace."""
    demo_athletes = list(
        session.scalars(select(Athlete.id).where(Athlete.id.in_(_demo_athlete_ids())))
    )
    dev_workspace = session.scalar(select(Athlete.id).where(Athlete.owner_user_id == DEV_USER_ID))
    owners = [*demo_athletes, *([dev_workspace] if dev_workspace is not None else [])]
    # Owned workspaces and the reserved range together: a foreign workout that
    # borrowed a demo id, or a non-demo id in the dev workspace, stays out.
    demo_rows = (
        Workout.athlete_id.in_(owners),
        Workout.workout_id >= DEMO_WORKOUT_ID_MIN,
        Workout.workout_id < _DEMO_WORKOUT_ID_LIMIT,
    )
    workouts = session.scalar(select(func.count()).select_from(Workout).where(*demo_rows)) or 0
    files = (
        session.scalar(
            select(func.count())
            .select_from(WorkoutFile)
            .join(Workout, Workout.workout_id == WorkoutFile.workout_id)
            .where(*demo_rows)
        )
        or 0
    )
    return SeedSummary(
        users=1 if session.get(User, DEV_USER_ID) is not None else 0,
        athletes=len(demo_athletes) + (1 if dev_workspace is not None else 0),
        workouts=int(workouts),
        files=int(files),
        elapsed_s=elapsed_s,
    )
