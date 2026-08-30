from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from trainhard_hub.infrastructure.database.models import Workout
from trainhard_hub.infrastructure.database.session import session_scope

TP_ATHLETE_ID = 4242
TP_WORKOUT_TITLE = "Easy spin"
TP_WORKOUT_DAY = "2026-08-01"
TP_WORKOUT_ID = 9_000_001


@pytest.fixture(autouse=True)
def _reset_fake_tp_workspace(engine: Engine) -> None:
    """Tests share Postgres; seed-once import must start from a missing row."""
    _ = engine
    with session_scope() as session:
        session.execute(
            text("DELETE FROM athletes WHERE tp_athlete_id = :tp_id"),
            {"tp_id": TP_ATHLETE_ID},
        )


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

    listed_again = client.get("/api/users/me/tp-athletes", headers=_headers(registered_user))
    assert listed_again.json()[0]["coached_by_me"] is True
    assert listed_again.json()[0]["workspace_id"] == workspace_id


def test_sync_inserts_workout_stub_without_overwriting_athlete(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    _save_cookie(client, registered_user)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    athlete_id = imported.json()["athlete_id"]
    assert imported.json()["first_name"] == "Pat"

    edited = client.patch(
        f"/api/athletes/{athlete_id}",
        headers=_headers(registered_user),
        json={
            "first_name": "Jules",
            "settings_patch": {"age": 40, "powerThreshold": 200},
        },
    )
    assert edited.status_code == 200, edited.text

    again = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    assert again.status_code == 200
    assert again.json()["first_name"] == "Jules"
    assert again.json()["settings"]["age"] == 40
    assert again.json()["settings"]["powerThreshold"] == 200

    missing_profile = client.post(
        f"/api/athletes/{athlete_id}/refresh-profile",
        headers=_headers(registered_user),
    )
    assert missing_profile.status_code == 404
    missing_zones = client.post(
        f"/api/athletes/{athlete_id}/refresh-zones",
        headers=_headers(registered_user),
    )
    assert missing_zones.status_code == 404

    synced = client.post(
        f"/api/athletes/{athlete_id}/sync",
        headers=_headers(registered_user),
    )
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1

    after_sync = client.get(
        f"/api/athletes/{athlete_id}",
        headers=_headers(registered_user),
    )
    assert after_sync.json()["first_name"] == "Jules"
    assert after_sync.json()["settings"]["age"] == 40
    assert after_sync.json()["settings"]["powerThreshold"] == 200

    workouts = client.get(
        f"/api/athletes/{athlete_id}/workouts",
        headers=_headers(registered_user),
    )
    assert workouts.status_code == 200
    rows = workouts.json()
    assert len(rows) == 1
    assert rows[0]["workout_id"] == TP_WORKOUT_ID
    assert rows[0]["title"] == TP_WORKOUT_TITLE
    assert str(rows[0]["workout_day"]) == TP_WORKOUT_DAY
    assert rows[0]["tss_actual"] == 45

    with session_scope() as session:
        stub = session.get(Workout, TP_WORKOUT_ID)
        assert stub is not None
        stub.title = "Local title"
        stub.tss_actual = 99

    synced_again = client.post(
        f"/api/athletes/{athlete_id}/sync",
        headers=_headers(registered_user),
    )
    assert synced_again.status_code == 200
    workouts_again = client.get(
        f"/api/athletes/{athlete_id}/workouts",
        headers=_headers(registered_user),
    )
    assert workouts_again.json()[0]["title"] == "Local title"
    assert workouts_again.json()[0]["tss_actual"] == 99


def _sse_events(body: str) -> list[dict]:
    events: list[dict] = []
    for block in body.split("\n\n"):
        line = block.strip()
        if line.startswith("data:"):
            events.append(json.loads(line[5:].strip()))
    return events


def test_sync_stream_emits_listed_item_and_done(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    _save_cookie(client, registered_user)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    athlete_id = imported.json()["athlete_id"]

    streamed = client.post(
        f"/api/athletes/{athlete_id}/sync/stream",
        headers=_headers(registered_user),
    )
    assert streamed.status_code == 200, streamed.text
    assert "text/event-stream" in streamed.headers["content-type"]

    events = _sse_events(streamed.text)
    kinds = [event["kind"] for event in events]
    assert "start" in kinds
    listed = next(event for event in events if event["kind"] == "listed")
    assert listed["total"] == 1
    item = next(event for event in events if event["kind"] == "item")
    assert item["current"] == 1
    assert item["total"] == 1
    assert TP_WORKOUT_TITLE in item["message"]
    done = next(event for event in events if event["kind"] == "done")
    assert done["workouts"] == 1


def test_sync_reports_plan_match_ambiguities(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    _save_cookie(client, registered_user)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    athlete_id = imported.json()["athlete_id"]
    templates = client.get("/api/workout-templates", headers=_headers(registered_user))
    template_id = templates.json()[0]["template_id"]
    for _ in range(2):
        created = client.post(
            f"/api/athletes/{athlete_id}/planned-workouts",
            headers=_headers(registered_user),
            json={"template_id": template_id, "planned_day": TP_WORKOUT_DAY},
        )
        assert created.status_code == 200, created.text

    streamed = client.post(
        f"/api/athletes/{athlete_id}/sync/stream",
        headers=_headers(registered_user),
    )
    assert streamed.status_code == 200, streamed.text
    events = _sse_events(streamed.text)
    done = next(event for event in events if event["kind"] == "done")
    assert done["ambiguities"]
    day = done["ambiguities"][0]
    assert day["day"] == TP_WORKOUT_DAY
    assert len(day["plans"]) == 2
    assert len(day["workouts"]) == 1
    assert day["workouts"][0]["id"] == TP_WORKOUT_ID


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
