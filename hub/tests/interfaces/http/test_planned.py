from __future__ import annotations

import uuid
from datetime import date

from fastapi.testclient import TestClient


def test_planned_workout_crud(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]
    assert athlete_id

    templates = client.get("/api/workout-templates", headers=headers)
    assert templates.status_code == 200
    assert templates.json()
    template_id = templates.json()[0]["template_id"]

    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template_id, "planned_day": date.today().isoformat()},
    )
    assert created.status_code == 200, created.text
    planned_id = created.json()["id"]
    assert created.json()["estimated_tss"] > 0
    assert created.json()["ftp_used"] is None

    listed = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
    )
    assert listed.status_code == 200
    assert any(row["id"] == planned_id for row in listed.json())

    detail = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == planned_id

    intruder = client.post(
        "/api/auth/register",
        json={
            "email": f"intruder-{uuid.uuid4().hex[:8]}@example.com",
            "password": "password12",
            "role": "athlete",
        },
    )
    intruder_headers = {"Authorization": f"Bearer {intruder.json()['access_token']}"}
    forbidden = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=intruder_headers,
    )
    assert forbidden.status_code == 403

    missing = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id + 1}",
        headers=headers,
    )
    assert missing.status_code == 404

    deleted = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
        headers=headers,
    )
    assert deleted.status_code == 204


def test_planned_workout_prefers_stored_ftp(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]

    patched = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 290,
            "ftp_source": "manual",
            "threshold_effective_on": date.today().isoformat(),
            "settings_patch": {
                "powerZones": [{"workoutTypeId": 0, "threshold": 250, "zones": []}],
            },
        },
    )
    assert patched.status_code == 200, patched.text

    templates = client.get("/api/workout-templates", headers=headers)
    template_id = templates.json()[0]["template_id"]
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={"template_id": template_id, "planned_day": date.today().isoformat()},
    )
    assert created.status_code == 200, created.text
    assert created.json()["ftp_used"] == 290


def test_session_type_from_catalog_and_planned_from_session_type(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]
    templates = client.get("/api/workout-templates", headers=headers)
    template = templates.json()[0]

    created_type = client.post(
        f"/api/athletes/{athlete_id}/session-types",
        headers=headers,
        json={"source_template_id": template["template_id"], "estimated_distance_m": 40_000},
    )
    assert created_type.status_code == 200, created_type.text
    session_type = created_type.json()
    assert session_type["name"] == template["name"]
    assert session_type["estimated_tss"] == template["tss"]
    assert session_type["estimated_distance_m"] == 40_000

    listed = client.get(f"/api/athletes/{athlete_id}/session-types", headers=headers)
    assert listed.status_code == 200
    assert any(row["id"] == session_type["id"] for row in listed.json())

    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "session_type_id": session_type["id"],
            "planned_day": date.today().isoformat(),
        },
    )
    assert planned.status_code == 200, planned.text
    body = planned.json()
    assert body["session_type_id"] == session_type["id"]
    assert body["estimated_distance_m"] == 40_000
    assert body["estimated_tss"] == session_type["estimated_tss"]

    patched = client.patch(
        f"/api/athletes/{athlete_id}/session-types/{session_type['id']}",
        headers=headers,
        json={"name": "My sweet spot", "estimated_distance_m": 42_000},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "My sweet spot"

    archived = client.delete(
        f"/api/athletes/{athlete_id}/session-types/{session_type['id']}",
        headers=headers,
    )
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None
    hidden = client.get(f"/api/athletes/{athlete_id}/session-types", headers=headers)
    assert all(row["id"] != session_type["id"] for row in hidden.json())
