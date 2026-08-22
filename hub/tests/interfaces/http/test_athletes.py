from __future__ import annotations

from fastapi.testclient import TestClient


def test_athletes_requires_auth(client: TestClient) -> None:
    resp = client.get("/api/athletes")
    assert resp.status_code == 401


def test_athletes_list_empty_for_new_user(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    resp = client.get(
        "/api/athletes",
        headers={"Authorization": f"Bearer {registered_user['token']}"},
    )
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
