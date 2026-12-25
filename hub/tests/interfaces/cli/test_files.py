from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import sys
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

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
from trainhard_hub.infrastructure.storage import (
    ConfiguredFitFileStorage,
    DatabaseFitFileStorage,
    S3FitFileStorage,
    gc_activity_files,
)
from trainhard_hub.interfaces.cli.app import app
from typer.testing import CliRunner

runner = CliRunner()


def _clear_eligible_files(session: Session) -> None:
    session.query(WorkoutFile).filter(WorkoutFile.storage_backend.in_(("db", "file"))).delete(
        synchronize_session=False
    )
    session.commit()


def _add_workout(session: Session, user: dict[str, str]) -> int:
    workout_id = uuid.uuid4().int % 10**9
    session.add(
        Workout(
            workout_id=workout_id,
            athlete_id=uuid.UUID(user["owned_athlete_id"]),
            workout_day=date.today(),
        )
    )
    session.flush()
    return workout_id


def _rows_for_workout(workout_id: int) -> list[WorkoutFile]:
    with session_scope() as session:
        return list(
            session.scalars(
                select(WorkoutFile)
                .where(WorkoutFile.workout_id == workout_id)
                .order_by(WorkoutFile.id)
            ).all()
        )


def _row_state(workout_id: int) -> list[tuple[object, ...]]:
    return [
        (wf.id, wf.storage_backend, wf.storage_key, wf.content, wf.file_path)
        for wf in _rows_for_workout(workout_id)
    ]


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


def _s3_key(data: bytes) -> str:
    return f"activity-files/{hashlib.sha256(data).hexdigest()}"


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
    def __init__(
        self, pages: list[dict[str, Any]], heads: dict[str, dict[str, Any] | None] | None = None
    ) -> None:
        self.pages = pages
        self.tokens: list[str | None] = []
        self.deleted: list[str] = []
        self.delete_batches: list[list[str]] = []
        self.events: list[tuple[str, str]] = []
        self.heads = heads or {}
        self.objects = {obj["Key"]: obj for page in pages for obj in page.get("Contents", [])}

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        self.tokens.append(kwargs.get("ContinuationToken"))
        return self.pages.pop(0)

    def head_object(self, **kwargs: Any) -> dict[str, Any]:
        key = kwargs["Key"]
        self.events.append(("head", key))
        if key in self.heads:
            head = self.heads[key]
            if head is None:
                raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
            return head
        return {"LastModified": self.objects[key]["LastModified"]}

    def delete_objects(self, **kwargs: Any) -> dict[str, Any]:
        batch = [item["Key"] for item in kwargs["Delete"]["Objects"]]
        self.events.append(("delete", batch[0]))
        self.deleted.extend(batch)
        self.delete_batches.append(batch)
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


def test_files_migrate_to_s3_copies_db_and_file_and_second_run_is_noop(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    monkeypatch.setenv("TRAINHARD__STORAGE__BACKEND", "db")
    reset_settings_cache()
    assert Settings.load().storage.backend == "db"
    user = make_user()
    workout_id = _add_workout(session, user)
    db_data = f"database FIT bytes {uuid.uuid4().hex}".encode()
    file_data = f"legacy FIT bytes {uuid.uuid4().hex}".encode()
    legacy = tmp_path / "legacy-to-s3.fit"
    legacy.write_bytes(file_data)
    session.add_all(
        [
            WorkoutFile(
                workout_id=workout_id,
                file_id="db",
                content=db_data,
                storage_backend="db",
            ),
            WorkoutFile(
                workout_id=workout_id,
                file_id="file",
                file_path=str(legacy),
                storage_backend="file",
            ),
        ]
    )
    session.commit()

    result = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "1"])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == ["migrated=2 skipped=0 missing=0 failed=0"]
    rows = _rows_for_workout(workout_id)
    assert len(rows) == 2
    client = _s3_client(test_config)
    for wf, data in zip(rows, (db_data, file_data), strict=True):
        assert wf.storage_backend == "s3"
        assert wf.content is None
        assert wf.file_path is None
        assert wf.storage_key == _s3_key(data)
        head = client.head_object(Bucket=s3_bucket, Key=wf.storage_key)
        assert head["ContentLength"] == len(data)
        object_data = client.get_object(Bucket=s3_bucket, Key=wf.storage_key)["Body"].read()
        assert object_data == data
        assert hashlib.sha256(object_data).hexdigest() == hashlib.sha256(data).hexdigest()
    assert legacy.read_bytes() == file_data

    before_state = _row_state(workout_id)
    before_heads = {
        wf.storage_key: client.head_object(Bucket=s3_bucket, Key=wf.storage_key) for wf in rows
    }

    def unexpected_upload(self: S3FitFileStorage, data: bytes) -> str:
        _ = self, data
        raise AssertionError("a no-op run must not upload")

    monkeypatch.setattr(S3FitFileStorage, "upload", unexpected_upload)
    second = runner.invoke(app, ["files", "migrate-to-s3"])

    assert second.exit_code == 0, second.output
    assert second.stdout.splitlines() == ["migrated=0 skipped=0 missing=0 failed=0"]
    assert _row_state(workout_id) == before_state
    for key, before in before_heads.items():
        after = client.head_object(Bucket=s3_bucket, Key=key)
        assert (after["ContentLength"], after["ETag"], after["LastModified"]) == (
            before["ContentLength"],
            before["ETag"],
            before["LastModified"],
        )


