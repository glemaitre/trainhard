"""`trainhard db seed` fills a local database with a demo dataset. Needs Postgres."""

from __future__ import annotations

import os
import socket
import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from trainhard_hub.common.config import reset_settings_cache
from trainhard_hub.devtools import seed as seed_module
from trainhard_hub.devtools.seed import (
    DEMO_WORKOUT_ID_MIN,
    DEV_USER_EMAIL,
    DEV_USER_ID,
    WINDOW_DAYS,
    demo_athlete_id,
    seed_demo_dataset,
)
from trainhard_hub.domain.athletes.service import upsert_threshold_events
from trainhard_hub.domain.identity.api_keys import create_api_key
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    AthleteThresholdEvent,
    CoachAthlete,
    Ride,
    User,
    Workout,
    WorkoutFile,
)
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.interfaces.cli.app import app
from typer.testing import CliRunner

runner = CliRunner()

DEMO_WORKOUT_ID_LIMIT = 10_000_000_000
DEMO_SLOTS = ("anna", "bruno", "chloe", "diego")
EXPECTED_COUNTS = {"users": 1, "athletes": 5, "workouts": 300, "files": 300}
# A workout id outside the reserved demo range, in the dev workspace.
KEEP_WORKOUT_ID = 8_000_000_001
# An in-range id in a workspace the seed does not own.
OTHER_RANGE_WORKOUT_ID = 9_500_000_000
# A threshold value only the user could have set.
USER_FTP_WATTS = 342.0
ACTIVE_SLOTS = ("dev", "anna", "bruno", "chloe")
# Counts for the tests that rebuild the demo set: each active athlete keeps at
# least one interval ride, and the whole set stays cheap to build.
REDUCED_RIDE_COUNTS = {"dev": 3, "anna": 3, "bruno": 7, "chloe": 10, "diego": 0}
REDUCED_WORKOUTS = sum(REDUCED_RIDE_COUNTS.values())
REDUCED_COUNTS = {**EXPECTED_COUNTS, "workouts": REDUCED_WORKOUTS, "files": REDUCED_WORKOUTS}


@pytest.fixture(scope="module", autouse=True)
def local_env() -> Iterator[None]:
    """Seed as local development does: env=local and files in the test S3 bucket.

    The S3 backend keeps the demo files out of reach of the `files` tests, which
    wipe every db-backed `workout_files` row to start from a clean slate.
    """
    overrides = {"TRAINHARD__ENV": "local", "TRAINHARD__STORAGE__BACKEND": "s3"}
    previous = {key: os.environ.get(key) for key in overrides}
    os.environ.update(overrides)
    reset_settings_cache()
    yield
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    reset_settings_cache()


@pytest.fixture(scope="module")
def seeded(s3_bucket: str, engine: object) -> str:
    """Run the full seed once for the module and return its summary line."""
    _ = s3_bucket, engine
    result = runner.invoke(app, ["db", "seed"])
    assert result.exit_code == 0, result.output
    return result.output.strip()


def _summary(output: str) -> dict[str, int]:
    counts = {
        key: int(value)
        for key, value in (token.split("=") for token in output.split())
        if key in EXPECTED_COUNTS
    }
    assert set(counts) == set(EXPECTED_COUNTS), output
    return counts


def _dev_workspace_id() -> uuid.UUID:
    with session_scope() as session:
        workspace_id = session.scalar(
            select(Athlete.id).where(Athlete.owner_user_id == DEV_USER_ID)
        )
    assert workspace_id is not None
    return workspace_id


def _dev_headers() -> dict[str, str]:
    with session_scope() as session:
        user = session.get(User, DEV_USER_ID)
        assert user is not None
        _row, cleartext = create_api_key(session, user, name="seed-test")
    return {"Authorization": f"Bearer {cleartext}"}


def _demo_scope() -> tuple[list[uuid.UUID], tuple[object, ...]]:
    """Demo athletes and the SQL predicate that selects the rows the seed owns.

    The reserved id range alone is not enough: other tests borrow ids from it in
    workspaces the seed does not own.
    """
    with session_scope() as session:
        demo_athletes = list(
            session.scalars(
                select(Athlete.id).where(
                    Athlete.id.in_([demo_athlete_id(slot) for slot in DEMO_SLOTS])
                )
            )
        )
        workspace_id = session.scalar(
            select(Athlete.id).where(Athlete.owner_user_id == DEV_USER_ID)
        )
    owners = [*demo_athletes, *([workspace_id] if workspace_id is not None else [])]
    predicate = (
        Workout.athlete_id.in_(owners),
        Workout.workout_id >= DEMO_WORKOUT_ID_MIN,
        Workout.workout_id < DEMO_WORKOUT_ID_LIMIT,
    )
    return demo_athletes, predicate


