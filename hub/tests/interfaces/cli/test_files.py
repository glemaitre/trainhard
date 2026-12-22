from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard_hub.common.config import Settings, reset_settings_cache
from trainhard_hub.infrastructure.database.models import Workout, WorkoutFile
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.storage import gc_activity_files
from trainhard_hub.interfaces.cli.app import app
from typer.testing import CliRunner

runner = CliRunner()


def _s3_client(test_config: Settings) -> BaseClient:
    storage = test_config.storage
    return boto3.client(
        "s3",
        endpoint_url=storage.endpoint_url,
        region_name=storage.region,
        aws_access_key_id=storage.access_key.get_secret_value(),
        aws_secret_access_key=storage.secret_key.get_secret_value(),
        config=Config(s3={"addressing_style": "path"}),
    )


def _upload(client: BaseClient, bucket: str, data: bytes, *, prefix: str = "activity-files") -> str:
    key = f"{prefix}/{hashlib.sha256(data).hexdigest()}"
    client.put_object(Bucket=bucket, Key=key, Body=data)
    return key


def _exists(client: BaseClient, bucket: str, key: str) -> bool:
    try:
        client.head_object(Bucket=bucket, Key=key)
    except ClientError:
        return False
    return True


def _add_workout_file(
    session: Session, user: dict[str, str], *, file_id: str, storage_key: str
) -> int:
    workout_id = uuid.uuid4().int % 10**9
    session.add(
        Workout(
            workout_id=workout_id,
            athlete_id=uuid.UUID(user["owned_athlete_id"]),
            workout_day=date.today(),
        )
    )
    session.flush()
    session.add(
        WorkoutFile(
            workout_id=workout_id,
            file_id=file_id,
            storage_backend="s3",
            storage_key=storage_key,
        )
    )
    session.commit()
    return workout_id


class _PagedS3:
    def __init__(self, pages: list[dict[str, Any]]) -> None:
        self.pages = pages
        self.tokens: list[str | None] = []
        self.deleted: list[str] = []

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        self.tokens.append(kwargs.get("ContinuationToken"))
        return self.pages.pop(0)

    def delete_objects(self, **kwargs: Any) -> dict[str, Any]:
        self.deleted.extend(item["Key"] for item in kwargs["Delete"]["Objects"])
        return {}


