from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from trainhard.analytics import NBINS, compute_w_prime_balance, fit_capacity_model
from trainhard_hub.domain.athletes.physiology import MAX_TRACK_DURATION_S, power_from_track
from trainhard_hub.infrastructure.database.models import (
    AthleteThresholdEvent,
    Ride,
    RidePowerCurve,
    RidePowerCurveAfterWork,
    Workout,
    WorkoutFile,
)
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.interfaces.http.deps import get_fit_storage


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _owned_id(client: TestClient, user: dict[str, str]) -> uuid.UUID:
    response = client.get("/api/users/me", headers=_headers(user))
    assert response.status_code == 200
    return uuid.UUID(response.json()["owned_athlete_id"])


def _power_values() -> tuple[np.ndarray, np.ndarray]:
    durations = np.array(
        [1, 5, 10, 20, 30, 60, 120, 180, 240, 300, 360, 420, 600, 1200, 1800, 3600],
        dtype=float,
    )
    cp = 300.0
    w_prime = 20_000.0
    p_max = 1000.0
    fade = 25.0 * np.maximum(0.0, np.log(durations / 1800.0))
    ceiling = p_max - cp
    w_eff = w_prime * (-np.expm1(-durations * ceiling / w_prime))
    return durations, np.maximum(0.0, cp + w_eff / durations - fade)


def _seed_capacity_ride(
    athlete_id: uuid.UUID,
    *,
    workout_id: int | None = None,
    day: date | None = None,
    with_track: bool = False,
) -> tuple[int, date]:
    workout_id = workout_id or uuid.uuid4().int % 2_000_000_000 + 1_000_000
    day = day or date.today() - timedelta(days=2)
    durations, powers = _power_values()
    track_power = np.concatenate([np.full(60, 100.0), np.full(120, 400.0), np.full(60, 100.0)])
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=athlete_id,
                workout_day=day,
                title="Physiology ride",
                sport="Bike",
                completed=True,
            )
        )
        session.flush()
        ride = Ride(
            workout_id=workout_id,
            sport="cycling",
            track=(
                {
                    "points": [
                        {"t": float(index), "power": float(power)}
                        for index, power in enumerate(track_power)
                    ],
                    "laps": [],
                    "has_gps": False,
                    "bounds": None,
                    "available_metrics": ["power"],
                }
                if with_track
                else None
            ),
        )
        session.add(ride)
        session.flush()
        histogram = [0] * NBINS
        histogram[25] = 8
        for duration, power in zip(durations, powers, strict=True):
            values = [float(power * (1.0 - 0.008 * index)) for index in range(31)]
            session.add(
                RidePowerCurve(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=int(duration),
                    max_power=float(power),
                    samples_count=int(duration),
                    histogram=histogram,
                )
            )
            session.add(
                RidePowerCurveAfterWork(
                    ride_id=ride.id,
                    workout_id=workout_id,
                    duration_s=int(duration),
                    max_power_by_step=values,
                )
            )
        session.add(
            AthleteThresholdEvent(
                athlete_id=athlete_id,
                metric="weight_kg",
                value=70.0,
                source="manual",
                effective_on=day - timedelta(days=30),
            )
        )
    return workout_id, day


def _lab_payload(test_type: str) -> dict:
    if test_type == "lactate_step":
        return {
            "tested_on": date.today().isoformat(),
            "test_type": test_type,
            "protocol": "six-stage",
            "stages": [
                {"power_watts": power, "lactate_mmol_l": lactate, "duration_s": 180}
                for power, lactate in zip(
                    (80, 130, 180, 230, 280, 330),
                    (1.1, 1.2, 1.5, 2.2, 3.5, 6.0),
                    strict=True,
                )
            ],
            "sprint_power_watts": 1000.0,
            "sprint_duration_s": 15.0,
            "sprint_delta_lactate_mmol_l": 5.75,
            "notes": "synthetic",
        }
    return {
        "tested_on": date.today().isoformat(),
        "test_type": test_type,
        "protocol": "ramp",
        "stages": [
            {"power_watts": power, "vo2_ml_min": 350.0 + 10.8 * power} for power in (100, 200, 300)
        ],
        "vo2_max_ml_min": 350.0 + 10.8 * 360.0,
        "notes": "synthetic",
    }