def _demo_counts() -> dict[str, int]:
    """Rows the demo set owns, plus the dev login's identity."""
    demo_athletes, demo_rows = _demo_scope()
    with session_scope() as session:
        user = session.get(User, DEV_USER_ID)
        workouts = session.scalar(select(func.count()).select_from(Workout).where(*demo_rows))
        files = session.scalar(
            select(func.count())
            .select_from(WorkoutFile)
            .join(Workout, Workout.workout_id == WorkoutFile.workout_id)
            .where(*demo_rows)
        )
    return {
        "email": user.email if user else "",
        "athletes": len(demo_athletes),
        "workouts": int(workouts or 0),
        "files": int(files or 0),
    }


def _workout_days() -> list[tuple[int, date]]:
    _demo_athletes, demo_rows = _demo_scope()
    with session_scope() as session:
        rows = session.execute(
            select(Workout.workout_id, Workout.workout_day)
            .where(*demo_rows)
            .order_by(Workout.workout_id)
        ).all()
    return [(int(workout_id), day) for workout_id, day in rows]


@pytest.fixture()
def reduced_dataset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shrink the demo set so a rebuild and a later run date stay cheap to check."""
    reduced = tuple(
        replace(profile, ride_count=REDUCED_RIDE_COUNTS[profile.slot])
        for profile in seed_module._PROFILES
    )
    monkeypatch.setattr(seed_module, "_PROFILES", reduced)


def _reseed_reduced() -> str:
    """Rebuild the demo set with the reduced counts; return the CLI summary."""
    result = runner.invoke(app, ["db", "seed", "--reset"])
    assert result.exit_code == 0, result.output
    return result.output.strip()


def _interval_ride_count() -> int:
    _demo_athletes, demo_rows = _demo_scope()
    with session_scope() as session:
        return int(
            session.scalar(
                select(func.count())
                .select_from(Workout)
                .where(*demo_rows, Workout.template_id.is_not(None))
            )
            or 0
        )


def _threshold_event_count() -> int:
    demo_athletes, _demo_rows = _demo_scope()
    owners = [*demo_athletes, _dev_workspace_id()]
    with session_scope() as session:
        return int(
            session.scalar(
                select(func.count())
                .select_from(AthleteThresholdEvent)
                .where(AthleteThresholdEvent.athlete_id.in_(owners))
            )
            or 0
        )


def _forget_thresholds(athlete_id: uuid.UUID) -> None:
    """Drop an athlete's threshold events so the seed records them again.

    Keeps the test pinned to the seed's current events instead of to when the
    database was last seeded.
    """
    with session_scope() as session:
        session.execute(
            delete(AthleteThresholdEvent).where(AthleteThresholdEvent.athlete_id == athlete_id)
        )


def _stored_rows() -> tuple[list[tuple[int, int, str | None]], list[tuple[int, int]]]:
    """File and ride ids, so a rebuild shows up even when the workout ids match."""
    _demo_athletes, demo_rows = _demo_scope()
    with session_scope() as session:
        files = session.execute(
            select(WorkoutFile.id, WorkoutFile.workout_id, WorkoutFile.storage_key)
            .join(Workout, Workout.workout_id == WorkoutFile.workout_id)
            .where(*demo_rows)
            .order_by(WorkoutFile.id)
        ).all()
        rides = session.execute(
            select(Ride.id, Ride.workout_id)
            .join(Workout, Workout.workout_id == Ride.workout_id)
            .where(*demo_rows)
            .order_by(Ride.id)
        ).all()
    return (
        [(int(row[0]), int(row[1]), row[2]) for row in files],
        [(int(row[0]), int(row[1])) for row in rides],
    )


def _threshold_events(
    athlete_id: uuid.UUID,
) -> dict[str, list[tuple[str | None, float | None, date]]]:
    with session_scope() as session:
        rows = session.execute(
            select(
                AthleteThresholdEvent.metric,
                AthleteThresholdEvent.source,
                AthleteThresholdEvent.value,
                AthleteThresholdEvent.effective_on,
            )
            .where(AthleteThresholdEvent.athlete_id == athlete_id)
            .order_by(AthleteThresholdEvent.metric, AthleteThresholdEvent.effective_on)
        ).all()
    events: dict[str, list[tuple[str | None, float | None, date]]] = {}
    for metric, source, value, effective_on in rows:
        events.setdefault(metric, []).append((source, value, effective_on))
    return events


def _closed_port() -> str:
    """A port nothing listens on, so any connection attempt is refused."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return str(sock.getsockname()[1])


