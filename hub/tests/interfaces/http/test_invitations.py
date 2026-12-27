from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from trainhard_hub.domain.identity.service import create_workspace
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    CoachAthlete,
    Invitation,
    User,
    Workout,
)
from trainhard_hub.infrastructure.database.session import session_scope


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _verify_email(user_id: str, verified: bool = True) -> None:
    with session_scope() as session:
        user = session.get(User, uuid.UUID(user_id))
        assert user is not None
        user.email_verified = verified


def _set_user_name(user_id: str, first_name: str, last_name: str) -> None:
    with session_scope() as session:
        user = session.get(User, uuid.UUID(user_id))
        assert user is not None
        user.first_name = first_name
        user.last_name = last_name


def _set_workspace_name(workspace_id: str, first_name: str, last_name: str) -> None:
    with session_scope() as session:
        workspace = session.get(Athlete, uuid.UUID(workspace_id))
        assert workspace is not None
        workspace.first_name = first_name
        workspace.last_name = last_name


def _invite(client: TestClient, inviter: dict[str, str], **payload: object) -> dict:
    created = client.post("/api/invitations", headers=_headers(inviter), json=payload)
    assert created.status_code == 200, created.text
    return created.json()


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


def test_coaching_request_links_only_after_acceptance(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])

    created = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=athlete["email"],
        expires_in_days=7,
    )
    invitation_id = uuid.UUID(created["invitation_id"])

    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id)) is None
        invitation = session.get(Invitation, invitation_id)
        assert invitation is not None
        assert invitation.athlete_id is None

    blocked = client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach))
    assert blocked.status_code == 403

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(athlete),
        json={"raw_token": created["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text
    user = accepted.json()["user"]
    assert user["is_athlete"] is True
    assert user["owned_athlete_id"] == athlete["owned_athlete_id"]

    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id)) is not None
        invitation = session.get(Invitation, invitation_id)
        assert invitation is not None
        assert invitation.athlete_id == workspace_id
        assert invitation.accepted_at is not None
        assert invitation.accepted_by_user_id == uuid.UUID(athlete["id"])
        owned = session.scalar(
            select(func.count())
            .select_from(Athlete)
            .where(Athlete.owner_user_id == uuid.UUID(athlete["id"]))
        )
        assert owned == 1

    allowed = client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach))
    assert allowed.status_code == 200, allowed.text


def test_coaching_request_creates_workspace_for_user_without_one(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete", provision_workspace=False)
    coach = make_user(role="coach")
    assert athlete["owned_athlete_id"] == ""

    created = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=athlete["email"],
        expires_in_days=7,
    )
    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(athlete),
        json={"raw_token": created["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text
    user = accepted.json()["user"]
    assert user["is_athlete"] is True
    assert user["owned_athlete_id"]
    new_workspace_id = uuid.UUID(user["owned_athlete_id"])

    with session_scope() as session:
        workspace = session.get(Athlete, new_workspace_id)
        assert workspace is not None
        assert workspace.owner_user_id == uuid.UUID(athlete["id"])
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), new_workspace_id)) is not None


def test_athlete_invites_coach_links_only_after_acceptance(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])

    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
    )
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id)) is None

    blocked = client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach))
    assert blocked.status_code == 403

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(coach),
        json={"raw_token": created["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["user"]["is_coach"] is True
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id)) is not None

    allowed = client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach))
    assert allowed.status_code == 200, allowed.text


