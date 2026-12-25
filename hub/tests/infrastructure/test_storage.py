from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from trainhard_hub.common.config import Settings, reset_settings_cache
from trainhard_hub.domain.ingest.sync import (
    backfill_hr_curves,
    backfill_power_curves,
    sync_athlete_window,
)
from trainhard_hub.infrastructure.database.models import Athlete, Ride, Workout, WorkoutFile
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.storage import S3FitFileStorage, get_fit_storage

from .fakes import TP_WORKOUT, TP_WORKOUT_ID, FakeTPClient

TP_ATHLETE_ID = 4242


def _headers(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['token']}"}


def _gpx(powers: list[float], hr: float = 150.0) -> bytes:
    start = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)
    points: list[str] = []
    for index, watts in enumerate(powers):
        stamp = (start + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")
        points.append(
            "<trkpt lat='45.0' lon='5.0'>"
            f"<ele>100</ele><time>{stamp}</time><power>{watts}</power><hr>{hr}</hr>"
            "</trkpt>"
        )
    body = "".join(points)
    return (
        f"<?xml version='1.0'?><gpx version='1.1'><trk><trkseg>{body}</trkseg></trk></gpx>"
    ).encode()


def _seed_workout(athlete_id: str) -> int:
    workout_id = uuid.uuid4().int % 10**9
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(athlete_id),
                workout_day=date.today(),
            )
        )
    return workout_id


def _s3_key(data: bytes) -> str:
    return f"activity-files/{hashlib.sha256(data).hexdigest()}"


def _link_tp_workspace(athlete_id: str) -> uuid.UUID:
    workspace_id = uuid.UUID(athlete_id)
    with session_scope() as session:
        session.execute(
            text("DELETE FROM athletes WHERE tp_athlete_id = :tp_id"),
            {"tp_id": TP_ATHLETE_ID},
        )
        athlete = session.get(Athlete, workspace_id)
        assert athlete is not None
        athlete.tp_athlete_id = TP_ATHLETE_ID
    return workspace_id


class _DownloadingTPClient(FakeTPClient):
    """FakeTPClient whose FIT download returns GPX instead of asserting."""

    content: bytes = b""

    async def download_workout_file(
        self, athlete_id: int, workout_id: int, file_id: str | int
    ) -> tuple[bytes, str | None, str | None]:
        _ = athlete_id, workout_id, file_id
        return self.content, "application/gpx+xml", 'attachment; filename="ride.gpx"'


def test_s3_put_get_round_trip(
    test_config: Settings,
    s3_bucket: str,
    registered_user: dict[str, str],
) -> None:
    assert s3_bucket == test_config.storage.bucket
    workout_id = _seed_workout(registered_user["owned_athlete_id"])
    data = b"round trip FIT bytes"
    with session_scope() as session:
        wf = WorkoutFile(workout_id=workout_id, file_id=f"gpx-{uuid.uuid4().hex[:6]}")
        session.add(wf)
        session.flush()
        S3FitFileStorage(test_config).put(wf, data)
        session.flush()
        assert wf.storage_backend == "s3"
        assert wf.storage_key == _s3_key(data)
        assert wf.content is None
        assert wf.file_path is None
        assert get_fit_storage().get(wf) == data


def test_missing_s3_object_raises_and_track_returns_410(
    client: TestClient, registered_user: dict[str, str]
) -> None:
    workout_id = _seed_workout(registered_user["owned_athlete_id"])
    with session_scope() as session:
        session.add(
            WorkoutFile(
                workout_id=workout_id,
                file_id=f"gpx-{uuid.uuid4().hex[:6]}",
                storage_backend="s3",
                storage_key=f"activity-files/{uuid.uuid4().hex}",
            )
        )

    with session_scope() as session:
        wf = session.scalar(select(WorkoutFile).where(WorkoutFile.workout_id == workout_id))
        assert wf is not None
        with pytest.raises(FileNotFoundError) as exc_info:
            get_fit_storage().get(wf)
        # Chained from botocore, so a broken read-by-row dispatch also fails this test.
        assert isinstance(exc_info.value.__cause__, ClientError)

    track = client.get(f"/api/workouts/{workout_id}/track", headers=_headers(registered_user))
    assert track.status_code == 410, track.text


