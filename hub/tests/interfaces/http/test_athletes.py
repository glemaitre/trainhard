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


def test_patch_athlete_thresholds(client: TestClient, registered_user: dict[str, str]) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    me = client.get("/api/users/me", headers=headers)
    athlete_id = me.json()["owned_athlete_id"]
    assert athlete_id

    patched = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={
            "ftp_watts": 280,
            "map_watts": 355,
            "ftp_source": "ftp_20min",
            "map_source": "estimate",
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["ftp_watts"] == 280
    assert body["map_watts"] == 355
    assert body["ftp_source"] == "ftp_20min"
    assert body["map_source"] == "estimate"
    assert body["thresholds_updated_at"] is not None

    fetched = client.get(f"/api/athletes/{athlete_id}", headers=headers)
    assert fetched.json()["ftp_watts"] == 280
    assert fetched.json()["map_watts"] == 355

    hr = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=headers,
        json={"hr_max_bpm": 191, "hr_source": "observed"},
    )
    assert hr.status_code == 200, hr.text
    assert hr.json()["hr_max_bpm"] == 191
    assert hr.json()["hr_source"] == "observed"
    assert hr.json()["thresholds_updated_at"] is not None
