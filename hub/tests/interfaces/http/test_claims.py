from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine

from trainhard_hub.domain.identity.service import create_workspace
from trainhard_hub.infrastructure.crypto import encrypt
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    AthleteRecoveryDay,
    AthleteThresholdEvent,
    CoachAthlete,
    Invitation,
    PlannedWorkout,
    PolarOauthState,
    SavedRoute,
    Sync,
    User,
    Workout,
)
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.interfaces.http.app import create_app

from ...infrastructure.fakes import TP_WORKOUT  # noqa: TID252

TP_ATHLETE_ID = 4242


@pytest.fixture(autouse=True)
def _reset_claim_state(engine: Engine) -> None:
    _ = engine

    def cleanup() -> None:
        with session_scope() as session:
            session.execute(
                text("DELETE FROM athletes WHERE tp_athlete_id = :tp_id"),
                {"tp_id": TP_ATHLETE_ID},
            )

    cleanup()
    yield
    cleanup()


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _unique_int() -> int:
    return uuid.uuid4().int % 10**12


def _create_claim(
    client: TestClient,
    coach: dict[str, str],
    athlete_id: uuid.UUID,
    *,
    invitee_email: str | None = None,
) -> dict:
    payload: dict[str, object] = {
        "kind": "coach_invites_athlete",
        "athlete_id": str(athlete_id),
        "expires_in_days": 7,
    }
    if invitee_email is not None:
        payload["invitee_email"] = invitee_email
    response = client.post("/api/invitations", headers=_headers(coach), json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def _unowned_linked_workspace(
    coach: dict[str, str],
    *,
    can_manage_integrations: bool = False,
) -> uuid.UUID:
    with session_scope() as session:
        workspace_id = create_workspace(session, owner_user_id=None).id
        session.add(
            CoachAthlete(
                coach_user_id=uuid.UUID(coach["id"]),
                athlete_id=workspace_id,
                can_manage_integrations=can_manage_integrations,
            )
        )
    return workspace_id


def _seed_blocker(
    kind: str,
    *,
    claimer: dict[str, str],
    own_workspace_id: uuid.UUID,
    extra_coach: dict[str, str],
) -> None:
    with session_scope() as session:
        if kind == "workouts":
            session.add(
                Workout(
                    workout_id=_unique_int(),
                    athlete_id=own_workspace_id,
                    workout_day=date(2026, 1, 1),
                    title="Own ride",
                )
            )
        elif kind == "planned_workouts":
            session.add(
                PlannedWorkout(
                    athlete_id=own_workspace_id,
                    planned_day=date(2026, 1, 2),
                    estimated_tss=45,
                    estimated_duration_h=1,
                    estimated_if=0.75,
                )
            )
        elif kind == "saved_routes":
            session.add(
                SavedRoute(
                    athlete_id=own_workspace_id,
                    name="Own route",
                    geometry={"points": []},
                    geometry_hash=uuid.uuid4().hex,
                    distance_m=1000,
                    ascent_m=10,
                    descent_m=10,
                    south=0,
                    west=0,
                    north=1,
                    east=1,
                    centroid_lat=0.5,
                    centroid_lng=0.5,
                    preview_points=[],
                )
            )
        elif kind == "threshold_events":
            session.add(
                AthleteThresholdEvent(
                    athlete_id=own_workspace_id,
                    metric="ftp",
                    value=280,
                    source="manual",
                    effective_on=date(2026, 1, 1),
                )
            )
        elif kind == "recovery_days":
            session.add(
                AthleteRecoveryDay(
                    athlete_id=own_workspace_id,
                    date=date(2026, 1, 1),
                    source="polar",
                )
            )
        elif kind == "coach_links":
            session.add(
                CoachAthlete(
                    coach_user_id=uuid.UUID(extra_coach["id"]),
                    athlete_id=own_workspace_id,
                )
            )
        elif kind == "trainingpeaks":
            own = session.get(Athlete, own_workspace_id)
            assert own is not None
            own.tp_athlete_id = _unique_int() + 10**12
            own.tp_connected_by_user_id = uuid.UUID(claimer["id"])
        elif kind == "polar":
            own = session.get(Athlete, own_workspace_id)
            assert own is not None
            own.polar_user_id = _unique_int() + 10**12
            own.polar_access_token_encrypted = "encrypted-token"
            own.polar_connected_at = datetime.now(UTC)
        elif kind == "syncs":
            session.add(Sync(athlete_id=own_workspace_id, status="done", message="Done"))
        elif kind == "invitations":
            session.add(
                Invitation(
                    token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
                    kind="athlete_invites_coach",
                    inviter_user_id=uuid.UUID(claimer["id"]),
                    athlete_id=own_workspace_id,
                    expires_at=datetime.now(UTC) + timedelta(days=7),
                )
            )
        elif kind == "polar_oauth_states":
            session.add(
                PolarOauthState(
                    state=uuid.uuid4().hex,
                    athlete_id=own_workspace_id,
                    user_id=uuid.UUID(claimer["id"]),
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                )
            )
        else:
            raise AssertionError(f"Unknown blocker kind: {kind}")


def _blocker_was_kept(kind: str, own_workspace_id: uuid.UUID) -> bool:
    with session_scope() as session:
        own = session.get(Athlete, own_workspace_id)
        if own is None:
            return False
        if kind == "trainingpeaks":
            return (
                own.tp_athlete_id is not None and own.tp_connected_by_user_id is not None
            )
        if kind == "polar":
            return own.polar_user_id is not None and own.polar_access_token_encrypted is not None
        model = {
            "workouts": Workout,
            "planned_workouts": PlannedWorkout,
            "saved_routes": SavedRoute,
            "threshold_events": AthleteThresholdEvent,
            "recovery_days": AthleteRecoveryDay,
            "coach_links": CoachAthlete,
            "syncs": Sync,
            "invitations": Invitation,
            "polar_oauth_states": PolarOauthState,
        }[kind]
        count = session.scalar(
            select(func.count()).select_from(model).where(model.athlete_id == own_workspace_id)
        )
        return bool(count)


BLOCKER_KINDS = [
    "workouts",
    "planned_workouts",
    "saved_routes",
    "threshold_events",
    "recovery_days",
    "coach_links",
    "trainingpeaks",
    "polar",
    "syncs",
    "invitations",
    "polar_oauth_states",
]


@pytest.mark.parametrize("kind", BLOCKER_KINDS)
def test_claim_refuses_to_delete_workspace_with_data(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    kind: str,
) -> None:
    coach = make_user(role="coach")
    claimer = make_user(role="athlete")
    extra_coach = make_user(role="coach")
    own_workspace_id = uuid.UUID(claimer["owned_athlete_id"])
    target_id = _unowned_linked_workspace(coach)
    _seed_blocker(
        kind,
        claimer=claimer,
        own_workspace_id=own_workspace_id,
        extra_coach=extra_coach,
    )
    claim = _create_claim(client, coach, target_id, invitee_email=claimer["email"])

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(claimer),
        json={"raw_token": claim["raw_token"]},
    )

    assert accepted.status_code == 409, accepted.text
    body = accepted.json()
    assert body["detail"]
    assert kind in body["blockers"]
    with session_scope() as session:
        own = session.get(Athlete, own_workspace_id)
        assert own is not None
        assert own.owner_user_id == uuid.UUID(claimer["id"])
        target = session.get(Athlete, target_id)
        assert target is not None
        assert target.owner_user_id is None
        invitation = session.get(Invitation, uuid.UUID(claim["invitation_id"]))
        assert invitation is not None
        assert invitation.accepted_at is None
        assert invitation.declined_at is None
        assert invitation.accepted_by_user_id is None
    assert _blocker_was_kept(kind, own_workspace_id)