def _post_lab(client: TestClient, athlete_id: uuid.UUID, user: dict[str, str], test_type: str):
    return client.post(
        f"/api/athletes/{athlete_id}/lab-tests",
        headers=_headers(user),
        json=_lab_payload(test_type),
    )


def test_lab_test_crud_validation_and_access(
    client: TestClient,
    registered_user: dict[str, str],
    make_user,
) -> None:
    athlete_id = _owned_id(client, registered_user)
    lactate = _post_lab(client, athlete_id, registered_user, "lactate_step")
    cpet = _post_lab(client, athlete_id, registered_user, "cpet")
    assert lactate.status_code == 201, lactate.text
    assert cpet.status_code == 201, cpet.text

    listed = client.get(f"/api/athletes/{athlete_id}/lab-tests", headers=_headers(registered_user))
    assert listed.status_code == 200
    assert [row["test_type"] for row in listed.json()] == ["cpet", "lactate_step"]
    assert len(listed.json()[0]["stages"]) == 3

    invalid_payloads = [
        {"tested_on": date.today().isoformat(), "test_type": "lactate_step", "stages": []},
        {
            "tested_on": date.today().isoformat(),
            "test_type": "lactate_step",
            "stages": [{"power_watts": 0, "lactate_mmol_l": 1.0}],
            "sprint_delta_lactate_mmol_l": 2.0,
        },
        {**_lab_payload("cpet"), "sprint_duration_s": 15.0},
        {**_lab_payload("lactate_step"), "vo2_max_ml_min": 4000.0},
        {
            "tested_on": date.today().isoformat(),
            "test_type": "cpet",
            "stages": [{"power_watts": 100, "vo2_ml_min": 1000, "duration_s": 20}],
        },
    ]
    for payload in invalid_payloads:
        response = client.post(
            f"/api/athletes/{athlete_id}/lab-tests",
            headers=_headers(registered_user),
            json=payload,
        )
        assert response.status_code == 422, response.text

    outsider = make_user(role="athlete")
    forbidden = client.get(f"/api/athletes/{athlete_id}/lab-tests", headers=_headers(outsider))
    assert forbidden.status_code == 403
    other_id = _owned_id(client, outsider)
    wrong_athlete = client.delete(
        f"/api/athletes/{other_id}/lab-tests/{lactate.json()['id']}",
        headers=_headers(outsider),
    )
    assert wrong_athlete.status_code == 404

    for row in (lactate, cpet):
        deleted = client.delete(
            f"/api/athletes/{athlete_id}/lab-tests/{row.json()['id']}",
            headers=_headers(registered_user),
        )
        assert deleted.status_code == 204
    assert (
        client.get(
            f"/api/athletes/{athlete_id}/lab-tests", headers=_headers(registered_user)
        ).json()
        == []
    )


