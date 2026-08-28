from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient


def test_create_and_accept_invitation(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    created = client.post(
        "/api/invitations",
        headers=headers,
        json={"kind": "coach_invites_athlete", "expires_in_days": 7},
    )
    assert created.status_code == 200, created.text
    raw = created.json()["raw_token"]

    peek = client.get(f"/api/invitations/peek/{raw}")
    assert peek.status_code == 200
    assert peek.json()["kind"] == "coach_invites_athlete"

    invitee = make_user(role="athlete", provision_workspace=False)
    accepted = client.post(
        "/api/invitations/accept",
        headers={"Authorization": f"Bearer {invitee['token']}"},
        json={"raw_token": raw},
    )
    assert accepted.status_code == 200, accepted.text
    user = accepted.json()["user"]
    assert user["is_athlete"] is True
    assert user["owned_athlete_id"]

    invitee_athletes = client.get(
        "/api/athletes",
        headers={"Authorization": f"Bearer {invitee['token']}"},
    )
    assert invitee_athletes.status_code == 200
    assert any(a["athlete_id"] == user["owned_athlete_id"] for a in invitee_athletes.json())

    coach_athletes = client.get("/api/athletes", headers=headers)
    assert coach_athletes.status_code == 200
    assert any(a["athlete_id"] == user["owned_athlete_id"] for a in coach_athletes.json())
