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


def test_athlete_can_store_list_and_clear_tp_credentials(
    client: TestClient,
    make_user,
    fake_tp: type,
) -> None:
    _ = fake_tp
    athlete = make_user(role="athlete")
    headers = {"Authorization": f"Bearer {athlete['token']}"}
    initial = client.get("/api/users/me/tp-credentials", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["connected"] is False

    saved = client.put(
        "/api/users/me/tp-credentials",
        headers=headers,
        json={"cookie": "athlete-cookie-value"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["connected"] is True

    athletes = client.get("/api/users/me/tp-athletes", headers=headers)
    assert athletes.status_code == 200, athletes.text
    assert [row["tp_athlete_id"] for row in athletes.json()] == [4242]

    cleared = client.delete("/api/users/me/tp-credentials", headers=headers)
    assert cleared.status_code == 204, cleared.text
    after = client.get("/api/users/me/tp-credentials", headers=headers)
    assert after.json()["connected"] is False