def test_unverified_invitee_gets_no_in_app_invitation_but_can_accept_by_link(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    assert athlete["owned_athlete_id"]
    created = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=athlete["email"],
        expires_in_days=7,
    )
    invitation_id = created["invitation_id"]

    received = client.get("/api/invitations/received", headers=_headers(athlete))
    assert received.status_code == 200
    assert received.json() == []
    assert (
        client.post(
            f"/api/invitations/{invitation_id}/accept", headers=_headers(athlete)
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/invitations/{invitation_id}/decline", headers=_headers(athlete)
        ).status_code
        == 404
    )

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(athlete),
        json={"raw_token": created["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text
    with session_scope() as session:
        assert (
            session.get(
                CoachAthlete,
                (uuid.UUID(coach["id"]), uuid.UUID(athlete["owned_athlete_id"])),
            )
            is not None
        )


def test_verified_invitee_sees_and_accepts_invitation_in_app(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    invitee = make_user(role="coach")
    _verify_email(invitee["id"])
    _set_user_name(athlete["id"], "Jane", "Roe")
    _set_workspace_name(athlete["owned_athlete_id"], "Jane", "Roe")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])

    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=invitee["email"],
        expires_in_days=7,
    )
    received = client.get("/api/invitations/received", headers=_headers(invitee))
    assert received.status_code == 200
    items = received.json()
    assert len(items) == 1
    item = items[0]
    assert item["id"] == created["invitation_id"]
    assert item["kind"] == "athlete_invites_coach"
    assert item["inviter_name"] == "Jane Roe"
    assert item["inviter_email"] == athlete["email"]
    assert item["athlete_display"] == "Jane Roe"
    assert item["expires_at"] == created["expires_at"]

    accepted = client.post(
        f"/api/invitations/{created['invitation_id']}/accept",
        headers=_headers(invitee),
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["user"]["is_coach"] is True
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(invitee["id"]), workspace_id)) is not None
    received_after = client.get("/api/invitations/received", headers=_headers(invitee))
    assert received_after.json() == []


def test_received_invitations_report_is_claim(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    invitee = make_user(role="athlete", provision_workspace=False)
    _verify_email(invitee["id"])
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    with session_scope() as session:
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach["id"]), athlete_id=workspace_id))

    request = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=invitee["email"],
        expires_in_days=7,
    )
    claim = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        athlete_id=athlete["owned_athlete_id"],
        invitee_email=invitee["email"],
        expires_in_days=7,
    )
    received = client.get("/api/invitations/received", headers=_headers(invitee))
    assert received.status_code == 200, received.text
    by_id = {item["id"]: item for item in received.json()}
    assert by_id[request["invitation_id"]]["is_claim"] is False
    assert by_id[claim["invitation_id"]]["is_claim"] is True


def test_peek_reports_is_claim(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    with session_scope() as session:
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach["id"]), athlete_id=workspace_id))

    request = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=athlete["email"],
        expires_in_days=7,
    )
    peek = client.get(f"/api/invitations/peek/{request['raw_token']}")
    assert peek.status_code == 200, peek.text
    assert peek.json()["is_claim"] is False

    claim = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        athlete_id=athlete["owned_athlete_id"],
        invitee_email=athlete["email"],
        expires_in_days=7,
    )
    peek = client.get(f"/api/invitations/peek/{claim['raw_token']}")
    assert peek.status_code == 200, peek.text
    assert peek.json()["is_claim"] is True


def test_declined_invitation_cannot_be_accepted_or_declined_again(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    _verify_email(coach["id"])
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
    )
    invitation_id = created["invitation_id"]
    raw = created["raw_token"]

    declined = client.post(
        "/api/invitations/decline",
        headers=_headers(coach),
        json={"raw_token": raw},
    )
    assert declined.status_code == 204, declined.text
    with session_scope() as session:
        invitation = session.get(Invitation, uuid.UUID(invitation_id))
        assert invitation is not None
        assert invitation.declined_at is not None

    sent = client.get("/api/invitations", headers=_headers(athlete))
    assert sent.status_code == 200
    row = next(item for item in sent.json() if item["id"] == invitation_id)
    assert row["declined_at"] is not None

    assert (
        client.post(
            "/api/invitations/accept", headers=_headers(coach), json={"raw_token": raw}
        ).status_code
        == 400
    )
    assert (
        client.post(f"/api/invitations/{invitation_id}/accept", headers=_headers(coach)).status_code
        == 400
    )
    assert (
        client.post(
            "/api/invitations/decline", headers=_headers(coach), json={"raw_token": raw}
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/invitations/{invitation_id}/decline", headers=_headers(coach)
        ).status_code
        == 400
    )


