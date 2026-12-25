"""Durable status for API-owned syncs."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy import select, update

from trainhard_hub.infrastructure.database.models import Sync
from trainhard_hub.infrastructure.database.session import session_scope

SyncStatusKind = Literal["running", "done", "error", "interrupted"]


@dataclass(frozen=True)
class SyncStatus:
    sync_id: uuid.UUID
    status: SyncStatusKind
    message: str
    current: int | None
    total: int | None


def start_sync(athlete_id: uuid.UUID) -> uuid.UUID:
    with session_scope() as session:
        row = Sync(athlete_id=athlete_id, status="running", message="Sync queued")
        session.add(row)
        session.flush()
        return row.id


def update_sync_progress(
    sync_id: uuid.UUID,
    *,
    message: str,
    current: int | None,
    total: int | None,
) -> None:
    values: dict[str, object] = {"message": message}
    if current is not None:
        values["current"] = current
    if total is not None:
        values["total"] = total
    with session_scope() as session:
        session.execute(
            update(Sync)
            .where(
                Sync.id == sync_id,
                Sync.status == "running",
                Sync.finished_at.is_(None),
            )
            .values(**values)
        )


def finish_sync(
    sync_id: uuid.UUID, status: Literal["done", "error", "interrupted"], message: str | None
) -> None:
    with session_scope() as session:
        row = session.get(Sync, sync_id)
        if row is None:
            return
        row.status = status
        if message is not None:
            row.message = message
        row.finished_at = datetime.now(UTC)


def latest_sync(athlete_id: uuid.UUID) -> SyncStatus | None:
    with session_scope() as session:
        row = session.scalar(
            select(Sync)
            .where(Sync.athlete_id == athlete_id)
            .order_by(Sync.created_at.desc())
            .limit(1)
        )
        if row is None:
            return None
        return SyncStatus(
            sync_id=row.id,
            status=cast(SyncStatusKind, row.status),
            message=row.message,
            current=row.current,
            total=row.total,
        )


def interrupt_running_syncs() -> int:
    with session_scope() as session:
        rows = list(session.scalars(select(Sync).where(Sync.status == "running")))
        for row in rows:
            row.status = "interrupted"
            row.message = "Sync stopped when the API restarted; start it again to resume."
            row.finished_at = datetime.now(UTC)
        return len(rows)
