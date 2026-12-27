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
    mark_tp_cookie_rejected_by_id,
    mark_tp_cookie_used_by_id,
    require_athlete_access,
    require_integration_access,
    resolve_tp_cookie,
    user_display_name,
)
from trainhard_hub.domain.ingest.polar_sync import sync_polar_athlete
from trainhard_hub.domain.ingest.sync import (
    TP_INTEGRATION,
    OnProgress,
    SyncAlreadyRunningError,
    SyncProgress,
    sync_athlete_window,
)
from trainhard_hub.domain.ingest.sync_state import (
    finish_sync,
    latest_sync,
    start_sync,
    update_sync_progress,
)
from trainhard_hub.infrastructure.database.models import Athlete, User
from trainhard_hub.infrastructure.trainingpeaks.client import TPAuthError
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    MatchAmbiguityOut,
    MatchCandidateOut,
    SyncProgressEvent,
    SyncStatusOut,
)

log = logging.getLogger(__name__)
router = APIRouter()


def _load_sync_settings() -> Settings:
    try:
        cfg = Settings.load()
        cfg.require_secret_key()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return cfg


def _resolve_workspace_tp_cookie(
    session: Session,
    athlete: Athlete,
    caller: User,
    cfg: Settings,
) -> tuple[str | None, uuid.UUID | None, str | None]:
    connector = (
        session.get(User, athlete.tp_connected_by_user_id)
        if athlete.tp_connected_by_user_id is not None
        else None
    )
    if connector is None:
        return (
            None,
            None,
            (
                "TrainingPeaks has no connector for this workspace. "
                "You must reconnect TrainingPeaks to sync."
            ),
        )
    principal = (
        "You" if connector.id == caller.id else (user_display_name(connector) or connector.email)
    )
    if not connector.tp_cookie_encrypted:
        return (
            None,
            connector.id,
            (
                "No stored TrainingPeaks cookie for this workspace. "
                f"{principal} must reconnect TrainingPeaks to sync."
            ),
        )
    try:
        return resolve_tp_cookie(connector, cfg.secret_key), connector.id, None
    except RuntimeError:
        return (
            None,
            connector.id,
            (
                "No usable TrainingPeaks cookie for this workspace. "
                f"{principal} must reconnect TrainingPeaks to sync."
            ),
        )


def _validate_workspace_sync(has_tp: bool, has_polar: bool) -> None:
    if not has_tp and not has_polar:
        raise HTTPException(status_code=400, detail="No integrations linked to this workspace.")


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
        trainingpeaks_error=event.trainingpeaks_error,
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
    tp_cookie_error: str | None,
    connector_user_id: uuid.UUID | None = None,
    cfg: Settings,
    on_progress: OnProgress | None = None,
) -> dict[str, int | str]:
    stats: dict[str, int | str] = {"athletes": 0, "workouts": 0, "files": 0}
    if has_tp and cookie is not None:
        try:
            stats.update(
                await sync_athlete_window(
                    cookie=cookie,
                    athlete_id=None,
                    athlete_name=None,
                    start=date(2010, 1, 1),
                    end=date.today(),
                    settings=cfg,
                    workspace_id=workspace_id,
                    on_progress=on_progress,
                )
            )
        except TPAuthError:
            if connector_user_id is not None:
                await asyncio.to_thread(mark_tp_cookie_rejected_by_id, connector_user_id)
            raise
    elif has_polar:
        if tp_cookie_error is not None:
            stats["trainingpeaks_error"] = tp_cookie_error
            if on_progress is not None:
                await on_progress(
                    SyncProgress(
                        kind="item",
                        message=tp_cookie_error,
                        integration=TP_INTEGRATION,
                        trainingpeaks_error=tp_cookie_error,
                    )
                )
        polar_stats = await sync_polar_athlete(workspace_id, cfg, on_progress=on_progress)
        stats["recovery_days"] = polar_stats.get("days", 0)
    return stats


