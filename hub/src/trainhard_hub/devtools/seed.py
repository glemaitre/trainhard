"""Seed a local demo dataset: the dev login, demo athletes, rides and workout files.

The rows are deterministic for a given run date: every RNG seed comes from the
slot name and the ride index, never from the clock. Workout ids come from the
reserved demo range, so a re-run skips what the database already holds and only
``--reset`` refreshes the dates.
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
    threshold_event_effective_on,
    upsert_threshold_events,
)
from trainhard_hub.domain.identity.service import (
    create_user_with_roles,
    create_workspace,
    get_user_by_email,
)
from trainhard_hub.domain.ingest.sync import store_activity_file
from trainhard_hub.domain.workouts.templates import expand_block_layout, parse_block_layout
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    CoachAthlete,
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

WINDOW_DAYS = 365
LEAD_IN_S = 300
_COMMIT_EVERY = 50
# Valid for the FTP, MAP and HR sources the athlete endpoints accept (`schemas.py`).
_DEMO_SOURCE = "manual"
_SPORT = "Bike"
_NO_POWER_EVERY = 17
_NO_HR_EVERY = 23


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


def _demo_profiles() -> tuple[_AthleteProfile, ...]:
    return tuple(profile for profile in _PROFILES if profile.demo)


def _demo_athlete_ids() -> list[uuid.UUID]:
    return [demo_athlete_id(profile.slot) for profile in _demo_profiles()]


def _window_start(run_date: date) -> date:
    return run_date - timedelta(days=WINDOW_DAYS - 1)


def seed_demo_dataset(run_date: date, *, reset: bool = False) -> SeedSummary:
    """Create the demo users, athletes, rides and files for one run date.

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
    if reset:
        _reset_demo_rows()
    with session_scope() as session:
        user = _ensure_dev_user(session)
        dev_workspace_id = session.scalar(
            select(Athlete.id).where(Athlete.owner_user_id == user.id)
        )
        assert dev_workspace_id is not None
    for index, profile in enumerate(_PROFILES):
        _seed_athlete(index, profile, run_date, dev_workspace_id)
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


def _reset_demo_rows() -> None:
    """Delete the demo athletes (cascades) and demo workouts of the dev workspace. Nothing else."""
    with session_scope() as session:
        session.execute(delete(Athlete).where(Athlete.id.in_(_demo_athlete_ids())))
        workspace_id = session.scalar(
            select(Athlete.id).where(Athlete.owner_user_id == DEV_USER_ID)
        )
        if workspace_id is not None:
            session.execute(
                delete(Workout).where(
                    Workout.athlete_id == workspace_id,
                    Workout.workout_id >= DEMO_WORKOUT_ID_MIN,
                    Workout.workout_id < _DEMO_WORKOUT_ID_LIMIT,
                )
            )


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
    """Seed one athlete's thresholds and rides, committing every `_COMMIT_EVERY` rides."""
    days = _ride_days(profile, run_date)
    with session_scope() as session:
        workspace_id = _workspace_id(session, profile, dev_workspace_id)
        if not days:
            # The empty demo athlete exists for empty-state screens only.
            return
        athlete = session.get(Athlete, workspace_id)
        assert athlete is not None
        _ensure_thresholds(session, athlete, profile, _window_start(run_date))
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
        session.add(CoachAthlete(coach_user_id=DEV_USER_ID, athlete_id=athlete_id))
        session.flush()
    return athlete_id


def _ensure_thresholds(
    session: Session, athlete: Athlete, profile: _AthleteProfile, effective_on: date
) -> None:
    """Record the demo FTP/MAP/HR-max events the athlete does not already hold.

    Decided per metric, so a threshold the user saved before seeding keeps its
    event and the remaining metrics are still seeded.
    """
    wanted: dict[ThresholdMetric, float] = {
        "ftp": profile.ftp_watts,
        "map": profile.map_watts,
        "hr_max": profile.hr_max_bpm,
    }
    missing: dict[ThresholdMetric, ThresholdUpdate] = {
        metric: {"value": value, "source": _DEMO_SOURCE}
        for metric, value in wanted.items()
        if threshold_event_effective_on(session, athlete.id, metric, effective_on) is None
    }
    if not missing:
        # One event set per athlete: a later run date adds nothing.
        return
    upsert_threshold_events(session, athlete, effective_on, missing)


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
    event = threshold_event_effective_on(session, athlete_id, metric, on)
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
