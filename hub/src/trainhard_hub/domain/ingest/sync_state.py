"""Durable status for API-owned syncs."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy import select

from trainhard_hub.infrastructure.database.models import SyncRun
from trainhard_hub.infrastructure.database.session import session_scope

SyncStatusKind = Literal["running", "done", "error", "interrupted"]


@dataclass(frozen=True)
class SyncStatus:
    run_id: uuid.UUID
    status: SyncStatusKind
    message: str


def start_sync(athlete_id: uuid.UUID) -> uuid.UUID:
    with session_scope() as session:
        row = SyncRun(athlete_id=athlete_id, status="running", message="Sync queued")
        session.add(row)
        session.flush()
        return row.id


def finish_sync(
    run_id: uuid.UUID, status: Literal["done", "error", "interrupted"], message: str
) -> None:
    with session_scope() as session:
        row = session.get(SyncRun, run_id)
        if row is None:
            return
        row.status = status
        row.message = message
        row.finished_at = datetime.now(UTC)


def latest_sync(athlete_id: uuid.UUID) -> SyncStatus | None:
    with session_scope() as session:
        row = session.scalar(
            select(SyncRun)
            .where(SyncRun.athlete_id == athlete_id)
            .order_by(SyncRun.created_at.desc())
            .limit(1)
        )
        if row is None:
            return None
        return SyncStatus(
            run_id=row.id,
            status=cast(SyncStatusKind, row.status),
            message=row.message,
        )


def interrupt_running_syncs() -> int:
    with session_scope() as session:
        rows = list(session.scalars(select(SyncRun).where(SyncRun.status == "running")))
        for row in rows:
            row.status = "interrupted"
            row.message = "Sync stopped when the API restarted; start it again to resume."
            row.finished_at = datetime.now(UTC)
        return len(rows)