def test_seed_summary_counts_and_api(client: TestClient, seeded: str) -> None:
    assert _summary(seeded) == EXPECTED_COUNTS

    headers = _dev_headers()
    listed = client.get("/api/athletes", headers=headers)
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    # The dev user's own workspace plus every coached athlete, empty one included.
    assert len(rows) == 5
    assert sum(row["workout_count"] for row in rows) == EXPECTED_COUNTS["workouts"]

    # The profile cards PATCH the stored sources back on every save, so the
    # seeded ones must be values the athlete endpoints accept.
    anna_id = demo_athlete_id("anna")
    _forget_thresholds(anna_id)
    assert runner.invoke(app, ["db", "seed"]).exit_code == 0
    anna = client.get(f"/api/athletes/{anna_id}", headers=headers)
    assert anna.status_code == 200, anna.text
    seeded_sources = {key: anna.json()[key] for key in ("ftp_source", "map_source", "hr_source")}
    assert seeded_sources == {"ftp_source": "manual", "map_source": "manual", "hr_source": "manual"}
    saved = client.patch(
        f"/api/athletes/{anna_id}",
        headers=headers,
        json={
            "ftp_watts": anna.json()["ftp_watts"],
            "map_watts": anna.json()["map_watts"],
            "hr_max_bpm": anna.json()["hr_max_bpm"],
            **seeded_sources,
            "threshold_effective_on": date.today().isoformat(),
        },
    )
    assert saved.status_code == 200, saved.text

    workspace_id = _dev_workspace_id()
    power_curve = client.get(f"/api/athletes/{workspace_id}/power-curve?period=1y", headers=headers)
    assert power_curve.status_code == 200, power_curve.text
    assert power_curve.json()["points"]

    _demo_athletes, demo_rows = _demo_scope()
    with session_scope() as session:
        interval_id = session.scalar(
            select(Workout.workout_id)
            .where(*demo_rows, Workout.template_id.is_not(None))
            .order_by(Workout.workout_id)
            .limit(1)
        )
    assert interval_id is not None
    track = client.get(f"/api/workouts/{interval_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    body = track.json()
    assert body["points"]
    assert body["layout_matched"] is True
    assert any(lap["step_group"] is not None for lap in body["detected_laps"])

    pmc = client.get(f"/api/athletes/{workspace_id}/pmc?period=1y", headers=headers)
    assert pmc.status_code == 200, pmc.text
    assert any(point["ctl"] > 0 for point in pmc.json()["points"]), pmc.text


def test_powered_rides_carry_tss_and_sensorless_rides_do_not(seeded: str) -> None:
    assert _summary(seeded) == EXPECTED_COUNTS

    _demo_athletes, demo_rows = _demo_scope()
    with session_scope() as session:
        powered = session.execute(
            select(func.count())
            .select_from(Workout)
            .where(
                *demo_rows,
                Workout.normalized_power.is_not(None),
                Workout.tss_actual.is_not(None),
            )
        ).scalar()
        sensorless = session.execute(
            select(func.count())
            .select_from(Workout)
            .where(
                *demo_rows,
                Workout.normalized_power.is_(None),
                Workout.if_actual.is_(None),
                Workout.tss_actual.is_(None),
            )
        ).scalar()
    assert powered
    assert sensorless


def test_second_run_creates_nothing(engine: object, seeded: str) -> None:
    _ = engine
    before_days = _workout_days()
    before_files, before_rides = _stored_rows()

    again = runner.invoke(app, ["db", "seed"])

    assert again.exit_code == 0, again.output
    assert _summary(again.output.strip()) == EXPECTED_COUNTS
    assert _workout_days() == before_days
    # Same ids: a rebuild would replace the files and rides behind them.
    assert _stored_rows() == (before_files, before_rides)


def test_later_run_date_keeps_threshold_events(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine
    _ = seeded
    assert _summary(_reseed_reduced()) == REDUCED_COUNTS
    before = _threshold_event_count()
    assert before

    seed_demo_dataset(date.today() + timedelta(days=7))

    # The later window start must not add another event per metric.
    assert _threshold_event_count() == before


def test_user_threshold_does_not_block_the_seed(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine
    _ = seeded
    dev_workspace = _dev_workspace_id()
    window_start = date.today() - timedelta(days=WINDOW_DAYS - 1)
    user_day = window_start + timedelta(days=30)
    dev_profile = next(profile for profile in seed_module._PROFILES if profile.slot == "dev")
    # The user saved an FTP in the UI before seeding, the same call the API makes.
    _forget_thresholds(dev_workspace)
    with session_scope() as session:
        athlete = session.get(Athlete, dev_workspace)
        assert athlete is not None
        upsert_threshold_events(
            session,
            athlete,
            user_day,
            {"ftp": {"value": USER_FTP_WATTS, "source": "manual"}},
        )

    try:
        assert _summary(_reseed_reduced()) == REDUCED_COUNTS

        assert _demo_counts()["workouts"] == REDUCED_WORKOUTS
        events = _threshold_events(dev_workspace)
        # The user's FTP event is left alone; the other metrics are seeded.
        assert events["ftp"] == [("manual", USER_FTP_WATTS, user_day)]
        assert events["map"] == [("manual", dev_profile.map_watts, window_start)]
        assert events["hr_max"] == [("manual", dev_profile.hr_max_bpm, window_start)]
    finally:
        # Leave the dev workspace's events as the seed writes them.
        _forget_thresholds(dev_workspace)


def test_wrong_env_writes_nothing(
    engine: object, seeded: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = engine
    _ = seeded
    before = _demo_counts()
    monkeypatch.setenv("TRAINHARD__ENV", "test")
    # A refused database, so reaching it at all would show up as a Postgres error.
    monkeypatch.setenv("TRAINHARD__DB__PORT", _closed_port())
    reset_settings_cache()

    result = runner.invoke(app, ["db", "seed"])

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    lines = result.stderr.strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("error: ")
    assert "only seeds a local database" in lines[0]
    assert "Postgres" not in lines[0]
    assert _demo_counts() == before


def test_email_clash_stops_without_merging(engine: object, seeded: str) -> None:
    _ = engine
    _ = seeded
    clash_id = uuid.uuid4()
    with session_scope() as session:
        dev = session.get(User, DEV_USER_ID)
        assert dev is not None
        original_email = dev.email
        dev.email = "dev-moved@trainhard.local"
    with session_scope() as session:
        session.add(User(id=clash_id, email=DEV_USER_EMAIL, is_coach=True, is_athlete=True))
    try:
        before = _demo_counts()

        result = runner.invoke(app, ["db", "seed"])

        assert result.exit_code == 2, result.output
        assert DEV_USER_EMAIL in result.stderr
        assert len(result.stderr.strip().splitlines()) == 1
        # The clash is left alone, and the dev login keeps its own email and rows.
        assert _demo_counts() == before
    finally:
        with session_scope() as session:
            session.execute(delete(User).where(User.id == clash_id))
            dev = session.get(User, DEV_USER_ID)
            assert dev is not None
            dev.email = original_email


def test_reset_keeps_rows_outside_the_demo_set(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine
    _ = seeded
    workspace_id = _dev_workspace_id()
    extra_athlete_id = uuid.uuid4()
    with session_scope() as session:
        session.add(
            Athlete(
                id=extra_athlete_id,
                first_name="Keep",
                last_name="Me",
                email="keep-me@trainhard.local",
            )
        )
        session.add(CoachAthlete(coach_user_id=DEV_USER_ID, athlete_id=extra_athlete_id))
        session.add(
            Workout(
                workout_id=KEEP_WORKOUT_ID,
                athlete_id=workspace_id,
                workout_day=date.today(),
                title="Keep me",
                sport="Bike",
            )
        )
        session.add(
            Workout(
                workout_id=OTHER_RANGE_WORKOUT_ID,
                athlete_id=extra_athlete_id,
                workout_day=date.today(),
                title="Not the seed's to delete",
                sport="Bike",
            )
        )
    try:
        assert _summary(_reseed_reduced()) == REDUCED_COUNTS
        # The reduced set stays representative: one interval ride per active athlete.
        assert _interval_ride_count() >= len(ACTIVE_SLOTS)
        assert _demo_counts()["workouts"] == REDUCED_WORKOUTS
        with session_scope() as session:
            assert session.get(Athlete, extra_athlete_id) is not None
            assert session.get(Workout, KEEP_WORKOUT_ID) is not None
            # The reserved range is not licence to delete another workspace's row.
            assert session.get(Workout, OTHER_RANGE_WORKOUT_ID) is not None
    finally:
        with session_scope() as session:
            session.execute(delete(Workout).where(Workout.workout_id == KEEP_WORKOUT_ID))
            session.execute(delete(Workout).where(Workout.workout_id == OTHER_RANGE_WORKOUT_ID))
            session.execute(delete(Athlete).where(Athlete.id == extra_athlete_id))
