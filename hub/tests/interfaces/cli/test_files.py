from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from datetime import date
from pathlib import Path

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from sqlalchemy import select
from trainhard_hub.common.config import Settings, reset_settings_cache
from trainhard_hub.infrastructure.database.models import Workout, WorkoutFile
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.interfaces.cli.app import app
from typer.testing import CliRunner

runner = CliRunner()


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