def test_claim_deletes_empty_own_workspace_and_succeeds(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    claimer = make_user(role="athlete")
    own_workspace_id = uuid.UUID(claimer["owned_athlete_id"])
    target_id = _unowned_linked_workspace(coach)
    kept_workout_id = _unique_int()
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=kept_workout_id,
                athlete_id=target_id,
                workout_day=date(2026, 1, 3),
                title="Imported ride",
            )
        )
    claim = _create_claim(client, coach, target_id, invitee_email=claimer["email"])

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(claimer),
        json={"raw_token": claim["raw_token"]},
    )

    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["user"]["owned_athlete_id"] == str(target_id)
    with session_scope() as session:
        assert session.get(Athlete, own_workspace_id) is None
        target = session.get(Athlete, target_id)
        assert target is not None
        assert target.owner_user_id == uuid.UUID(claimer["id"])
        assert session.get(Workout, kept_workout_id) is not None
        invitation = session.get(Invitation, uuid.UUID(claim["invitation_id"]))
        assert invitation is not None
        assert invitation.accepted_at is not None


@pytest.mark.parametrize("can_manage_integrations", [False, True])
def test_claim_keeps_history_coach_link_and_connections(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
    fake_polar: type,
    test_config,
    can_manage_integrations: bool,
) -> None:
    _ = fake_polar
    coach = make_user(role="coach")
    claimer = make_user(role="athlete", provision_workspace=False)
    with session_scope() as session:
        coach_row = session.get(User, uuid.UUID(coach["id"]))
        assert coach_row is not None
        coach_row.first_name = "Sam"
        coach_row.last_name = "Coach"
    target_id = _unowned_linked_workspace(
        coach, can_manage_integrations=can_manage_integrations
    )
    workout_id = _unique_int()
    polar_user_id = _unique_int() + 10**12
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=target_id,
                workout_day=date(2026, 1, 4),
                title="Imported ride",
            )
        )
        target = session.get(Athlete, target_id)
        assert target is not None
        target.tp_athlete_id = TP_ATHLETE_ID
        target.tp_connected_by_user_id = uuid.UUID(coach["id"])
        target.polar_user_id = polar_user_id
        target.polar_access_token_encrypted = encrypt(
            "polar-access-token", test_config.secret_key
        )
        target.polar_connected_at = datetime(2026, 1, 1, tzinfo=UTC)
    cookie_response = client.put(
        "/api/users/me/tp-credentials",
        headers=_headers(coach),
        json={"cookie": "coach-cookie-value-123"},
    )
    assert cookie_response.status_code == 200, cookie_response.text
    claim = _create_claim(client, coach, target_id, invitee_email=claimer["email"])

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(claimer),
        json={"raw_token": claim["raw_token"]},
    )

    assert accepted.status_code == 200, accepted.text
    with session_scope() as session:
        target = session.get(Athlete, target_id)
        assert target is not None
        assert target.owner_user_id == uuid.UUID(claimer["id"])
        assert target.tp_athlete_id == TP_ATHLETE_ID
        assert target.tp_connected_by_user_id == uuid.UUID(coach["id"])
        assert target.polar_user_id == polar_user_id
        assert target.polar_access_token_encrypted is not None
        assert target.polar_connected_at == datetime(2026, 1, 1, tzinfo=UTC)
        assert session.get(Workout, workout_id) is not None
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), target_id))
        assert link is not None
        assert link.can_manage_integrations is can_manage_integrations
        user = session.get(User, uuid.UUID(claimer["id"]))
        assert user is not None
        assert user.is_athlete is True

    assert client.get(f"/api/athletes/{target_id}", headers=_headers(coach)).status_code == 200
    assert client.get(f"/api/athletes/{target_id}", headers=_headers(claimer)).status_code == 200

    fake_tp.workouts = [dict(TP_WORKOUT, workoutId=_unique_int() + 10**13)]
    fake_tp.details = {}
    fake_tp.files = {}
    fake_tp.last_instance = None
    sync_user = coach if can_manage_integrations else claimer
    synced = client.post(f"/api/athletes/{target_id}/sync", headers=_headers(sync_user))
    assert synced.status_code == 200, synced.text
    assert fake_tp.last_instance is not None
    assert fake_tp.last_instance.cookie == "coach-cookie-value-123"