@dataclass
class _ActiveSync:
    sync_id: uuid.UUID
    workspace_id: uuid.UUID
    task: asyncio.Task[dict[str, int | str]] | None = None
    events: list[SyncProgress] = field(default_factory=list)
    subscribers: set[asyncio.Queue[SyncProgress | None]] = field(default_factory=set)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    closed: bool = False

    async def publish(self, event: SyncProgress) -> None:
        async with self.lock:
            self.events.append(event)
            for queue in self.subscribers:
                queue.put_nowait(event)
        await asyncio.to_thread(
            update_sync_progress,
            self.sync_id,
            message=event.message,
            current=event.current,
            total=event.total,
        )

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


SyncFactory = Callable[[OnProgress], Awaitable[dict[str, int | str]]]


class SyncRegistry:
    """Process-local sync tasks; Postgres advisory locks also cover the CLI."""

    def __init__(self) -> None:
        self._active: dict[uuid.UUID, _ActiveSync] = {}
        self._lock = asyncio.Lock()

    def current(self, workspace_id: uuid.UUID) -> _ActiveSync | None:
        return self._active.get(workspace_id)

    async def start(
        self, workspace_id: uuid.UUID, sync_func: SyncFactory
    ) -> tuple[_ActiveSync, bool]:
        async with self._lock:
            existing = self._active.get(workspace_id)
            if existing is not None:
                return existing, False
            sync_id = await asyncio.to_thread(start_sync, workspace_id)
            active = _ActiveSync(sync_id=sync_id, workspace_id=workspace_id)
            task = asyncio.create_task(self._execute(active, sync_func))
            active.task = task
            self._active[workspace_id] = active
            task.add_done_callback(self._consume_result)
            return active, True

    @staticmethod
    def _consume_result(task: asyncio.Task[dict[str, int | str]]) -> None:
        if not task.cancelled():
            task.exception()

    async def _execute(self, active: _ActiveSync, sync_func: SyncFactory) -> dict[str, int | str]:
        try:
            stats = await sync_func(active.publish)
        except asyncio.CancelledError:
            message = "Sync interrupted; start it again to resume."
            await active.publish(SyncProgress(kind="error", message=message))
            await asyncio.to_thread(finish_sync, active.sync_id, "interrupted", message)
            raise
        except Exception as exc:
            if isinstance(exc, RuntimeError):
                message = str(exc)
            else:
                log.exception("Sync failed for workspace %s", active.workspace_id)
                message = "Sync failed unexpectedly; start it again to resume."
            await active.publish(SyncProgress(kind="error", message=message))
            await asyncio.to_thread(finish_sync, active.sync_id, "error", message)
            raise
        else:
            await asyncio.to_thread(finish_sync, active.sync_id, "done", None)
            return stats
        finally:
            await active.close()
            async with self._lock:
                if self._active.get(active.workspace_id) is active:
                    del self._active[active.workspace_id]

    async def aclose(self) -> None:
        async with self._lock:
            active_syncs = list(self._active.values())
        for active in active_syncs:
            if active.task is not None:
                active.task.cancel()
        await asyncio.gather(
            *(active.task for active in active_syncs if active.task is not None),
            return_exceptions=True,
        )


def _sync_factory(
    *,
    workspace_id: uuid.UUID,
    connector_user_id: uuid.UUID | None,
    has_tp: bool,
    has_polar: bool,
    cookie: str | None,
    tp_cookie_error: str | None,
    cfg: Settings,
) -> SyncFactory:
    async def execute(on_progress: OnProgress) -> dict[str, int | str]:
        stats = await _run_workspace_sync(
            workspace_id=workspace_id,
            has_tp=has_tp,
            has_polar=has_polar,
            cookie=cookie,
            tp_cookie_error=tp_cookie_error,
            connector_user_id=connector_user_id,
            cfg=cfg,
            on_progress=on_progress,
        )
        if cookie is not None and connector_user_id is not None:
            await asyncio.to_thread(mark_tp_cookie_used_by_id, connector_user_id)
        return stats

    return execute


