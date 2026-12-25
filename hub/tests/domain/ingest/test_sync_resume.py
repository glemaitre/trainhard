from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine
from trainhard_hub.common.config import Settings
from trainhard_hub.domain.ingest import sync as ingest_sync
from trainhard_hub.domain.ingest.sync import SyncProgress, sync_athlete_window
from trainhard_hub.infrastructure.database.models import Athlete, PlannedWorkout, Ride, Workout
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.trainingpeaks.client import TPAPIError, TPAuthError

TP_ATHLETE_ID = 4242
WORKOUT_IDS = [9_000_101, 9_000_102, 9_000_103, 9_000_104, 9_000_105]
START = date(2026, 8, 1)
END = date(2026, 8, 5)


@pytest.fixture(autouse=True)
def _reset_tp_workspace(engine: Engine) -> None:
    _ = engine
    with session_scope() as session:
        session.execute(text("DELETE FROM athletes WHERE tp_athlete_id = 4242"))


def _link_workspace(user: dict[str, str]) -> uuid.UUID:
    workspace_id = uuid.UUID(user["owned_athlete_id"])
    with session_scope() as session:
        session.execute(
            text("DELETE FROM athletes WHERE tp_athlete_id = 4242 AND id != :id"),
            {"id": str(workspace_id)},
        )
        workspace = session.get(Athlete, workspace_id)
        assert workspace is not None
        workspace.tp_athlete_id = TP_ATHLETE_ID
    return workspace_id