def test_synced_s3_workout_stores_no_bytes_and_still_serves_track(
    client: TestClient,
    registered_user: dict[str, str],
    fake_tp: type,
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
    s3_bucket: str,
) -> None:
    _ = fake_tp, s3_bucket
    monkeypatch.setenv("TRAINHARD__STORAGE__BACKEND", "s3")
    reset_settings_cache()
    headers = _headers(registered_user)
    athlete_id = registered_user["owned_athlete_id"]
    today = date.today().isoformat()

    assert (
        client.patch(
            f"/api/athletes/{athlete_id}",
            headers=headers,
            json={"ftp_watts": 200, "ftp_source": "manual", "threshold_effective_on": today},
        ).status_code
        == 200
    )
    planned = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts",
        headers=headers,
        json={
            "planned_day": today,
            "name": "Two blocks",
            "block_layout": {
                "nodes": [
                    {
                        "type": "step",
                        "end": {"kind": "time", "duration_s": 8},
                        "power": {"basis": "ftp", "value": 1.4},
                        "cadence": None,
                    },
                    {
                        "type": "step",
                        "end": {"kind": "time", "duration_s": 8},
                        "power": {"basis": "ftp", "value": 0.7},
                        "cadence": None,
                    },
                ]
            },
            "total_duration_s": 16,
        },
    )
    assert planned.status_code == 200, planned.text

    workspace_id = _link_tp_workspace(athlete_id)
    workout_id = TP_WORKOUT_ID
    samples = [100.0] * 12 + [280.0] * 8 + [140.0] * 8 + [100.0] * 6
    monkeypatch.setattr(_DownloadingTPClient, "content", _gpx(samples))
    monkeypatch.setattr(_DownloadingTPClient, "workouts", [{**TP_WORKOUT, "workoutDay": today}])
    monkeypatch.setattr(
        _DownloadingTPClient,
        "details",
        {TP_WORKOUT_ID: {"workoutDeviceFileInfos": [{"fileId": "file-1", "fileName": "ride.gpx"}]}},
    )
    monkeypatch.setattr("trainhard_hub.domain.ingest.sync.TPClient", _DownloadingTPClient)
    stats = asyncio.run(
        sync_athlete_window(
            cookie="fake-cookie",
            athlete_id=None,
            athlete_name=None,
            start=date.fromisoformat(today),
            end=date.fromisoformat(today),
            settings=test_config,
            workspace_id=workspace_id,
        )
    )
    assert stats["files"] == 1

    with session_scope() as session:
        wf = session.scalar(select(WorkoutFile).where(WorkoutFile.workout_id == workout_id))
        assert wf is not None
        assert wf.storage_backend == "s3"
        assert wf.storage_key == _s3_key(_DownloadingTPClient.content)
        assert wf.content is None
        ride = session.scalar(select(Ride).where(Ride.workout_id == workout_id))
        assert ride is not None
        assert ride.power_curve
        assert ride.hr_curve

    linked = client.post(
        f"/api/athletes/{athlete_id}/planned-workouts/{planned.json()['id']}/link",
        headers=headers,
        json={"workout_id": workout_id},
    )
    assert linked.status_code == 200, linked.text
    track = client.get(f"/api/workouts/{workout_id}/track", headers=headers)
    assert track.status_code == 200, track.text
    body = track.json()
    assert body["points"]
    assert [row["step_group"] for row in body["detected_laps"]] == [None, 0, 1, None]

    # Already-computed rides are skipped before any object GET.
    def _boom(self: S3FitFileStorage) -> None:
        raise AssertionError("a skipped backfill must not reach the object store")

    monkeypatch.setattr(S3FitFileStorage, "client", property(_boom))
    for backfill in (backfill_power_curves, backfill_hr_curves):
        stats = backfill(workout_ids=[workout_id])
        assert stats == {"considered": 1, "computed": 0, "skipped": 1, "missing": 0}


