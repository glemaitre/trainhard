from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from trainhard_hub.infrastructure.database.models import Ride, RideDetectedLap, Workout, WorkoutFile
from trainhard_hub.infrastructure.database.session import session_scope


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def test_track_rejects_unbounded_max_points(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    rejected = client.get("/api/workouts/1/track?max_points=10000000", headers=headers)
    assert rejected.status_code == 422


def test_workout_detail_includes_weight_on_workout_day(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date(2026, 8, 23),
                title="Weighted ride",
            )
        )

    detail = client.get(f"/api/workouts/{workout_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["weight_kg"] is None

    for effective_on, value in (("2026-08-01", 70), ("2026-09-01", 72)):
        updated = client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={
                "weight_kg": value,
                "weight_source": "manual",
                "threshold_effective_on": effective_on,
            },
        )
        assert updated.status_code == 200, updated.text

    detail = client.get(f"/api/workouts/{workout_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["weight_kg"] == 70.0


def test_patch_workout_description_and_template(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    template = templates[0]
    workout_id = uuid.uuid4().int % 10**9

    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date(2026, 8, 27),
                title="Outdoor ride",
                description="Old notes",
                completed=True,
            )
        )

    patched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={
            "title": "  Tuesday endurance  ",
            "description": "  Hold Z2.  ",
            "template_id": template["template_id"],
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["title"] == "Tuesday endurance"
    assert body["description"] == "Hold Z2."
    assert body["template_id"] == template["template_id"]
    assert body["template_name"] == template["name"]
    assert body["template_group"] == template["group"]

    cleared = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"title": "   ", "description": "   ", "template_id": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["title"] is None
    assert cleared.json()["description"] is None
    assert cleared.json()["template_id"] is None
    assert cleared.json()["template_name"] is None


def test_patch_workout_rejects_unknown_template(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                completed=True,
            )
        )

    missing = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"template_id": "does-not-exist"},
    )
    assert missing.status_code == 400
    assert "does-not-exist" in missing.json()["detail"]


def test_get_workout_falls_back_to_linked_plan_template(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    template = templates[0]
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
            )
        )
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text

    detail = client.get(f"/api/workouts/{workout_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["template_id"] == template["template_id"]
    assert detail.json()["template_name"] == template["name"]
    assert detail.json()["template_group"] == template["group"]
    assert detail.json()["planned_workout_id"] == planned.json()["id"]


def test_patch_workout_template_rejected_when_linked(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    template = templates[0]
    other = next(row for row in templates if row["template_id"] != template["template_id"])
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
                template_id=other["template_id"],
            )
        )
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text

    detail = client.get(f"/api/workouts/{workout_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["template_id"] == template["template_id"]
    assert detail.json()["planned_workout_id"] == planned.json()["id"]

    rejected = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"template_id": other["template_id"]},
    )
    assert rejected.status_code == 409
    notes = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"title": "Done ride", "description": "Felt good."},
    )
    assert notes.status_code == 200, notes.text
    assert notes.json()["title"] == "Done ride"
    assert notes.json()["description"] == "Felt good."
    assert notes.json()["template_id"] == template["template_id"]


def test_patch_workout_access(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                completed=True,
            )
        )

    missing = client.patch(
        "/api/workouts/999999999",
        headers=headers,
        json={"description": "nope"},
    )
    assert missing.status_code == 404

    intruder = make_user(role="athlete")
    forbidden = client.patch(
        f"/api/workouts/{workout_id}",
        headers={"Authorization": f"Bearer {intruder['token']}"},
        json={"description": "stolen"},
    )
    assert forbidden.status_code == 403


def test_delete_workout(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date(2026, 8, 27),
                title="Outdoor ride",
                completed=True,
            )
        )

    deleted = client.delete(f"/api/workouts/{workout_id}", headers=headers)
    assert deleted.status_code == 204, deleted.text
    missing = client.get(f"/api/workouts/{workout_id}", headers=headers)
    assert missing.status_code == 404