def test_physiology_model_levels_durability_and_lab_reversion(
    client: TestClient,
    registered_user: dict[str, str],
    make_user,
) -> None:
    athlete_id = _owned_id(client, registered_user)
    headers = _headers(registered_user)
    empty = client.get(f"/api/athletes/{athlete_id}/physiology-model", headers=headers)
    assert empty.status_code == 200
    assert empty.json()["available"] is False
    assert empty.json()["profile"] is None
    assert empty.json()["warnings"] == [
        "At least 3 power-curve durations are needed to fit the capacity model."
    ]

    _seed_capacity_ride(athlete_id)
    level1 = client.get(
        f"/api/athletes/{athlete_id}/physiology-model",
        headers=headers,
        params={"period": "all", "exclude_outliers": "false"},
    )
    assert level1.status_code == 200, level1.text
    body = level1.json()
    assert body["available"] is True
    assert body["profile"]["calibration_level"] == 1
    assert len(body["decomposition"]) == 35
    assert body["profile"]["durability"] is not None
    assert len(body["durability_curves"]) == 3
    assert all(len(curve["points"]) == 35 for curve in body["durability_curves"])

    threshold = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "lt1_watts": 240.0,
            "lt2_watts": 290.0,
            "threshold_effective_on": date.today().isoformat(),
        },
    )
    assert threshold.status_code == 200, threshold.text
    level2 = client.get(
        f"/api/athletes/{athlete_id}/physiology-model",
        headers=headers,
        params={"period": "all", "exclude_outliers": "false"},
    )
    assert level2.json()["profile"]["calibration_level"] == 2
    assert level2.json()["profile"]["calibration_label"] == "Threshold-anchored"
    assert level2.json()["profile"]["lt1"]["source"] == "measured"
    assert level2.json()["profile"]["lt2"]["source"] == "measured"

    lactate = _post_lab(client, athlete_id, registered_user, "lactate_step")
    cpet = _post_lab(client, athlete_id, registered_user, "cpet")
    assert lactate.status_code == 201
    assert cpet.status_code == 201
    level3 = client.get(
        f"/api/athletes/{athlete_id}/physiology-model",
        headers=headers,
        params={"period": "all", "exclude_outliers": "false"},
    )
    assert level3.status_code == 200, level3.text
    assert level3.json()["profile"]["calibration_level"] == 3
    assert level3.json()["profile"]["calibration_label"] == "Lab-calibrated"
    assert {row["test_type"] for row in level3.json()["active_lab_tests"]} == {
        "lactate_step",
        "cpet",
    }

    for row in (lactate, cpet):
        assert (
            client.delete(
                f"/api/athletes/{athlete_id}/lab-tests/{row.json()['id']}", headers=headers
            ).status_code
            == 204
        )
    reverted = client.get(
        f"/api/athletes/{athlete_id}/physiology-model",
        headers=headers,
        params={"period": "all", "exclude_outliers": "false"},
    )
    assert reverted.json()["profile"]["calibration_level"] == 2

    outsider = make_user(role="athlete")
    assert (
        client.get(
            f"/api/athletes/{athlete_id}/physiology-model", headers=_headers(outsider)
        ).status_code
        == 403
    )


