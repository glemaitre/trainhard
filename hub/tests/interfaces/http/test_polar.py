from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from trainhard_hub.infrastructure.crypto import encrypt
from trainhard_hub.infrastructure.database.models import Athlete
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.polar.oauth_state import save_polar_oauth_state


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


@pytest.fixture(autouse=True)
def _clear_polar_links(engine) -> None:
    _ = engine
    from sqlalchemy import text

    with session_scope() as session:
        session.execute(
            text(
                "UPDATE athletes SET polar_user_id = NULL, "
                "polar_access_token_encrypted = NULL, polar_connected_at = NULL, "
                "polar_last_synced_at = NULL, polar_token_expires_at = NULL"
            )
        )
        session.execute(text("DELETE FROM athlete_recovery_days"))
        session.execute(text("DELETE FROM polar_oauth_states"))


def test_polar_connect_returns_authorize_url(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    athlete_id = registered_user["owned_athlete_id"]
    resp = client.get(
        f"/api/athletes/{athlete_id}/polar/connect",
        headers=_headers(registered_user),
    )
    assert resp.status_code == 200, resp.text
    url = resp.json()["authorization_url"]
    assert "flow.polar.com/oauth2/authorization" in url
    assert "client_id=test-polar-client" in url
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Foauth2%2Fcallback" in url


def test_polar_connect_purges_expired_states(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    from datetime import UTC, datetime, timedelta

    from trainhard_hub.infrastructure.database.models import PolarOauthState

    athlete_id = uuid.UUID(registered_user["owned_athlete_id"])
    with session_scope() as sess:
        sess.add(
            PolarOauthState(
                state="polar-expired",
                athlete_id=athlete_id,
                user_id=uuid.UUID(registered_user["id"]),
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )

    resp = client.get(
        f"/api/athletes/{athlete_id}/polar/connect",
        headers=_headers(registered_user),
    )
    assert resp.status_code == 200, resp.text

    with session_scope() as sess:
        assert sess.get(PolarOauthState, "polar-expired") is None


def test_polar_callback_that_errors_still_burns_the_state(
    client: TestClient, registered_user: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.common.config import reset_settings_cache

    monkeypatch.setenv("TRAINHARD__POLAR__CLIENT_ID", "")
    reset_settings_cache()
    athlete_id = uuid.UUID(registered_user["owned_athlete_id"])
    with session_scope() as sess:
        save_polar_oauth_state(
            sess,
            state="polar-replay",
            athlete_id=athlete_id,
            user_id=uuid.UUID(registered_user["id"]),
        )

    first = client.get(
        "/oauth2/callback",
        params={"code": "auth-code", "state": "polar-replay"},
        follow_redirects=False,
    )
    assert first.status_code == 503

    replay = client.get(
        "/oauth2/callback",
        params={"code": "auth-code", "state": "polar-replay"},
        follow_redirects=False,
    )
    assert replay.status_code == 400
    assert replay.json()["detail"] == "Unknown or expired Polar OAuth state"


def test_polar_callback_stores_token(
    client: TestClient, registered_user: dict[str, str], fake_polar: type
) -> None:
    athlete_id = uuid.UUID(registered_user["owned_athlete_id"])
    with session_scope() as sess:
        save_polar_oauth_state(
            sess,
            state="polar-state",
            athlete_id=athlete_id,
            user_id=uuid.UUID(registered_user["id"]),
        )

    resp = client.get(
        "/oauth2/callback",
        params={"code": "auth-code", "state": "polar-state"},
        follow_redirects=False,
    )
    assert resp.status_code == 303, resp.text
    assert "polar=connected" in resp.headers["location"]
    assert fake_polar.last_code == "auth-code"

    with session_scope() as sess:
        row = sess.get(Athlete, athlete_id)
        assert row is not None
        assert row.polar_user_id == 475
        assert row.polar_access_token_encrypted


def test_polar_user_id_conflict(
    client: TestClient,
    registered_user: dict[str, str],
    make_user,
    fake_polar: type,
) -> None:
    _ = fake_polar
    other = make_user(role="both")
    with session_scope() as sess:
        taken = sess.get(Athlete, uuid.UUID(registered_user["owned_athlete_id"]))
        assert taken is not None
        taken.polar_user_id = 475
        sess.add(taken)
        save_polar_oauth_state(
            sess,
            state="polar-state-2",
            athlete_id=uuid.UUID(other["owned_athlete_id"]),
            user_id=uuid.UUID(other["id"]),
        )

    resp = client.get(
        "/oauth2/callback",
        params={"code": "auth-code", "state": "polar-state-2"},
        follow_redirects=False,
    )
    assert resp.status_code == 409


def test_recovery_forbidden_without_access(
    client: TestClient, registered_user: dict[str, str], make_user
) -> None:
    other = make_user(role="both")
    athlete_id = other["owned_athlete_id"]
    resp = client.get(
        f"/api/athletes/{athlete_id}/recovery",
        headers=_headers(registered_user),
    )
    assert resp.status_code == 403


def test_polar_sync_and_recovery_get(
    client: TestClient, registered_user: dict[str, str], fake_polar: type, test_config
) -> None:
    _ = fake_polar
    import uuid

    athlete_id = registered_user["owned_athlete_id"]
    with session_scope() as sess:
        row = sess.get(Athlete, uuid.UUID(athlete_id))
        assert row is not None
        row.polar_user_id = 475
        row.polar_access_token_encrypted = encrypt("token", test_config.require_secret_key())
        sess.add(row)

    synced = client.post(f"/api/athletes/{athlete_id}/sync", headers=_headers(registered_user))
    assert synced.status_code == 200, synced.text

    listed = client.get(
        f"/api/athletes/{athlete_id}/recovery?start=2026-08-01&end=2026-08-31",
        headers=_headers(registered_user),
    )
    assert listed.status_code == 200, listed.text
    days = listed.json()
    assert any(item["date"] == "2026-08-20" and item["steps"] == 8421 for item in days)
    assert all(item["heart_rate_samples"] is None for item in days)

    detail = client.get(
        f"/api/athletes/{athlete_id}/recovery/2026-08-20",
        headers=_headers(registered_user),
    )
    assert detail.status_code == 200
    assert detail.json()["sleep_score"] == 82
    assert detail.json()["beat_to_beat_avg"] == 816
    assert detail.json()["heart_rate_samples"] == {"23:15": 54.0, "23:20": 52.0, "23:25": 51.0}
    assert detail.json()["hrv_samples"] == {"23:40": 45.0, "23:45": 48.0, "23:50": 50.0}
    assert detail.json()["breathing_samples"] == {
        "23:40": 13.4,
        "23:45": 13.2,
        "23:50": 13.1,
    }


def test_polar_sync_stream_includes_polar(
    client: TestClient, registered_user: dict[str, str], fake_polar: type, test_config
) -> None:
    _ = fake_polar
    athlete_id = registered_user["owned_athlete_id"]
    with session_scope() as sess:
        row = sess.get(Athlete, uuid.UUID(athlete_id))
        assert row is not None
        row.polar_user_id = 475
        row.polar_access_token_encrypted = encrypt("token", test_config.require_secret_key())
        sess.add(row)

    streamed = client.post(
        f"/api/athletes/{athlete_id}/sync/stream",
        headers=_headers(registered_user),
    )
    assert streamed.status_code == 200, streamed.text
    events = []
    for block in streamed.text.split("\n\n"):
        line = block.strip()
        if line.startswith("data:"):
            events.append(json.loads(line[5:].strip()))
    integrations = {event.get("integration") for event in events}
    assert "Polar" in integrations