def test_expired_invitation_cannot_be_accepted_or_declined(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    _verify_email(coach["id"])
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
    )
    invitation_id = created["invitation_id"]
    raw = created["raw_token"]
    with session_scope() as session:
        invitation = session.get(Invitation, uuid.UUID(invitation_id))
        assert invitation is not None
        invitation.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    received = client.get("/api/invitations/received", headers=_headers(coach))
    assert received.json() == []
    assert (
        client.post(
            "/api/invitations/accept", headers=_headers(coach), json={"raw_token": raw}
        ).status_code
        == 400
    )
    assert (
        client.post(f"/api/invitations/{invitation_id}/accept", headers=_headers(coach)).status_code
        == 400
    )
    assert (
        client.post(
            "/api/invitations/decline", headers=_headers(coach), json={"raw_token": raw}
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/invitations/{invitation_id}/decline", headers=_headers(coach)
        ).status_code
        == 400
    )


def test_used_invitation_cannot_be_accepted_again(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    _verify_email(coach["id"])
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
    )
    invitation_id = created["invitation_id"]
    raw = created["raw_token"]
    used = client.post("/api/invitations/accept", headers=_headers(coach), json={"raw_token": raw})
    assert used.status_code == 200, used.text

    assert (
        client.post(
            "/api/invitations/accept", headers=_headers(coach), json={"raw_token": raw}
        ).status_code
        == 400
    )
    assert (
        client.post(f"/api/invitations/{invitation_id}/accept", headers=_headers(coach)).status_code
        == 400
    )
    assert (
        client.post(
            "/api/invitations/decline", headers=_headers(coach), json={"raw_token": raw}
        ).status_code
        == 400
    )


def test_inviter_cannot_accept_their_own_invitation(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    _verify_email(coach["id"])
    created = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=coach["email"],
        expires_in_days=7,
    )
    raw = created["raw_token"]
    invitation_id = created["invitation_id"]

    by_token = client.post(
        "/api/invitations/accept", headers=_headers(coach), json={"raw_token": raw}
    )
    assert by_token.status_code == 400
    by_id = client.post(f"/api/invitations/{invitation_id}/accept", headers=_headers(coach))
    assert by_id.status_code == 400
    with session_scope() as session:
        invitation = session.get(Invitation, uuid.UUID(invitation_id))
        assert invitation is not None
        assert invitation.accepted_at is None


def test_replace_link_invalidates_old_token_and_resets_expiry(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
    )
    invitation_id = created["invitation_id"]
    old_raw = created["raw_token"]
    old_expires_at = created["expires_at"]

    replaced = client.post(
        f"/api/invitations/{invitation_id}/link",
        headers=_headers(athlete),
        json={"expires_in_days": 3},
    )
    assert replaced.status_code == 200, replaced.text
    body = replaced.json()
    new_raw = body["raw_token"]
    assert new_raw != old_raw
    assert body["accept_url"] == f"/invite/{new_raw}"
    assert body["expires_at"] != old_expires_at
    assert datetime.fromisoformat(body["expires_at"]) > datetime.now(UTC)

    assert client.get(f"/api/invitations/peek/{old_raw}").status_code == 404
    old_accept = client.post(
        "/api/invitations/accept", headers=_headers(coach), json={"raw_token": old_raw}
    )
    assert old_accept.status_code == 404
    assert client.get(f"/api/invitations/peek/{new_raw}").status_code == 200

    accepted = client.post(
        "/api/invitations/accept", headers=_headers(coach), json={"raw_token": new_raw}
    )
    assert accepted.status_code == 200, accepted.text

    for days in (0, 31):
        invalid = client.post(
            f"/api/invitations/{invitation_id}/link",
            headers=_headers(athlete),
            json={"expires_in_days": days},
        )
        assert invalid.status_code == 422


