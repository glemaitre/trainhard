"""FIT file blob storage — database today, S3 (or filesystem) later."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from trainhard_hub.infrastructure.database.models import WorkoutFile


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


def get_fit_storage() -> FitFileStorage:
    # Future: read TRAINHARD_FILE_STORAGE and return S3FitFileStorage, etc.
    return DatabaseFitFileStorage()