def test_delete_workout_unlinks_plan(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": templates[0]["template_id"], "planned_day": date.today().isoformat()},
    )
    assert planned.status_code == 200, planned.text
    planned_id = planned.json()["id"]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
            )
        )
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["completed_workout_id"] == workout_id

    deleted = client.delete(f"/api/workouts/{workout_id}", headers=headers)
    assert deleted.status_code == 204, deleted.text

    remaining = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert remaining.status_code == 200, remaining.text
    assert remaining.json()["completed_workout_id"] is None


def test_delete_workout_access(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                completed=True,
            )
        )

    missing = client.delete("/api/workouts/999999999", headers=headers)
    assert missing.status_code == 404

    intruder = make_user(role="athlete")
    forbidden = client.delete(
        f"/api/workouts/{workout_id}",
        headers={"Authorization": f"Bearer {intruder['token']}"},
    )
    assert forbidden.status_code == 403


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


def test_track_aligns_linked_block_layout(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    ftp = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"ftp_watts": 200, "ftp_source": "manual", "threshold_effective_on": today},
    )
    assert ftp.status_code == 200, ftp.text

    layout = {
        "nodes": [
            {
                "type": "step",
                "end": {"kind": "time", "duration_s": 8},
                "power": {"basis": "ftp", "value": 1.4},
                "cadence": None,
            },
            {
                "type": "step",
                "end": {"kind": "time", "duration_s": 8},
                "power": {"basis": "ftp", "value": 0.7},
                "cadence": None,
            },
        ],
        "duration_behavior": "fill",
        "default_power": {"basis": "ftp", "value": 0.55},
    }
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Short intervals",
            "block_layout": layout,
            "total_duration_s": 16,
        },
    )
    assert planned.status_code == 200, planned.text

    offset = 12
    samples = [100.0] * offset + [280.0] * 8 + [140.0] * 8 + [100.0] * 6
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
            )
        )
        session.flush()
        session.add(
            WorkoutFile(
                workout_id=workout_id,
                file_id="gpx-1",
                file_name="ride.gpx",
                content=_gpx_power(samples),
            )
        )

    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text

    track = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    body = track.json()
    assert body["layout_matched"] is True
    assert body["layout_offset_s"] == offset
    assert body["layout_match_score"] > 0.9
    assert body["layout_default_power_watts"] == pytest.approx(110.0)
    detected = body["detected_laps"]
    assert [row["lap_index"] for row in detected] == [0, 1, 2, 3]
    assert [(row["start_t"], row["end_t"]) for row in detected] == [
        (0.0, 12.0),
        (12.0, 20.0),
        (20.0, 28.0),
        (28.0, 34.0),
    ]
    # Only the two middle windows come from a prescribed step.
    assert [row["step_group"] for row in detected] == [None, 0, 1, None]
    assert [row["total_elapsed_time_s"] for row in detected] == [12.0, 8.0, 8.0, 6.0]
    assert [row["avg_power"] for row in detected] == [100.0, 280.0, 140.0, 100.0]

    again = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert again.status_code == 200, again.text
    assert again.json()["detected_laps"] == detected


def _interval_layout() -> dict:
    return {
        "nodes": [
            {
                "type": "step",
                "end": {"kind": "time", "duration_s": 8},
                "power": {"basis": "ftp", "value": 1.4},
                "cadence": None,
            },
            {
                "type": "step",
                "end": {"kind": "time", "duration_s": 8},
                "power": {"basis": "ftp", "value": 0.7},
                "cadence": None,
            },
        ],
        "duration_behavior": "fill",
        "default_power": {"basis": "ftp", "value": 0.55},
    }


def _interval_samples() -> list[float]:
    return [100.0] * 12 + [280.0] * 8 + [140.0] * 8 + [100.0] * 6


def _seed_gpx_workout(athlete_id: str, samples: list[float]) -> int:
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
            )
        )
        session.flush()
        session.add(
            WorkoutFile(
                workout_id=workout_id,
                file_id="gpx-1",
                file_name="ride.gpx",
                content=_gpx_power(samples),
            )
        )
    return workout_id


