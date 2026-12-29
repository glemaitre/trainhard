from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from trainhard.analytics import HR_NBINS, NBINS, compute_ftp, compute_map
from trainhard_hub.domain.ingest.sync import _copy_ride_metrics_to_workout
from trainhard_hub.infrastructure.database.models import (
    AthleteThresholdEvent,
    PlannedWorkout,
    Ride,
    RideHrCurve,
    RidePowerCurve,
    RidePowerCurveAfterWork,
    Workout,
)
from trainhard_hub.infrastructure.database.session import get_engine, session_scope


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _owned_id(client: TestClient, user: dict[str, str]) -> uuid.UUID:
    me = client.get("/api/users/me", headers=_headers(user))
    assert me.status_code == 200
    return uuid.UUID(me.json()["owned_athlete_id"])


def _seed_training(athlete_id: uuid.UUID) -> tuple[int, date]:
    """Insert one workout + ride + power-curve rows; return (workout_id, day)."""
    workout_id = uuid.uuid4().int % 2_000_000_000 + 1_000_000
    day = date.today() - timedelta(days=2)
    hist = [0] * NBINS
    hist[25] = 8
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=athlete_id,
                workout_day=day,
                title="Threshold",
                sport="Bike",
                completed=True,
                tss_actual=80.0,
                max_hr=185.0,
            )
        )
        session.flush()
        ride = Ride(workout_id=workout_id, sport="cycling", avg_power=220.0)
        session.add(ride)
        session.flush()
        # Decreasing MMP so FTP 20-min / 60-min points exist.
        for duration_s, max_power in (
            (1, 900.0),
            (60, 450.0),
            (180, 380.0),
            (300, 340.0),
            (600, 310.0),
            (1200, 290.0),
            (1800, 270.0),
            (3600, 250.0),
        ):
            session.add(
                RidePowerCurve(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=duration_s,
                    max_power=max_power,
                    samples_count=duration_s,
                    histogram=list(hist),
                )
            )
        hr_hist = [0] * HR_NBINS
        hr_hist[180] = 12
        for duration_s, max_hr in (
            (1, 188.0),
            (60, 185.0),
            (300, 180.0),
            (1200, 172.0),
            (3600, 165.0),
        ):
            session.add(
                RideHrCurve(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=duration_s,
                    max_hr=max_hr,
                    samples_count=duration_s,
                    histogram=list(hr_hist),
                )
            )
    return workout_id, day


def _seed_power_ride(
    athlete_id: uuid.UUID,
    workout_id: int,
    day: date,
    peaks: tuple[tuple[int, float], ...],
) -> None:
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=athlete_id,
                workout_day=day,
                title="Per-kg ride",
                sport="Bike",
                completed=True,
            )
        )
        session.flush()
        ride = Ride(workout_id=workout_id, sport="cycling")
        session.add(ride)
        session.flush()
        hist = [0] * NBINS
        hist[25] = 8
        for duration_s, max_power in peaks:
            session.add(
                RidePowerCurve(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=duration_s,
                    max_power=max_power,
                    samples_count=duration_s,
                    histogram=list(hist),
                )
            )


def _seed_after_work_ride(
    athlete_id: uuid.UUID,
    workout_id: int,
    day: date,
    lists: dict[int, list[float]],
) -> None:
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=athlete_id,
                workout_day=day,
                title="After work",
                sport="Bike",
                completed=True,
            )
        )
        session.flush()
        ride = Ride(workout_id=workout_id, sport="cycling")
        session.add(ride)
        session.flush()
        hist = [0] * NBINS
        hist[25] = 8
        for duration_s, values in lists.items():
            session.add(
                RidePowerCurve(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=duration_s,
                    max_power=values[0],
                    samples_count=duration_s,
                    histogram=list(hist),
                )
            )
            session.add(
                RidePowerCurveAfterWork(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=duration_s,
                    max_power_by_step=values,
                )
            )


def _add_weight_events(athlete_id: uuid.UUID, events: tuple[tuple[date, float], ...]) -> None:
    with session_scope() as session:
        for day, value in events:
            session.add(
                AthleteThresholdEvent(
                    athlete_id=athlete_id,
                    metric="weight_kg",
                    value=value,
                    source="manual",
                    effective_on=day,
                )
            )


