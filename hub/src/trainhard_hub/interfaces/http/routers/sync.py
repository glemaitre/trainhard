"""TrainingPeaks ride sync trigger."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.identity.service import (
    mark_tp_cookie_used,
    require_athlete_access,
    resolve_tp_cookie,
)
from trainhard_hub.domain.ingest.polar_sync import sync_polar_athlete
from trainhard_hub.domain.ingest.sync import OnProgress, SyncProgress, sync_athlete_window
from trainhard_hub.infrastructure.database.models import User
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    MatchAmbiguityOut,
    MatchCandidateOut,
    SyncProgressEvent,
)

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


@router.post("/api/athletes/{athlete_id}/sync")
async def athlete_sync(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, int]:
    """Download new FIT rides (skips files already in DB; does not overwrite athlete data)."""
    athlete = require_athlete_access(session, athlete_id, current_user)
    cookie, cfg = _resolve_tp_cookie_optional(session, current_user)
    try:
        result = await _run_workspace_sync(
            workspace_id=athlete.id,
            has_tp=athlete.tp_athlete_id is not None,
            has_polar=athlete.polar_access_token_encrypted is not None,
            cookie=cookie,
            cfg=cfg,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if cookie is not None:
        db_user = session.get(User, current_user.id)
        if db_user is not None:
            mark_tp_cookie_used(session, db_user)
    return result


@router.post("/api/athletes/{athlete_id}/sync/stream")
async def athlete_sync_stream(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> StreamingResponse:
    """Same ingest as `/sync`, streamed as `text/event-stream` progress events."""
    athlete = require_athlete_access(session, athlete_id, current_user)
    cookie, cfg = _resolve_tp_cookie_optional(session, current_user)
    has_tp = athlete.tp_athlete_id is not None
    has_polar = athlete.polar_access_token_encrypted is not None
    user_id = current_user.id
    queue: asyncio.Queue[SyncProgress | None] = asyncio.Queue()

    async def on_progress(event: SyncProgress) -> None:
        await queue.put(event)

    async def run() -> None:
        try:
            await _run_workspace_sync(
                workspace_id=athlete_id,
                has_tp=has_tp,
                has_polar=has_polar,
                cookie=cookie,
                cfg=cfg,
                on_progress=on_progress,
            )
            if cookie is not None:
                db_user = session.get(User, user_id)
                if db_user is not None:
                    mark_tp_cookie_used(session, db_user)
        except RuntimeError as exc:
            await queue.put(SyncProgress(kind="error", message=str(exc)))
        finally:
            await queue.put(None)

    async def events() -> AsyncIterator[str]:
        task = asyncio.create_task(run())
        try:
            while True:
                event = await queue.get()
                if event is None:
                    break
                yield _sse_data(event)
        finally:
            await task

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