def test_files_migrate_to_s3_resumes_after_a_committed_batch(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    payloads = [f"resume {uuid.uuid4().hex} {index}".encode() for index in range(5)]
    session.add_all(
        [
            WorkoutFile(
                workout_id=workout_id,
                file_id=f"db-{index}",
                content=data,
                storage_backend="db",
            )
            for index, data in enumerate(payloads)
        ]
    )
    session.commit()
    real_session_scope = session_scope
    scope_calls = 0

    @contextmanager
    def interrupt_second_batch() -> Iterator[Session]:
        nonlocal scope_calls
        scope_calls += 1
        if scope_calls == 2:
            raise RuntimeError("interrupted after first batch")
        with real_session_scope() as scoped_session:
            yield scoped_session

    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.session_scope", interrupt_second_batch)
    first = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "2"])

    assert first.exit_code == 2
    assert first.stdout == ""
    assert first.stderr.splitlines() == ["error: interrupted after first batch"]
    rows = _rows_for_workout(workout_id)
    client = _s3_client(test_config)
    for index, (wf, data) in enumerate(zip(rows, payloads, strict=True)):
        if index < 2:
            assert wf.storage_backend == "s3"
            assert wf.content is None
            assert client.get_object(Bucket=s3_bucket, Key=wf.storage_key)["Body"].read() == data
        else:
            assert wf.storage_backend == "db"
            assert wf.content == data
            assert wf.storage_key is None

    second = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "2"])

    assert second.exit_code == 0, second.output
    assert second.stdout.splitlines() == ["migrated=3 skipped=0 missing=0 failed=0"]
    for wf, data in zip(_rows_for_workout(workout_id), payloads, strict=True):
        assert wf.storage_backend == "s3"
        assert wf.content is None
        assert wf.file_path is None
        assert wf.storage_key == _s3_key(data)
        assert client.get_object(Bucket=s3_bucket, Key=wf.storage_key)["Body"].read() == data


