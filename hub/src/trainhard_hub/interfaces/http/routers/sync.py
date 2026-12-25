"""TrainingPeaks ride sync trigger."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.identity.service import (
    mark_tp_cookie_used_by_id,
    require_athlete_access,
    resolve_tp_cookie,
)
from trainhard_hub.domain.ingest.polar_sync import sync_polar_athlete
from trainhard_hub.domain.ingest.sync import (
    OnProgress,
    SyncAlreadyRunningError,
    SyncProgress,
    sync_athlete_window,
)
from trainhard_hub.domain.ingest.sync_state import (
    finish_sync,
    latest_sync,
    start_sync,
)
from trainhard_hub.infrastructure.database.models import User
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    MatchAmbiguityOut,
    MatchCandidateOut,
    SyncProgressEvent,
    SyncStatusOut,
)

log = logging.getLogger(__name__)
router = APIRouter()


def _resolve_tp_cookie_optional(session: Session, user: User) -> tuple[str | None, Settings]:
    try:
        cfg = Settings.load()
        cfg.require_secret_key()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    db_user = session.get(User, user.id)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        return resolve_tp_cookie(db_user, cfg.secret_key), cfg
    except RuntimeError:
        return None, cfg


def _sse_data(event: SyncProgress) -> str:
    payload = SyncProgressEvent(
        kind=event.kind,
        message=event.message,
        integration=event.integration,
        integrations=list(event.integrations) if event.integrations is not None else None,
        current=event.current,
        total=event.total,
        athletes=event.athletes,
        workouts=event.workouts,
        files=event.files,
        failed=event.failed,
        ambiguities=(
            [
                MatchAmbiguityOut(
                    day=item.day,
                    plans=[
                        MatchCandidateOut(id=c.id, title=c.title, tss=c.tss) for c in item.plans
                    ],
                    workouts=[
                        MatchCandidateOut(id=c.id, title=c.title, tss=c.tss) for c in item.workouts
                    ],
                )
                for item in event.ambiguities
            ]
            if event.ambiguities
            else None
        ),
    )
    return f"data: {payload.model_dump_json()}\n\n"


async def _run_workspace_sync(
    *,
    workspace_id: uuid.UUID,
    has_tp: bool,
    has_polar: bool,
    cookie: str | None,
    cfg: Settings,
    on_progress: OnProgress | None = None,
) -> dict[str, int]:
    if not has_tp and not has_polar:
        raise HTTPException(status_code=400, detail="No integrations linked to this workspace.")
    if has_tp and cookie is None and not has_polar:
        raise HTTPException(
            status_code=503,
            detail="No TrainingPeaks credentials. Connect your coach cookie at /coach/profile.",
        )
    stats: dict[str, int] = {"athletes": 0, "workouts": 0, "files": 0}
    if has_tp and cookie is not None:
        stats = await sync_athlete_window(
            cookie=cookie,
            athlete_id=None,
            athlete_name=None,
            start=date(2010, 1, 1),
            end=date.today(),
            settings=cfg,
            workspace_id=workspace_id,
            on_progress=on_progress,
        )
    elif has_polar:
        polar_stats = await sync_polar_athlete(workspace_id, cfg, on_progress=on_progress)
        stats["recovery_days"] = polar_stats.get("days", 0)
    return stats


@dataclass
class _RunningSync:
    run_id: uuid.UUID
    workspace_id: uuid.UUID
    task: asyncio.Task[dict[str, int]] | None = None
    events: list[SyncProgress] = field(default_factory=list)
    subscribers: set[asyncio.Queue[SyncProgress | None]] = field(default_factory=set)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    closed: bool = False
    latest: SyncProgress | None = None

    async def publish(self, event: SyncProgress) -> None:
        async with self.lock:
            self.events.append(event)
            self.latest = event
            for queue in self.subscribers:
                queue.put_nowait(event)

    async def subscribe(self) -> asyncio.Queue[SyncProgress | None]:
        queue: asyncio.Queue[SyncProgress | None] = asyncio.Queue()
        async with self.lock:
            for event in self.events:
                queue.put_nowait(event)
            if self.closed:
                queue.put_nowait(None)
            else:
                self.subscribers.add(queue)
        return queue

    async def unsubscribe(self, queue: asyncio.Queue[SyncProgress | None]) -> None:
        async with self.lock:
            self.subscribers.discard(queue)

    async def close(self) -> None:
        async with self.lock:
            self.closed = True
            for queue in self.subscribers:
                queue.put_nowait(None)
            self.subscribers.clear()


SyncRunner = Callable[[OnProgress], Awaitable[dict[str, int]]]


class SyncRegistry:
    """Process-local sync tasks; Postgres advisory locks also cover the CLI."""

    def __init__(self) -> None:
        self._runs: dict[uuid.UUID, _RunningSync] = {}
        self._lock = asyncio.Lock()

    def current(self, workspace_id: uuid.UUID) -> _RunningSync | None:
        return self._runs.get(workspace_id)

    async def start(self, workspace_id: uuid.UUID, runner: SyncRunner) -> tuple[_RunningSync, bool]:
        async with self._lock:
            existing = self._runs.get(workspace_id)
            if existing is not None:
                return existing, False
            run_id = await asyncio.to_thread(start_sync, workspace_id)
            running = _RunningSync(run_id=run_id, workspace_id=workspace_id)
            task = asyncio.create_task(self._execute(running, runner))
            running.task = task
            self._runs[workspace_id] = running
            task.add_done_callback(self._consume_result)
            return running, True

    @staticmethod
    def _consume_result(task: asyncio.Task[dict[str, int]]) -> None:
        if not task.cancelled():
            task.exception()

    async def _execute(self, running: _RunningSync, runner: SyncRunner) -> dict[str, int]:
        try:
            stats = await runner(running.publish)
        except asyncio.CancelledError:
            message = "Sync interrupted; start it again to resume."
            await running.publish(SyncProgress(kind="error", message=message))
            await asyncio.to_thread(finish_sync, running.run_id, "interrupted", message)
            raise
        except HTTPException as exc:
            message = str(exc.detail)
            await running.publish(SyncProgress(kind="error", message=message))
            await asyncio.to_thread(finish_sync, running.run_id, "error", message)
            raise
        except RuntimeError as exc:
            await running.publish(SyncProgress(kind="error", message=str(exc)))
            await asyncio.to_thread(finish_sync, running.run_id, "error", str(exc))
            raise
        except Exception:
            log.exception("Sync failed for workspace %s", running.workspace_id)
            message = "Sync failed unexpectedly; start it again to resume."
            await running.publish(SyncProgress(kind="error", message=message))
            await asyncio.to_thread(finish_sync, running.run_id, "error", message)
            raise
        else:
            message = (
                running.latest.message
                if running.latest is not None and running.latest.kind == "done"
                else "Sync completed."
            )
            await asyncio.to_thread(finish_sync, running.run_id, "done", message)
            return stats
        finally:
            await running.close()
            async with self._lock:
                if self._runs.get(running.workspace_id) is running:
                    del self._runs[running.workspace_id]

    async def aclose(self) -> None:
        async with self._lock:
            runs = list(self._runs.values())
        for running in runs:
            if running.task is not None:
                running.task.cancel()
        await asyncio.gather(
            *(running.task for running in runs if running.task is not None),
            return_exceptions=True,
        )


def _runner(
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    has_tp: bool,
    has_polar: bool,
    cookie: str | None,
    cfg: Settings,
) -> SyncRunner:
    async def run(on_progress: OnProgress) -> dict[str, int]:
        stats = await _run_workspace_sync(
            workspace_id=workspace_id,
            has_tp=has_tp,
            has_polar=has_polar,
            cookie=cookie,
            cfg=cfg,
            on_progress=on_progress,
        )
        if cookie is not None:
            await asyncio.to_thread(mark_tp_cookie_used_by_id, user_id)
        return stats

    return run


async def _start_sync(
    request: Request,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    has_tp: bool,
    has_polar: bool,
    cookie: str | None,
    cfg: Settings,
) -> tuple[_RunningSync, bool]:
    registry = cast(SyncRegistry, request.app.state.sync_registry)
    return await registry.start(
        workspace_id,
        _runner(
            workspace_id=workspace_id,
            user_id=user_id,
            has_tp=has_tp,
            has_polar=has_polar,
            cookie=cookie,
            cfg=cfg,
        ),
    )


@router.post("/api/athletes/{athlete_id}/sync")
async def athlete_sync(
    athlete_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, int]:
    """Download new FIT rides (skips files already in DB; does not overwrite athlete data)."""
    athlete = require_athlete_access(session, athlete_id, current_user)
    cookie, cfg = _resolve_tp_cookie_optional(session, current_user)
    session.commit()
    running, created = await _start_sync(
        request,
        workspace_id=athlete.id,
        user_id=current_user.id,
        has_tp=athlete.tp_athlete_id is not None,
        has_polar=athlete.polar_access_token_encrypted is not None,
        cookie=cookie,
        cfg=cfg,
    )
    if not created:
        raise HTTPException(status_code=409, detail="A sync is already running for this workspace.")
    assert running.task is not None
    try:
        return await asyncio.shield(running.task)
    except SyncAlreadyRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/athletes/{athlete_id}/sync/stream")
async def athlete_sync_stream(
    athlete_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> StreamingResponse:
    """Start or join the process-owned sync and stream its progress events."""
    athlete = require_athlete_access(session, athlete_id, current_user)
    cookie, cfg = _resolve_tp_cookie_optional(session, current_user)
    session.commit()
    running, _ = await _start_sync(
        request,
        workspace_id=athlete.id,
        user_id=current_user.id,
        has_tp=athlete.tp_athlete_id is not None,
        has_polar=athlete.polar_access_token_encrypted is not None,
        cookie=cookie,
        cfg=cfg,
    )
    queue = await running.subscribe()

    async def events() -> AsyncIterator[str]:
        try:
            while True:
                event = await queue.get()
                if event is None:
                    break
                yield _sse_data(event)
        finally:
            await running.unsubscribe(queue)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/api/athletes/{athlete_id}/sync/status")
async def athlete_sync_status(
    athlete_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SyncStatusOut:
    require_athlete_access(session, athlete_id, current_user)
    registry = cast(SyncRegistry, request.app.state.sync_registry)
    running = registry.current(athlete_id)
    if running is not None:
        event = running.latest
        return SyncStatusOut(
            run_id=running.run_id,
            status="running",
            message=event.message if event is not None else "Sync queued",
            integration=event.integration if event is not None else None,
            current=event.current if event is not None else None,
            total=event.total if event is not None else None,
        )
    status = await asyncio.to_thread(latest_sync, athlete_id)
    if status is None:
        return SyncStatusOut(status="idle", message="No sync recorded")
    return SyncStatusOut(
        run_id=status.run_id,
        status=status.status,
        message=status.message,
    )
