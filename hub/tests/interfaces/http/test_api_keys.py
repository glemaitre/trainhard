from __future__ import annotations

from fastapi.testclient import TestClient


def test_create_list_revoke_api_key(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    created = client.post("/api/users/me/api-keys", headers=headers, json={"name": "sdk"})
    assert created.status_code == 200, created.text
    assert created.json()["api_key"]
    key_id = created.json()["id"]
    secret = created.json()["api_key"]

    listed = client.get("/api/users/me/api-keys", headers=headers)
    assert listed.status_code == 200
    assert any(row["id"] == key_id for row in listed.json())

    me = client.get("/api/users/me", headers={"X-API-Key": secret})
    assert me.status_code == 200
    assert me.json()["email"] == registered_user["email"]

    deleted = client.delete(f"/api/users/me/api-keys/{key_id}", headers=headers)
    assert deleted.status_code == 204
    blocked = client.get("/api/users/me", headers={"X-API-Key": secret})
    assert blocked.status_code == 401