def test_default_track_uses_cache_without_storage_or_parse(
    client: TestClient,
    registered_user: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = _seed_gpx_workout(athlete_id, _interval_samples())
    first = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert first.status_code == 200, first.text

    def fail_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("a cached default track must not read or parse the workout file")

    monkeypatch.setattr(
        "trainhard_hub.infrastructure.storage.ConfiguredFitFileStorage.get", fail_read
    )
    monkeypatch.setattr(
        "trainhard_hub.interfaces.http.routers.workouts.parse_activity_in_process", fail_read
    )

    second = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert second.status_code == 200, second.text
    assert second.json() == first.json()

    from trainhard_hub.domain.workouts.align import persist_detected_intervals_from_file

    with session_scope() as session:
        workout = session.get(Workout, workout_id)
        assert workout is not None
        assert persist_detected_intervals_from_file(session, workout) is not None


def test_track_does_not_use_cache_from_another_workout_file(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    workout_id = uuid.uuid4().int % 10**9
    first_content = _gpx_power([100.0] * 60)
    second_content = _gpx_power([200.0] * 60)

    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
            )
        )
        session.flush()
        first = WorkoutFile(workout_id=workout_id, file_id="first", content=first_content)
        second = WorkoutFile(workout_id=workout_id, file_id="second", content=second_content)
        session.add_all([first, second])
        session.flush()

        from trainhard.io import parse_activity_from_bytes
        from trainhard_hub.domain.ingest.sync import store_parsed_ride

        store_parsed_ride(session, workout_id, second.id, parse_activity_from_bytes(second_content))

    response = client.get(f"/api/workouts/{workout_id}/track", headers=headers)

    assert response.status_code == 200, response.text
    assert {point["power"] for point in response.json()["points"]} == {100.0}


def _ride_detected(workout_id: int) -> tuple[Ride, list[RideDetectedLap]]:
    with session_scope() as session:
        ride = session.scalar(select(Ride).where(Ride.workout_id == workout_id))
        assert ride is not None
        laps = list(
            session.scalars(
                select(RideDetectedLap)
                .where(RideDetectedLap.ride_id == ride.id)
                .order_by(RideDetectedLap.lap_index)
            ).all()
        )
        session.expunge(ride)
        for lap in laps:
            session.expunge(lap)
        return ride, laps


def test_link_persists_detected_laps_without_track(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    ftp = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"ftp_watts": 200, "ftp_source": "manual", "threshold_effective_on": today},
    )
    assert ftp.status_code == 200, ftp.text
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Short intervals",
            "block_layout": _interval_layout(),
            "total_duration_s": 16,
        },
    )
    assert planned.status_code == 200, planned.text
    workout_id = _seed_gpx_workout(athlete_id, _interval_samples())

    track = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    assert track.json()["layout_matched"] is False
    assert track.json()["detected_laps"] == []
    ride, laps = _ride_detected(workout_id)
    assert ride.layout_matched is False
    assert laps == []

    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    ride, laps = _ride_detected(workout_id)
    assert ride.layout_matched is True
    assert ride.layout_offset_s == 12
    assert [row.avg_power for row in laps] == [100.0, 280.0, 140.0, 100.0]


def test_unlink_clears_detected_laps(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    ftp = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"ftp_watts": 200, "ftp_source": "manual", "threshold_effective_on": today},
    )
    assert ftp.status_code == 200, ftp.text
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Short intervals",
            "block_layout": _interval_layout(),
            "total_duration_s": 16,
        },
    )
    assert planned.status_code == 200, planned.text
    workout_id = _seed_gpx_workout(athlete_id, _interval_samples())
    planned_id = planned.json()["id"]
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    _, laps = _ride_detected(workout_id)
    assert len(laps) == 4

    unlinked = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
        headers=headers,
    )
    assert unlinked.status_code == 200, unlinked.text
    ride, laps = _ride_detected(workout_id)
    assert ride.layout_matched is False
    assert laps == []