def test_replace_link_rules(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    stranger = make_user(role="coach")

    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
    )
    invitation_id = created["invitation_id"]
    not_inviter = client.post(
        f"/api/invitations/{invitation_id}/link",
        headers=_headers(stranger),
        json={"expires_in_days": 7},
    )
    assert not_inviter.status_code == 404
    missing = client.post(
        f"/api/invitations/{uuid.uuid4()}/link",
        headers=_headers(athlete),
        json={"expires_in_days": 7},
    )
    assert missing.status_code == 404

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(coach),
        json={"raw_token": created["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text
    after_accept = client.post(
        f"/api/invitations/{invitation_id}/link",
        headers=_headers(athlete),
        json={"expires_in_days": 7},
    )
    assert after_accept.status_code == 400

    coach_two = make_user(role="coach")
    declined_invite = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach_two["email"],
        expires_in_days=7,
    )
    declined = client.post(
        "/api/invitations/decline",
        headers=_headers(coach_two),
        json={"raw_token": declined_invite["raw_token"]},
    )
    assert declined.status_code == 204, declined.text
    after_decline = client.post(
        f"/api/invitations/{declined_invite['invitation_id']}/link",
        headers=_headers(athlete),
        json={"expires_in_days": 7},
    )
    assert after_decline.status_code == 400

    coach_three = make_user(role="coach")
    expired_invite = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach_three["email"],
        expires_in_days=7,
    )
    with session_scope() as session:
        invitation = session.get(Invitation, uuid.UUID(expired_invite["invitation_id"]))
        assert invitation is not None
        invitation.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    renewed = client.post(
        f"/api/invitations/{expired_invite['invitation_id']}/link",
        headers=_headers(athlete),
        json={"expires_in_days": 7},
    )
    assert renewed.status_code == 200, renewed.text
    accepted_renewed = client.post(
        "/api/invitations/accept",
        headers=_headers(coach_three),
        json={"raw_token": renewed.json()["raw_token"]},
    )
    assert accepted_renewed.status_code == 200, accepted_renewed.text


def test_owner_removes_coach_link_keeping_workspace_data(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    workout_id = uuid.uuid4().int % 10**12
    with session_scope() as session:
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach["id"]), athlete_id=workspace_id))
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=workspace_id,
                title="Kept workout",
            )
        )
    assert client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach)).status_code == 200

    removed = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}",
        headers=_headers(owner),
    )
    assert removed.status_code == 204, removed.text
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id)) is None
        assert session.get(Workout, workout_id) is not None

    assert client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach)).status_code == 403
    workouts = client.get(f"/api/athletes/{workspace_id}/workouts", headers=_headers(owner))
    assert workouts.status_code == 200
    assert any(row["workout_id"] == workout_id for row in workouts.json())

    missing = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}",
        headers=_headers(owner),
    )
    assert missing.status_code == 404


def test_coach_can_remove_only_their_own_link(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner = make_user(role="athlete")
    coach_one = make_user(role="coach")
    coach_two = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach_one["id"]), athlete_id=workspace_id))
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach_two["id"]), athlete_id=workspace_id))

    forbidden = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach_two['id']}",
        headers=_headers(coach_one),
    )
    assert forbidden.status_code == 403
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach_one["id"]), workspace_id)) is not None
        assert session.get(CoachAthlete, (uuid.UUID(coach_two["id"]), workspace_id)) is not None

    own = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach_one['id']}",
        headers=_headers(coach_one),
    )
    assert own.status_code == 204, own.text
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach_one["id"]), workspace_id)) is None
        assert session.get(CoachAthlete, (uuid.UUID(coach_two["id"]), workspace_id)) is not None


def test_remove_coach_link_access_control(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    stranger = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach["id"]), athlete_id=workspace_id))

    stranger_attempt = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}",
        headers=_headers(stranger),
    )
    assert stranger_attempt.status_code == 404

    no_workspace = client.delete(
        f"/api/athletes/{uuid.uuid4()}/coaches/{coach['id']}",
        headers=_headers(owner),
    )
    assert no_workspace.status_code == 404

    no_link = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{uuid.uuid4()}",
        headers=_headers(owner),
    )
    assert no_link.status_code == 404


