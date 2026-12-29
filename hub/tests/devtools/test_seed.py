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
    demo_team_id,
    seed_demo_dataset,
)
from trainhard_hub.domain.athletes.service import upsert_threshold_events
from trainhard_hub.domain.identity.api_keys import create_api_key
from trainhard_hub.domain.planning.planned_workout import link_planned_workout
from trainhard_hub.domain.planning.saved_route import create_saved_route
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    AthleteRecoveryDay,
    AthleteThresholdEvent,
    CoachAthlete,
    CoachTeam,
    CoachTeamMember,
    PlannedWorkout,
    Ride,
    SavedRoute,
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
    result = runner.invoke(app, ["db", "seed", "--reset"])
    assert result.exit_code == 0, result.output
    return result.output.strip()


def _summary(output: str) -> dict[str, int]:
    counts = {
        key: int(value)
        for key, value in (token.split("=", 1) for token in output.split() if "=" in token)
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
    """Rebuild the demo set with the reduced counts; return the CLI output."""
    result = runner.invoke(app, ["db", "seed", "--reset"])
    assert result.exit_code == 0, result.output
    assert result.output.strip().splitlines()[-2] == "reset: demo rows deleted and rebuilt"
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


def _new_row_fingerprint() -> dict[str, list[tuple]]:
    demo_athletes, _demo_rows = _demo_scope()
    owners = [*demo_athletes, _dev_workspace_id()]
    specs = (
        (
            "plans",
            PlannedWorkout,
            seed_module._DEMO_PLAN_ID_MIN,
            (
                PlannedWorkout.id,
                PlannedWorkout.athlete_id,
                PlannedWorkout.planned_day,
                PlannedWorkout.template_id,
                PlannedWorkout.completed_workout_id,
                PlannedWorkout.params,
                PlannedWorkout.planned_route,
                PlannedWorkout.estimated_tss,
                PlannedWorkout.estimated_duration_h,
                PlannedWorkout.estimated_if,
                PlannedWorkout.ftp_used,
                PlannedWorkout.map_used,
                PlannedWorkout.notes,
                PlannedWorkout.created_at,
            ),
        ),
        (
            "routes",
            SavedRoute,
            seed_module._DEMO_ROUTE_ID_MIN,
            (
                SavedRoute.id,
                SavedRoute.athlete_id,
                SavedRoute.name,
                SavedRoute.geometry_hash,
                SavedRoute.geometry,
                SavedRoute.updated_at,
            ),
        ),
        (
            "recovery",
            AthleteRecoveryDay,
            seed_module._DEMO_RECOVERY_ID_MIN,
            (
                AthleteRecoveryDay.id,
                AthleteRecoveryDay.athlete_id,
                AthleteRecoveryDay.date,
                AthleteRecoveryDay.source,
                AthleteRecoveryDay.raw,
                AthleteRecoveryDay.synced_at,
            ),
        ),
        (
            "thresholds",
            AthleteThresholdEvent,
            seed_module._DEMO_THRESHOLD_ID_MIN,
            (
                AthleteThresholdEvent.id,
                AthleteThresholdEvent.athlete_id,
                AthleteThresholdEvent.metric,
                AthleteThresholdEvent.value,
                AthleteThresholdEvent.source,
                AthleteThresholdEvent.effective_on,
                AthleteThresholdEvent.updated_at,
            ),
        ),
    )
    fingerprint: dict[str, list[tuple]] = {}
    with session_scope() as session:
        for key, model, minimum, columns in specs:
            rows = session.execute(
                select(*columns)
                .where(
                    model.athlete_id.in_(owners),
                    model.id >= minimum,
                    model.id < minimum + seed_module._DEMO_ENTITY_ID_SPAN,
                )
                .order_by(model.id)
            ).all()
            fingerprint[key] = [tuple(row) for row in rows]
    return fingerprint


def _new_row_ids() -> dict[str, list[int]]:
    return {key: [int(row[0]) for row in rows] for key, rows in _new_row_fingerprint().items()}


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
    assert anna.json()["weight_kg"] is not None
    assert anna.json()["weight_source"] == "manual"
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


def test_seed_weight_history_only_for_athletes_with_rides(seeded: str) -> None:
    _ = seeded
    expected = {demo_athlete_id(slot): 3 for slot in ACTIVE_SLOTS if slot != "dev"}
    expected[_dev_workspace_id()] = 3
    with session_scope() as session:
        rows = session.execute(
            select(AthleteThresholdEvent.athlete_id, func.count())
            .where(
                AthleteThresholdEvent.athlete_id.in_([*expected, demo_athlete_id("diego")]),
                AthleteThresholdEvent.metric == "weight_kg",
            )
            .group_by(AthleteThresholdEvent.athlete_id)
        ).all()
    assert dict(rows) == expected


def test_seed_planning_route_and_recovery_api(client: TestClient, seeded: str) -> None:
    _ = seeded
    headers = _dev_headers()
    workspace_id = _dev_workspace_id()
    today = date.today()

    effective = client.get(
        f"/api/athletes/{workspace_id}/thresholds/effective",
        headers=headers,
        params={"on": today.isoformat()},
    )
    assert effective.status_code == 200, effective.text
    assert all(effective.json()[metric] is not None for metric in ("ftp", "map", "hr_max"))
    history = client.get(
        f"/api/athletes/{workspace_id}/thresholds/history",
        headers=headers,
        params={"metric": "ftp", "page_size": 100},
    )
    assert history.status_code == 200, history.text
    assert history.json()["total"] >= len(seed_module._THRESHOLD_OFFSETS), history.text

    past = client.get(
        f"/api/athletes/{workspace_id}/planned-workouts",
        headers=headers,
        params={
            "start": (today - timedelta(days=WINDOW_DAYS)).isoformat(),
            "end": today.isoformat(),
        },
    )
    assert past.status_code == 200, past.text
    linked_past = [row for row in past.json() if row["completed_workout_id"] is not None]
    unmatched_past = [row for row in past.json() if row["completed_workout_id"] is None]
    assert linked_past and unmatched_past
    for row in unmatched_past:
        day = date.fromisoformat(row["planned_day"])
        assert today - timedelta(days=27) <= day <= today
    with session_scope() as session:
        for row in unmatched_past:
            ride_id = session.scalar(
                select(Workout.workout_id)
                .where(
                    Workout.athlete_id == workspace_id,
                    Workout.workout_day == date.fromisoformat(row["planned_day"]),
                )
                .limit(1)
            )
            assert ride_id is None
    future = client.get(
        f"/api/athletes/{workspace_id}/planned-workouts",
        headers=headers,
        params={
            "start": (today + timedelta(days=1)).isoformat(),
            "end": (today + timedelta(days=28)).isoformat(),
        },
    )
    assert future.status_code == 200, future.text
    assert len(future.json()) == len(seed_module._FUTURE_PLAN_OFFSETS)
    with_route = client.get(
        f"/api/athletes/{workspace_id}/planned-workouts/{future.json()[0]['id']}",
        headers=headers,
    )
    assert with_route.status_code == 200, with_route.text
    assert with_route.json()["planned_route"] is not None

    routes = client.get(f"/api/athletes/{workspace_id}/saved-routes", headers=headers)
    assert routes.status_code == 200, routes.text
    assert len(routes.json()) == 3
    recovery = client.get(
        f"/api/athletes/{workspace_id}/recovery",
        headers=headers,
        params={
            "start": (today - timedelta(days=seed_module.RECOVERY_DAYS - 1)).isoformat(),
            "end": today.isoformat(),
        },
    )
    assert recovery.status_code == 200, recovery.text
    assert len(recovery.json()) == seed_module.RECOVERY_DAYS
    detail = client.get(
        f"/api/athletes/{workspace_id}/recovery/{today.isoformat()}", headers=headers
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["sleep_score"] is not None
    assert detail.json()["heart_rate_samples"]
    assert detail.json()["hrv_samples"]

    track = client.get(
        f"/api/workouts/{linked_past[0]['completed_workout_id']}/track", headers=headers
    )
    assert track.status_code == 200, track.text
    assert track.json()["layout_matched"] is True
    assert track.json()["detected_laps"]

    pmc = client.get(
        f"/api/athletes/{workspace_id}/pmc",
        headers=headers,
        params={"period": "1y", "forecast_days": 28, "include_planned": "true"},
    )
    assert pmc.status_code == 200, pmc.text
    assert any(
        point["day"] > today.isoformat() and point["tss"] > 0 for point in pmc.json()["points"]
    )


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
    before_new_rows = _new_row_fingerprint()

    again = runner.invoke(app, ["db", "seed"])

    assert again.exit_code == 0, again.output
    assert "reset:" not in again.output
    assert _summary(again.output.strip()) == EXPECTED_COUNTS
    assert _workout_days() == before_days
    # Same ids and values: a rebuild or an upsert would change these fingerprints.
    assert _stored_rows() == (before_files, before_rides)
    assert _new_row_fingerprint() == before_new_rows


def test_seed_demo_teams_and_roster_assignments(client: TestClient, seeded: str) -> None:
    _ = seeded
    headers = _dev_headers()
    response = client.get("/api/teams", headers=headers)
    assert response.status_code == 200, response.text
    teams = {row["name"]: row for row in response.json()}
    assert set(teams) == {"Road Squad", "Gravel & Ultra"}
    assert teams["Road Squad"]["id"] == str(demo_team_id("road-squad"))
    assert teams["Road Squad"]["color"] == "#0ea5e9"
    assert teams["Gravel & Ultra"]["id"] == str(demo_team_id("gravel-ultra"))
    assert teams["Gravel & Ultra"]["color"] == "#10b981"

    listed = client.get("/api/athletes", headers=headers)
    assert listed.status_code == 200, listed.text
    rows = {row["athlete_id"]: row for row in listed.json()}
    road_id = teams["Road Squad"]["id"]
    gravel_id = teams["Gravel & Ultra"]["id"]
    assert rows[str(demo_athlete_id("anna"))]["team_id"] == road_id
    assert rows[str(demo_athlete_id("bruno"))]["team_id"] == road_id
    assert rows[str(demo_athlete_id("chloe"))]["team_id"] == gravel_id
    assert rows[str(demo_athlete_id("diego"))]["team_id"] is None
    assert rows[str(_dev_workspace_id())]["team_id"] is None


def test_seed_team_reruns_preserve_changes_and_reset_preserves_custom_teams(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine, seeded
    assert _summary(_reseed_reduced()) == REDUCED_COUNTS
    road_id = demo_team_id("road-squad")
    custom_id = uuid.uuid4()
    try:
        with session_scope() as session:
            road = session.get(CoachTeam, road_id)
            assert road is not None
            road.name = "My road"
            road.color = "#8b5cf6"
            anna_membership = session.get(CoachTeamMember, (DEV_USER_ID, demo_athlete_id("anna")))
            assert anna_membership is not None
            session.delete(anna_membership)
        assert runner.invoke(app, ["db", "seed"]).exit_code == 0
        with session_scope() as session:
            road = session.get(CoachTeam, road_id)
            assert road is not None
            assert (road.name, road.color) == ("My road", "#8b5cf6")
            assert session.get(CoachTeamMember, (DEV_USER_ID, demo_athlete_id("anna"))) is None
            session.add(
                CoachTeam(
                    id=custom_id,
                    coach_user_id=DEV_USER_ID,
                    name="Custom",
                    color="#f97316",
                )
            )
            session.flush()
            session.add(
                CoachTeamMember(
                    coach_user_id=DEV_USER_ID,
                    athlete_id=demo_athlete_id("anna"),
                    team_id=custom_id,
                )
            )
            session.delete(road)
        assert runner.invoke(app, ["db", "seed"]).exit_code == 0
        with session_scope() as session:
            road = session.get(CoachTeam, road_id)
            assert road is not None
            assert (road.name, road.color) == ("Road Squad", "#0ea5e9")
            anna = session.get(CoachTeamMember, (DEV_USER_ID, demo_athlete_id("anna")))
            bruno = session.get(CoachTeamMember, (DEV_USER_ID, demo_athlete_id("bruno")))
            assert anna is not None and anna.team_id == custom_id
            assert bruno is not None and bruno.team_id == road_id

        assert _summary(_reseed_reduced()) == REDUCED_COUNTS
        with session_scope() as session:
            assert session.get(CoachTeam, custom_id) is not None
            assert session.get(CoachTeam, road_id) is not None
            assert session.get(CoachTeam, demo_team_id("gravel-ultra")) is not None
    finally:
        with session_scope() as session:
            custom = session.get(CoachTeam, custom_id)
            if custom is not None:
                session.delete(custom)


def test_seed_skips_demo_team_when_custom_team_has_same_name(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine, seeded
    assert _summary(_reseed_reduced()) == REDUCED_COUNTS
    road_id = demo_team_id("road-squad")
    custom_id = uuid.uuid4()
    try:
        with session_scope() as session:
            road = session.get(CoachTeam, road_id)
            assert road is not None
            session.delete(road)
            session.flush()
            session.add(
                CoachTeam(
                    id=custom_id,
                    coach_user_id=DEV_USER_ID,
                    name="road squad",
                    color="#8b5cf6",
                )
            )

        for arguments in (["db", "seed"], ["db", "seed", "--reset"]):
            result = runner.invoke(app, arguments)
            assert result.exit_code == 0, result.output
            with session_scope() as session:
                assert session.get(CoachTeam, custom_id) is not None
                assert session.get(CoachTeam, road_id) is None
                matching_names = session.scalar(
                    select(func.count())
                    .select_from(CoachTeam)
                    .where(
                        CoachTeam.coach_user_id == DEV_USER_ID,
                        func.lower(CoachTeam.name) == "road squad",
                    )
                )
                assert matching_names == 1
    finally:
        with session_scope() as session:
            custom = session.get(CoachTeam, custom_id)
            if custom is not None:
                session.delete(custom)
        assert _summary(_reseed_reduced()) == REDUCED_COUNTS


def test_later_run_date_keeps_seeded_rows(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine
    _ = seeded
    assert _summary(_reseed_reduced()) == REDUCED_COUNTS
    before = _new_row_fingerprint()
    assert all(before.values())

    seed_demo_dataset(date.today() + timedelta(days=7))

    assert _new_row_fingerprint() == before


def test_reset_refreshes_reserved_dates_on_later_run(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine
    _ = seeded
    assert _summary(_reseed_reduced()) == REDUCED_COUNTS
    before = _new_row_fingerprint()
    delta = timedelta(days=7)

    summary = seed_demo_dataset(date.today() + delta, reset=True)

    assert (summary.workouts, summary.files) == (REDUCED_WORKOUTS, REDUCED_WORKOUTS)
    after = _new_row_fingerprint()
    # Saved routes have no run-date field. Every dated reserved row must move.
    for key, date_index in (("plans", 2), ("recovery", 2), ("thresholds", 5)):
        before_dates = {int(row[0]): row[date_index] for row in before[key]}
        after_dates = {int(row[0]): row[date_index] for row in after[key]}
        assert before_dates
        assert after_dates.keys() == before_dates.keys()
        assert all(after_dates[row_id] == day + delta for row_id, day in before_dates.items()), key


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
        # The user's FTP event is left alone; the other metrics get full histories.
        assert events["ftp"] == [("manual", USER_FTP_WATTS, user_day)]
        assert len(events["map"]) == len(seed_module._THRESHOLD_OFFSETS)
        assert len(events["hr_max"]) == len(seed_module._THRESHOLD_OFFSETS)
        assert events["map"][0] == ("manual", dev_profile.map_watts, window_start)
        assert events["hr_max"][0] == ("manual", dev_profile.hr_max_bpm, window_start)
    finally:
        # Leave the dev workspace's events as the seed writes them.
        _forget_thresholds(dev_workspace)


def test_null_user_threshold_is_preserved_and_checked_before_reset(
    engine: object, seeded: str, reduced_dataset: None
) -> None:
    _ = engine
    _ = seeded
    workspace_id = _dev_workspace_id()
    window_start = date.today() - timedelta(days=WINDOW_DAYS - 1)
    _forget_thresholds(workspace_id)
    with session_scope() as session:
        athlete = session.get(Athlete, workspace_id)
        assert athlete is not None
        for day in (window_start, date.today()):
            upsert_threshold_events(
                session,
                athlete,
                day,
                {"ftp": {"value": None, "source": "manual"}},
            )
        user_event_ids = list(
            session.scalars(
                select(AthleteThresholdEvent.id).where(
                    AthleteThresholdEvent.athlete_id == workspace_id,
                    AthleteThresholdEvent.metric == "ftp",
                    AthleteThresholdEvent.value.is_(None),
                )
            ).all()
        )

    try:
        assert _summary(_reseed_reduced()) == REDUCED_COUNTS
        with session_scope() as session:
            for event_id in user_event_ids:
                event = session.get(AthleteThresholdEvent, event_id)
                assert event is not None and event.value is None
            _demo_athletes, demo_rows = _demo_scope()
            powered = session.scalar(
                select(func.count())
                .select_from(Workout)
                .where(*demo_rows, Workout.normalized_power.is_not(None))
            )
            computed = session.scalar(
                select(func.count())
                .select_from(Workout)
                .where(
                    *demo_rows,
                    Workout.normalized_power.is_not(None),
                    Workout.if_actual.is_not(None),
                    Workout.tss_actual.is_not(None),
                )
            )
            assert powered > 0 and computed == powered
            future = session.scalar(
                select(func.count())
                .select_from(PlannedWorkout)
                .where(
                    PlannedWorkout.athlete_id == workspace_id,
                    PlannedWorkout.id >= seed_module._DEMO_PLAN_ID_MIN,
                    PlannedWorkout.id
                    < seed_module._DEMO_PLAN_ID_MIN + seed_module._DEMO_ENTITY_ID_SPAN,
                    PlannedWorkout.planned_day > date.today(),
                )
            )
            assert future == len(seed_module._FUTURE_PLAN_OFFSETS)
        events = _threshold_events(workspace_id)["ftp"]
        assert sum(value is not None for _source, value, _day in events) == 3
        assert {day for _source, value, day in events if value is None} == {
            window_start,
            date.today(),
        }

        # Occupying every demo date with null user events is not repairable.
        with session_scope() as session:
            session.execute(
                delete(AthleteThresholdEvent).where(
                    AthleteThresholdEvent.athlete_id == workspace_id,
                    AthleteThresholdEvent.metric == "ftp",
                    AthleteThresholdEvent.id >= seed_module._DEMO_THRESHOLD_ID_MIN,
                    AthleteThresholdEvent.id
                    < seed_module._DEMO_THRESHOLD_ID_MIN + seed_module._DEMO_ENTITY_ID_SPAN,
                )
            )
            athlete = session.get(Athlete, workspace_id)
            assert athlete is not None
            for offset in seed_module._THRESHOLD_OFFSETS[1:]:
                upsert_threshold_events(
                    session,
                    athlete,
                    window_start + timedelta(days=offset),
                    {"ftp": {"value": None, "source": "manual"}},
                )
        before = _demo_counts()
        with pytest.raises(RuntimeError, match="no ftp threshold"):
            seed_demo_dataset(date.today(), reset=True)
        assert _demo_counts() == before
    finally:
        _forget_thresholds(workspace_id)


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
    assert _summary(_reseed_reduced()) == REDUCED_COUNTS
    workspace_id = _dev_workspace_id()
    before_ids = _new_row_ids()
    with session_scope() as session:
        linked_before = dict(
            session.execute(
                select(PlannedWorkout.id, PlannedWorkout.completed_workout_id).where(
                    PlannedWorkout.athlete_id == workspace_id,
                    PlannedWorkout.id >= seed_module._DEMO_PLAN_ID_MIN,
                    PlannedWorkout.id
                    < seed_module._DEMO_PLAN_ID_MIN + seed_module._DEMO_ENTITY_ID_SPAN,
                    PlannedWorkout.completed_workout_id.is_not(None),
                )
            ).all()
        )
    assert linked_before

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
        user_plan = PlannedWorkout(
            athlete_id=workspace_id,
            planned_day=date.today() + timedelta(days=60),
            estimated_tss=1.0,
            estimated_duration_h=1.0,
            estimated_if=1.0,
        )
        foreign_plan = PlannedWorkout(
            id=seed_module._demo_row_id(seed_module._DEMO_PLAN_ID_MIN, 4, 900),
            athlete_id=extra_athlete_id,
            planned_day=date.today() + timedelta(days=61),
            estimated_tss=1.0,
            estimated_duration_h=1.0,
            estimated_if=1.0,
        )
        session.add_all([user_plan, foreign_plan])
        user_route = create_saved_route(
            session, workspace_id, seed_module._demo_route(4, 8), "Keep my route"
        )
        foreign_route = create_saved_route(
            session, extra_athlete_id, seed_module._demo_route(4, 9), "Keep foreign route"
        )
        foreign_route.id = seed_module._demo_row_id(seed_module._DEMO_ROUTE_ID_MIN, 4, 900)
        user_recovery = AthleteRecoveryDay(
            athlete_id=workspace_id,
            date=date.today() - timedelta(days=120),
            source="manual",
            raw={},
        )
        foreign_recovery = AthleteRecoveryDay(
            id=seed_module._demo_row_id(seed_module._DEMO_RECOVERY_ID_MIN, 4, 900),
            athlete_id=extra_athlete_id,
            date=date.today() - timedelta(days=121),
            source="manual",
            raw={},
        )
        session.add_all(
            [
                user_recovery,
                foreign_recovery,
                AthleteThresholdEvent(
                    id=seed_module._demo_row_id(seed_module._DEMO_THRESHOLD_ID_MIN, 4, 900),
                    athlete_id=extra_athlete_id,
                    metric="ftp",
                    value=999.0,
                    source="manual",
                    effective_on=date.today(),
                ),
            ]
        )
        session.flush()
        user_plan_id = user_plan.id
        user_route_id = user_route.id
        user_recovery_id = user_recovery.id
        foreign_plan_id = foreign_plan.id
        foreign_route_id = foreign_route.id
        foreign_recovery_id = foreign_recovery.id

    try:
        assert _summary(_reseed_reduced()) == REDUCED_COUNTS
        assert _interval_ride_count() >= len(ACTIVE_SLOTS)
        assert _demo_counts()["workouts"] == REDUCED_WORKOUTS
        assert _new_row_ids() == before_ids
        after_counts = {key: len(rows) for key, rows in _new_row_fingerprint().items()}
        assert after_counts["thresholds"] == (
            len(seed_module._METRICS) * len(ACTIVE_SLOTS) * len(seed_module._THRESHOLD_OFFSETS)
            + len(ACTIVE_SLOTS) * len(seed_module._WEIGHT_OFFSETS)
        )
        assert after_counts["routes"] == 3 * len(ACTIVE_SLOTS)
        assert after_counts["recovery"] == seed_module.RECOVERY_DAYS * len(ACTIVE_SLOTS)
        with session_scope() as session:
            assert session.get(Athlete, extra_athlete_id) is not None
            assert session.get(Workout, KEEP_WORKOUT_ID) is not None
            assert session.get(Workout, OTHER_RANGE_WORKOUT_ID) is not None
            assert session.get(PlannedWorkout, user_plan_id) is not None
            assert session.get(SavedRoute, user_route_id) is not None
            assert session.get(AthleteRecoveryDay, user_recovery_id) is not None
            # Reserved ids in a foreign workspace are not demo-owned either.
            assert session.get(PlannedWorkout, foreign_plan_id) is not None
            assert session.get(SavedRoute, foreign_route_id) is not None
            assert session.get(AthleteRecoveryDay, foreign_recovery_id) is not None
            assert (
                session.get(
                    AthleteThresholdEvent,
                    seed_module._demo_row_id(seed_module._DEMO_THRESHOLD_ID_MIN, 4, 900),
                )
                is not None
            )
            linked_after = dict(
                session.execute(
                    select(PlannedWorkout.id, PlannedWorkout.completed_workout_id).where(
                        PlannedWorkout.athlete_id == workspace_id,
                        PlannedWorkout.id >= seed_module._DEMO_PLAN_ID_MIN,
                        PlannedWorkout.id
                        < seed_module._DEMO_PLAN_ID_MIN + seed_module._DEMO_ENTITY_ID_SPAN,
                        PlannedWorkout.completed_workout_id.is_not(None),
                    )
                ).all()
            )
        assert linked_after == linked_before
    finally:
        with session_scope() as session:
            session.execute(delete(PlannedWorkout).where(PlannedWorkout.id == user_plan_id))
            session.execute(delete(SavedRoute).where(SavedRoute.id == user_route_id))
            session.execute(
                delete(AthleteRecoveryDay).where(AthleteRecoveryDay.id == user_recovery_id)
            )
            session.execute(delete(Workout).where(Workout.workout_id == KEEP_WORKOUT_ID))
            session.execute(delete(Athlete).where(Athlete.id == extra_athlete_id))


def test_link_recomputes_detected_intervals(engine: object, seeded: str) -> None:
    _ = engine
    _ = seeded
    with session_scope() as session:
        plan = session.scalar(
            select(PlannedWorkout)
            .where(
                PlannedWorkout.id >= seed_module._DEMO_PLAN_ID_MIN,
                PlannedWorkout.id
                < seed_module._DEMO_PLAN_ID_MIN + seed_module._DEMO_ENTITY_ID_SPAN,
                PlannedWorkout.completed_workout_id.is_not(None),
            )
            .order_by(PlannedWorkout.id)
            .limit(1)
        )
        assert plan is not None and plan.completed_workout_id is not None
        workout = session.get(Workout, plan.completed_workout_id)
        assert workout is not None
        ride = session.scalar(select(Ride).where(Ride.workout_id == workout.workout_id))
        assert ride is not None
        plan.completed_workout_id = None
        workout.template_id = None
        ride.layout_fingerprint = "stale"
        ride.layout_matched = None
        ride.detected_laps.clear()
        session.flush()

        link_planned_workout(session, plan.athlete_id, plan.id, workout.workout_id)
        session.flush()

        assert ride.layout_matched is True
        assert ride.detected_laps
        session.rollback()