def test_patch_template_refreshes_detected_fingerprint(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    first, second = templates[0], templates[1]
    workout_id = _seed_gpx_workout(athlete_id, _interval_samples())
    opened = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert opened.status_code == 200, opened.text
    ride, _ = _ride_detected(workout_id)
    empty_fingerprint = ride.layout_fingerprint

    patched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"template_id": first["template_id"]},
    )
    assert patched.status_code == 200, patched.text
    ride, _ = _ride_detected(workout_id)
    assert ride.layout_matched is not None
    assert ride.layout_fingerprint != empty_fingerprint
    first_fingerprint = ride.layout_fingerprint

    switched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"template_id": second["template_id"]},
    )
    assert switched.status_code == 200, switched.text
    ride, _ = _ride_detected(workout_id)
    assert ride.layout_fingerprint != first_fingerprint


def _layout_shape(block_layout: dict) -> list[tuple[int, float]]:
    return [(node["end"]["duration_s"], node["power"]["value"]) for node in block_layout["nodes"]]


def test_patch_workout_block_layout_overrides_catalog(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    template = client.get("/api/workout-templates", headers=headers).json()[0]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
                template_id=template["template_id"],
            )
        )

    detail = client.get(f"/api/workouts/{workout_id}", headers=headers).json()
    assert detail["block_layout_overridden"] is False
    assert detail["block_layout"] == template["block_layout"]

    patched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": _interval_layout()},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["block_layout_overridden"] is True
    assert _layout_shape(patched.json()["block_layout"]) == [(8, 1.4), (8, 0.7)]
    assert patched.json()["template_id"] == template["template_id"]

    cleared = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["block_layout_overridden"] is False
    assert cleared.json()["block_layout"] == template["block_layout"]


def test_patch_workout_template_drops_stale_layout_override(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers).json()
    first, second = templates[0], templates[1]
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
                template_id=first["template_id"],
            )
        )

    overridden = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": _interval_layout()},
    )
    assert overridden.status_code == 200, overridden.text
    assert overridden.json()["block_layout_overridden"] is True

    switched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"template_id": second["template_id"]},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["block_layout_overridden"] is False
    assert switched.json()["block_layout"] == second["block_layout"]

    # A layout sent alongside the ride type is the athlete's own, so it stays.
    together = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"template_id": first["template_id"], "block_layout": _interval_layout()},
    )
    assert together.status_code == 200, together.text
    assert together.json()["block_layout_overridden"] is True
    assert _layout_shape(together.json()["block_layout"]) == [(8, 1.4), (8, 0.7)]

    # Clearing the ride type leaves nothing to align against, so the layout stays.
    untagged = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"template_id": None},
    )
    assert untagged.status_code == 200, untagged.text
    assert untagged.json()["template_id"] is None
    assert untagged.json()["block_layout_overridden"] is True


def test_patch_workout_block_layout_overrides_linked_plan(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Short intervals",
            "block_layout": _interval_layout(),
            "total_duration_s": 16,
        },
    )
    assert planned.status_code == 200, planned.text
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
                completed=True,
            )
        )
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text

    detail = client.get(f"/api/workouts/{workout_id}", headers=headers).json()
    assert detail["block_layout_overridden"] is False
    assert _layout_shape(detail["block_layout"]) == [(8, 1.4), (8, 0.7)]

    # Unlike the ride type, the layout stays editable on a linked workout.
    tweaked = _interval_layout()
    tweaked["nodes"][0]["end"]["duration_s"] = 20
    patched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": tweaked},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["block_layout_overridden"] is True
    assert _layout_shape(patched.json()["block_layout"]) == [(20, 1.4), (8, 0.7)]
    assert patched.json()["planned_workout_id"] == planned.json()["id"]

    cleared = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert _layout_shape(cleared.json()["block_layout"]) == [(8, 1.4), (8, 0.7)]