async def _start_sync(
    request: Request,
    *,
    workspace_id: uuid.UUID,
    connector_user_id: uuid.UUID | None,
    has_tp: bool,
    has_polar: bool,
    cookie: str | None,
    tp_cookie_error: str | None,
    cfg: Settings,
) -> tuple[_ActiveSync, bool]:
    registry = cast(SyncRegistry, request.app.state.sync_registry)
    return await registry.start(
        workspace_id,
        _sync_factory(
            workspace_id=workspace_id,
            connector_user_id=connector_user_id,
            has_tp=has_tp,
            has_polar=has_polar,
            cookie=cookie,
            tp_cookie_error=tp_cookie_error,
            cfg=cfg,
        ),
    )


@router.post("/api/athletes/{athlete_id}/sync")
async def athlete_sync(
    athlete_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, int | str]:
    """Download new FIT rides (skips files already in DB; does not overwrite athlete data)."""
    athlete = require_integration_access(session, athlete_id, current_user)
    cfg = _load_sync_settings()
    has_tp = athlete.tp_athlete_id is not None
    has_polar = athlete.polar_access_token_encrypted is not None
    _validate_workspace_sync(has_tp, has_polar)
    cookie: str | None = None
    connector_user_id: uuid.UUID | None = None
    tp_cookie_error: str | None = None
    if has_tp:
        cookie, connector_user_id, tp_cookie_error = _resolve_workspace_tp_cookie(
            session, athlete, current_user, cfg
        )
        if tp_cookie_error is not None and not has_polar:
            raise HTTPException(status_code=503, detail=tp_cookie_error)
    session.commit()
    active, created = await _start_sync(
        request,
        workspace_id=athlete.id,
        connector_user_id=connector_user_id,
        has_tp=has_tp,
        has_polar=has_polar,
        cookie=cookie,
        tp_cookie_error=tp_cookie_error,
        cfg=cfg,
    )
    if not created:
        raise HTTPException(status_code=409, detail="A sync is already running for this workspace.")
    assert active.task is not None
    try:
        return await asyncio.shield(active.task)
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
    athlete = require_integration_access(session, athlete_id, current_user)
    cfg = _load_sync_settings()
    has_tp = athlete.tp_athlete_id is not None
    has_polar = athlete.polar_access_token_encrypted is not None
    _validate_workspace_sync(has_tp, has_polar)
    cookie: str | None = None
    connector_user_id: uuid.UUID | None = None
    tp_cookie_error: str | None = None
    if has_tp:
        cookie, connector_user_id, tp_cookie_error = _resolve_workspace_tp_cookie(
            session, athlete, current_user, cfg
        )
        if tp_cookie_error is not None and not has_polar:
            raise HTTPException(status_code=503, detail=tp_cookie_error)
    session.commit()
    active, _ = await _start_sync(
        request,
        workspace_id=athlete.id,
        connector_user_id=connector_user_id,
        has_tp=has_tp,
        has_polar=has_polar,
        cookie=cookie,
        tp_cookie_error=tp_cookie_error,
        cfg=cfg,
    )
    queue = await active.subscribe()

    async def events() -> AsyncIterator[str]:
        try:
            while True:
                event = await queue.get()
                if event is None:
                    break
                yield _sse_data(event)
        finally:
            await active.unsubscribe(queue)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/api/athletes/{athlete_id}/sync/status")
async def athlete_sync_status(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SyncStatusOut:
    require_athlete_access(session, athlete_id, current_user)
    status = await asyncio.to_thread(latest_sync, athlete_id)
    if status is None:
        return SyncStatusOut(status="idle", message="No sync recorded")
    return SyncStatusOut(
        sync_id=status.sync_id,
        status=status.status,
        message=status.message,
        current=status.current,
        total=status.total,
    )