def test_w_prime_balance_cached_track_and_unavailable(
    client: TestClient,
    registered_user: dict[str, str],
    make_user,
) -> None:
    athlete_id = _owned_id(client, registered_user)
    workout_id, _day = _seed_capacity_ride(athlete_id, with_track=True)
    headers = _headers(registered_user)
    response = client.get(
        f"/api/workouts/{workout_id}/w-prime-balance",
        headers=headers,
        params={"max_points": 50},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["available"] is True
    assert body["calibration_level"] == 1
    work = body["domain_work"]
    assert work["moderate_kj"] + work["heavy_kj"] + work["severe_kj"] == pytest.approx(
        work["total_kj"]
    )
    assert len(body["points"]) == 50
    assert body["min_w_prime_bal_kj"] <= body["initial_w_prime_kj"]

    with session_scope() as session:
        empty_id = uuid.uuid4().int % 2_000_000_000 + 1_000_000
        session.add(
            Workout(
                workout_id=empty_id,
                athlete_id=athlete_id,
                workout_day=date.today(),
                completed=True,
            )
        )
        session.flush()
        session.add(Ride(workout_id=empty_id, sport="cycling", track=None))
    unavailable = client.get(f"/api/workouts/{empty_id}/w-prime-balance", headers=headers)
    assert unavailable.status_code == 200
    assert unavailable.json()["available"] is False

    outsider = make_user(role="athlete")
    assert (
        client.get(
            f"/api/workouts/{workout_id}/w-prime-balance", headers=_headers(outsider)
        ).status_code
        == 403
    )


def test_track_pause_has_no_phantom_work_and_recovers_w_prime() -> None:
    profile = fit_capacity_model(*_power_values())
    profile = replace(profile, cp=replace(profile.cp, value=250.0))
    power = power_from_track(
        {"points": [{"t": 0.0, "power": 300.0}, {"t": 1800.0, "power": 300.0}]}
    )

    assert power.shape == (1801,)
    assert power[0] == power[-1] == 300.0
    assert np.count_nonzero(power[1:-1]) == 0
    assert float(power.sum() / 1000.0) == pytest.approx(0.6)
    balance, _ = compute_w_prime_balance(power, profile, fatigue_aware=False)
    assert balance[0] < profile.w_prime_kj.value * 1000.0
    assert balance[1000] > balance[0]


def test_corrupted_track_span_is_unavailable_without_allocating(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    workout_id, _day = _seed_capacity_ride(athlete_id, with_track=True)
    with session_scope() as session:
        ride = session.scalar(select(Ride).where(Ride.workout_id == workout_id))
        assert ride is not None
        ride.track = {
            "points": [
                {"t": 0.0, "power": 300.0},
                {"t": float(MAX_TRACK_DURATION_S + 1), "power": 300.0},
            ]
        }
    response = client.get(
        f"/api/workouts/{workout_id}/w-prime-balance",
        headers=_headers(registered_user),
    )
    assert response.status_code == 200, response.text
    assert response.json()["available"] is False


def test_inverted_historical_thresholds_warn_on_both_endpoints(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    workout_id, _day = _seed_capacity_ride(athlete_id, with_track=True)
    today = date.today()
    with session_scope() as session:
        session.add(
            AthleteThresholdEvent(
                athlete_id=athlete_id,
                metric="lt1_watts",
                value=290.0,
                source="manual",
                effective_on=today - timedelta(days=10),
            )
        )
        session.add(
            AthleteThresholdEvent(
                athlete_id=athlete_id,
                metric="lt2_watts",
                value=270.0,
                source="manual",
                effective_on=today - timedelta(days=5),
            )
        )
    headers = _headers(registered_user)
    warning = "Ignored inconsistent historical thresholds where T1 >= T2."
    model = client.get(
        f"/api/athletes/{athlete_id}/physiology-model",
        headers=headers,
        params={"period": "all", "exclude_outliers": "false"},
    )
    assert model.status_code == 200, model.text
    assert model.json()["available"] is True
    assert warning in model.json()["warnings"]

    ride = client.get(f"/api/workouts/{workout_id}/w-prime-balance", headers=headers)
    assert ride.status_code == 200, ride.text
    assert ride.json()["available"] is True
    assert warning in ride.json()["warnings"]


def _gpx_power(samples: list[float]) -> bytes:
    start = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)
    points: list[str] = []
    for index, watts in enumerate(samples):
        stamp = (start + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        points.append(
            "<trkpt lat='45.0' lon='5.0'>"
            f"<ele>100</ele><time>{stamp}</time><power>{watts}</power>"
            "</trkpt>"
        )
    body = "".join(points)
    return (
        f"<?xml version='1.0'?><gpx version='1.1'><trk><trkseg>{body}</trkseg></trk></gpx>"
    ).encode()


def test_track_cache_miss_uses_injected_storage(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = _owned_id(client, registered_user)
    workout_id, _day = _seed_capacity_ride(athlete_id)
    data = _gpx_power([100.0, 200.0, 300.0])
    with session_scope() as session:
        ride = session.scalar(select(Ride).where(Ride.workout_id == workout_id))
        assert ride is not None
        workout_file = WorkoutFile(
            workout_id=workout_id,
            file_id="fallback-gpx",
            storage_backend="db",
            content=None,
        )
        session.add(workout_file)
        session.flush()
        file_id = workout_file.id
        ride.workout_file_id = file_id
        ride.track = None

    class Storage:
        def __init__(self) -> None:
            self.calls: list[int] = []

        def get(self, workout_file: WorkoutFile) -> bytes:
            self.calls.append(workout_file.id)
            return data

    storage = Storage()
    client.app.dependency_overrides[get_fit_storage] = lambda: storage
    try:
        response = client.get(
            f"/api/workouts/{workout_id}/w-prime-balance",
            headers=_headers(registered_user),
        )
    finally:
        client.app.dependency_overrides.clear()

    assert response.status_code == 200, response.text
    assert response.json()["available"] is True
    assert response.json()["domain_work"]["total_kj"] > 0
    assert storage.calls == [file_id]
