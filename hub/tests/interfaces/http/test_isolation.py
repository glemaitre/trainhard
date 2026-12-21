from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient


def test_athletes_are_scoped_to_the_current_user(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    first = make_user(role="athlete")
    second = make_user(role="athlete")
    a_id = first["owned_athlete_id"]
    b_id = second["owned_athlete_id"]
    assert a_id and b_id and a_id != b_id

    listed = client.get(
        "/api/athletes",
        headers={"Authorization": f"Bearer {first['token']}"},
    )
    assert listed.status_code == 200
    ids = {row["athlete_id"] for row in listed.json()}
    assert a_id in ids
    assert b_id not in ids

    blocked = client.get(
        f"/api/athletes/{b_id}",
        headers={"Authorization": f"Bearer {first['token']}"},
    )
    assert blocked.status_code == 403
