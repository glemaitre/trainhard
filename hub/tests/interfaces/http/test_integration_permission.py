from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from trainhard_hub.domain.identity.service import create_workspace
from trainhard_hub.infrastructure.database.models import Athlete, CoachAthlete, User
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.polar.oauth_state import save_polar_oauth_state

from ...infrastructure.fakes import TP_WORKOUT_ID  # noqa: TID252

TP_ATHLETE_ID = 4242


@pytest.fixture(autouse=True)
def _reset_integration_state(engine: Engine) -> None:
    _ = engine
    with session_scope() as session:
        session.execute(
            text("DELETE FROM athletes WHERE tp_athlete_id = :tp_id"),
            {"tp_id": TP_ATHLETE_ID},
        )
        session.execute(
            text(
                "DELETE FROM athletes WHERE id IN "
                "(SELECT athlete_id FROM workouts WHERE workout_id = :workout_id)"
            ),
            {"workout_id": TP_WORKOUT_ID},
        )
        session.execute(
            text(
                "UPDATE athletes SET polar_user_id = NULL, "
                "polar_access_token_encrypted = NULL, polar_connected_at = NULL, "
                "polar_last_synced_at = NULL, polar_token_expires_at = NULL"
            )
        )
        session.execute(text("DELETE FROM athlete_recovery_days"))
        session.execute(text("DELETE FROM polar_oauth_states"))


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _link_coach(
    workspace_id: uuid.UUID,
    coach: dict[str, str],
    *,
    can_manage_integrations: bool = False,
) -> None:
    with session_scope() as session:
        session.add(
            CoachAthlete(
                coach_user_id=uuid.UUID(coach["id"]),
                athlete_id=workspace_id,
                can_manage_integrations=can_manage_integrations,
            )
        )


def _save_cookie(client: TestClient, user: dict[str, str], cookie: str = "fake-tp-cookie") -> None:
    response = client.put(
        "/api/users/me/tp-credentials",
        headers=_headers(user),
        json={"cookie": cookie},
    )
    assert response.status_code == 200, response.text


def _owner_and_coach(
    make_user: Callable[..., dict[str, str]],
) -> tuple[dict[str, str], dict[str, str], uuid.UUID]:
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    return owner, coach, workspace_id


def _set_tp_connection(
    workspace_id: uuid.UUID,
    *,
    connector_user_id: uuid.UUID | None = None,
) -> None:
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = TP_ATHLETE_ID
        row.tp_connected_by_user_id = connector_user_id


def _set_polar_connection(workspace_id: uuid.UUID) -> None:
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.polar_user_id = 475
        row.polar_connected_at = datetime.now(UTC)