def test_pmc_hr_max_and_power_curve(client: TestClient, registered_user: dict[str, str]) -> None:
    athlete_id = _owned_id(client, registered_user)
    workout_id, workout_day = _seed_training(athlete_id)
    headers = _headers(registered_user)

    pmc = client.get(
        f"/api/athletes/{athlete_id}/pmc",
        headers=headers,
        params={"period": "3m", "forecast_days": 0},
    )
    assert pmc.status_code == 200, pmc.text
    body = pmc.json()
    assert body["ride_count"] >= 1
    assert any(p["tss"] == 80.0 for p in body["points"])

    hr = client.get(f"/api/athletes/{athlete_id}/hr-max", headers=headers)
    assert hr.status_code == 200, hr.text
    windows = hr.json()["periods"]
    assert windows["3m"]["hr_max"] == 185.0
    assert windows["3m"]["best_workout_id"] == workout_id

    observed = client.get(
        f"/api/athletes/{athlete_id}/hr-max",
        headers=headers,
        params={"period": "3m"},
    )
    assert observed.status_code == 200, observed.text
    slot = observed.json()["observed"]
    assert slot is not None
    assert slot["hr_max"] == 185.0
    assert slot["best_workout_id"] == workout_id
    assert slot["workout_count"] >= 1

    hr_curve = client.get(
        f"/api/athletes/{athlete_id}/hr-curve",
        headers=headers,
        params={"period": "all", "exclude_outliers": False},
    )
    assert hr_curve.status_code == 200, hr_curve.text
    hr_points = hr_curve.json()["points"]
    assert hr_curve.json()["ride_count"] == 1
    assert {p["duration_s"] for p in hr_points} >= {60, 1200, 3600}
    assert {p["best_day"] for p in hr_points} == {workout_day.isoformat()}
    by_duration = {p["duration_s"]: p["max_hr"] for p in hr_points}
    assert by_duration[60] >= by_duration[1200]

    hr_dist = client.get(
        f"/api/athletes/{athlete_id}/hr-distribution",
        headers=headers,
        params={"period": "all"},
    )
    assert hr_dist.status_code == 200, hr_dist.text
    dist = hr_dist.json()
    assert dist["ride_count"] == 1
    assert dist["bin_width_bpm"] == 1
    # Only the 1-second curve point counts, so the seeded 12 samples at
    # 180 bpm are the whole distribution.
    assert dist["total_seconds"] == 12
    assert len(dist["seconds_per_bpm"]) == HR_NBINS
    assert dist["seconds_per_bpm"][180] == 12

    curve = client.get(
        f"/api/athletes/{athlete_id}/power-curve",
        headers=headers,
        params={"period": "all", "exclude_outliers": False},
    )
    assert curve.status_code == 200, curve.text
    durations = {p["duration_s"] for p in curve.json()["points"]}
    assert {1200, 3600} <= durations
    assert curve.json()["ride_count"] == 1
    assert {p["best_day"] for p in curve.json()["points"]} == {workout_day.isoformat()}

    ftp = client.get(
        f"/api/athletes/{athlete_id}/ftp",
        headers=headers,
        params={"period": "all", "exclude_outliers": False},
    )
    assert ftp.status_code == 200, ftp.text
    assert ftp.json()["ftp_20min"] == 290.0 * 0.95
    assert ftp.json()["ftp_60min"] == 250.0

    ride_curve = client.get(
        f"/api/workouts/{workout_id}/power-curve",
        headers=headers,
    )
    assert ride_curve.status_code == 200, ride_curve.text
    assert ride_curve.json()["workout_id"] == workout_id
    assert ride_curve.json()["points"]