def test_mixed_backends_read_side_by_side(
    test_config: Settings,
    s3_bucket: str,
    registered_user: dict[str, str],
    tmp_path: Path,
) -> None:
    _ = s3_bucket
    workout_id = _seed_workout(registered_user["owned_athlete_id"])
    legacy = tmp_path / "legacy.fit"
    legacy.write_bytes(b"file bytes")
    with session_scope() as session:
        database_row = WorkoutFile(
            workout_id=workout_id, file_id="db", content=b"db bytes", storage_backend="db"
        )
        legacy_row = WorkoutFile(
            workout_id=workout_id,
            file_id="file",
            file_path=str(legacy),
            storage_backend="file",
        )
        object_row = WorkoutFile(workout_id=workout_id, file_id="s3", storage_backend="s3")
        session.add_all([database_row, legacy_row, object_row])
        session.flush()
        S3FitFileStorage(test_config).put(object_row, b"s3 bytes")
        session.flush()

        storage = get_fit_storage()
        assert storage.get(database_row) == b"db bytes"
        assert storage.get(legacy_row) == b"file bytes"
        assert storage.get(object_row) == b"s3 bytes"
        assert storage.exists(database_row) is True
        assert storage.exists(legacy_row) is True
        assert storage.exists(object_row) is True


def test_exists_does_not_call_the_object_store(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(self: S3FitFileStorage) -> None:
        raise AssertionError("exists must not reach the object store")

    monkeypatch.setattr(S3FitFileStorage, "client", property(_boom))
    wf = WorkoutFile(
        workout_id=1,
        file_id="gpx-1",
        storage_backend="s3",
        storage_key="activity-files/abc123",
    )
    assert get_fit_storage().exists(wf) is True
    wf.storage_key = None
    assert get_fit_storage().exists(wf) is False


def test_sync_athlete_window_logs_and_skips_unparsable_file(
    registered_user: dict[str, str],
    fake_tp: type,
    test_config: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _ = fake_tp

    class MixedDownloadsTPClient(_DownloadingTPClient):
        async def download_workout_file(
            self, athlete_id: int, workout_id: int, file_id: str | int
        ) -> tuple[bytes, str | None, str | None]:
            _ = athlete_id, workout_id
            self.downloads.append(str(file_id))
            content = b"not an activity file" if file_id == "broken" else _gpx([100.0] * 60)
            return content, "application/gpx+xml", 'attachment; filename="ride.gpx"'

    workspace_id = _link_tp_workspace(registered_user["owned_athlete_id"])
    workout_id = TP_WORKOUT_ID
    monkeypatch.setattr(MixedDownloadsTPClient, "workouts", [dict(TP_WORKOUT)])
    monkeypatch.setattr(
        MixedDownloadsTPClient,
        "details",
        {
            TP_WORKOUT_ID: {
                "workoutDeviceFileInfos": [
                    {"fileId": "broken", "fileName": "broken.gpx"},
                    {"fileId": "good", "fileName": "ride.gpx"},
                ]
            }
        },
    )
    monkeypatch.setattr("trainhard_hub.domain.ingest.sync.TPClient", MixedDownloadsTPClient)
    with caplog.at_level(logging.ERROR, logger="trainhard_hub.domain.ingest.sync"):
        stats = asyncio.run(
            sync_athlete_window(
                cookie="fake-cookie",
                athlete_id=None,
                athlete_name=None,
                start=date(2026, 8, 1),
                end=date(2026, 8, 1),
                settings=test_config,
                workspace_id=workspace_id,
            )
        )

    assert stats["files"] == 2
    assert stats["failed"] == 0
    assert f"Failed to parse device file broken.gpx for workout {workout_id}" in caplog.text
    with session_scope() as session:
        assert session.get(Workout, workout_id) is not None
        files = session.scalars(
            select(WorkoutFile)
            .where(WorkoutFile.workout_id == workout_id)
            .order_by(WorkoutFile.file_id)
        ).all()
        assert [workout_file.file_id for workout_file in files] == ["broken", "good"]
        assert get_fit_storage().get(files[0]) == b"not an activity file"
        rides = session.scalars(select(Ride).where(Ride.workout_id == workout_id)).all()
        assert len(rides) == 1
        assert rides[0].workout_file_id == files[1].id

    second_stats = asyncio.run(
        sync_athlete_window(
            cookie="fake-cookie",
            athlete_id=None,
            athlete_name=None,
            start=date(2026, 8, 1),
            end=date(2026, 8, 1),
            settings=test_config,
            workspace_id=workspace_id,
        )
    )
    second_client = MixedDownloadsTPClient.last_instance
    assert second_stats["files"] == 0
    assert second_client is not None
    assert second_client.downloads == []
