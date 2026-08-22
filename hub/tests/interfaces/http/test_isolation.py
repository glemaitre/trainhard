from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def test_athletes_are_scoped_to_the_current_user(client: TestClient) -> None:
    password = "password12"
    first = client.post(
        "/api/auth/register",
        json={
            "email": f"a-{uuid.uuid4().hex[:8]}@example.com",
            "password": password,
            "role": "athlete",
        },
    )
    second = client.post(
        "/api/auth/register",
        json={
            "email": f"b-{uuid.uuid4().hex[:8]}@example.com",
            "password": password,
            "role": "athlete",
        },
    )
    assert first.status_code == 200
    assert second.status_code == 200
    a_id = first.json()["user"]["owned_athlete_id"]
    b_id = second.json()["user"]["owned_athlete_id"]
    assert a_id and b_id and a_id != b_id

    listed = client.get(
        "/api/athletes",
        headers={"Authorization": f"Bearer {first.json()['access_token']}"},
    )
    assert listed.status_code == 200
    ids = {row["athlete_id"] for row in listed.json()}
    assert a_id in ids
    assert b_id not in ids

    blocked = client.get(
        f"/api/athletes/{b_id}",
        headers={"Authorization": f"Bearer {first.json()['access_token']}"},
    )
    assert blocked.status_code == 403