def test_patch_workout_block_layout_realigns_detected_laps(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    ftp = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"ftp_watts": 200, "ftp_source": "manual", "threshold_effective_on": today},
    )
    assert ftp.status_code == 200, ftp.text
    workout_id = _seed_gpx_workout(athlete_id, _interval_samples())

    track = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    assert track.json()["layout_matched"] is False

    patched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": _interval_layout()},
    )
    assert patched.status_code == 200, patched.text
    ride, laps = _ride_detected(workout_id)
    assert ride.layout_matched is True
    assert ride.layout_offset_s == 12
    assert ride.layout_default_power_watts == pytest.approx(110.0)
    assert [row.avg_power for row in laps] == [100.0, 280.0, 140.0, 100.0]

    cleared = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": None},
    )
    assert cleared.status_code == 200, cleared.text
    ride, laps = _ride_detected(workout_id)
    assert ride.layout_matched is False
    assert laps == []


def test_measurement_block_does_not_block_interval_detection(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    """A whole-ride measurement window is already placed on the activity.

    Counting it as another sequential block makes the template longer than the
    ride, and correlation then reports no match at all.
    """
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    ftp = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"ftp_watts": 200, "ftp_source": "manual", "threshold_effective_on": today},
    )
    assert ftp.status_code == 200, ftp.text
    samples = _interval_samples()
    workout_id = _seed_gpx_workout(athlete_id, samples)
    layout = _interval_layout()
    layout["nodes"].append(
        {
            "type": "step",
            "end": {"kind": "time", "duration_s": len(samples)},
            "power": {"basis": "watts", "value": 100},
            "measurement_interval": {"start_t": 0, "end_t": len(samples)},
        }
    )

    patched = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": layout},
    )
    assert patched.status_code == 200, patched.text

    track = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    body = track.json()
    assert body["layout_matched"] is True
    assert body["layout_offset_s"] == 12
    assert [(row["start_t"], row["end_t"], row["step_group"]) for row in body["detected_laps"]] == [
        (0.0, 12.0, None),
        (12.0, 20.0, 0),
        (20.0, 28.0, 1),
        (28.0, 34.0, None),
    ]


def test_patch_workout_block_layout_replaces_existing_detected_laps(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    """Re-aligning over already stored laps reuses their (ride_id, lap_index) keys."""
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    ftp = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"ftp_watts": 200, "ftp_source": "manual", "threshold_effective_on": today},
    )
    assert ftp.status_code == 200, ftp.text
    workout_id = _seed_gpx_workout(athlete_id, _interval_samples())

    first = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": _interval_layout()},
    )
    assert first.status_code == 200, first.text
    _, laps = _ride_detected(workout_id)
    assert [(row.start_t, row.end_t) for row in laps] == [
        (0.0, 12.0),
        (12.0, 20.0),
        (20.0, 28.0),
        (28.0, 34.0),
    ]

    shortened = _interval_layout()
    shortened["nodes"][1]["end"]["duration_s"] = 6
    second = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"block_layout": shortened},
    )
    assert second.status_code == 200, second.text
    ride, laps = _ride_detected(workout_id)
    assert ride.layout_matched is True
    assert [(row.start_t, row.end_t) for row in laps] == [
        (0.0, 12.0),
        (12.0, 20.0),
        (20.0, 26.0),
        (26.0, 34.0),
    ]


def _endurance_layout() -> dict:
    def step(duration_s: int, watts: float) -> dict:
        return {
            "type": "step",
            "end": {"kind": "time", "duration_s": duration_s},
            "power": {"basis": "watts", "value": watts},
            "cadence": None,
        }

    return {
        "nodes": [step(300, 180.0), step(300, 220.0), step(300, 260.0)],
        "duration_behavior": "fill",
        "default_power": {"basis": "watts", "value": 120.0},
    }