def test_files_migrate_to_s3_dry_run_only_counts(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    db_data = f"dry database {uuid.uuid4().hex}".encode()
    file_data = f"dry file {uuid.uuid4().hex}".encode()
    legacy = tmp_path / "dry-run.fit"
    legacy.write_bytes(file_data)
    session.add_all(
        [
            WorkoutFile(workout_id=workout_id, file_id="db", content=db_data, storage_backend="db"),
            WorkoutFile(
                workout_id=workout_id,
                file_id="file",
                file_path=str(legacy),
                storage_backend="file",
            ),
            WorkoutFile(
                workout_id=workout_id,
                file_id="already-s3",
                storage_backend="s3",
                storage_key=_s3_key(b"already stored"),
            ),
        ]
    )
    session.commit()
    before_state = _row_state(workout_id)
    client = _s3_client(test_config)
    for data in (db_data, file_data):
        with pytest.raises(ClientError):
            client.head_object(Bucket=s3_bucket, Key=_s3_key(data))

    def unexpected_call(*args: object, **kwargs: object) -> None:
        _ = args, kwargs
        raise AssertionError("dry-run must not read or write workout file bytes")

    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.get_fit_storage", unexpected_call)
    monkeypatch.setattr(S3FitFileStorage, "upload", unexpected_call)
    monkeypatch.setattr(S3FitFileStorage, "put", unexpected_call)
    result = runner.invoke(app, ["files", "migrate-to-s3", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == ["would_migrate=2"]
    assert _row_state(workout_id) == before_state
    assert legacy.read_bytes() == file_data
    for data in (db_data, file_data):
        with pytest.raises(ClientError):
            client.head_object(Bucket=s3_bucket, Key=_s3_key(data))


def test_files_migrate_to_s3_counts_missing_and_verification_failures(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    good_data = f"good {uuid.uuid4().hex}".encode()
    bad_data = f"bad {uuid.uuid4().hex}".encode()
    missing_path = tmp_path / "missing.fit"
    session.add_all(
        [
            WorkoutFile(
                workout_id=workout_id, file_id="good", content=good_data, storage_backend="db"
            ),
            WorkoutFile(
                workout_id=workout_id, file_id="bad", content=bad_data, storage_backend="db"
            ),
            WorkoutFile(
                workout_id=workout_id,
                file_id="missing",
                file_path=str(missing_path),
                storage_backend="file",
            ),
        ]
    )
    session.commit()
    real_upload = S3FitFileStorage.upload

    def corrupt_upload(self: S3FitFileStorage, data: bytes) -> str:
        key = real_upload(self, data)
        if data == bad_data:
            corrupted = bytes(byte ^ 0xFF for byte in data)
            self.client.put_object(Bucket=s3_bucket, Key=key, Body=corrupted)
        return key

    monkeypatch.setattr(S3FitFileStorage, "upload", corrupt_upload)
    result = runner.invoke(app, ["files", "migrate-to-s3"])

    assert result.exit_code == 1, result.output
    assert result.stdout.splitlines() == ["migrated=1 skipped=0 missing=1 failed=1"]
    rows = {wf.file_id: wf for wf in _rows_for_workout(workout_id)}
    assert rows["good"].storage_backend == "s3"
    assert rows["good"].content is None
    assert rows["bad"].storage_backend == "db"
    assert rows["bad"].content == bad_data
    assert rows["bad"].storage_key is None
    assert rows["missing"].storage_backend == "file"
    assert rows["missing"].file_path == str(missing_path)
    client = _s3_client(test_config)
    assert client.get_object(Bucket=s3_bucket, Key=_s3_key(good_data))["Body"].read() == good_data
    corrupted = client.get_object(Bucket=s3_bucket, Key=_s3_key(bad_data))["Body"].read()
    assert len(corrupted) == len(bad_data)
    assert hashlib.sha256(corrupted).digest() != hashlib.sha256(bad_data).digest()


def test_files_migrate_to_s3_reports_bucket_failure_without_traceback(
    session: Session,
    s3_bucket: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    monkeypatch.setenv("TRAINHARD__STORAGE__BUCKET", f"missing-{uuid.uuid4().hex}")
    reset_settings_cache()

    result = runner.invoke(app, ["files", "migrate-to-s3"])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert len(result.stderr.splitlines()) == 1
    assert result.stderr.startswith("error: ")
    assert "Traceback" not in result.output


def test_files_migrate_to_s3_counts_wrong_object_size_as_failed(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    data = f"truncated {uuid.uuid4().hex}".encode()
    session.add(
        WorkoutFile(workout_id=workout_id, file_id="truncated", content=data, storage_backend="db")
    )
    session.commit()

    def truncated_upload(self: S3FitFileStorage, data: bytes) -> str:
        key = _s3_key(data)
        self.client.put_object(Bucket=s3_bucket, Key=key, Body=data[: len(data) // 2])
        return key

    monkeypatch.setattr(S3FitFileStorage, "upload", truncated_upload)
    with caplog.at_level(logging.WARNING, logger="trainhard_hub.interfaces.cli.app"):
        result = runner.invoke(app, ["files", "migrate-to-s3"])

    assert result.exit_code == 1, result.output
    assert result.stdout.splitlines() == ["migrated=0 skipped=0 missing=0 failed=1"]
    assert "S3 object size does not match the source" in caplog.text
    row = _rows_for_workout(workout_id)[0]
    assert row.storage_backend == "db"
    assert row.content == data
    assert row.file_path is None
    assert row.storage_key is None


def test_files_migrate_to_s3_counts_source_read_errors_as_failed(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    data = f"unreadable {uuid.uuid4().hex}".encode()
    session.add(
        WorkoutFile(workout_id=workout_id, file_id="unreadable", content=data, storage_backend="db")
    )
    session.commit()

    def broken_get(self: DatabaseFitFileStorage, wf: WorkoutFile) -> bytes:
        _ = self, wf
        raise OSError("disk on fire")

    monkeypatch.setattr(DatabaseFitFileStorage, "get", broken_get)
    result = runner.invoke(app, ["files", "migrate-to-s3"])

    assert result.exit_code == 1, result.output
    assert result.stdout.splitlines() == ["migrated=0 skipped=0 missing=0 failed=1"]
    assert "Traceback" not in result.output
    row = _rows_for_workout(workout_id)[0]
    assert row.storage_backend == "db"
    assert row.content == data
    assert row.storage_key is None


def test_files_migrate_to_s3_leaves_s3_rows_untouched(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    data = f"migrate me {uuid.uuid4().hex}".encode()
    s3_data = f"already in s3 {uuid.uuid4().hex}".encode()
    client = _s3_client(test_config)
    client.put_object(Bucket=s3_bucket, Key=_s3_key(s3_data), Body=s3_data)
    session.add_all(
        [
            WorkoutFile(workout_id=workout_id, file_id="db", content=data, storage_backend="db"),
            WorkoutFile(
                workout_id=workout_id,
                file_id="s3",
                storage_backend="s3",
                storage_key=_s3_key(s3_data),
            ),
        ]
    )
    session.commit()
    before = {wf.file_id: wf for wf in _rows_for_workout(workout_id)}
    s3_before = (before["s3"].storage_key, before["s3"].content, before["s3"].file_path)

    result = runner.invoke(app, ["files", "migrate-to-s3"])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == ["migrated=1 skipped=0 missing=0 failed=0"]
    rows = {wf.file_id: wf for wf in _rows_for_workout(workout_id)}
    assert rows["db"].storage_backend == "s3"
    assert rows["db"].storage_key == _s3_key(data)
    assert rows["s3"].storage_backend == "s3"
    assert (rows["s3"].storage_key, rows["s3"].content, rows["s3"].file_path) == s3_before


def test_files_migrate_to_s3_advances_past_a_batch_where_every_row_fails(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    session.add_all(
        [
            WorkoutFile(
                workout_id=workout_id,
                file_id=f"db-{index}",
                content=f"fail {uuid.uuid4().hex} {index}".encode(),
                storage_backend="db",
            )
            for index in range(3)
        ]
    )
    session.commit()
    real_get = ConfiguredFitFileStorage.get
    broken = {"on": True}

    def flaky_get(self: ConfiguredFitFileStorage, wf: WorkoutFile) -> bytes:
        if broken["on"]:
            raise OSError("disk on fire")
        return real_get(self, wf)

    monkeypatch.setattr(ConfiguredFitFileStorage, "get", flaky_get)
    first = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "2"])

    assert first.exit_code == 1, first.output
    assert first.stdout.splitlines() == ["migrated=0 skipped=0 missing=0 failed=3"]
    assert [wf.storage_backend for wf in _rows_for_workout(workout_id)] == ["db"] * 3

    broken["on"] = False
    second = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "2"])

    assert second.exit_code == 0, second.output
    assert second.stdout.splitlines() == ["migrated=3 skipped=0 missing=0 failed=0"]


def test_files_migrate_to_s3_retries_a_failure_in_the_last_row_of_a_batch(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    payloads = [f"batch {uuid.uuid4().hex} {index}".encode() for index in range(3)]
    session.add_all(
        [
            WorkoutFile(
                workout_id=workout_id,
                file_id=f"db-{index}",
                content=data,
                storage_backend="db",
            )
            for index, data in enumerate(payloads)
        ]
    )
    session.commit()
    real_get = ConfiguredFitFileStorage.get
    failing = {"file_id": "db-1"}

    def flaky_get(self: ConfiguredFitFileStorage, wf: WorkoutFile) -> bytes:
        if wf.file_id == failing["file_id"]:
            raise OSError("disk on fire")
        return real_get(self, wf)

    monkeypatch.setattr(ConfiguredFitFileStorage, "get", flaky_get)
    first = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "2"])

    assert first.exit_code == 1, first.output
    assert first.stdout.splitlines() == ["migrated=2 skipped=0 missing=0 failed=1"]
    assert {wf.file_id: wf.storage_backend for wf in _rows_for_workout(workout_id)} == {
        "db-0": "s3",
        "db-1": "db",
        "db-2": "s3",
    }

    failing["file_id"] = ""
    second = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "2"])

    assert second.exit_code == 0, second.output
    assert second.stdout.splitlines() == ["migrated=1 skipped=0 missing=0 failed=0"]
    client = _s3_client(test_config)
    for wf, data in zip(_rows_for_workout(workout_id), payloads, strict=True):
        assert wf.storage_backend == "s3"
        assert wf.storage_key == _s3_key(data)
        assert client.get_object(Bucket=s3_bucket, Key=wf.storage_key)["Body"].read() == data


def test_files_migrate_to_s3_counts_empty_db_row_as_missing(
    session: Session,
    make_user: Callable[..., dict[str, str]],
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    session.add(WorkoutFile(workout_id=workout_id, file_id="empty", storage_backend="db"))
    session.commit()

    result = runner.invoke(app, ["files", "migrate-to-s3"])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == ["migrated=0 skipped=0 missing=1 failed=0"]
    row = _rows_for_workout(workout_id)[0]
    assert row.storage_backend == "db"
    assert row.content is None
    assert row.file_path is None
    assert row.storage_key is None


def test_files_migrate_to_s3_rolls_back_a_batch_interrupted_midway(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_eligible_files(session)
    user = make_user()
    workout_id = _add_workout(session, user)
    payloads = [f"crash {uuid.uuid4().hex} {index}".encode() for index in range(5)]
    session.add_all(
        [
            WorkoutFile(
                workout_id=workout_id,
                file_id=f"db-{index}",
                content=data,
                storage_backend="db",
            )
            for index, data in enumerate(payloads)
        ]
    )
    session.commit()
    real_upload = S3FitFileStorage.upload
    fail = {"on": True}
    uploads: list[bytes] = []

    def flaky_upload(self: S3FitFileStorage, data: bytes) -> str:
        if fail["on"] and data == payloads[2]:
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "nope"}}, "PutObject")
        uploads.append(data)
        return real_upload(self, data)

    monkeypatch.setattr(S3FitFileStorage, "upload", flaky_upload)
    first = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "3"])

    assert first.exit_code == 2
    assert first.stdout == ""
    assert len(first.stderr.splitlines()) == 1
    assert first.stderr.startswith("error: ")
    assert "Traceback" not in first.output
    assert [wf.storage_backend for wf in _rows_for_workout(workout_id)] == ["db"] * 5

    fail["on"] = False
    uploads.clear()
    second = runner.invoke(app, ["files", "migrate-to-s3", "--batch-size", "3"])

    assert second.exit_code == 0, second.output
    assert second.stdout.splitlines() == ["migrated=5 skipped=0 missing=0 failed=0"]
    assert uploads == payloads
    client = _s3_client(test_config)
    for wf, data in zip(_rows_for_workout(workout_id), payloads, strict=True):
        assert wf.storage_backend == "s3"
        assert wf.storage_key == _s3_key(data)
        assert client.get_object(Bucket=s3_bucket, Key=wf.storage_key)["Body"].read() == data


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

    stats = gc_activity_files(
        fake, "bucket", set(), lambda keys: set(), min_age_hours=24, delete=True, now=now
    )

    assert sorted(fake.deleted) == keys
    assert stats == {"count": 4, "bytes": 8}


def test_gc_activity_files_chunks_heads_and_deletes_with_matching_counts() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    old = now - timedelta(hours=25)
    keys = [f"activity-files/chunk-{i:03d}" for i in range(120)]

    def make_fake() -> _PagedS3:
        return _PagedS3(
            [
                {
                    "Contents": [{"Key": key, "LastModified": old, "Size": 2} for key in keys],
                    "IsTruncated": False,
                }
            ]
        )

    dry_fake = make_fake()
    real_fake = make_fake()
    dry = gc_activity_files(
        dry_fake, "bucket", set(), lambda keys: set(), min_age_hours=24, delete=False, now=now
    )
    real = gc_activity_files(
        real_fake, "bucket", set(), lambda keys: set(), min_age_hours=24, delete=True, now=now
    )

    assert dry == real == {"count": 120, "bytes": 240}
    assert [len(batch) for batch in real_fake.delete_batches] == [50, 50, 20]
    assert real_fake.events[50] == ("delete", keys[0])
    assert sorted(real_fake.deleted) == keys
    assert dry_fake.deleted == []


def test_gc_activity_files_deletes_only_head_accepted_objects_in_a_chunk() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    old = now - timedelta(hours=25)
    accepted = "activity-files/chunk-accepted"
    rejected = "activity-files/chunk-rejected"
    fake = _PagedS3(
        [
            {
                "Contents": [
                    {"Key": accepted, "LastModified": old, "Size": 4},
                    {"Key": rejected, "LastModified": old, "Size": 8},
                ],
                "IsTruncated": False,
            }
        ],
        heads={rejected: {"LastModified": now}},
    )

    stats = gc_activity_files(
        fake, "bucket", set(), lambda keys: set(), min_age_hours=24, delete=True, now=now
    )

    assert fake.deleted == [accepted]
    assert fake.delete_batches == [[accepted]]
    assert stats == {"count": 1, "bytes": 4}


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
        fake,
        "bucket",
        {"activity-files/referenced"},
        lambda keys: set(),
        min_age_hours=24,
        delete=True,
        now=now,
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


def test_gc_activity_files_skips_key_referenced_after_listing() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    old = now - timedelta(hours=25)
    key = "activity-files/requeried"
    fake = _PagedS3(
        [{"Contents": [{"Key": key, "LastModified": old, "Size": 4}], "IsTruncated": False}]
    )
    calls: list[list[str]] = []

    def referenced_for(keys: list[str]) -> set[str]:
        calls.append(keys)
        return {key}

    stats = gc_activity_files(
        fake, "bucket", set(), referenced_for, min_age_hours=24, delete=True, now=now
    )

    assert calls == [[key]]
    assert fake.deleted == []
    assert stats == {"count": 0, "bytes": 0}


def test_gc_activity_files_skips_object_reuploaded_after_listing() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    old = now - timedelta(hours=25)
    key = "activity-files/reuploaded"
    fake = _PagedS3(
        [{"Contents": [{"Key": key, "LastModified": old, "Size": 4}], "IsTruncated": False}],
        heads={key: {"LastModified": now}},
    )

    stats = gc_activity_files(
        fake, "bucket", set(), lambda keys: set(), min_age_hours=24, delete=True, now=now
    )

    assert fake.deleted == []
    assert stats == {"count": 0, "bytes": 0}


def test_gc_activity_files_treats_concurrent_404_as_gone() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=UTC)
    old = now - timedelta(hours=25)
    key = "activity-files/vanished"
    fake = _PagedS3(
        [{"Contents": [{"Key": key, "LastModified": old, "Size": 4}], "IsTruncated": False}],
        heads={key: None},
    )

    stats = gc_activity_files(
        fake, "bucket", set(), lambda keys: set(), min_age_hours=24, delete=True, now=now
    )

    assert fake.deleted == []
    assert stats == {"count": 0, "bytes": 0}


