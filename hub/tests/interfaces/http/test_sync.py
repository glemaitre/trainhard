from __future__ import annotations

from fastapi.testclient import TestClient

TP_ATHLETE_ID = 4242
TP_WORKOUT_TITLE = "Easy spin"
TP_WORKOUT_DAY = "2026-08-01"


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _save_cookie(client: TestClient, user: dict[str, str]) -> None:
    resp = client.put(
        "/api/users/me/tp-credentials",
        headers=_headers(user),
        json={"cookie": "fake-tp-cookie-value"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["connected"] is True
    assert resp.json()["tp_user_id"] == 99


def test_tp_credentials_list_and_import(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    _save_cookie(client, registered_user)

    listed = client.get("/api/users/me/tp-athletes", headers=_headers(registered_user))
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert len(rows) == 1
    assert rows[0]["tp_athlete_id"] == TP_ATHLETE_ID
    assert rows[0]["coached_by_me"] is False

    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    assert imported.status_code == 200, imported.text
    workspace_id = imported.json()["athlete_id"]
    assert imported.json()["tp_athlete_id"] == TP_ATHLETE_ID
    assert imported.json()["first_name"] == "Pat"

    listed_again = client.get(
        "/api/users/me/tp-athletes", headers=_headers(registered_user)
    )
    assert listed_again.json()[0]["coached_by_me"] is True
    assert listed_again.json()[0]["workspace_id"] == workspace_id


def test_refresh_profile_and_sync_with_fake_tp(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    _save_cookie(client, registered_user)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    athlete_id = imported.json()["athlete_id"]

    profile = client.post(
        f"/api/athletes/{athlete_id}/refresh-profile",
        headers=_headers(registered_user),
    )
    assert profile.status_code == 200, profile.text
    assert profile.json()["updated"] == 1

    zones = client.post(
        f"/api/athletes/{athlete_id}/refresh-zones",
        headers=_headers(registered_user),
    )
    assert zones.status_code == 200, zones.text
    assert zones.json()["updated"] == 1

    synced = client.post(
        f"/api/athletes/{athlete_id}/sync",
        headers=_headers(registered_user),
    )
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1

    workouts = client.get(
        f"/api/athletes/{athlete_id}/workouts",
        headers=_headers(registered_user),
    )
    assert workouts.status_code == 200
    titles = {row["title"] for row in workouts.json()}
    assert TP_WORKOUT_TITLE in titles
    days = {str(row["workout_day"]) for row in workouts.json()}
    assert TP_WORKOUT_DAY in days


def test_import_unknown_tp_athlete_is_404(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    _save_cookie(client, registered_user)
    missing = client.post(
        "/api/users/me/tp-athletes/1/import",
        headers=_headers(registered_user),
    )
    assert missing.status_code == 404
