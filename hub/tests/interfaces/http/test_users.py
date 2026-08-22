from __future__ import annotations

from fastapi.testclient import TestClient


def test_users_me_and_roles(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == registered_user["email"]
    assert body["is_coach"] is True
    assert body["is_athlete"] is True
    assert body["owned_athlete_id"]

    patched = client.patch(
        "/api/users/me/roles",
        headers=headers,
        json={"is_coach": True, "is_athlete": True},
    )
    assert patched.status_code == 200
    assert patched.json()["is_coach"] is True


def test_cannot_drop_last_role(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    resp = client.patch(
        "/api/users/me/roles",
        headers=headers,
        json={"is_coach": False, "is_athlete": False},
    )
    assert resp.status_code == 400