def _gpx(power: float) -> bytes:
    start = datetime(2026, 8, 1, 7, 0, tzinfo=UTC)
    points = []
    for index in range(12):
        stamp = (start + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        points.append(
            "<trkpt lat='45.0' lon='5.0'>"
            f"<ele>100</ele><time>{stamp}</time><power>{power + index}</power><hr>150</hr>"
            "</trkpt>"
        )
    return (
        "<?xml version='1.0'?><gpx version='1.1'><trk><trkseg>"
        + "".join(points)
        + "</trkseg></trk></gpx>"
    ).encode()


def _configure_workouts(fake_tp: type, count: int) -> None:
    fake_tp.workouts = [
        {
            "workoutId": workout_id,
            "title": f"Ride {index}",
            "workoutDay": (START + timedelta(days=index)).isoformat(),
            "completed": True,
            "tssActual": 50,
        }
        for index, workout_id in enumerate(WORKOUT_IDS[:count])
    ]
    fake_tp.details = {
        workout_id: {
            "workoutDeviceFileInfos": [
                {"fileId": f"file-{index}", "fileName": f"ride-{index}.gpx"}
            ]
        }
        for index, workout_id in enumerate(WORKOUT_IDS[:count])
    }
    fake_tp.files = {f"file-{index}": _gpx(100 + index) for index in range(count)}


def _sync(workspace_id: uuid.UUID, settings: Settings, on_progress: Any = None) -> dict[str, int]:
    return asyncio.run(
        sync_athlete_window(
            cookie="fake-cookie",
            athlete_id=None,
            athlete_name=None,
            start=START,
            end=END,
            settings=settings,
            workspace_id=workspace_id,
            on_progress=on_progress,
        )
    )


def _stored_workout_ids() -> list[int]:
    with session_scope() as session:
        return list(
            session.scalars(
                select(Workout.workout_id)
                .where(Workout.workout_id.in_(WORKOUT_IDS))
                .order_by(Workout.workout_id)
            )
        )


def _ride_count() -> int:
    with session_scope() as session:
        return session.scalar(
            select(func.count())
            .select_from(Ride)
            .join(Workout, Workout.workout_id == Ride.workout_id)
            .where(Workout.workout_id.in_(WORKOUT_IDS))
        ) or 0


def test_interrupted_sync_commits_workouts_and_resume_downloads_only_remaining(
    registered_user: dict[str, str],
    fake_tp: type,
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _link_workspace(registered_user)
    _configure_workouts(fake_tp, 5)
    monkeypatch.setattr(ingest_sync, "SYNC_CONCURRENCY", 1)
    two_committed = asyncio.Event()

    async def on_progress(event: SyncProgress) -> None:
        if event.kind == "item" and event.current == 2:
            two_committed.set()

    async def interrupt() -> None:
        task = asyncio.create_task(
            sync_athlete_window(
                cookie="fake-cookie",
                athlete_id=None,
                athlete_name=None,
                start=START,
                end=END,
                settings=test_config,
                workspace_id=workspace_id,
                on_progress=on_progress,
            )
        )
        await two_committed.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(interrupt())
    first_client = fake_tp.last_instance
    assert first_client is not None
    assert _stored_workout_ids() == WORKOUT_IDS[:2]
    assert _ride_count() == 2

    stats = _sync(workspace_id, test_config)
    second_client = fake_tp.last_instance
    assert second_client is not None
    assert second_client is not first_client
    assert set(second_client.downloads) == {"file-2", "file-3", "file-4"}
    assert stats["files"] == 3
    assert _stored_workout_ids() == WORKOUT_IDS
    assert _ride_count() == 5


def test_resume_matches_workouts_committed_by_interrupted_sync(
    registered_user: dict[str, str],
    fake_tp: type,
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _link_workspace(registered_user)
    _configure_workouts(fake_tp, 2)
    monkeypatch.setattr(ingest_sync, "SYNC_CONCURRENCY", 1)
    with session_scope() as session:
        plan = PlannedWorkout(
            athlete_id=workspace_id,
            planned_day=START,
            estimated_tss=50,
            estimated_duration_h=1,
            estimated_if=0.8,
            notes="Plan for the interrupted ride",
        )
        session.add(plan)
        session.flush()
        plan_id = plan.id

    committed = asyncio.Event()

    async def on_progress(event: SyncProgress) -> None:
        if event.kind == "item" and event.current == 1:
            committed.set()

    async def interrupt() -> None:
        task = asyncio.create_task(
            sync_athlete_window(
                cookie="fake-cookie",
                athlete_id=None,
                athlete_name=None,
                start=START,
                end=END,
                settings=test_config,
                workspace_id=workspace_id,
                on_progress=on_progress,
            )
        )
        await committed.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(interrupt())
    with session_scope() as session:
        assert session.get(PlannedWorkout, plan_id).completed_workout_id is None

    _sync(workspace_id, test_config)

    with session_scope() as session:
        assert session.get(PlannedWorkout, plan_id).completed_workout_id == WORKOUT_IDS[0]


def test_permanently_failing_file_is_counted_and_retried_by_next_sync(
    registered_user: dict[str, str], fake_tp: type, test_config: Settings
) -> None:
    workspace_id = _link_workspace(registered_user)
    _configure_workouts(fake_tp, 3)
    fake_tp.files["file-1"] = TPAPIError("permanent download failure")
    events: list[SyncProgress] = []

    async def on_progress(event: SyncProgress) -> None:
        events.append(event)

    stats = _sync(workspace_id, test_config, on_progress)

    assert stats["failed"] == 1
    assert stats["files"] == 2
    assert events[-1].kind == "done"
    assert events[-1].failed == 1
    assert any(
        event.kind == "item" and "permanent download failure" in event.message
        for event in events
    )
    assert _stored_workout_ids() == [WORKOUT_IDS[0], WORKOUT_IDS[2]]
    assert _ride_count() == 2

    fake_tp.files["file-1"] = _gpx(200)
    _sync(workspace_id, test_config)
    second_client = fake_tp.last_instance
    assert second_client is not None
    assert second_client.downloads == ["file-1"]
    assert _stored_workout_ids() == WORKOUT_IDS[:3]
    assert _ride_count() == 3


def test_auth_error_stops_sync_and_preserves_earlier_commits(
    registered_user: dict[str, str],
    fake_tp: type,
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _link_workspace(registered_user)
    _configure_workouts(fake_tp, 2)
    monkeypatch.setattr(ingest_sync, "SYNC_CONCURRENCY", 1)
    message = "Cookie rejected. Paste a fresh Production_tpAuth value."
    fake_tp.files["file-1"] = TPAuthError(message)

    with pytest.raises(TPAuthError, match=message):
        _sync(workspace_id, test_config)

    assert _stored_workout_ids() == WORKOUT_IDS[:1]
    assert _ride_count() == 1


def test_downloads_run_in_parallel_up_to_fixed_limit(
    registered_user: dict[str, str],
    fake_tp: type,
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace_id = _link_workspace(registered_user)
    _configure_workouts(fake_tp, 5)

    async def run() -> int:
        active = 0
        maximum = 0
        details_started = 0
        four_downloads = asyncio.Event()
        serial_detail_batch = asyncio.Event()
        release = asyncio.Event()
        original_details = fake_tp.get_workout_details

        async def details(
            self: Any, athlete_id: int, workout_id: int
        ) -> dict[str, Any] | None:
            nonlocal details_started
            details_started += 1
            if details_started > ingest_sync.SYNC_CONCURRENCY:
                serial_detail_batch.set()
            return await original_details(self, athlete_id, workout_id)

        async def download(
            self: Any, athlete_id: int, workout_id: int, file_id: str | int
        ) -> tuple[bytes, str | None, str | None]:
            nonlocal active, maximum
            _ = athlete_id, workout_id
            self.downloads.append(str(file_id))
            active += 1
            maximum = max(maximum, active)
            if active == ingest_sync.SYNC_CONCURRENCY:
                four_downloads.set()
            try:
                await release.wait()
                return fake_tp.files[str(file_id)], "application/gpx+xml", None
            finally:
                active -= 1

        monkeypatch.setattr(fake_tp, "get_workout_details", details)
        monkeypatch.setattr(fake_tp, "download_workout_file", download)
        task = asyncio.create_task(
            sync_athlete_window(
                cookie="fake-cookie",
                athlete_id=None,
                athlete_name=None,
                start=START,
                end=END,
                settings=test_config,
                workspace_id=workspace_id,
            )
        )
        waiters = [
            asyncio.create_task(four_downloads.wait()),
            asyncio.create_task(serial_detail_batch.wait()),
        ]
        await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        release.set()
        await task
        for waiter in waiters:
            waiter.cancel()
        await asyncio.gather(*waiters, return_exceptions=True)
        return maximum

    maximum = asyncio.run(run())
    assert maximum == ingest_sync.SYNC_CONCURRENCY
    assert maximum <= 4


def test_domain_guard_rejects_concurrent_cli_sync(
    registered_user: dict[str, str],
    fake_tp: type,
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trainhard_hub.domain.ingest.sync import SyncAlreadyRunningError

    workspace_id = _link_workspace(registered_user)
    _configure_workouts(fake_tp, 1)

    async def run() -> None:
        started = asyncio.Event()
        release = asyncio.Event()
        calls = 0
        original_details = fake_tp.get_workout_details

        async def slow_first_details(
            self: Any, athlete_id: int, workout_id: int
        ) -> dict[str, Any] | None:
            nonlocal calls
            calls += 1
            if calls == 1:
                started.set()
                await release.wait()
            return await original_details(self, athlete_id, workout_id)

        monkeypatch.setattr(fake_tp, "get_workout_details", slow_first_details)
        first = asyncio.create_task(
            sync_athlete_window(
                cookie="fake-cookie",
                athlete_id=None,
                athlete_name=None,
                start=START,
                end=END,
                settings=test_config,
                workspace_id=workspace_id,
            )
        )
        await started.wait()
        try:
            with pytest.raises(SyncAlreadyRunningError, match="already running"):
                await sync_athlete_window(
                    cookie="fake-cookie",
                    athlete_id=None,
                    athlete_name=None,
                    start=START,
                    end=END,
                    settings=test_config,
                    workspace_id=workspace_id,
                )
        finally:
            release.set()
        await first

    asyncio.run(run())
    assert _stored_workout_ids() == WORKOUT_IDS[:1]
