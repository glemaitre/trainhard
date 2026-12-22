"""Workout-file bytes: Postgres by default, an S3-compatible object store on demand."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import ClientError

from trainhard_hub.common.config import Settings
from trainhard_hub.infrastructure.database.models import WorkoutFile

_MISSING_OBJECT_CODES = {"NoSuchKey", "404"}
_ACTIVITY_FILES_PREFIX = "activity-files/"
_GC_CHUNK = 50


def _object_is_older_than(client: BaseClient, bucket: str, key: str, cutoff: datetime) -> bool:
    """Re-read ``LastModified``; a concurrent 404 means there is nothing to delete."""
    try:
        head = client.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in _MISSING_OBJECT_CODES:
            return False
        raise
    return head["LastModified"] < cutoff


def gc_activity_files(
    client: BaseClient,
    bucket: str,
    referenced_keys: set[str],
    referenced_for: Callable[[list[str]], set[str]],
    *,
    min_age_hours: int,
    delete: bool = False,
    now: datetime | None = None,
) -> dict[str, int]:
    """Count or delete objects under ``activity-files/`` that no row references.

    Per page, candidates are re-queried in the database, then a HEAD check runs
    on each ``_GC_CHUNK``-sized chunk immediately before that chunk is deleted.
    A re-upload is kept when it lands before that object's HEAD; an upload that
    completes between the HEAD and ``delete_objects`` is still removed. Objects
    younger than ``min_age_hours`` are kept. One page is listed at a time: a page
    holds at most 1000 objects, the ``delete_objects`` limit. ``referenced_for``
    is the CLI's per-page database lookup for exactly the candidate keys.
    """
    cutoff = (now or datetime.now(UTC)) - timedelta(hours=min_age_hours)
    stats = {"count": 0, "bytes": 0}
    token: str | None = None
    while True:
        request: dict[str, Any] = {"Bucket": bucket, "Prefix": _ACTIVITY_FILES_PREFIX}
        if token is not None:
            request["ContinuationToken"] = token
        page = client.list_objects_v2(**request)
        candidates = [
            obj
            for obj in page.get("Contents", [])
            if obj["Key"] not in referenced_keys and obj["LastModified"] < cutoff
        ]
        if candidates:
            keys = [obj["Key"] for obj in candidates]
            now_referenced = referenced_for(keys)
            candidates = [obj for obj in candidates if obj["Key"] not in now_referenced]
        for start in range(0, len(candidates), _GC_CHUNK):
            chunk = [
                obj
                for obj in candidates[start : start + _GC_CHUNK]
                if _object_is_older_than(client, bucket, obj["Key"], cutoff)
            ]
            stats["count"] += len(chunk)
            stats["bytes"] += sum(obj["Size"] for obj in chunk)
            if delete and chunk:
                # An upload between a key's HEAD and this chunk's delete_objects is still removed.
                response = client.delete_objects(
                    Bucket=bucket, Delete={"Objects": [{"Key": obj["Key"]} for obj in chunk]}
                )
                errors = response.get("Errors", [])
                if errors:
                    first = errors[0]
                    raise RuntimeError(
                        f"failed to delete {len(errors)} object(s): "
                        f"{first.get('Code')} {first.get('Key')}"
                    )
        if not page.get("IsTruncated"):
            return stats
        token = page["NextContinuationToken"]


class FitFileStorage(Protocol):
    def put(self, wf: WorkoutFile, data: bytes) -> None: ...
    def get(self, wf: WorkoutFile) -> bytes: ...
    def delete(self, wf: WorkoutFile) -> None: ...
    def exists(self, wf: WorkoutFile) -> bool: ...


class DatabaseFitFileStorage:
    """Store FIT bytes in ``workout_files.content`` (Postgres BYTEA / TOAST)."""

    def put(self, wf: WorkoutFile, data: bytes) -> None:
        wf.content = data
        wf.storage_backend = "db"
        wf.file_path = None

    def get(self, wf: WorkoutFile) -> bytes:
        if wf.content is not None:
            return bytes(wf.content)
        if wf.file_path:
            path = Path(wf.file_path)
            if path.exists():
                return path.read_bytes()
        raise FileNotFoundError(f"workout_file {wf.id} has no content")

    def delete(self, wf: WorkoutFile) -> None:
        wf.content = None
        wf.file_path = None

    def exists(self, wf: WorkoutFile) -> bool:
        if wf.content is not None:
            return True
        if wf.file_path:
            return Path(wf.file_path).exists()
        return False


class S3FitFileStorage:
    """Store FIT bytes as objects under content-addressed ``activity-files/<sha256>`` keys."""

    def __init__(self, settings: Settings) -> None:
        self._storage = settings.storage
        self._client: BaseClient | None = None

    @property
    def client(self) -> BaseClient:
        if self._client is None:
            endpoint_url = self._storage.endpoint_url or None
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                region_name=self._storage.region,
                aws_access_key_id=self._storage.access_key.get_secret_value(),
                aws_secret_access_key=self._storage.secret_key.get_secret_value(),
                config=Config(s3={"addressing_style": "path"}) if endpoint_url else None,
            )
        return self._client

    def upload(self, data: bytes) -> str:
        key = f"activity-files/{hashlib.sha256(data).hexdigest()}"
        self.client.put_object(Bucket=self._storage.bucket, Key=key, Body=data)
        return key

    def put(self, wf: WorkoutFile, data: bytes) -> None:
        # Upload before the caller's commit: failure leaves an orphan object, never a dangling row.
        key = self.upload(data)
        wf.storage_backend = "s3"
        wf.storage_key = key
        wf.content = None
        wf.file_path = None

    def get(self, wf: WorkoutFile) -> bytes:
        if not wf.storage_key:
            raise FileNotFoundError(f"workout_file {wf.id} has no storage_key")
        try:
            body = self.client.get_object(Bucket=self._storage.bucket, Key=wf.storage_key)["Body"]
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in _MISSING_OBJECT_CODES:
                raise FileNotFoundError(
                    f"workout_file {wf.id} object {wf.storage_key} is missing"
                ) from exc
            raise
        return body.read()

    def exists(self, wf: WorkoutFile) -> bool:
        return bool(wf.storage_key)

    def delete(self, wf: WorkoutFile) -> None:
        wf.content = None
        wf.file_path = None
        wf.storage_key = None


class ConfiguredFitFileStorage:
    """Read by row, write by config: each row's backend decides where ``get`` reads."""

    def __init__(self) -> None:
        settings = Settings.load()
        self._database = DatabaseFitFileStorage()
        self._s3 = S3FitFileStorage(settings)
        self._write_backend = settings.storage.backend

    def _reader(self, wf: WorkoutFile) -> FitFileStorage:
        return self._s3 if wf.storage_backend == "s3" else self._database

    def put(self, wf: WorkoutFile, data: bytes) -> None:
        writer = self._s3 if self._write_backend == "s3" else self._database
        writer.put(wf, data)

    def get(self, wf: WorkoutFile) -> bytes:
        return self._reader(wf).get(wf)

    def exists(self, wf: WorkoutFile) -> bool:
        return self._reader(wf).exists(wf)

    def delete(self, wf: WorkoutFile) -> None:
        self._reader(wf).delete(wf)


def get_fit_storage() -> FitFileStorage:
    return ConfiguredFitFileStorage()