def test_second_claimer_gets_409_and_owner_is_unchanged(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    first = make_user(role="athlete", provision_workspace=False)
    second = make_user(role="athlete", provision_workspace=False)
    target_id = _unowned_linked_workspace(coach)
    first_claim = _create_claim(client, coach, target_id, invitee_email=first["email"])
    second_claim = _create_claim(client, coach, target_id, invitee_email=second["email"])

    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(first),
        json={"raw_token": first_claim["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text
    refused = client.post(
        "/api/invitations/accept",
        headers=_headers(second),
        json={"raw_token": second_claim["raw_token"]},
    )

    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == "This workspace already has an owner"
    with session_scope() as session:
        target = session.get(Athlete, target_id)
        assert target is not None
        assert target.owner_user_id == uuid.UUID(first["id"])
        invitation = session.get(Invitation, uuid.UUID(second_claim["invitation_id"]))
        assert invitation is not None
        assert invitation.accepted_at is None


def test_concurrent_claims_leave_one_owner(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    _ = client
    coach = make_user(role="coach")
    first = make_user(role="athlete", provision_workspace=False)
    second = make_user(role="athlete", provision_workspace=False)
    target_id = _unowned_linked_workspace(coach)
    first_claim = _create_claim(client, coach, target_id, invitee_email=first["email"])
    second_claim = _create_claim(client, coach, target_id, invitee_email=second["email"])

    async def run() -> list[httpx.Response]:
        app = create_app()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as async_client:
            return await asyncio.gather(
                async_client.post(
                    "/api/invitations/accept",
                    headers=_headers(first),
                    json={"raw_token": first_claim["raw_token"]},
                ),
                async_client.post(
                    "/api/invitations/accept",
                    headers=_headers(second),
                    json={"raw_token": second_claim["raw_token"]},
                ),
            )

    responses = asyncio.run(run())
    statuses = sorted(response.status_code for response in responses)
    assert statuses == [200, 409], [response.text for response in responses]
    with session_scope() as session:
        target = session.get(Athlete, target_id)
        assert target is not None
        assert target.owner_user_id in {
            uuid.UUID(first["id"]),
            uuid.UUID(second["id"]),
        }
        accepted = session.scalar(
            select(func.count())
            .select_from(Invitation)
            .where(
                Invitation.id.in_(
                    [
                        uuid.UUID(first_claim["invitation_id"]),
                        uuid.UUID(second_claim["invitation_id"]),
                    ]
                ),
                Invitation.accepted_at.is_not(None),
            )
        )
        assert accepted == 1


def test_create_claim_on_owned_workspace_is_refused(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.add(
            CoachAthlete(coach_user_id=uuid.UUID(coach["id"]), athlete_id=workspace_id)
        )

    response = client.post(
        "/api/invitations",
        headers=_headers(coach),
        json={
            "kind": "coach_invites_athlete",
            "athlete_id": str(workspace_id),
            "expires_in_days": 7,
        },
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "This workspace already has an owner"
    with session_scope() as session:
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


def test_claim_by_unlinked_coach_is_refused(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    workspace_id = _unowned_linked_workspace(make_user(role="coach"))

    response = client.post(
        "/api/invitations",
        headers=_headers(coach),
        json={
            "kind": "coach_invites_athlete",
            "athlete_id": str(workspace_id),
            "expires_in_days": 7,
        },
    )

    assert response.status_code == 403, response.text


def test_peek_returns_claim_fields_only_for_claims(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    with session_scope() as session:
        coach_row = session.get(User, uuid.UUID(coach["id"]))
        assert coach_row is not None
        coach_row.first_name = "Anna"
        coach_row.last_name = "Costa"
    target_id = _unowned_linked_workspace(coach, can_manage_integrations=True)
    with session_scope() as session:
        for index in range(2):
            session.add(
                Workout(
                    workout_id=_unique_int(),
                    athlete_id=target_id,
                    workout_day=date(2026, 1, 5 + index),
                )
            )
    claim = _create_claim(client, coach, target_id, invitee_email="claim@example.com")
    request = client.post(
        "/api/invitations",
        headers=_headers(coach),
        json={
            "kind": "coach_invites_athlete",
            "invitee_email": "request@example.com",
        },
    )
    assert request.status_code == 200, request.text

    claim_peek = client.get(f"/api/invitations/peek/{claim['raw_token']}")
    assert claim_peek.status_code == 200, claim_peek.text
    assert claim_peek.json()["is_claim"] is True
    assert claim_peek.json()["inviter_name"] == "Anna Costa"
    assert claim_peek.json()["athlete_display"] is None
    assert claim_peek.json()["claim_workout_count"] == 2
    assert claim_peek.json()["claim_can_manage_integrations"] is True

    request_peek = client.get(f"/api/invitations/peek/{request.json()['raw_token']}")
    assert request_peek.status_code == 200, request_peek.text
    assert request_peek.json()["is_claim"] is False
    assert request_peek.json()["claim_workout_count"] is None
    assert request_peek.json()["claim_can_manage_integrations"] is None


def test_claim_can_be_declined(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    claimer = make_user(role="athlete", provision_workspace=False)
    target_id = _unowned_linked_workspace(coach)
    claim = _create_claim(client, coach, target_id, invitee_email=claimer["email"])

    declined = client.post(
        "/api/invitations/decline",
        headers=_headers(claimer),
        json={"raw_token": claim["raw_token"]},
    )

    assert declined.status_code == 204, declined.text
    with session_scope() as session:
        invitation = session.get(Invitation, uuid.UUID(claim["invitation_id"]))
        assert invitation is not None
        assert invitation.declined_at is not None
        target = session.get(Athlete, target_id)
        assert target is not None
        assert target.owner_user_id is None


def test_claim_email_binding_still_applies(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    invitee = make_user(role="athlete", provision_workspace=False)
    stranger = make_user(role="athlete", provision_workspace=False)
    target_id = _unowned_linked_workspace(coach)
    claim = _create_claim(client, coach, target_id, invitee_email=invitee["email"])

    refused = client.post(
        "/api/invitations/accept",
        headers=_headers(stranger),
        json={"raw_token": claim["raw_token"]},
    )

    assert refused.status_code == 403, refused.text
    assert refused.json()["detail"] == "This invitation was sent to a different email address"
    with session_scope() as session:
        target = session.get(Athlete, target_id)
        assert target is not None
        assert target.owner_user_id is None
        invitation = session.get(Invitation, uuid.UUID(claim["invitation_id"]))
        assert invitation is not None
        assert invitation.accepted_at is None


def test_athletes_list_reports_whether_a_workspace_has_an_owner(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    coach = make_user(role="coach")
    owner = make_user(role="athlete")
    owned_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.add(CoachAthlete(coach_user_id=uuid.UUID(coach["id"]), athlete_id=owned_id))
    unowned_id = _unowned_linked_workspace(coach)

    listed = client.get("/api/athletes", headers=_headers(coach))

    assert listed.status_code == 200, listed.text
    by_id = {row["athlete_id"]: row for row in listed.json()}
    assert by_id[str(owned_id)]["has_owner"] is True
    assert by_id[str(unowned_id)]["has_owner"] is False
