from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from trainhard_hub.domain.identity.service import create_workspace
from trainhard_hub.infrastructure.database.models import CoachAthlete, Invitation
from trainhard_hub.infrastructure.database.session import session_scope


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


def test_unlinked_coach_cannot_invite_to_workspace(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    with session_scope() as session:
        workspace_id = create_workspace(session, owner_user_id=None).id

    created = client.post(
        "/api/invitations",
        headers={"Authorization": f"Bearer {coach['token']}"},
        json={
            "kind": "coach_invites_athlete",
            "athlete_id": str(workspace_id),
            "expires_in_days": 7,
        },
    )
    assert created.status_code == 403, created.text

    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id)) is None
        assert (
            session.scalar(
                select(func.count())
                .select_from(Invitation)
                .where(
                    Invitation.inviter_user_id == uuid.UUID(coach["id"]),
                    Invitation.athlete_id == workspace_id,
                )
            )
            == 0
        )
