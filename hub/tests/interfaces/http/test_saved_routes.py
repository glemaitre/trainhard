from __future__ import annotations

from collections.abc import Callable
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from trainhard_hub.infrastructure.database.models import PlannedWorkout


def _route(lat_offset: float = 0.0) -> dict:
    return {
        "version": 1,
        "waypoints": [
            {"lat": 45.0 + lat_offset, "lng": 6.0},
            {"lat": 45.1 + lat_offset, "lng": 6.1},
        ],
        "points": [
            {"lat": 45.0 + lat_offset, "lng": 6.0, "elevation_m": 500, "distance_m": 0},
            {"lat": 45.1 + lat_offset, "lng": 6.1, "elevation_m": 550, "distance_m": 1000},
        ],
        "distance_m": 1000,
        "ascent_m": 50,
        "descent_m": 0,
    }


def _create_planned_with_route(
    client: TestClient, headers: dict[str, str], athlete_id: str, route: dict, name: str = "Loop"
) -> dict:
    today = date.today().isoformat()
    template_id = client.get("/api/workout-templates", headers=headers).json()[0]["template_id"]
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "template_id": template_id,
            "planned_day": today,
            "name": name,
            "planned_route": route,
        },
    )
    assert created.status_code == 200, created.text
    return created.json()


def test_saved_route_upsert_list_detail_and_delete(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
    session: Session,
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    first = _create_planned_with_route(client, headers, athlete_id, _route(), name="Morning loop")
    listed = client.get(f"/api/athletes/{athlete_id}/saved-routes", headers=headers)
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert len(rows) == 1
    assert rows[0]["name"] == "Morning loop"
    assert "geometry" not in rows[0]
    assert rows[0]["preview_points"]
    route_id = rows[0]["id"]

    _create_planned_with_route(client, headers, athlete_id, _route(), name="Same path")
    listed_again = client.get(f"/api/athletes/{athlete_id}/saved-routes", headers=headers)
    assert len(listed_again.json()) == 1
    assert listed_again.json()[0]["name"] == "Same path"

    _create_planned_with_route(client, headers, athlete_id, _route(lat_offset=1.0), name="North")
    assert len(client.get(f"/api/athletes/{athlete_id}/saved-routes", headers=headers).json()) == 2

    detail = client.get(f"/api/athletes/{athlete_id}/saved-routes/{route_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["geometry"]["waypoints"][0]["lat"] == 45.0

    other = make_user()
    other_headers = {"Authorization": f"Bearer {other['token']}"}
    forbidden = client.get(f"/api/athletes/{athlete_id}/saved-routes", headers=other_headers)
    assert forbidden.status_code == 403

    deleted = client.delete(
        f"/api/athletes/{athlete_id}/saved-routes/{route_id}",
        headers=headers,
    )
    assert deleted.status_code == 204
    remaining = client.get(f"/api/athletes/{athlete_id}/saved-routes", headers=headers).json()
    assert len(remaining) == 1
    stored = session.get(PlannedWorkout, first["id"])
    assert stored is not None
    assert stored.planned_route is not None

    missing = client.get(f"/api/athletes/{athlete_id}/saved-routes/{route_id}", headers=headers)
    assert missing.status_code == 404


def test_saved_route_edit_and_duplicate(
    client: TestClient,
    registered_user: dict[str, str],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    _create_planned_with_route(client, headers, athlete_id, _route(), name="Original")
    original = client.get(f"/api/athletes/{athlete_id}/saved-routes", headers=headers).json()[0]

    duplicate = client.post(
        f"/api/athletes/{athlete_id}/saved-routes/{original['id']}/duplicate",
        headers=headers,
        json={"geometry": _route()},
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] != original["id"]
    assert duplicate.json()["geometry"]["waypoints"] == _route()["waypoints"]

    changed = _route(lat_offset=2.0)
    edited = client.patch(
        f"/api/athletes/{athlete_id}/saved-routes/{duplicate.json()['id']}",
        headers=headers,
        json={"geometry": changed},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["geometry"]["waypoints"] == changed["waypoints"]
    assert edited.json()["south"] == 47.0

    original_detail = client.get(
        f"/api/athletes/{athlete_id}/saved-routes/{original['id']}",
        headers=headers,
    )
    assert original_detail.json()["geometry"]["waypoints"] == _route()["waypoints"]
    assert len(client.get(f"/api/athletes/{athlete_id}/saved-routes", headers=headers).json()) == 2


def test_create_saved_route_directly(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    athlete_id = client.get("/api/users/me", headers=headers).json()["owned_athlete_id"]
    created = client.post(
        f"/api/athletes/{athlete_id}/saved-routes",
        headers=headers,
        json={"geometry": _route()},
    )

    assert created.status_code == 200, created.text
    assert created.json()["name"] == "Unnamed route"
    assert created.json()["distance_m"] == 1000
    assert created.json()["south"] == 45.0
    assert created.json()["preview_points"] == [
        {"lat": 45.0, "lng": 6.0},
        {"lat": 45.1, "lng": 6.1},
    ]
    assert (
        client.get(
            f"/api/athletes/{athlete_id}/saved-routes/{created.json()['id']}",
            headers=headers,
        ).status_code
        == 200
    )

    other = make_user()
    forbidden = client.post(
        f"/api/athletes/{athlete_id}/saved-routes",
        headers={"Authorization": f"Bearer {other['token']}"},
        json={"geometry": _route(lat_offset=1.0)},
    )
    assert forbidden.status_code == 403