@pytest.mark.parametrize(
    ("database_names", "arguments", "expected_exit"),
    [
        (["postgres", "template0", "template1", "trainhard_test"], ["--delete"], 0),
        (
            ["postgres", "template0", "template1", "trainhard_test", "custom_worktree"],
            ["--delete"],
            2,
        ),
        (
            ["postgres", "template0", "template1", "trainhard_test", "custom_worktree"],
            ["--delete", "--force"],
            0,
        ),
    ],
    ids=["single-database", "shared-server", "forced-shared-server"],
)
def test_files_gc_local_delete_checks_other_databases(
    monkeypatch: pytest.MonkeyPatch,
    test_config: Settings,
    database_names: list[str],
    arguments: list[str],
    expected_exit: int,
) -> None:
    settings = test_config.model_copy(update={"env": "local"})
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.Settings.load", lambda: settings)
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.init_schema", lambda: None)
    session = MagicMock()
    session.scalars.return_value = ["activity-files/referenced"]
    session.execute.return_value.scalars.return_value = [
        *database_names,
        test_config.db.name,
    ]

    @contextmanager
    def fake_session_scope() -> Iterator[MagicMock]:
        yield session

    gc = MagicMock(return_value={"count": 0, "bytes": 0})
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.session_scope", fake_session_scope)
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.gc_activity_files", gc)

    result = runner.invoke(app, ["files", "gc", *arguments, "--min-age", "0"])

    assert result.exit_code == expected_exit, result.output
    assert gc.call_count == int(expected_exit == 0)
    if expected_exit:
        assert "custom_worktree" in result.stderr
        assert "refusing --delete without --force" in result.stderr