def test_in_app_accept_and_decline_return_404_for_different_verified_email(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    invitee = make_user(role="coach")
    stranger = make_user(role="coach")
    _verify_email(invitee["id"])
    _verify_email(stranger["id"])
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=invitee["email"],
        expires_in_days=7,
    )
    invitation_id = created["invitation_id"]

    accept = client.post(f"/api/invitations/{invitation_id}/accept", headers=_headers(stranger))
    decline = client.post(f"/api/invitations/{invitation_id}/decline", headers=_headers(stranger))
    assert accept.status_code == 404
    assert decline.status_code == 404

    with session_scope() as session:
        invitation = session.get(Invitation, uuid.UUID(invitation_id))
        assert invitation is not None
        assert invitation.accepted_at is None
        assert invitation.declined_at is None
        assert invitation.accepted_by_user_id is None
        links = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(CoachAthlete.athlete_id == workspace_id)
        )
        assert links == 0
    received = client.get("/api/invitations/received", headers=_headers(invitee))
    assert [item["id"] for item in received.json()] == [invitation_id]


def test_in_app_accept_and_decline_return_404_for_open_invitation(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    invitee = make_user(role="coach")
    _verify_email(invitee["id"])
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        expires_in_days=7,
    )
    invitation_id = uuid.UUID(created["invitation_id"])

    with session_scope() as session:
        invitation = session.get(Invitation, invitation_id)
        assert invitation is not None
        assert invitation.invitee_email is None

    accept = client.post(f"/api/invitations/{invitation_id}/accept", headers=_headers(invitee))
    decline = client.post(f"/api/invitations/{invitation_id}/decline", headers=_headers(invitee))
    assert accept.status_code == 404
    assert decline.status_code == 404

    with session_scope() as session:
        invitation = session.get(Invitation, invitation_id)
        assert invitation is not None
        assert invitation.accepted_at is None
        assert invitation.declined_at is None
        links = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(CoachAthlete.athlete_id == workspace_id)
        )
        assert links == 0


def test_token_accept_and_decline_return_403_for_different_email(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    invitee = make_user(role="coach")
    stranger = make_user(role="coach")
    _verify_email(invitee["id"])
    _verify_email(stranger["id"])
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=invitee["email"],
        expires_in_days=7,
    )
    invitation_id = uuid.UUID(created["invitation_id"])
    raw = created["raw_token"]

    accept = client.post(
        "/api/invitations/accept", headers=_headers(stranger), json={"raw_token": raw}
    )
    decline = client.post(
        "/api/invitations/decline", headers=_headers(stranger), json={"raw_token": raw}
    )
    assert accept.status_code == 403
    assert accept.json()["detail"] == "This invitation was sent to a different email address"
    assert decline.status_code == 403
    assert decline.json()["detail"] == "This invitation was sent to a different email address"

    with session_scope() as session:
        invitation = session.get(Invitation, invitation_id)
        assert invitation is not None
        assert invitation.accepted_at is None
        assert invitation.declined_at is None
        assert invitation.accepted_by_user_id is None
        links = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(CoachAthlete.athlete_id == workspace_id)
        )
        assert links == 0
    received = client.get("/api/invitations/received", headers=_headers(invitee))
    assert [item["id"] for item in received.json()] == [str(invitation_id)]


def test_accepting_coaching_request_from_demoted_coach_returns_409(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    inviter = make_user(role="coach")
    athlete = make_user(role="athlete")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    created = _invite(
        client,
        inviter,
        kind="coach_invites_athlete",
        invitee_email=athlete["email"],
        expires_in_days=7,
    )
    invitation_id = uuid.UUID(created["invitation_id"])

    demoted = client.patch(
        "/api/users/me/roles",
        headers=_headers(inviter),
        json={"is_coach": False, "is_athlete": True},
    )
    assert demoted.status_code == 200, demoted.text
    assert demoted.json()["is_coach"] is False

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(athlete),
        json={"raw_token": created["raw_token"]},
    )
    assert accepted.status_code == 409, accepted.text
    assert accepted.json()["detail"] == "Inviter is no longer a coach"

    with session_scope() as session:
        invitation = session.get(Invitation, invitation_id)
        assert invitation is not None
        assert invitation.accepted_at is None
        assert invitation.declined_at is None
        assert invitation.athlete_id is None
        links = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(CoachAthlete.athlete_id == workspace_id)
        )
        assert links == 0


def test_last_coach_cannot_leave_unowned_workspace(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    with session_scope() as session:
        workspace_id = create_workspace(session, owner_user_id=None).id
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach["id"]), athlete_id=workspace_id))

    response = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}",
        headers=_headers(coach),
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "The athlete must claim this workspace before its last coach can leave"
    )
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id)) is not None


