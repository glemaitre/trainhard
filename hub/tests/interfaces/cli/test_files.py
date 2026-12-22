from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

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