def test_files_migrate_to_db_writes_postgres_even_when_s3_is_configured(
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRAINHARD__STORAGE__BACKEND", "s3")
    reset_settings_cache()
    user = make_user()
    workout_id = uuid.uuid4().int % 10**9
    data = f"legacy FIT bytes {uuid.uuid4().hex}".encode()
    legacy = tmp_path / "legacy.fit"
    legacy.write_bytes(data)
    with session_scope() as session:
        session.add(
            Workout(
                workout_id=workout_id,
                athlete_id=uuid.UUID(user["owned_athlete_id"]),
                workout_day=date.today(),
            )
        )
        session.flush()
        session.add(
            WorkoutFile(
                workout_id=workout_id,
                file_id="legacy-1",
                file_path=str(legacy),
                storage_backend="file",
            )
        )

    result = runner.invoke(app, ["files", "migrate-to-db"])
    assert result.exit_code == 0, result.output

    with session_scope() as session:
        wf = session.scalar(select(WorkoutFile).where(WorkoutFile.workout_id == workout_id))
        assert wf is not None
        assert wf.storage_backend == "db"
        assert wf.content == data
        assert wf.file_path is None
        assert wf.storage_key is None

    storage = test_config.storage
    client = boto3.client(
        "s3",
        endpoint_url=storage.endpoint_url,
        region_name=storage.region,
        aws_access_key_id=storage.access_key.get_secret_value(),
        aws_secret_access_key=storage.secret_key.get_secret_value(),
        config=Config(s3={"addressing_style": "path"}),
    )
    key = f"activity-files/{hashlib.sha256(data).hexdigest()}"
    with pytest.raises(ClientError):
        client.head_object(Bucket=s3_bucket, Key=key)


def test_files_gc_deletes_object_after_workout_is_deleted(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
) -> None:
    client = _s3_client(test_config)
    key = _upload(client, s3_bucket, f"gc orphan {uuid.uuid4().hex}".encode())
    workout_id = _add_workout_file(session, make_user(), file_id="gc-1", storage_key=key)

    workout = session.get(Workout, workout_id)
    assert workout is not None
    session.delete(workout)
    session.commit()

    result = runner.invoke(app, ["files", "gc", "--delete", "--min-age", "0"])

    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("deleted="), result.output
    assert not _exists(client, s3_bucket, key)


def test_files_gc_keeps_object_shared_by_two_rows(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
) -> None:
    client = _s3_client(test_config)
    key = _upload(client, s3_bucket, f"gc shared {uuid.uuid4().hex}".encode())
    user = make_user()
    first = _add_workout_file(session, user, file_id="shared-1", storage_key=key)
    _add_workout_file(session, user, file_id="shared-2", storage_key=key)

    workout = session.get(Workout, first)
    assert workout is not None
    session.delete(workout)
    session.commit()

    result = runner.invoke(app, ["files", "gc", "--delete", "--min-age", "0"])

    assert result.exit_code == 0, result.output
    assert _exists(client, s3_bucket, key)


def test_files_gc_keeps_object_a_row_still_references(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
) -> None:
    client = _s3_client(test_config)
    key = _upload(client, s3_bucket, f"gc referenced {uuid.uuid4().hex}".encode())
    workout_id = _add_workout_file(session, make_user(), file_id="ref-1", storage_key=key)

    result = runner.invoke(app, ["files", "gc", "--delete", "--min-age", "0"])

    assert result.exit_code == 0, result.output
    assert _exists(client, s3_bucket, key)
    assert session.scalar(select(WorkoutFile).where(WorkoutFile.workout_id == workout_id))


def test_files_gc_keeps_fresh_unreferenced_object_during_grace_period(
    test_config: Settings, s3_bucket: str
) -> None:
    client = _s3_client(test_config)
    key = _upload(client, s3_bucket, f"gc fresh {uuid.uuid4().hex}".encode())

    result = runner.invoke(app, ["files", "gc", "--delete"])

    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("deleted="), result.output
    assert _exists(client, s3_bucket, key)


def test_files_gc_without_delete_changes_nothing(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
) -> None:
    client = _s3_client(test_config)
    referenced = _upload(client, s3_bucket, f"gc dry referenced {uuid.uuid4().hex}".encode())
    orphan = _upload(client, s3_bucket, f"gc dry orphan {uuid.uuid4().hex}".encode())
    workout_id = _add_workout_file(session, make_user(), file_id="dry-1", storage_key=referenced)
    before = [
        (wf.id, wf.storage_backend, wf.storage_key, wf.content, wf.file_path)
        for wf in session.scalars(select(WorkoutFile).where(WorkoutFile.workout_id == workout_id))
    ]

    result = runner.invoke(app, ["files", "gc", "--min-age", "0"])

    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("would_delete="), result.output
    assert _exists(client, s3_bucket, referenced)
    assert _exists(client, s3_bucket, orphan)
    after = [
        (wf.id, wf.storage_backend, wf.storage_key, wf.content, wf.file_path)
        for wf in session.scalars(select(WorkoutFile).where(WorkoutFile.workout_id == workout_id))
    ]
    assert after == before


def test_files_gc_never_deletes_objects_outside_activity_files(
    test_config: Settings, s3_bucket: str
) -> None:
    client = _s3_client(test_config)
    key = _upload(
        client, s3_bucket, f"gc other prefix {uuid.uuid4().hex}".encode(), prefix="other-files"
    )

    result = runner.invoke(app, ["files", "gc", "--delete", "--min-age", "0"])

    assert result.exit_code == 0, result.output
    assert _exists(client, s3_bucket, key)


def test_gc_activity_files_pages_through_every_object() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    old = now - timedelta(hours=25)
    keys = [f"activity-files/page-{i}" for i in range(4)]
    fake = _PagedS3(
        [
            {
                "Contents": [{"Key": key, "LastModified": old, "Size": 2} for key in keys[:2]],
                "IsTruncated": True,
                "NextContinuationToken": "page-2",
            },
            {
                "Contents": [{"Key": key, "LastModified": old, "Size": 2} for key in keys[2:]],
                "IsTruncated": False,
            },
        ]
    )

    stats = gc_activity_files(fake, "bucket", set(), min_age_hours=24, delete=True, now=now)

    assert sorted(fake.deleted) == keys
    assert stats == {"count": 4, "bytes": 8}


def test_gc_activity_files_keeps_objects_at_the_exact_grace_boundary() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    boundary = now - timedelta(hours=24)
    fake = _PagedS3(
        [
            {
                "Contents": [
                    {"Key": "activity-files/boundary", "LastModified": boundary, "Size": 3},
                    {
                        "Key": "activity-files/older",
                        "LastModified": boundary - timedelta(microseconds=1),
                        "Size": 5,
                    },
                    {"Key": "activity-files/referenced", "LastModified": boundary, "Size": 7},
                ],
                "IsTruncated": False,
            }
        ]
    )

    stats = gc_activity_files(
        fake, "bucket", {"activity-files/referenced"}, min_age_hours=24, delete=True, now=now
    )

    assert fake.deleted == ["activity-files/older"]
    assert stats == {"count": 1, "bytes": 5}


def test_files_gc_reports_bucket_error_without_traceback() -> None:
    env = os.environ.copy()
    env["TRAINHARD__STORAGE__ENDPOINT_URL"] = "http://127.0.0.1:1"
    env["TRAINHARD__STORAGE__BUCKET"] = "unreachable"

    result = subprocess.run(
        [sys.executable, "-m", "trainhard_hub", "files", "gc"],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert result.returncode == 2, result.stderr
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    lines = result.stderr.strip().splitlines()
    assert lines[-1].startswith("error: "), result.stderr
    assert sum(line.startswith("error: ") for line in lines) == 1, result.stderr