def test_per_kg_normalizes_each_ride_before_curve_ftp_and_map(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    athlete_id = _owned_id(client, registered_user)
    heavy_day = date.today() - timedelta(days=10)
    light_day = date.today() - timedelta(days=5)
    heavy_peaks = (
        (1, 900.0),
        (60, 450.0),
        (180, 380.0),
        (300, 340.0),
        (600, 310.0),
        (1200, 290.0),
        (1800, 270.0),
        (3600, 250.0),
    )
    light_peaks = tuple((duration, power * 0.8) for duration, power in heavy_peaks)
    _seed_power_ride(
        athlete_id, uuid.uuid4().int % 2_000_000_000 + 5_000_000, heavy_day, heavy_peaks
    )
    _seed_power_ride(
        athlete_id, uuid.uuid4().int % 2_000_000_000 + 6_000_000, light_day, light_peaks
    )
    _add_weight_events(athlete_id, ((heavy_day, 80.0), (light_day, 60.0)))
    headers = _headers(registered_user)
    paths = ("power-curve", "ftp", "map")
    legacy_keys = {
        "power-curve": {
            "athlete_id",
            "start",
            "end",
            "period",
            "ride_count",
            "excluded_outliers",
            "exclude_outliers",
            "points",
            "max_work",
            "history_max_work",
        },
        "ftp": {
            "athlete_id",
            "start",
            "end",
            "period",
            "ride_count",
            "fit_points",
            "ftp_20min",
            "ftp_60min",
            "cp2",
            "ftp_cp2",
            "cp3",
            "ftp_cp3",
            "fit_min_s",
            "fit_max_s",
            "cp_to_ftp_ratio",
        },
        "map": {
            "athlete_id",
            "start",
            "end",
            "period",
            "ride_count",
            "slope",
            "intercept",
            "r_squared",
            "residual_sd",
            "fit_points",
            "candidates",
            "map_power",
            "map_duration_s",
            "fit_min_s",
            "fit_max_s",
            "candidate_min_s",
            "candidate_max_s",
        },
    }

    absolute: dict[str, dict] = {}
    for path in paths:
        url = f"/api/athletes/{athlete_id}/{path}"
        params = {"period": "all", "exclude_outliers": "false"}
        default = client.get(url, headers=headers, params=params)
        explicit_false = client.get(url, headers=headers, params={**params, "per_kg": "false"})
        assert default.status_code == 200, default.text
        assert default.content == explicit_false.content
        default_body = default.json()
        assert default_body["per_kg"] is False
        legacy_body = {key: value for key, value in default_body.items() if key != "per_kg"}
        assert legacy_body == {
            key: value for key, value in explicit_false.json().items() if key != "per_kg"
        }
        assert set(legacy_body) == legacy_keys[path]
        absolute[path] = legacy_body

    absolute_curve = {point["duration_s"]: point for point in absolute["power-curve"]["points"]}
    assert absolute_curve[1200]["max_power"] == 290.0
    assert absolute_curve[1200]["best_day"] == heavy_day.isoformat()
    assert absolute["ftp"]["ftp_20min"] == 290.0 * 0.95
    assert absolute["ftp"]["ftp_60min"] == 250.0

    statements: list[str] = []

    def count_weight_queries(*args) -> None:
        statement = args[2]
        if statement.lstrip().startswith("SELECT") and "athlete_threshold_events" in statement:
            statements.append(statement)

    engine = get_engine()
    event.listen(engine, "before_cursor_execute", count_weight_queries)
    try:
        normalized: dict[str, dict] = {}
        for path in paths:
            statements.clear()
            response = client.get(
                f"/api/athletes/{athlete_id}/{path}",
                headers=headers,
                params={
                    "period": "all",
                    "exclude_outliers": "false",
                    "per_kg": "true",
                },
            )
            assert response.status_code == 200, response.text
            assert len(statements) == 1
            normalized[path] = response.json()
            assert normalized[path]["per_kg"] is True
    finally:
        event.remove(engine, "before_cursor_execute", count_weight_queries)

    curve = {point["duration_s"]: point for point in normalized["power-curve"]["points"]}
    for point in curve.values():
        assert point["best_day"] == light_day.isoformat()
        assert all(point[key] is None for key in ("p50", "p90", "p95", "p99"))
    assert curve[1200]["max_power"] == pytest.approx(290.0 * 0.8 / 60.0)

    normalized_points = [(duration, power * 0.8 / 60.0) for duration, power in heavy_peaks]
    expected_ftp = compute_ftp(normalized_points)
    assert normalized["ftp"]["ftp_20min"] == pytest.approx(290.0 * 0.8 / 60.0 * 0.95)
    assert normalized["ftp"]["ftp_60min"] == pytest.approx(250.0 * 0.8 / 60.0)
    assert expected_ftp.cp2 is not None
    assert normalized["ftp"]["cp2"]["w_prime_j"] == pytest.approx(expected_ftp.cp2.w_prime_j)

    expected_map = compute_map(normalized_points)
    assert expected_map is not None
    actual_fit_points = normalized["map"]["fit_points"]
    assert [point["duration_s"] for point in actual_fit_points] == [
        duration for duration, _power in expected_map.fit_points
    ]
    for actual, (_duration, expected_power) in zip(
        actual_fit_points, expected_map.fit_points, strict=True
    ):
        assert actual["max_power"] == pytest.approx(expected_power)
    assert normalized["map"]["map_power"] == pytest.approx(expected_map.map_power)


def test_per_kg_requires_weight_for_every_ride(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    for path in ("power-curve", "ftp", "map"):
        empty = client.get(
            f"/api/athletes/{athlete_id}/{path}",
            headers=_headers(registered_user),
            params={"per_kg": "true"},
        )
        assert empty.status_code == 422
        assert "at least one usable weight_kg event" in empty.json()["detail"]
        assert "every ride" not in empty.json()["detail"]

    _seed_training(athlete_id)
    for path in ("power-curve", "ftp", "map"):
        response = client.get(
            f"/api/athletes/{athlete_id}/{path}",
            headers=_headers(registered_user),
            params={"period": "all", "exclude_outliers": "false", "per_kg": "true"},
        )
        assert response.status_code == 422
        assert "weight_kg" in response.json()["detail"]


def test_outlier_ride_is_excluded_at_every_duration(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    durations = (60, 120, 180)
    peaks_by_ride = [
        (400.0, 100.0, 90.0),
        (401.0, 200.0, 190.0),
        (402.0, 300.0, 290.0),
        (403.0, 400.0, 390.0),
        (1000.0, 450.0, 440.0),
    ]
    normal_ride_peaks = (404.0, 402.0, 401.0)
    workout_ids = [uuid.uuid4().int % 2_000_000_000 + 3_000_000 for _ in peaks_by_ride]
    rides = list(zip(workout_ids, peaks_by_ride, strict=True))
    rides.append((workout_ids[-1], normal_ride_peaks))
    with session_scope() as session:
        for ride_index, workout_id in enumerate(workout_ids):
            session.add(
                Workout(
                    workout_id=workout_id,
                    athlete_id=athlete_id,
                    workout_day=date.today() - timedelta(days=ride_index + 1),
                    title="Outlier history",
                    sport="Bike",
                    completed=True,
                )
            )
        session.flush()
        for workout_id, peaks in rides:
            ride = Ride(workout_id=workout_id, sport="cycling")
            session.add(ride)
            session.flush()
            for duration_s, max_power in zip(durations, peaks, strict=True):
                session.add(
                    RidePowerCurve(
                        ride_id=ride.id,
                        workout_id=workout_id,
                        duration_s=duration_s,
                        max_power=max_power,
                        samples_count=duration_s,
                        histogram=[0] * NBINS,
                    )
                )

    response = client.get(
        f"/api/athletes/{athlete_id}/power-curve",
        headers=_headers(registered_user),
        params={"period": "all", "exclude_outliers": "true"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ride_count"] == 5
    assert body["excluded_outliers"] == 3
    points = {point["duration_s"]: point for point in body["points"]}
    assert set(points) == set(durations)
    assert {duration_s: point["ride_count"] for duration_s, point in points.items()} == {
        60: 5,
        120: 5,
        180: 5,
    }
    assert {duration_s: point["max_power"] for duration_s, point in points.items()} == dict(
        zip(durations, normal_ride_peaks, strict=True)
    )

    _add_weight_events(
        athlete_id,
        tuple(
            (date.today() - timedelta(days=index + 1), 50.0 + index)
            for index in range(len(workout_ids))
        ),
    )
    normalized_response = client.get(
        f"/api/athletes/{athlete_id}/power-curve",
        headers=_headers(registered_user),
        params={"period": "all", "exclude_outliers": "true", "per_kg": "true"},
    )
    assert normalized_response.status_code == 200, normalized_response.text
    normalized_body = normalized_response.json()
    assert normalized_body["ride_count"] == body["ride_count"]
    assert normalized_body["excluded_outliers"] == body["excluded_outliers"]
    normalized_points = {point["duration_s"]: point for point in normalized_body["points"]}
    expected_normalized = (400.0 / 50.0, 400.0 / 53.0, 401.0 / 54.0)
    for duration_s, expected in zip(durations, expected_normalized, strict=True):
        assert normalized_points[duration_s]["ride_count"] == points[duration_s]["ride_count"]
        assert normalized_points[duration_s]["max_power"] == pytest.approx(expected)


def test_power_curve_preserves_rising_stored_peaks(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    workout_id = uuid.uuid4().int % 2_000_000_000 + 3_000_000
    workout_day = date.today() - timedelta(days=4)
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=athlete_id,
                workout_day=workout_day,
                title="Separated efforts",
                sport="Bike",
                completed=True,
            )
        )
        session.flush()
        ride = Ride(workout_id=workout_id, sport="cycling")
        session.add(ride)
        session.flush()
        for duration_s, max_power in ((20, 50.0), (30, 66.7)):
            session.add(
                RidePowerCurve(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=duration_s,
                    max_power=max_power,
                    samples_count=duration_s,
                    histogram=[0] * NBINS,
                )
            )

        second_workout_id = uuid.uuid4().int % 2_000_000_000 + 4_000_000
        session.add(
            Workout(
                workout_id=second_workout_id,
                athlete_id=athlete_id,
                workout_day=workout_day - timedelta(days=1),
                title="Lower longer effort",
                sport="Bike",
                completed=True,
            )
        )
        session.flush()
        second_ride = Ride(workout_id=second_workout_id, sport="cycling")
        session.add(second_ride)
        session.flush()
        for duration_s, max_power in ((20, 55.0), (30, 40.0)):
            session.add(
                RidePowerCurve(
                    ride_id=second_ride.id,
                    workout_id=second_workout_id,
                    duration_s=duration_s,
                    max_power=max_power,
                    samples_count=duration_s,
                    histogram=[0] * NBINS,
                )
            )

    headers = _headers(registered_user)
    ride_response = client.get(f"/api/workouts/{workout_id}/power-curve", headers=headers)
    assert ride_response.status_code == 200, ride_response.text
    ride_points = {p["duration_s"]: p for p in ride_response.json()["points"]}
    assert ride_points[20]["max_power"] == 50.0
    assert ride_points[30]["max_power"] == 66.7

    athlete_response = client.get(
        f"/api/athletes/{athlete_id}/power-curve",
        headers=headers,
        params={"exclude_outliers": False},
    )
    assert athlete_response.status_code == 200, athlete_response.text
    athlete_points = {p["duration_s"]: p for p in athlete_response.json()["points"]}
    assert athlete_points[20]["max_power"] == 55.0
    assert athlete_points[30]["max_power"] == 66.7
    assert athlete_points[30]["best_day"] == workout_day.isoformat()


def test_analytics_requires_access(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    other = make_user(role="athlete")
    other_id = other["owned_athlete_id"]
    resp = client.get(
        f"/api/athletes/{other_id}/pmc",
        headers=_headers(registered_user),
    )
    assert resp.status_code == 403


def test_copy_ride_metrics_onto_workout(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    workout_id = uuid.uuid4().int % 2_000_000_000 + 2_000_000
    day = date.today() - timedelta(days=1)
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=athlete_id,
                workout_day=day,
                title="HR copy",
                sport="Bike",
                completed=True,
                max_hr=170.0,
            )
        )
        session.flush()
        ride = Ride(
            workout_id=workout_id,
            sport="cycling",
            max_heart_rate=191.0,
            avg_heart_rate=148.0,
            training_stress_score=72.0,
        )
        session.add(ride)
        session.flush()
        _copy_ride_metrics_to_workout(session, workout_id, ride)
        session.flush()
        workout = session.get(Workout, workout_id)
        assert workout is not None
        assert workout.max_hr == 191.0
        assert workout.avg_hr == 148.0
        assert workout.tss_actual == 72.0


def test_pmc_skips_linked_planned_tss(client: TestClient, registered_user: dict[str, str]) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    tomorrow = date.today() + timedelta(days=1)
    workout_id = uuid.uuid4().int % 2_000_000_000 + 1_000_000
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=athlete_id,
                workout_day=date.today() - timedelta(days=3),
                title="Past",
                tss_actual=40.0,
            )
        )
        linked = PlannedWorkout(
            athlete_id=athlete_id,
            planned_day=tomorrow,
            template_id=None,
            estimated_tss=999.0,
            estimated_duration_h=2.0,
            estimated_if=0.9,
            completed_workout_id=workout_id,
        )
        open_plan = PlannedWorkout(
            athlete_id=athlete_id,
            planned_day=tomorrow + timedelta(days=1),
            template_id=None,
            estimated_tss=55.0,
            estimated_duration_h=1.0,
            estimated_if=0.7,
        )
        session.add_all([linked, open_plan])

    pmc = client.get(
        f"/api/athletes/{athlete_id}/pmc",
        headers=headers,
        params={"period": "3m", "forecast_days": 7, "include_planned": "true"},
    )
    assert pmc.status_code == 200, pmc.text
    by_day = {p["day"]: p["tss"] for p in pmc.json()["points"]}
    assert by_day.get(tomorrow.isoformat(), 0) != 999.0
    assert by_day.get((tomorrow + timedelta(days=1)).isoformat()) == 55.0


def test_pmc_includes_planned_from_today(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    today = date.today()
    later = today + timedelta(days=3)
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=uuid.uuid4().int % 2_000_000_000 + 1_000_000,
                athlete_id=athlete_id,
                workout_day=today - timedelta(days=3),
                title="Past",
                tss_actual=40.0,
            )
        )
        session.add_all(
            [
                PlannedWorkout(
                    athlete_id=athlete_id,
                    planned_day=today,
                    template_id=None,
                    estimated_tss=88.0,
                    estimated_duration_h=1.5,
                    estimated_if=0.8,
                ),
                PlannedWorkout(
                    athlete_id=athlete_id,
                    planned_day=later,
                    template_id=None,
                    estimated_tss=66.0,
                    estimated_duration_h=1.0,
                    estimated_if=0.7,
                ),
            ]
        )

    # forecast_days=0 used to null out forecast_start, which silenced every
    # planned workout regardless of include_planned.
    pmc = client.get(
        f"/api/athletes/{athlete_id}/pmc",
        headers=headers,
        params={
            "start": (today - timedelta(days=30)).isoformat(),
            "end": later.isoformat(),
            "forecast_days": 0,
            "include_planned": "true",
        },
    )
    assert pmc.status_code == 200, pmc.text
    by_day = {p["day"]: p["tss"] for p in pmc.json()["points"]}
    assert by_day[today.isoformat()] == 88.0
    assert by_day[later.isoformat()] == 66.0


def test_pmc_planned_today_yields_to_recorded_workout(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    today = date.today()
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=uuid.uuid4().int % 2_000_000_000 + 1_000_000,
                athlete_id=athlete_id,
                workout_day=today,
                title="Ridden",
                completed=True,
                tss_actual=60.0,
            )
        )
        session.add(
            PlannedWorkout(
                athlete_id=athlete_id,
                planned_day=today,
                template_id=None,
                estimated_tss=88.0,
                estimated_duration_h=1.5,
                estimated_if=0.8,
            )
        )

    pmc = client.get(
        f"/api/athletes/{athlete_id}/pmc",
        headers=headers,
        params={"period": "3m", "forecast_days": 7, "include_planned": "true"},
    )
    assert pmc.status_code == 200, pmc.text
    by_day = {p["day"]: p["tss"] for p in pmc.json()["points"]}
    assert by_day[today.isoformat()] == 60.0


