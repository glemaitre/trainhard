from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text
from trainhard_hub.infrastructure.database.models import Athlete
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.trainingpeaks.client import TPAuthError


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


def _raise_tp_auth(self):
    raise TPAuthError("Cookie rejected. Paste a fresh Production_tpAuth value.")


def test_tp_credential_rejection_is_recorded_and_exposed(
    client: TestClient, make_user, fake_tp: type, monkeypatch
) -> None:
    athlete = make_user(role="athlete")
    headers = {"Authorization": f"Bearer {athlete['token']}"}
    saved = client.put(
        "/api/users/me/tp-credentials",
        headers=headers,
        json={"cookie": "athlete-cookie-value"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["needs_reconnect"] is False

    original_get_user = fake_tp.get_user
    monkeypatch.setattr(fake_tp, "get_user", _raise_tp_auth)
    rejected = client.get("/api/users/me/tp-athletes", headers=headers)
    assert rejected.status_code == 400, rejected.text

    creds = client.get("/api/users/me/tp-credentials", headers=headers)
    assert creds.json()["needs_reconnect"] is True

    with session_scope() as session:
        row = session.get(Athlete, uuid.UUID(athlete["owned_athlete_id"]))
        assert row is not None
        row.tp_athlete_id = 800000000 + uuid.uuid4().int % 100000000
        row.tp_connected_by_user_id = uuid.UUID(athlete["id"])
    detail = client.get(f"/api/athletes/{athlete['owned_athlete_id']}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["tp_connected_by"]["needs_reconnect"] is True

    monkeypatch.setattr(fake_tp, "get_user", original_get_user)
    refreshed = client.put(
        "/api/users/me/tp-credentials",
        headers=headers,
        json={"cookie": "fresh-cookie-value"},
    )
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["needs_reconnect"] is False
    detail_after = client.get(f"/api/athletes/{athlete['owned_athlete_id']}", headers=headers)
    assert detail_after.json()["tp_connected_by"]["needs_reconnect"] is False


def test_tp_credential_rejection_is_recorded_on_connect_and_sync(
    client: TestClient, make_user, fake_tp: type, monkeypatch, test_config
) -> None:
    owner = make_user(role="athlete")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.execute(text("DELETE FROM athletes WHERE tp_athlete_id = 4242"))
    headers = {"Authorization": f"Bearer {owner['token']}"}
    saved = client.put(
        "/api/users/me/tp-credentials",
        headers=headers,
        json={"cookie": "athlete-cookie-value"},
    )
    assert saved.status_code == 200, saved.text

    original_get_user = fake_tp.get_user
    monkeypatch.setattr(fake_tp, "get_user", _raise_tp_auth)
    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=headers,
        json={"tp_athlete_id": 4242},
    )
    assert connected.status_code == 400, connected.text
    assert client.get("/api/users/me/tp-credentials", headers=headers).json()["needs_reconnect"]

    # Clear the flag, then make a sync fail with a rejected cookie.
    monkeypatch.setattr(fake_tp, "get_user", original_get_user)
    client.put(
        "/api/users/me/tp-credentials",
        headers=headers,
        json={"cookie": "fresh-cookie-value"},
    )
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = 4242
        row.tp_connected_by_user_id = uuid.UUID(owner["id"])

    monkeypatch.setattr(fake_tp, "get_user", _raise_tp_auth)
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=headers)
    assert synced.status_code == 400, synced.text
    assert client.get("/api/users/me/tp-credentials", headers=headers).json()["needs_reconnect"]


def test_tp_credential_rejection_is_recorded_on_stream_sync(
    client: TestClient, make_user, fake_tp: type, monkeypatch
) -> None:
    owner = make_user(role="athlete")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.execute(text("DELETE FROM athletes WHERE tp_athlete_id = 4242"))
    headers = {"Authorization": f"Bearer {owner['token']}"}
    saved = client.put(
        "/api/users/me/tp-credentials",
        headers=headers,
        json={"cookie": "athlete-cookie-value"},
    )
    assert saved.status_code == 200, saved.text
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = 4242
        row.tp_connected_by_user_id = uuid.UUID(owner["id"])

    monkeypatch.setattr(fake_tp, "get_user", _raise_tp_auth)
    streamed = client.post(f"/api/athletes/{workspace_id}/sync/stream", headers=headers)
    assert streamed.status_code == 200, streamed.text
    assert client.get("/api/users/me/tp-credentials", headers=headers).json()["needs_reconnect"]
