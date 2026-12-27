from __future__ import annotations

import asyncio
import json
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine
from trainhard_hub.domain.ingest import sync as ingest_sync
from trainhard_hub.infrastructure.crypto import encrypt
from trainhard_hub.infrastructure.database.models import Athlete, CoachAthlete, User, Workout
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.interfaces.http.app import create_app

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
        session.execute(
            text(
                "DELETE FROM athletes WHERE id IN "
                "(SELECT athlete_id FROM workouts WHERE workout_id = :workout_id)"
            ),
            {"workout_id": TP_WORKOUT_ID},
        )


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _save_cookie(
    client: TestClient,
    user: dict[str, str],
    cookie: str = "fake-tp-cookie-value",
    *,
    expected_tp_user_id: int = 99,
) -> str:
    resp = client.put(
        "/api/users/me/tp-credentials",
        headers=_headers(user),
        json={"cookie": cookie},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["connected"] is True
    assert resp.json()["tp_user_id"] == expected_tp_user_id
    return cookie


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


def test_import_of_workspace_linked_to_another_coach_is_conflict(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    other_coach = make_user(role="coach")
    _save_cookie(client, registered_user)
    first = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    assert first.status_code == 200, first.text
    workspace_id = uuid.UUID(first.json()["athlete_id"])

    _save_cookie(client, other_coach)
    second = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(other_coach),
    )
    assert second.status_code == 409, second.text

    with session_scope() as session:
        assert session.get(CoachAthlete, (uuid.UUID(other_coach["id"]), workspace_id)) is None
        assert (
            session.get(CoachAthlete, (uuid.UUID(registered_user["id"]), workspace_id)) is not None
        )


def test_import_of_owned_workspace_is_conflict(
    client: TestClient,
    registered_user: dict[str, str],
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    owner = make_user(role="coach")
    with session_scope() as session:
        session.add(
            Athlete(
                tp_athlete_id=TP_ATHLETE_ID,
                owner_user_id=uuid.UUID(owner["id"]),
                first_name="Pat",
            )
        )

    _save_cookie(client, registered_user)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    assert imported.status_code == 409, imported.text

    with session_scope() as session:
        workspace_id = session.scalar(
            select(Athlete.id).where(Athlete.tp_athlete_id == TP_ATHLETE_ID)
        )
        assert workspace_id is not None
        assert session.get(CoachAthlete, (uuid.UUID(registered_user["id"]), workspace_id)) is None


def test_import_links_coach_to_workspace_without_owner_or_coach(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    with session_scope() as session:
        session.add(Athlete(tp_athlete_id=TP_ATHLETE_ID, first_name="Pat"))

    _save_cookie(client, registered_user)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    assert imported.status_code == 200, imported.text
    workspace_id = uuid.UUID(imported.json()["athlete_id"])

    with session_scope() as session:
        count = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(
                CoachAthlete.coach_user_id == uuid.UUID(registered_user["id"]),
                CoachAthlete.athlete_id == workspace_id,
            )
        )
        assert count == 1
        link = session.get(CoachAthlete, (uuid.UUID(registered_user["id"]), workspace_id))
        assert link is not None
        assert link.can_manage_integrations is True


def test_import_links_coach_and_repeat_import_creates_no_duplicate(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    _save_cookie(client, registered_user)
    first = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(registered_user),
    )
    assert second.status_code == 200, second.text
    workspace_id = uuid.UUID(first.json()["athlete_id"])
    assert uuid.UUID(second.json()["athlete_id"]) == workspace_id

    with session_scope() as session:
        count = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(
                CoachAthlete.coach_user_id == uuid.UUID(registered_user["id"]),
                CoachAthlete.athlete_id == workspace_id,
            )
        )
        assert count == 1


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

    streamed_again = client.post(
        f"/api/athletes/{athlete_id}/sync/stream",
        headers=_headers(registered_user),
    )
    done_again = next(
        event for event in _sse_events(streamed_again.text) if event["kind"] == "done"
    )
    assert not done_again["ambiguities"]


def test_resync_does_not_relink_an_unlinked_plan(
    client: TestClient, registered_user: dict[str, str], fake_tp: type
) -> None:
    _ = fake_tp
    athlete_id = _import_workspace(client, registered_user)
    templates = client.get("/api/workout-templates", headers=_headers(registered_user))
    created = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=_headers(registered_user),
        json={"template_id": templates.json()[0]["template_id"], "planned_day": TP_WORKOUT_DAY},
    )
    assert created.status_code == 200, created.text
    plan_id = created.json()["id"]

    first = client.post(f"/api/athletes/{athlete_id}/sync", headers=_headers(registered_user))
    assert first.status_code == 200, first.text
    linked = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan_id}",
        headers=_headers(registered_user),
    )
    assert linked.json()["completed_workout_id"] == TP_WORKOUT_ID

    unlinked = client.delete(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan_id}/link",
        headers=_headers(registered_user),
    )
    assert unlinked.status_code == 200, unlinked.text
    second = client.post(f"/api/athletes/{athlete_id}/sync", headers=_headers(registered_user))
    assert second.status_code == 200, second.text
    after = client.get(
        f"/api/athletes/{athlete_id}/planned-workouts/{plan_id}",
        headers=_headers(registered_user),
    )
    assert after.json()["completed_workout_id"] is None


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