def test_unowned_workspace_last_coach_cannot_leave_after_another_leaves(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach_one = make_user(role="coach")
    coach_two = make_user(role="coach")
    with session_scope() as session:
        workspace_id = create_workspace(session, owner_user_id=None).id
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach_one["id"]), athlete_id=workspace_id))
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach_two["id"]), athlete_id=workspace_id))

    first = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach_one['id']}",
        headers=_headers(coach_one),
    )
    assert first.status_code == 204, first.text
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach_one["id"]), workspace_id)) is None
        assert session.get(CoachAthlete, (uuid.UUID(coach_two["id"]), workspace_id)) is not None

    second = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach_two['id']}",
        headers=_headers(coach_two),
    )
    assert second.status_code == 409, second.text
    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(coach_two["id"]), workspace_id)) is not None


def test_athlete_coach_invitation_carries_integration_permission(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    _verify_email(coach["id"])
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])

    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
        can_manage_integrations=True,
    )
    peek = client.get(f"/api/invitations/peek/{created['raw_token']}")
    assert peek.status_code == 200, peek.text
    assert peek.json()["can_manage_integrations"] is True

    sent = client.get("/api/invitations", headers=_headers(athlete))
    assert sent.status_code == 200, sent.text
    row = next(item for item in sent.json() if item["id"] == created["invitation_id"])
    assert row["can_manage_integrations"] is True

    received = client.get("/api/invitations/received", headers=_headers(coach))
    assert received.status_code == 200, received.text
    item = next(entry for entry in received.json() if entry["id"] == created["invitation_id"])
    assert item["can_manage_integrations"] is True

    accepted = client.post(
        f"/api/invitations/{created['invitation_id']}/accept",
        headers=_headers(coach),
    )
    assert accepted.status_code == 200, accepted.text
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is True


@pytest.mark.parametrize("via", ["token", "id"])
def test_coach_accepting_cannot_grant_integration_permission(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    via: str,
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    _verify_email(coach["id"])
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    created = _invite(
        client,
        athlete,
        kind="athlete_invites_coach",
        invitee_email=coach["email"],
        expires_in_days=7,
    )

    if via == "token":
        accepted = client.post(
            "/api/invitations/accept",
            headers=_headers(coach),
            json={"raw_token": created["raw_token"], "can_manage_integrations": True},
        )
    else:
        accepted = client.post(
            f"/api/invitations/{created['invitation_id']}/accept",
            headers=_headers(coach),
            json={"can_manage_integrations": True},
        )
    assert accepted.status_code == 200, accepted.text
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is False


@pytest.mark.parametrize("via", ["token", "id"])
@pytest.mark.parametrize("granted", [True, False])
def test_athlete_accepting_coaching_request_chooses_integration_permission(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    via: str,
    granted: bool,
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    _verify_email(athlete["id"])
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    created = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=athlete["email"],
        expires_in_days=7,
    )

    if via == "token":
        payload = {"raw_token": created["raw_token"]}
        if granted:
            payload["can_manage_integrations"] = True
        accepted = client.post(
            "/api/invitations/accept",
            headers=_headers(athlete),
            json=payload,
        )
    elif granted:
        accepted = client.post(
            f"/api/invitations/{created['invitation_id']}/accept",
            headers=_headers(athlete),
            json={"can_manage_integrations": True},
        )
    else:
        accepted = client.post(
            f"/api/invitations/{created['invitation_id']}/accept",
            headers=_headers(athlete),
        )
    assert accepted.status_code == 200, accepted.text
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is granted


def test_coach_cannot_set_permission_on_own_coaching_request(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    athlete = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    created = _invite(
        client,
        coach,
        kind="coach_invites_athlete",
        invitee_email=athlete["email"],
        expires_in_days=7,
        can_manage_integrations=True,
    )
    with session_scope() as session:
        invitation = session.get(Invitation, uuid.UUID(created["invitation_id"]))
        assert invitation is not None
        assert invitation.can_manage_integrations is False

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(athlete),
        json={"raw_token": created["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is False