def test_coach_without_permission_gets_403_on_tp_connect(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    _save_cookie(client, coach)

    response = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert response.status_code == 403, response.text
    assert "coach they allow" in response.json()["detail"]


def test_coach_without_permission_gets_403_on_tp_disconnect(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    _set_tp_connection(workspace_id)

    response = client.delete(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
    )
    assert response.status_code == 403, response.text
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.tp_athlete_id == TP_ATHLETE_ID


def test_coach_without_permission_gets_403_on_sync(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    _save_cookie(client, coach)
    _set_tp_connection(workspace_id, connector_user_id=uuid.UUID(coach["id"]))

    response = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert response.status_code == 403, response.text


def test_coach_without_permission_gets_403_on_sync_stream(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    _save_cookie(client, coach)
    _set_tp_connection(workspace_id, connector_user_id=uuid.UUID(coach["id"]))

    response = client.post(f"/api/athletes/{workspace_id}/sync/stream", headers=_headers(coach))
    assert response.status_code == 403, response.text


def test_coach_without_permission_gets_403_on_polar_connect(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)

    response = client.get(
        f"/api/athletes/{workspace_id}/polar/connect",
        headers=_headers(coach),
    )
    assert response.status_code == 403, response.text


def test_coach_without_permission_polar_callback_redirects_with_error(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_polar: type,
) -> None:
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    with session_scope() as session:
        save_polar_oauth_state(
            session,
            state="polar-no-permission",
            athlete_id=workspace_id,
            user_id=uuid.UUID(coach["id"]),
        )

    response = client.get(
        "/oauth2/callback",
        params={"code": "auth-code", "state": "polar-no-permission"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    assert "polar=error" in response.headers["location"]
    assert fake_polar.last_code is None
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.polar_user_id is None
        assert row.polar_access_token_encrypted is None


def test_coach_without_permission_gets_403_on_polar_disconnect(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    _set_polar_connection(workspace_id)

    response = client.delete(
        f"/api/athletes/{workspace_id}/polar",
        headers=_headers(coach),
    )
    assert response.status_code == 403, response.text
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.polar_user_id == 475


def test_coach_without_permission_still_reads_detail_status_and_sync_status(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    _set_tp_connection(workspace_id, connector_user_id=uuid.UUID(owner["id"]))
    _set_polar_connection(workspace_id)

    detail = client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach))
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["tp_athlete_id"] == TP_ATHLETE_ID
    assert body["polar_user_id"] == 475
    assert body["can_manage_integrations"] is False
    assert body["integrations_requested_at"] is None

    status = client.get(
        f"/api/athletes/{workspace_id}/sync/status",
        headers=_headers(coach),
    )
    assert status.status_code == 200, status.text


def test_withdrawing_permission_takes_effect_on_next_request(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)

    granted = client.put(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations",
        headers=_headers(owner),
        json={"allowed": True},
    )
    assert granted.status_code == 200, granted.text
    assert granted.json()["can_manage_integrations"] is True

    _save_cookie(client, coach)
    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert synced.status_code == 200, synced.text

    withdrawn = client.put(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations",
        headers=_headers(owner),
        json={"allowed": False},
    )
    assert withdrawn.status_code == 200, withdrawn.text
    refused = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert refused.status_code == 403, refused.text


def test_withdrawal_between_polar_connect_and_callback_is_refused(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_polar: type,
) -> None:
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach, can_manage_integrations=True)

    connect = client.get(
        f"/api/athletes/{workspace_id}/polar/connect",
        headers=_headers(coach),
    )
    assert connect.status_code == 200, connect.text
    state = parse_qs(urlsplit(connect.json()["authorization_url"]).query)["state"][0]

    withdrawn = client.put(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations",
        headers=_headers(owner),
        json={"allowed": False},
    )
    assert withdrawn.status_code == 200, withdrawn.text

    callback = client.get(
        "/oauth2/callback",
        params={"code": "auth-code", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 303, callback.text
    assert "polar=error" in callback.headers["location"]
    assert fake_polar.last_code is None
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.polar_user_id is None
        assert row.polar_access_token_encrypted is None


def test_coach_with_permission_can_connect_sync_and_disconnect_tp(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach, can_manage_integrations=True)
    _save_cookie(client, coach)

    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    assert connected.json()["can_manage_integrations"] is True
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert synced.status_code == 200, synced.text
    disconnected = client.delete(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
    )
    assert disconnected.status_code == 204, disconnected.text


def test_coach_with_permission_can_connect_and_disconnect_polar(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_polar: type,
) -> None:
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach, can_manage_integrations=True)

    connect = client.get(
        f"/api/athletes/{workspace_id}/polar/connect",
        headers=_headers(coach),
    )
    assert connect.status_code == 200, connect.text
    state = parse_qs(urlsplit(connect.json()["authorization_url"]).query)["state"][0]
    callback = client.get(
        "/oauth2/callback",
        params={"code": "auth-code", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 303, callback.text
    assert "polar=connected" in callback.headers["location"]

    disconnected = client.delete(
        f"/api/athletes/{workspace_id}/polar",
        headers=_headers(coach),
    )
    assert disconnected.status_code == 200, disconnected.text
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.polar_user_id is None
        assert row.polar_access_token_encrypted is None


def test_owner_can_connect_sync_and_disconnect_tp(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    owner, _coach, workspace_id = _owner_and_coach(make_user)
    _save_cookie(client, owner)

    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(owner),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    assert connected.json()["can_manage_integrations"] is True
    assert connected.json()["integrations_requested_at"] is None
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(owner))
    assert synced.status_code == 200, synced.text
    disconnected = client.delete(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(owner),
    )
    assert disconnected.status_code == 204, disconnected.text


def test_only_coach_of_unowned_workspace_can_manage_integrations_without_permission(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    coach = make_user(role="coach")
    with session_scope() as session:
        workspace_id = create_workspace(session, owner_user_id=None).id
    _link_coach(workspace_id, coach, can_manage_integrations=False)
    _save_cookie(client, coach)

    detail = client.get(f"/api/athletes/{workspace_id}", headers=_headers(coach))
    assert detail.status_code == 200, detail.text
    assert detail.json()["can_manage_integrations"] is True

    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert synced.status_code == 200, synced.text
    disconnected = client.delete(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
    )
    assert disconnected.status_code == 204, disconnected.text


def test_claim_ends_no_owner_integration_access(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    coach = make_user(role="coach")
    athlete = make_user(role="athlete", provision_workspace=False)
    with session_scope() as session:
        workspace_id = create_workspace(session, owner_user_id=None).id
    _link_coach(workspace_id, coach, can_manage_integrations=False)
    _save_cookie(client, coach)

    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert synced.status_code == 200, synced.text

    claim = client.post(
        "/api/invitations",
        headers=_headers(coach),
        json={
            "kind": "coach_invites_athlete",
            "athlete_id": str(workspace_id),
            "invitee_email": athlete["email"],
            "expires_in_days": 7,
        },
    )
    assert claim.status_code == 200, claim.text
    accepted = client.post(
        "/api/invitations/accept",
        headers=_headers(athlete),
        json={"raw_token": claim.json()["raw_token"]},
    )
    assert accepted.status_code == 200, accepted.text

    refused_sync = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert refused_sync.status_code == 403, refused_sync.text
    refused_connect = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert refused_connect.status_code == 403, refused_connect.text


def test_only_owner_lists_grants_withdraws_and_answers_not_now(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        link.integrations_requested_at = datetime.now(UTC)

    assert (
        client.get(f"/api/athletes/{workspace_id}/coaches", headers=_headers(coach)).status_code
        == 403
    )
    for allowed in (True, False):
        assert (
            client.put(
                f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations",
                headers=_headers(coach),
                json={"allowed": allowed},
            ).status_code
            == 403
        )
    assert (
        client.delete(
            f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations-request",
            headers=_headers(coach),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/athletes/{workspace_id}/integrations-request",
            headers=_headers(owner),
        ).status_code
        == 403
    )

    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is False
        assert link.integrations_requested_at is not None


def test_owner_lists_coaches_with_permission_and_connector_state(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner, coach_one, workspace_id = _owner_and_coach(make_user)
    coach_two = make_user(role="coach")
    _link_coach(workspace_id, coach_one, can_manage_integrations=True)
    _link_coach(workspace_id, coach_two)
    with session_scope() as session:
        for coach, first, last in ((coach_one, "Ana", "One"), (coach_two, "Ben", "Two")):
            user = session.get(User, uuid.UUID(coach["id"]))
            assert user is not None
            user.first_name = first
            user.last_name = last
        link_two = session.get(CoachAthlete, (uuid.UUID(coach_two["id"]), workspace_id))
        assert link_two is not None
        link_two.integrations_requested_at = datetime.now(UTC)
    _set_tp_connection(workspace_id, connector_user_id=uuid.UUID(coach_one["id"]))

    response = client.get(f"/api/athletes/{workspace_id}/coaches", headers=_headers(owner))
    assert response.status_code == 200, response.text
    rows = {row["coach_user_id"]: row for row in response.json()}
    assert len(rows) == 2
    one = rows[coach_one["id"]]
    assert one["name"] == "Ana One"
    assert one["email"] == coach_one["email"]
    assert one["accepted_at"] is not None
    assert one["can_manage_integrations"] is True
    assert one["integrations_requested_at"] is None
    assert one["is_tp_connector"] is True
    two = rows[coach_two["id"]]
    assert two["can_manage_integrations"] is False
    assert two["integrations_requested_at"] is not None
    assert two["is_tp_connector"] is False


def test_request_permission_sets_and_updates_requested_time(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    old = datetime(2020, 1, 1, tzinfo=UTC)
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        link.integrations_requested_at = old

    response = client.post(
        f"/api/athletes/{workspace_id}/integrations-request",
        headers=_headers(coach),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["can_manage_integrations"] is False
    assert body["integrations_requested_at"] is not None
    assert datetime.fromisoformat(body["integrations_requested_at"]) > old


def test_granting_clears_request_and_turns_permission_on(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    requested = client.post(
        f"/api/athletes/{workspace_id}/integrations-request",
        headers=_headers(coach),
    )
    assert requested.status_code == 200, requested.text

    granted = client.put(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations",
        headers=_headers(owner),
        json={"allowed": True},
    )
    assert granted.status_code == 200, granted.text
    body = granted.json()
    assert body["can_manage_integrations"] is True
    assert body["integrations_requested_at"] is None
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is True
        assert link.integrations_requested_at is None


def test_not_now_clears_request_and_leaves_permission_off(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    requested = client.post(
        f"/api/athletes/{workspace_id}/integrations-request",
        headers=_headers(coach),
    )
    assert requested.status_code == 200, requested.text

    cleared = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations-request",
        headers=_headers(owner),
    )
    assert cleared.status_code == 204, cleared.text
    with session_scope() as session:
        link = session.get(CoachAthlete, (uuid.UUID(coach["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is False
        assert link.integrations_requested_at is None


def test_request_conflicts_when_permission_exists_or_workspace_has_no_owner(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach, can_manage_integrations=True)
    existing = client.post(
        f"/api/athletes/{workspace_id}/integrations-request",
        headers=_headers(coach),
    )
    assert existing.status_code == 409, existing.text

    unowned_coach = make_user(role="coach")
    with session_scope() as session:
        unowned_id = create_workspace(session, owner_user_id=None).id
    _link_coach(unowned_id, unowned_coach)
    unowned = client.post(
        f"/api/athletes/{unowned_id}/integrations-request",
        headers=_headers(unowned_coach),
    )
    assert unowned.status_code == 409, unowned.text


def test_grant_and_withdraw_unknown_link_returns_404(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
) -> None:
    owner, _coach, workspace_id = _owner_and_coach(make_user)
    missing_coach_id = uuid.uuid4()
    put = client.put(
        f"/api/athletes/{workspace_id}/coaches/{missing_coach_id}/integrations",
        headers=_headers(owner),
        json={"allowed": True},
    )
    assert put.status_code == 404, put.text
    delete = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{missing_coach_id}/integrations-request",
        headers=_headers(owner),
    )
    assert delete.status_code == 404, delete.text


def test_withdrawing_permission_keeps_connection_and_owner_can_sync(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach, can_manage_integrations=True)
    _save_cookie(client, coach, "coach-cookie-value")
    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text

    withdrawn = client.put(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}/integrations",
        headers=_headers(owner),
        json={"allowed": False},
    )
    assert withdrawn.status_code == 200, withdrawn.text
    detail = client.get(f"/api/athletes/{workspace_id}", headers=_headers(owner))
    assert detail.status_code == 200, detail.text
    assert detail.json()["tp_athlete_id"] == TP_ATHLETE_ID
    assert detail.json()["tp_connected_by"]["is_caller"] is False

    fake_tp.last_instance = None
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(owner))
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1
    assert fake_tp.last_instance is not None
    assert fake_tp.last_instance.cookie == "coach-cookie-value"


def test_linked_coach_without_permission_cannot_connect_to_change_connector(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    _owner, coach, workspace_id = _owner_and_coach(make_user)
    _link_coach(workspace_id, coach)
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = TP_ATHLETE_ID
    _save_cookie(client, coach)

    response = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert response.status_code == 403, response.text
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.tp_connected_by_user_id is None