def _import_workspace(client: TestClient, user: dict[str, str]) -> uuid.UUID:
    _save_cookie(client, user)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(user),
    )
    assert imported.status_code == 200, imported.text
    return uuid.UUID(imported.json()["athlete_id"])


def _gpx() -> bytes:
    start = datetime(2026, 8, 1, 7, 0, tzinfo=UTC)
    points = []
    for index in range(12):
        stamp = (start + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        points.append(
            "<trkpt lat='45.0' lon='5.0'>"
            f"<ele>100</ele><time>{stamp}</time><power>{100 + index}</power><hr>150</hr>"
            "</trkpt>"
        )
    return (
        "<?xml version='1.0'?><gpx version='1.1'><trk><trkseg>"
        + "".join(points)
        + "</trkseg></trk></gpx>"
    ).encode()


def _workout_count(workspace_id: uuid.UUID) -> int:
    with session_scope() as session:
        return (
            session.scalar(
                select(func.count()).select_from(Workout).where(Workout.athlete_id == workspace_id)
            )
            or 0
        )


def test_sse_client_disconnect_does_not_stop_sync(
    client: TestClient,
    registered_user: dict[str, str],
    fake_tp: type,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _import_workspace(client, registered_user)
    fake_tp.workouts = [
        {
            "workoutId": TP_WORKOUT_ID + index,
            "title": f"Ride {index}",
            "workoutDay": TP_WORKOUT_DAY,
        }
        for index in range(3)
    ]
    started = threading.Event()
    release = threading.Event()

    async def slow_details(self: object, athlete_id: int, workout_id: int) -> None:
        _ = self, athlete_id, workout_id
        started.set()
        await asyncio.to_thread(release.wait)
        return None

    monkeypatch.setattr(fake_tp, "get_workout_details", slow_details)
    finished = threading.Event()
    try:
        with client.stream(
            "POST",
            f"/api/athletes/{workspace_id}/sync/stream",
            headers=_headers(registered_user),
        ) as response:
            assert response.status_code == 200
            for line in response.iter_lines():
                if line.startswith("data:"):
                    event = json.loads(line[5:].strip())
                    if event["kind"] == "listed":
                        break
            assert started.wait(5)
            running = client.app.state.sync_registry.current(workspace_id)
            assert running is not None and running.task is not None
            running.task.add_done_callback(lambda _: finished.set())
    finally:
        release.set()

    assert finished.wait(10)
    assert _workout_count(workspace_id) == 3
    status = client.get(
        f"/api/athletes/{workspace_id}/sync/status", headers=_headers(registered_user)
    )
    assert status.status_code == 200
    assert status.json()["status"] == "done"


def test_concurrent_sync_returns_409_without_duplicate_workouts(
    client: TestClient,
    registered_user: dict[str, str],
    fake_tp: type,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _import_workspace(client, registered_user)
    started = threading.Event()
    release = threading.Event()

    async def slow_details(self: object, athlete_id: int, workout_id: int) -> None:
        _ = self, athlete_id, workout_id
        started.set()
        await asyncio.to_thread(release.wait)
        return None

    monkeypatch.setattr(fake_tp, "get_workout_details", slow_details)

    async def run() -> None:
        app = create_app()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as async_client:
            first = asyncio.create_task(
                async_client.post(
                    f"/api/athletes/{workspace_id}/sync", headers=_headers(registered_user)
                )
            )
            await asyncio.to_thread(started.wait)
            second_response = await async_client.post(
                f"/api/athletes/{workspace_id}/sync", headers=_headers(registered_user)
            )
            assert second_response.status_code == 409, second_response.text
            release.set()
            first_response = await first
            assert first_response.status_code == 200, first_response.text

    asyncio.run(run())
    assert _workout_count(workspace_id) == 1


def test_running_sync_status_can_be_rejoined_and_restart_marks_interrupted(
    client: TestClient,
    registered_user: dict[str, str],
    fake_tp: type,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _import_workspace(client, registered_user)
    started = threading.Event()
    release = threading.Event()

    async def slow_details(self: object, athlete_id: int, workout_id: int) -> None:
        _ = self, athlete_id, workout_id
        started.set()
        await asyncio.to_thread(release.wait)
        return None

    monkeypatch.setattr(fake_tp, "get_workout_details", slow_details)
    with ThreadPoolExecutor(max_workers=1) as pool:
        syncing = pool.submit(
            client.post,
            f"/api/athletes/{workspace_id}/sync",
            headers=_headers(registered_user),
        )
        assert started.wait(5)
        status = client.get(
            f"/api/athletes/{workspace_id}/sync/status", headers=_headers(registered_user)
        )
        assert status.json()["status"] == "running"
        with client.stream(
            "POST",
            f"/api/athletes/{workspace_id}/sync/stream",
            headers=_headers(registered_user),
        ) as response:
            replayed = []
            for line in response.iter_lines():
                if line.startswith("data:"):
                    event = json.loads(line[5:].strip())
                    replayed.append(event["kind"])
                    if event["kind"] == "listed":
                        break
            assert replayed == ["start", "listed"]
        release.set()
        assert syncing.result(timeout=10).status_code == 200

    from trainhard_hub.domain.ingest.sync_state import start_sync, update_sync_progress

    sync_id = start_sync(workspace_id)
    update_sync_progress(sync_id, message="2 / 5 workouts", current=2, total=5)
    client.close()
    with TestClient(create_app()) as restarted:
        status = restarted.get(
            f"/api/athletes/{workspace_id}/sync/status", headers=_headers(registered_user)
        )
        assert status.status_code == 200
        assert status.json()["sync_id"] == str(sync_id)
        assert status.json()["status"] == "interrupted"
        assert status.json()["current"] == 2
        assert status.json()["total"] == 5
        assert "stopped" in status.json()["message"]


def test_api_answers_while_fit_parse_is_blocked(
    client: TestClient,
    registered_user: dict[str, str],
    fake_tp: type,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _import_workspace(client, registered_user)
    fake_tp.details = {TP_WORKOUT_ID: {"workoutDeviceFileInfos": [{"fileId": "file-1"}]}}
    fake_tp.files = {"file-1": _gpx()}
    started = threading.Event()
    release = threading.Event()
    real_parse = ingest_sync.parse_activity_from_bytes

    def slow_parse(content: bytes) -> object:
        started.set()
        assert release.wait(timeout=5)
        return real_parse(content)

    monkeypatch.setattr(ingest_sync, "parse_activity_from_bytes", slow_parse)

    async def run() -> None:
        app = create_app()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as async_client:
            syncing = asyncio.create_task(
                async_client.post(
                    f"/api/athletes/{workspace_id}/sync", headers=_headers(registered_user)
                )
            )
            await asyncio.to_thread(started.wait)
            try:
                response = await async_client.get(
                    "/api/athletes", headers=_headers(registered_user)
                )
                assert response.status_code == 200, response.text
                assert not release.is_set()
            finally:
                release.set()
            synced = await syncing
            assert synced.status_code == 200, synced.text

    asyncio.run(asyncio.wait_for(run(), 10))
    assert _workout_count(workspace_id) == 1


@pytest.mark.parametrize("account", ["athlete", "athlete_empty_roster"])
def test_athlete_without_coach_connects_and_syncs(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
    account: str,
) -> None:
    fake_tp.account = account
    athlete = make_user(role="athlete")
    cookie = _save_cookie(client, athlete, expected_tp_user_id=TP_ATHLETE_ID)
    listed = client.get("/api/users/me/tp-athletes", headers=_headers(athlete))
    assert listed.status_code == 200, listed.text
    assert [row["tp_athlete_id"] for row in listed.json()] == [TP_ATHLETE_ID]

    workspace_id = athlete["owned_athlete_id"]
    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(athlete),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    detail = connected.json()
    assert detail["tp_athlete_id"] == TP_ATHLETE_ID
    assert detail["tp_connected_by"] == {
        "display_name": athlete["email"],
        "is_caller": True,
    }

    fake_tp.last_instance = None
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(athlete))
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1
    assert fake_tp.last_instance is not None
    assert fake_tp.last_instance.cookie == cookie


def test_sync_uses_connectors_cookie_whoever_starts_it(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    coach = make_user(role="coach")
    athlete = make_user(role="athlete")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    with session_scope() as session:
        session.add(
            CoachAthlete(
                coach_user_id=uuid.UUID(coach["id"]),
                athlete_id=workspace_id,
                can_manage_integrations=True,
            )
        )
        coach_row = session.get(User, uuid.UUID(coach["id"]))
        assert coach_row is not None
        coach_row.first_name = "Sam"
        coach_row.last_name = "Coach"
    coach_cookie = _save_cookie(client, coach, "coach-cookie-value-123")
    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    assert connected.json()["tp_connected_by"] == {
        "display_name": "Sam Coach",
        "is_caller": True,
    }

    from_athlete = client.get(f"/api/athletes/{workspace_id}", headers=_headers(athlete))
    assert from_athlete.status_code == 200, from_athlete.text
    assert from_athlete.json()["tp_connected_by"] == {
        "display_name": "Sam Coach",
        "is_caller": False,
    }

    with session_scope() as session:
        coach_row = session.get(User, uuid.UUID(coach["id"]))
        assert coach_row is not None
        coach_row.tp_cookie_last_used_at = None

    fake_tp.last_instance = None
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(athlete))
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1
    assert fake_tp.last_instance is not None
    assert fake_tp.last_instance.cookie == coach_cookie
    with session_scope() as session:
        coach_row = session.get(User, uuid.UUID(coach["id"]))
        athlete_row = session.get(User, uuid.UUID(athlete["id"]))
        assert coach_row is not None and coach_row.tp_cookie_last_used_at is not None
        assert athlete_row is not None and athlete_row.tp_cookie_last_used_at is None


def test_connect_trainingpeaks_rejects_id_not_in_roster(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    athlete = make_user(role="athlete")
    _save_cookie(client, athlete)
    workspace_id = athlete["owned_athlete_id"]
    response = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(athlete),
        json={"tp_athlete_id": 999_999},
    )
    assert response.status_code == 404, response.text
    detail = client.get(f"/api/athletes/{workspace_id}", headers=_headers(athlete)).json()
    assert detail["tp_athlete_id"] is None
    assert detail["tp_connected_by"] is None


def test_connect_trainingpeaks_rejects_id_held_by_another_workspace(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    holder = make_user(role="athlete", provision_workspace=False)
    caller = make_user(role="athlete")
    with session_scope() as session:
        session.add(
            Athlete(
                tp_athlete_id=TP_ATHLETE_ID,
                owner_user_id=uuid.UUID(holder["id"]),
                first_name="Pat",
            )
        )
    _save_cookie(client, caller)
    workspace_id = caller["owned_athlete_id"]
    response = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(caller),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert response.status_code == 409, response.text
    assert "claim link" in response.json()["detail"]
    detail = client.get(f"/api/athletes/{workspace_id}", headers=_headers(caller)).json()
    assert detail["tp_athlete_id"] is None
    assert detail["tp_connected_by"] is None


def test_connect_trainingpeaks_requires_stored_cookie(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    athlete = make_user(role="athlete")
    workspace_id = athlete["owned_athlete_id"]
    response = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(athlete),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert response.status_code in {400, 409}
    assert "cookie" in response.json()["detail"].lower()
    detail = client.get(f"/api/athletes/{workspace_id}", headers=_headers(athlete)).json()
    assert detail["tp_athlete_id"] is None


def test_connect_trainingpeaks_requires_workspace_access(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    owner = make_user(role="athlete")
    outsider = make_user(role="athlete")
    _save_cookie(client, outsider)
    response = client.post(
        f"/api/athletes/{owner['owned_athlete_id']}/trainingpeaks",
        headers=_headers(outsider),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert response.status_code in {403, 404}
    missing = client.post(
        f"/api/athletes/{uuid.uuid4()}/trainingpeaks",
        headers=_headers(outsider),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert missing.status_code == 404


def test_disconnect_trainingpeaks_clears_connection_and_keeps_workouts(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    athlete = make_user(role="athlete")
    _save_cookie(client, athlete)
    workspace_id = athlete["owned_athlete_id"]
    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(athlete),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(athlete))
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1

    deleted = client.delete(
        f"/api/athletes/{workspace_id}/trainingpeaks", headers=_headers(athlete)
    )
    assert deleted.status_code == 204, deleted.text
    detail = client.get(f"/api/athletes/{workspace_id}", headers=_headers(athlete)).json()
    assert detail["tp_athlete_id"] is None
    assert detail["tp_connected_by"] is None
    with session_scope() as session:
        row = session.get(Athlete, uuid.UUID(workspace_id))
        assert row is not None
        assert row.tp_athlete_id is None
        assert row.tp_connected_by_user_id is None
    workouts = client.get(f"/api/athletes/{workspace_id}/workouts", headers=_headers(athlete))
    assert workouts.status_code == 200
    assert [row["workout_id"] for row in workouts.json()] == [TP_WORKOUT_ID]


def test_sync_without_connector_returns_503_naming_reconnector(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    athlete = make_user(role="athlete")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = TP_ATHLETE_ID
    for path in ("sync", "sync/stream"):
        response = client.post(f"/api/athletes/{workspace_id}/{path}", headers=_headers(athlete))
        assert response.status_code == 503, response.text
        assert "you" in response.json()["detail"].lower()
        assert "reconnect" in response.json()["detail"].lower()


def test_sync_with_connector_missing_cookie_returns_503_naming_connector(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.add(
            CoachAthlete(
                coach_user_id=uuid.UUID(coach["id"]),
                athlete_id=workspace_id,
                can_manage_integrations=True,
            )
        )
        coach_row = session.get(User, uuid.UUID(coach["id"]))
        assert coach_row is not None
        coach_row.first_name = "Sam"
        coach_row.last_name = "Coach"
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = TP_ATHLETE_ID
        row.tp_connected_by_user_id = uuid.UUID(coach["id"])

    from_other = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(owner))
    assert from_other.status_code == 503, from_other.text
    assert "Sam Coach" in from_other.json()["detail"]

    from_connector = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(coach))
    assert from_connector.status_code == 503, from_connector.text
    assert "you" in from_connector.json()["detail"].lower()


def test_removing_connecting_coach_clears_connector_and_stops_sync(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        session.add(
            CoachAthlete(
                coach_user_id=uuid.UUID(coach["id"]),
                athlete_id=workspace_id,
                can_manage_integrations=True,
            )
        )
    _save_cookie(client, coach, "coach-cookie-value-123")
    connected = client.post(
        f"/api/athletes/{workspace_id}/trainingpeaks",
        headers=_headers(coach),
        json={"tp_athlete_id": TP_ATHLETE_ID},
    )
    assert connected.status_code == 200, connected.text
    synced = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(owner))
    assert synced.status_code == 200, synced.text
    assert synced.json()["workouts"] == 1

    removed = client.delete(
        f"/api/athletes/{workspace_id}/coaches/{coach['id']}", headers=_headers(owner)
    )
    assert removed.status_code == 204, removed.text
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.tp_connected_by_user_id is None
        assert row.tp_athlete_id == TP_ATHLETE_ID
    after = client.post(f"/api/athletes/{workspace_id}/sync", headers=_headers(owner))
    assert after.status_code == 503, after.text
    assert "you" in after.json()["detail"].lower()
    assert _workout_count(workspace_id) == 1


def test_import_sets_connector_when_creating_a_workspace(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    coach = make_user(role="coach")
    _save_cookie(client, coach)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(coach),
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["tp_connected_by"] == {
        "display_name": coach["email"],
        "is_caller": True,
    }
    with session_scope() as session:
        row = session.get(Athlete, uuid.UUID(imported.json()["athlete_id"]))
        assert row is not None
        assert row.tp_connected_by_user_id == uuid.UUID(coach["id"])


def test_import_sets_connector_when_linking_an_existing_workspace(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
) -> None:
    _ = fake_tp
    coach = make_user(role="coach")
    with session_scope() as session:
        session.add(Athlete(tp_athlete_id=TP_ATHLETE_ID, first_name="Pat"))
    _save_cookie(client, coach)
    imported = client.post(
        f"/api/users/me/tp-athletes/{TP_ATHLETE_ID}/import",
        headers=_headers(coach),
    )
    assert imported.status_code == 200, imported.text
    workspace_id = uuid.UUID(imported.json()["athlete_id"])
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        assert row.tp_connected_by_user_id == uuid.UUID(coach["id"])


@pytest.mark.parametrize("path", ["sync", "sync/stream"])
def test_tp_without_connector_syncs_polar_and_reports_reconnect(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
    fake_polar: type,
    test_config,
    path: str,
) -> None:
    _ = fake_tp, fake_polar
    athlete = make_user(role="athlete")
    workspace_id = uuid.UUID(athlete["owned_athlete_id"])
    with session_scope() as session:
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = TP_ATHLETE_ID
        row.polar_user_id = 1_000_000 + uuid.uuid4().int % 1_000_000_000
        row.polar_access_token_encrypted = encrypt("polar-token", test_config.require_secret_key())

    response = client.post(f"/api/athletes/{workspace_id}/{path}", headers=_headers(athlete))
    assert response.status_code == 200, response.text
    if path == "sync":
        body = response.json()
        assert body["recovery_days"] == 1
        message = body["trainingpeaks_error"]
        assert "you" in message.lower()
        assert "reconnect" in message.lower()
    else:
        events = _sse_events(response.text)
        assert any(
            "reconnect" in event["message"].lower() and "you" in event["message"].lower()
            for event in events
        )
        assert any(
            event["kind"] == "done" and event.get("integration") == "Polar" for event in events
        )

    recovery = client.get(
        f"/api/athletes/{workspace_id}/recovery?start=2026-08-19&end=2026-08-21",
        headers=_headers(athlete),
    )
    assert recovery.status_code == 200, recovery.text
    assert any(day["date"] == "2026-08-20" for day in recovery.json())


@pytest.mark.parametrize("path", ["sync", "sync/stream"])
def test_tp_connector_without_cookie_syncs_polar_and_reports_reconnect(
    client: TestClient,
    make_user: Callable[..., dict[str, str]],
    fake_tp: type,
    fake_polar: type,
    test_config,
    path: str,
) -> None:
    _ = fake_tp, fake_polar
    owner = make_user(role="athlete")
    coach = make_user(role="coach")
    workspace_id = uuid.UUID(owner["owned_athlete_id"])
    with session_scope() as session:
        coach_row = session.get(User, uuid.UUID(coach["id"]))
        assert coach_row is not None
        coach_row.first_name = "Sam"
        coach_row.last_name = "Coach"
        row = session.get(Athlete, workspace_id)
        assert row is not None
        row.tp_athlete_id = TP_ATHLETE_ID
        row.tp_connected_by_user_id = uuid.UUID(coach["id"])
        row.polar_user_id = 1_000_000 + uuid.uuid4().int % 1_000_000_007
        row.polar_access_token_encrypted = encrypt("polar-token", test_config.require_secret_key())

    response = client.post(f"/api/athletes/{workspace_id}/{path}", headers=_headers(owner))
    assert response.status_code == 200, response.text
    if path == "sync":
        body = response.json()
        assert body["recovery_days"] == 1
        message = body["trainingpeaks_error"]
        assert "Sam Coach" in message
        assert "reconnect" in message.lower()
    else:
        events = _sse_events(response.text)
        assert any(
            "Sam Coach" in event["message"] and "reconnect" in event["message"].lower()
            for event in events
        )
        assert any(
            event["kind"] == "done" and event.get("integration") == "Polar" for event in events
        )

    recovery = client.get(
        f"/api/athletes/{workspace_id}/recovery?start=2026-08-19&end=2026-08-21",
        headers=_headers(owner),
    )
    assert recovery.status_code == 200, recovery.text
    assert any(day["date"] == "2026-08-20" for day in recovery.json())