def test_track_elastic_aligns_drifted_endurance_blocks(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    thresholds = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 200,
            "map_watts": 300,
            "ftp_source": "manual",
            "map_source": "manual",
            "threshold_effective_on": today,
        },
    )
    assert thresholds.status_code == 200, thresholds.text
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Critical-shaped",
            "block_layout": _endurance_layout(),
            "total_duration_s": 900,
        },
    )
    assert planned.status_code == 200, planned.text
    offset = 20
    samples = [100.0] * offset + [180.0] * 360 + [220.0] * 240 + [260.0] * 360 + [100.0] * 15
    workout_id = _seed_gpx_workout(athlete_id, samples)
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    track = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    body = track.json()
    assert body["layout_matched"] is True
    assert body["layout_offset_s"] == offset
    detected = body["detected_laps"]
    prescribed = [row for row in detected if row["step_group"] is not None]
    assert [(row["start_t"], row["end_t"]) for row in prescribed] == [
        (20.0, 380.0),
        (380.0, 620.0),
        (620.0, 980.0),
    ]
    assert [row["total_elapsed_time_s"] for row in prescribed] == [360.0, 240.0, 360.0]
    assert [row["avg_power"] for row in prescribed] == [180.0, 220.0, 260.0]
    assert [row["step_group"] for row in detected] == [None, 0, 1, 2, None]


def test_track_falls_back_to_rigid_when_elastic_scores_lower(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    """Elastic is a candidate, not a commitment: the better score wins.

    The blocks below are executed at their prescribed lengths, which the rigid
    clock reproduces exactly while elastic's smoothing blurs the edges. A poor
    elastic fit must never cost the ride its detected intervals.
    """
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    thresholds = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 200,
            "map_watts": 300,
            "ftp_source": "manual",
            "map_source": "manual",
            "threshold_effective_on": today,
        },
    )
    assert thresholds.status_code == 200, thresholds.text
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Executed to the second",
            "block_layout": _endurance_layout(),
            "total_duration_s": 900,
        },
    )
    assert planned.status_code == 200, planned.text
    offset = 20
    samples = [100.0] * offset + [180.0] * 300 + [220.0] * 300 + [260.0] * 300 + [100.0] * 15
    workout_id = _seed_gpx_workout(athlete_id, samples)
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text

    body = client.get(f"/api/workouts/{workout_id}/track", headers=headers).json()
    assert body["layout_matched"] is True
    assert body["layout_offset_s"] == offset
    prescribed = [row for row in body["detected_laps"] if row["step_group"] is not None]
    assert [(row["start_t"], row["end_t"]) for row in prescribed] == [
        (20.0, 320.0),
        (320.0, 620.0),
        (620.0, 920.0),
    ]
    assert [row["avg_power"] for row in prescribed] == [180.0, 220.0, 260.0]


def test_track_matches_single_level_layout_without_correlation(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    """One steady block rasterizes to a constant, so there is no lag to find."""
    headers = _headers(registered_user)
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    today = date.today().isoformat()
    thresholds = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 200,
            "map_watts": 300,
            "ftp_source": "manual",
            "map_source": "manual",
            "threshold_effective_on": today,
        },
    )
    assert thresholds.status_code == 200, thresholds.text
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Steady endurance",
            "block_layout": {
                "nodes": [
                    {
                        "type": "step",
                        "end": {"kind": "time", "duration_s": 600},
                        "power": {"basis": "watts", "value": 200.0},
                        "cadence": None,
                    }
                ],
                "duration_behavior": "fill",
                "default_power": {"basis": "watts", "value": 200.0},
            },
            "total_duration_s": 600,
        },
    )
    assert planned.status_code == 200, planned.text
    workout_id = _seed_gpx_workout(athlete_id, [200.0] * 700)
    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text

    body = client.get(f"/api/workouts/{workout_id}/track", headers=headers).json()
    assert body["layout_matched"] is True
    assert body["layout_offset_s"] == 0
    assert body["layout_match_score"] is None
    prescribed = [row for row in body["detected_laps"] if row["step_group"] is not None]
    assert [(row["start_t"], row["end_t"]) for row in prescribed] == [(0.0, 600.0)]
    assert [row["avg_power"] for row in prescribed] == [200.0]