class _EmptyReferencedSession:
    def scalars(self, statement: Any) -> list[None]:
        _ = statement
        return []


@contextmanager
def _empty_referenced_session() -> Iterator[_EmptyReferencedSession]:
    yield _EmptyReferencedSession()


def test_files_gc_refuses_delete_when_no_row_references_any_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.init_schema", lambda: None)
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.session_scope", _empty_referenced_session)
    monkeypatch.setattr(
        "trainhard_hub.interfaces.cli.app.gc_activity_files",
        lambda *args, **kwargs: {"count": 0, "bytes": 0},
    )

    result = runner.invoke(app, ["files", "gc", "--delete", "--min-age", "0"])

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    assert result.stderr.splitlines()[-1] == (
        "error: no workout_files row references an S3 object; refusing --delete without --force"
    )
    assert "Traceback" not in result.output


def test_files_gc_force_allows_delete_when_no_row_references_any_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.init_schema", lambda: None)
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.session_scope", _empty_referenced_session)
    calls: list[bool] = []

    def fake_gc(*args: Any, **kwargs: Any) -> dict[str, int]:
        calls.append(kwargs["delete"])
        return {"count": 0, "bytes": 0}

    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.gc_activity_files", fake_gc)

    result = runner.invoke(app, ["files", "gc", "--delete", "--force"])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == ["deleted=0 bytes=0"]
    assert calls == [True]


