from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date

from fastapi.testclient import TestClient
from trainhard_hub.infrastructure.database.models import Workout
from trainhard_hub.infrastructure.database.session import session_scope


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
