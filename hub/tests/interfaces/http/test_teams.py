from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from trainhard_hub.domain.identity.service import create_workspace
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    CoachAthlete,
    CoachTeam,
    CoachTeamMember,
)
from trainhard_hub.infrastructure.database.session import get_engine, session_scope


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _create_team(client: TestClient, user: dict[str, str], name: str = "Road Squad") -> dict:
    response = client.post(
        "/api/teams",
        headers=_headers(user),
        json={"name": name, "color": "#0EA5E9"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _link(coach: dict[str, str], athlete_id: uuid.UUID, *, allowed: bool = False) -> None:
    with session_scope() as session:
        session.add(
            CoachAthlete(
                coach_user_id=uuid.UUID(coach["id"]),
                athlete_id=athlete_id,
                can_manage_integrations=allowed,
            )
        )


def test_teams_crud_validation_and_normalized_name_conflicts(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    coach = make_user(role="coach")
    headers = _headers(coach)
    assert client.get("/api/teams").status_code == 401

    for payload in (
        {"name": "   "},
        {"name": "x" * 81},
        {"name": "Road", "color": "blue"},
        {"name": "Road", "color": "#12345"},
    ):
        response = client.post("/api/teams", headers=headers, json=payload)
        assert response.status_code == 400, response.text
    assert client.post("/api/teams", headers=headers, json={"color": "#0ea5e9"}).status_code == 422

    created = client.post(
        "/api/teams", headers=headers, json={"name": "  Road Squad  ", "color": "#0EA5E9"}
    )
    assert created.status_code == 201, created.text
    team = created.json()
    assert team["name"] == "Road Squad"
    assert team["color"] == "#0ea5e9"
    assert team["created_at"] is not None

    duplicate = client.post(
        "/api/teams", headers=headers, json={"name": "road squad", "color": "#10b981"}
    )
    assert duplicate.status_code == 409, duplicate.text
    other = _create_team(client, coach, "aaa Gravel")
    listed = client.get("/api/teams", headers=headers)
    assert listed.status_code == 200
    assert [row["name"] for row in listed.json()] == ["aaa Gravel", "Road Squad"]

    updated = client.patch(
        f"/api/teams/{team['id']}",
        headers=headers,
        json={"name": "  Endurance  ", "color": "#10B981"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Endurance"
    assert updated.json()["color"] == "#10b981"
    conflict = client.patch(
        f"/api/teams/{team['id']}", headers=headers, json={"name": "AAA GRAVEL"}
    )
    assert conflict.status_code == 409
    invalid = client.patch(f"/api/teams/{team['id']}", headers=headers, json={"color": "#gg0000"})
    assert invalid.status_code == 400
    for payload in ({"name": None}, {"color": None}):
        null_field = client.patch(f"/api/teams/{team['id']}", headers=headers, json=payload)
        assert null_field.status_code == 422
    case_change = client.patch(
        f"/api/teams/{team['id']}", headers=headers, json={"name": "endurance"}
    )
    assert case_change.status_code == 200
    assert case_change.json()["name"] == "endurance"
    noop = client.patch(f"/api/teams/{team['id']}", headers=headers, json={})
    assert noop.status_code == 200
    assert noop.json()["name"] == "endurance"
    assert noop.json()["color"] == "#10b981"

    assert client.delete(f"/api/teams/{other['id']}", headers=headers).status_code == 204
    assert client.delete(f"/api/teams/{other['id']}", headers=headers).status_code == 404
    assert [row["id"] for row in client.get("/api/teams", headers=headers).json()] == [team["id"]]


def test_team_isolation_assignment_and_delete_cascade(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    coach = make_user(role="both")
    other = make_user(role="both")
    team = _create_team(client, coach)
    other_team = _create_team(client, other, "Other coach team")
    assert [row["id"] for row in client.get("/api/teams", headers=_headers(coach)).json()] == [
        team["id"]
    ]
    assert [row["id"] for row in client.get("/api/teams", headers=_headers(other)).json()] == [
        other_team["id"]
    ]
    athlete_id = coach["owned_athlete_id"]
    other_athlete_id = other["owned_athlete_id"]

    patched = client.patch(
        f"/api/teams/{team['id']}", headers=_headers(other), json={"name": "Stolen"}
    )
    assert patched.status_code == 404, patched.text
    deleted = client.delete(f"/api/teams/{team['id']}", headers=_headers(other))
    assert deleted.status_code == 404, deleted.text

    forbidden = client.put(
        f"/api/athletes/{athlete_id}/team",
        headers=_headers(other),
        json={"team_id": other_team["id"]},
    )
    assert forbidden.status_code == 403
    wrong_team = client.put(
        f"/api/athletes/{other_athlete_id}/team",
        headers=_headers(other),
        json={"team_id": team["id"]},
    )
    assert wrong_team.status_code == 404
    missing_athlete = client.put(
        f"/api/athletes/{uuid.uuid4()}/team",
        headers=_headers(coach),
        json={"team_id": team["id"]},
    )
    assert missing_athlete.status_code == 404

    assigned = client.put(
        f"/api/athletes/{athlete_id}/team",
        headers=_headers(coach),
        json={"team_id": team["id"]},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json() == {"athlete_id": athlete_id, "team_id": team["id"]}
    listed = client.get("/api/athletes", headers=_headers(coach)).json()
    row = next(row for row in listed if row["athlete_id"] == athlete_id)
    assert row["team_id"] == team["id"]

    unassigned = client.put(
        f"/api/athletes/{athlete_id}/team", headers=_headers(coach), json={"team_id": None}
    )
    assert unassigned.status_code == 200
    assert unassigned.json()["team_id"] is None
    assert (
        client.put(
            f"/api/athletes/{athlete_id}/team",
            headers=_headers(coach),
            json={"team_id": team["id"]},
        ).status_code
        == 200
    )

    assert client.delete(f"/api/teams/{team['id']}", headers=_headers(coach)).status_code == 204
    with session_scope() as session:
        count = session.scalar(
            select(func.count())
            .select_from(CoachTeamMember)
            .where(
                CoachTeamMember.coach_user_id == uuid.UUID(coach["id"]),
                CoachTeamMember.athlete_id == uuid.UUID(athlete_id),
            )
        )
        assert count == 0
        assert session.get(CoachTeam, uuid.UUID(team["id"])) is None
    row = next(
        row
        for row in client.get("/api/athletes", headers=_headers(coach)).json()
        if row["athlete_id"] == athlete_id
    )
    assert row["team_id"] is None


def test_remove_coach_link_removes_team_membership(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    athlete_id = uuid.UUID(owner["owned_athlete_id"])
    _link(coach, athlete_id)
    team = _create_team(client, coach)
    assert (
        client.put(
            f"/api/athletes/{athlete_id}/team",
            headers=_headers(coach),
            json={"team_id": team["id"]},
        ).status_code
        == 200
    )

    removed = client.delete(
        f"/api/athletes/{athlete_id}/coaches/{coach['id']}", headers=_headers(owner)
    )
    assert removed.status_code == 204, removed.text
    with session_scope() as session:
        assert session.get(CoachTeamMember, (uuid.UUID(coach["id"]), athlete_id)) is None


def test_can_sync_matches_integration_permission_and_sources(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    coach = make_user(role="coach")
    unowned_id = create_workspace_id()
    unowned_empty_id = create_workspace_id()
    denied_id = uuid.UUID(make_user(role="athlete")["owned_athlete_id"])
    allowed_id = uuid.UUID(make_user(role="athlete")["owned_athlete_id"])
    empty_id = uuid.UUID(make_user(role="athlete")["owned_athlete_id"])
    polar_id = uuid.UUID(make_user(role="athlete")["owned_athlete_id"])
    for workspace_id, allowed in (
        (unowned_id, False),
        (unowned_empty_id, False),
        (denied_id, False),
        (allowed_id, True),
        (empty_id, True),
        (polar_id, True),
    ):
        _link(coach, workspace_id, allowed=allowed)
    with session_scope() as session:
        for index, workspace_id in enumerate(
            (unowned_id, unowned_empty_id, denied_id, allowed_id, empty_id, polar_id),
            start=1,
        ):
            athlete = session.get(Athlete, workspace_id)
            assert athlete is not None
            if workspace_id not in {unowned_empty_id, empty_id, polar_id}:
                athlete.tp_athlete_id = uuid.uuid4().int % 1_000_000_000_000 + index
            if workspace_id == polar_id:
                athlete.polar_access_token_encrypted = "encrypted-token"

    response = client.get("/api/athletes", headers=_headers(coach))
    assert response.status_code == 200, response.text
    by_id = {row["athlete_id"]: row for row in response.json()}
    assert by_id[str(unowned_id)]["can_sync"] is True
    assert by_id[str(unowned_empty_id)]["can_sync"] is False
    assert by_id[str(denied_id)]["can_sync"] is False
    assert by_id[str(allowed_id)]["can_sync"] is True
    assert by_id[str(empty_id)]["can_sync"] is False
    assert by_id[str(polar_id)]["can_sync"] is True


def test_athletes_list_batches_integration_permission_queries(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    coach = make_user(role="coach")
    workspace_ids = [create_workspace_id() for _ in range(3)]
    for workspace_id in workspace_ids:
        _link(coach, workspace_id, allowed=True)
    statements: list[str] = []

    def count_coach_link_queries(*args) -> None:
        statement = args[2]
        if statement.lstrip().startswith("SELECT") and "FROM coach_athletes" in statement:
            statements.append(statement)

    engine = get_engine()
    event.listen(engine, "before_cursor_execute", count_coach_link_queries)
    try:
        response = client.get("/api/athletes", headers=_headers(coach))
    finally:
        event.remove(engine, "before_cursor_execute", count_coach_link_queries)

    assert response.status_code == 200, response.text
    assert len(response.json()) == 3
    # One query resolves accessible ids and one batch-loads integration permission.
    assert len(statements) == 2, statements


def create_workspace_id() -> uuid.UUID:
    with session_scope() as session:
        return create_workspace(session, owner_user_id=None).id


def test_can_sync_own_workspace_with_and_without_integrations(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    user = make_user(role="athlete")
    athlete_id = uuid.UUID(user["owned_athlete_id"])
    headers = _headers(user)

    def listed() -> dict:
        response = client.get("/api/athletes", headers=headers)
        assert response.status_code == 200, response.text
        return next(row for row in response.json() if row["athlete_id"] == str(athlete_id))

    assert listed()["can_sync"] is False
    with session_scope() as session:
        athlete = session.get(Athlete, athlete_id)
        assert athlete is not None
        athlete.tp_athlete_id = uuid.uuid4().int % 1_000_000_000_000 + 1
    assert listed()["can_sync"] is True
    with session_scope() as session:
        athlete = session.get(Athlete, athlete_id)
        assert athlete is not None
        athlete.tp_athlete_id = None
        athlete.polar_access_token_encrypted = "encrypted-token"
    assert listed()["can_sync"] is True
    with session_scope() as session:
        athlete = session.get(Athlete, athlete_id)
        assert athlete is not None
        athlete.polar_access_token_encrypted = None
    assert listed()["can_sync"] is False