def _gc_counts(output: str) -> tuple[int, int]:
    line = output.splitlines()[0]
    count = int(line.split("=", 1)[1].split()[0])
    nbytes = int(line.split("bytes=", 1)[1].split()[0])
    return count, nbytes


def test_files_gc_reports_delete_errors_without_traceback(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _s3_client(test_config)
    referenced = _upload(client, s3_bucket, f"gc errors ref {uuid.uuid4().hex}".encode())
    _add_workout_file(session, make_user(), file_id="errors-ref", storage_key=referenced)
    _upload(client, s3_bucket, f"gc errors orphan {uuid.uuid4().hex}".encode())

    class _ErrorsOnDelete:
        def __init__(self, inner: BaseClient) -> None:
            self._inner = inner

        def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
            return self._inner.list_objects_v2(**kwargs)

        def head_object(self, **kwargs: Any) -> dict[str, Any]:
            return self._inner.head_object(**kwargs)

        def delete_objects(self, **kwargs: Any) -> dict[str, Any]:
            _ = kwargs
            return {"Errors": [{"Code": "AccessDenied", "Key": "activity-files/denied"}]}

    delegate = _ErrorsOnDelete(client)
    monkeypatch.setattr(S3FitFileStorage, "client", property(lambda self: delegate))

    result = runner.invoke(app, ["files", "gc", "--delete", "--min-age", "0"])

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    lines = result.stderr.splitlines()
    assert lines[-1] == "error: failed to delete 1 object(s): AccessDenied activity-files/denied"
    assert sum(line.startswith("error: ") for line in lines) == 1
    assert "Traceback" not in result.output


def test_files_gc_dry_run_count_matches_delete_run(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    test_config: Settings,
    s3_bucket: str,
) -> None:
    client = _s3_client(test_config)
    referenced = _upload(client, s3_bucket, f"gc counts ref {uuid.uuid4().hex}".encode())
    _add_workout_file(session, make_user(), file_id="counts-ref", storage_key=referenced)
    orphan_data = f"gc counts orphan {uuid.uuid4().hex}".encode()
    _upload(client, s3_bucket, orphan_data)

    dry = runner.invoke(app, ["files", "gc", "--min-age", "0"])
    real = runner.invoke(app, ["files", "gc", "--delete", "--min-age", "0"])

    assert dry.exit_code == 0, dry.output
    assert real.exit_code == 0, real.output
    assert dry.stdout.replace("would_delete=", "deleted=") == real.stdout
    count, nbytes = _gc_counts(dry.stdout)
    assert count >= 1
    assert nbytes >= len(orphan_data)


def test_files_gc_uses_24_hour_default_grace_period(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.init_schema", lambda: None)
    captured: list[int] = []

    def fake_gc(*args: Any, **kwargs: Any) -> dict[str, int]:
        captured.append(kwargs["min_age_hours"])
        return {"count": 0, "bytes": 0}

    monkeypatch.setattr("trainhard_hub.interfaces.cli.app.gc_activity_files", fake_gc)

    result = runner.invoke(app, ["files", "gc"])

    assert result.exit_code == 0, result.output
    assert captured == [24]