def test_power_curve_after_work_drops_power_and_rides(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    day_a = date.today() - timedelta(days=3)
    day_b = date.today() - timedelta(days=2)
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 7_000_000,
        day_a,
        {60: [300.0, 250.0, 200.0], 300: [280.0, 240.0, 190.0]},
    )
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 7_000_000,
        day_b,
        {60: [280.0, 260.0, 150.0], 300: [260.0, 200.0]},
    )

    url = f"/api/athletes/{athlete_id}/power-curve"
    legacy = client.get(url, headers=headers, params={"period": "all", "exclude_outliers": "false"})
    zero = client.get(
        url,
        headers=headers,
        params={"period": "all", "exclude_outliers": "false", "after_kj": 0},
    )
    assert legacy.status_code == 200, legacy.text
    assert zero.content == legacy.content
    assert legacy.json()["max_work"] == 200.0
    assert legacy.json()["history_max_work"] == 200.0

    first = client.get(
        url,
        headers=headers,
        params={"period": "all", "exclude_outliers": "false", "after_kj": 100},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["max_work"] == 200.0
    assert body["history_max_work"] == 200.0
    points = {point["duration_s"]: point for point in body["points"]}
    assert points[60]["max_power"] == 260.0
    assert points[60]["ride_count"] == 2
    assert points[300]["max_power"] == 240.0
    assert points[300]["ride_count"] == 2
    assert all(
        point[key] is None for point in body["points"] for key in ("p50", "p90", "p95", "p99")
    )

    second = client.get(
        url,
        headers=headers,
        params={"period": "all", "exclude_outliers": "false", "after_kj": 200},
    )
    assert second.status_code == 200, second.text
    later_points = {point["duration_s"]: point for point in second.json()["points"]}
    for duration_s, point in later_points.items():
        assert point["max_power"] <= points[duration_s]["max_power"]
        assert point["ride_count"] <= points[duration_s]["ride_count"]
    assert later_points[60]["max_power"] == 200.0
    assert later_points[300]["max_power"] == 190.0
    assert later_points[300]["ride_count"] == 1


def test_power_curve_after_work_drops_history_outliers_at_every_level(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    normal_peaks = ((300.0, 200.0), (310.0, 210.0), (305.0, 205.0), (315.0, 215.0))
    spike_day = date.today() - timedelta(days=1)
    days = [date.today() - timedelta(days=index + 2) for index in range(4)]
    days.append(spike_day)
    for day, peaks in zip(days[:-1], normal_peaks, strict=True):
        _seed_after_work_ride(
            athlete_id,
            uuid.uuid4().int % 2_000_000_000 + 8_700_000,
            day,
            {60: [peaks[0], peaks[1]], 120: [peaks[0] - 10.0, peaks[1] - 10.0]},
        )
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 8_700_000,
        spike_day,
        {60: [1000.0, 900.0], 120: [990.0, 890.0]},
    )
    _add_weight_events(athlete_id, tuple((day, 70.0) for day in days))
    url = f"/api/athletes/{athlete_id}/power-curve"

    fresh = client.get(
        url,
        headers=headers,
        params={"period": "all", "exclude_outliers": "true"},
    )
    fresh_points = {point["duration_s"]: point for point in fresh.json()["points"]}
    assert fresh_points[60]["ride_count"] == 4

    for params in (
        {"after_kj": 100},
        {"after_kj_per_kg": 1.0},
    ):
        response = client.get(
            url,
            headers=headers,
            params={"period": "all", "exclude_outliers": "true", **params},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["excluded_outliers"] > 0
        points = {point["duration_s"]: point for point in body["points"]}
        assert points[60]["ride_count"] == fresh_points[60]["ride_count"]
        assert points[120]["ride_count"] == fresh_points[120]["ride_count"]
        assert points[60]["max_power"] == 215.0
        assert points[60]["best_day"] != spike_day.isoformat()
        assert points[120]["max_power"] == 205.0


def test_power_curve_after_kj_per_kg_uses_each_rides_weight(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    heavy_day = date.today() - timedelta(days=4)
    light_day = date.today() - timedelta(days=3)
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 8_000_000,
        heavy_day,
        {60: [300.0, 200.0]},
    )
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 8_000_000,
        light_day,
        {60: [250.0, 100.0]},
    )
    _add_weight_events(athlete_id, ((heavy_day, 80.0), (light_day, 40.0)))

    response = client.get(
        f"/api/athletes/{athlete_id}/power-curve",
        headers=headers,
        params={
            "period": "all",
            "exclude_outliers": "false",
            "after_kj_per_kg": 1.0,
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    points = {point["duration_s"]: point for point in body["points"]}
    # 80 kg -> step 1 (200 W), 40 kg -> step 0 (250 W).
    assert points[60]["max_power"] == 250.0
    assert points[60]["ride_count"] == 2
    assert body["max_work"] == pytest.approx(100.0 / 40.0)


def test_durability_kj_per_kg_and_per_kg_use_ride_weights(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    heavy_day = date.today() - timedelta(days=4)
    light_day = date.today() - timedelta(days=3)
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 8_500_000,
        heavy_day,
        {60: [300.0, 200.0, 150.0, 120.0, 100.0, 90.0, 80.0]},
    )
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 8_500_000,
        light_day,
        {60: [250.0, 210.0, 180.0, 160.0, 140.0, 130.0, 120.0]},
    )
    _add_weight_events(athlete_id, ((heavy_day, 80.0), (light_day, 40.0)))

    response = client.get(
        f"/api/athletes/{athlete_id}/durability",
        headers=headers,
        params={
            "period": "all",
            "work_unit": "kj_per_kg",
            "per_kg": "true",
            "exclude_outliers": "false",
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["work_unit"] == "kj_per_kg"
    # Longest list is 6 * 100 kJ; divided by the 40 kg ride.
    assert body["max_work"] == pytest.approx(600.0 / 40.0)
    assert [level["after"] for level in body["levels"]] == [0.0, 5.0, 10.0, 15.0]
    level_zero = body["levels"][0]["points"][0]
    assert level_zero["max_power"] == pytest.approx(250.0 / 40.0)
    level_15 = body["levels"][3]["points"][0]
    assert level_15["max_power"] == pytest.approx(120.0 / 40.0)


def test_power_curve_after_work_rejects_invalid_parameters(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    url = f"/api/athletes/{athlete_id}/power-curve"
    cases = (
        {"after_kj": 150},
        {"after_kj": -100},
        {"after_kj_per_kg": -1.0},
        {"after_kj_per_kg": float("nan")},
        {"after_kj_per_kg": float("inf")},
        {"after_kj_per_kg": 1e308},
        {"after_kj": 100, "after_kj_per_kg": 1.0},
    )
    for params in cases:
        response = client.get(url, headers=headers, params=params)
        assert response.status_code == 422, (params, response.text)


def test_per_kg_curve_uses_history_weight_outside_window(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    old_day = date.today() - timedelta(days=200)
    recent_day = date.today() - timedelta(days=5)
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 7_000_000,
        old_day,
        {60: [200.0, 150.0, 100.0]},
    )
    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 7_100_000,
        recent_day,
        {60: [160.0, 120.0]},
    )
    _add_weight_events(athlete_id, ((old_day, 60.0), (recent_day, 80.0)))

    response = client.get(
        f"/api/athletes/{athlete_id}/power-curve",
        headers=headers,
        params={
            "period": "3m",
            "per_kg": "true",
            "after_kj_per_kg": 0,
            "exclude_outliers": "false",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["max_work"] == pytest.approx(100.0 / 80.0)
    # The older ride reached 200 kJ at 60 kg, beyond the 3-month window.
    assert body["history_max_work"] == pytest.approx(200.0 / 60.0)


def test_workout_power_curve_after_work_and_total_work(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    workout_id = uuid.uuid4().int % 2_000_000_000 + 9_000_000
    _seed_after_work_ride(
        athlete_id,
        workout_id,
        date.today() - timedelta(days=1),
        {60: [300.0, 220.0, 180.0], 300: [280.0, 200.0]},
    )
    url = f"/api/workouts/{workout_id}/power-curve"

    legacy = client.get(url, headers=headers)
    assert legacy.status_code == 200, legacy.text
    assert legacy.json()["total_work"] == 200.0

    response = client.get(url, headers=headers, params={"after_kj": 100})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_work"] == 200.0
    points = {point["duration_s"]: point for point in body["points"]}
    assert points[60]["max_power"] == 220.0
    assert points[300]["max_power"] == 200.0

    invalid = client.get(url, headers=headers, params={"after_kj": 100, "after_kj_per_kg": 1.0})
    assert invalid.status_code == 422


def test_durability_level_zero_matches_power_curve_ftp_and_map(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    day = date.today() - timedelta(days=2)
    step_lists = {}
    for duration_s, start in (
        (60, 450.0),
        (180, 380.0),
        (300, 340.0),
        (600, 310.0),
        (1200, 290.0),
        (1800, 270.0),
    ):
        step_lists[duration_s] = [start - index * 5.0 for index in range(13)]
    step_lists[3600] = [250.0]
    workout_id = uuid.uuid4().int % 2_000_000_000 + 9_500_000
    _seed_after_work_ride(athlete_id, workout_id, day, step_lists)

    params = {"period": "all", "exclude_outliers": "false"}
    curve = client.get(f"/api/athletes/{athlete_id}/power-curve", headers=headers, params=params)
    ftp = client.get(f"/api/athletes/{athlete_id}/ftp", headers=headers, params=params)
    map_resp = client.get(f"/api/athletes/{athlete_id}/map", headers=headers, params=params)
    durability = client.get(
        f"/api/athletes/{athlete_id}/durability", headers=headers, params=params
    )
    assert durability.status_code == 200, durability.text
    body = durability.json()
    assert body["work_unit"] == "kj"
    assert [level["after"] for level in body["levels"]] == [0.0, 500.0, 1000.0]
    assert body["max_work"] == 1200.0

    level_zero = body["levels"][0]
    curve_by_duration = {point["duration_s"]: point for point in curve.json()["points"]}
    zero_by_duration = {point["duration_s"]: point for point in level_zero["points"]}
    assert set(zero_by_duration) == set(curve_by_duration)
    for duration_s, point in zero_by_duration.items():
        assert point["max_power"] == curve_by_duration[duration_s]["max_power"]
        assert point["best_day"] == curve_by_duration[duration_s]["best_day"]
    assert level_zero["ftp"]["ftp_20min"] == ftp.json()["ftp_20min"]
    assert level_zero["ftp"]["ftp_60min"] == ftp.json()["ftp_60min"]
    assert level_zero["ftp"]["ftp_cp2"] == ftp.json()["ftp_cp2"]
    assert level_zero["ftp"]["ftp_cp3"] == ftp.json()["ftp_cp3"]
    assert level_zero["map"]["map_power"] == map_resp.json()["map_power"]
    assert level_zero["map"]["fit_points"] == map_resp.json()["fit_points"]

    # 3600 s is missing after 500 kJ, so the 60-minute FTP method is null.
    level_500 = body["levels"][1]
    assert all(point["duration_s"] != 3600 for point in level_500["points"])
    assert level_500["ftp"]["ftp_60min"] is None
    assert level_500["ftp"]["ftp_20min"] is not None


def test_durability_uses_fresh_rows_until_after_work_backfill(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    day = date.today() - timedelta(days=2)
    peaks = ((60, 450.0), (300, 340.0), (600, 310.0), (1200, 290.0), (3600, 250.0))
    _seed_power_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 9_600_000,
        day,
        peaks,
    )
    url = f"/api/athletes/{athlete_id}/durability"
    params = {"period": "all", "exclude_outliers": "false"}

    response = client.get(url, headers=headers, params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ride_count"] == 1
    assert body["max_work"] == 0
    assert [level["after"] for level in body["levels"]] == [0.0]
    fresh = body["levels"][0]
    assert fresh["ride_count"] == 1
    assert [(point["duration_s"], point["max_power"]) for point in fresh["points"]] == list(peaks)

    _seed_after_work_ride(
        athlete_id,
        uuid.uuid4().int % 2_000_000_000 + 9_600_000,
        day - timedelta(days=1),
        {60: [400.0] * 6, 300: [350.0] * 6},
    )
    response = client.get(url, headers=headers, params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert [level["after"] for level in body["levels"]] == [0.0, 500.0]
    assert body["levels"][0]["ride_count"] == 2
    assert body["levels"][1]["ride_count"] == 1
    assert [(point["duration_s"], point["max_power"]) for point in body["levels"][1]["points"]] == [
        (60, 400.0),
        (300, 350.0),
    ]
