from __future__ import annotations

import uuid
from datetime import date

from fastapi.testclient import TestClient
from trainhard.infrastructure.database.models import Workout
from trainhard.infrastructure.database.session import session_scope


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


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
        json={"description": "  Hold Z2.  ", "template_id": template["template_id"]},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["description"] == "Hold Z2."
    assert body["template_id"] == template["template_id"]
    assert body["template_name"] == template["name"]
    assert body["template_group"] == template["group"]

    cleared = client.patch(
        f"/api/workouts/{workout_id}",
        headers=headers,
        json={"description": "   ", "template_id": None},
    )
    assert cleared.status_code == 200, cleared.text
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


def test_patch_workout_access(client: TestClient, registered_user: dict[str, str]) -> None:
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

    intruder = client.post(
        "/api/auth/register",
        json={
            "email": f"intruder-{uuid.uuid4().hex[:8]}@example.com",
            "password": "password12",
            "role": "athlete",
        },
    )
    forbidden = client.patch(
        f"/api/workouts/{workout_id}",
        headers={"Authorization": f"Bearer {intruder.json()['access_token']}"},
        json={"description": "stolen"},
    )
    assert forbidden.status_code == 403
