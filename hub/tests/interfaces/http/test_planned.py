from __future__ import annotations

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
