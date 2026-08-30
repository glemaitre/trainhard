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
from trainhard_hub.domain.ingest.sync import SyncProgress, sync_athlete_window
from trainhard_hub.infrastructure.database.models import User
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    MatchAmbiguityOut,
    MatchCandidateOut,
    SyncProgressEvent,
)

router = APIRouter()


def _resolve_tp_cookie_for_user(session: Session, user: User) -> tuple[str, Settings]:
    try:
        cfg = Settings.load()
        cfg.require_secret_key()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    db_user = session.get(User, user.id)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        cookie = resolve_tp_cookie(db_user, cfg.secret_key)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return cookie, cfg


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


@router.post("/api/athletes/{athlete_id}/sync")
async def athlete_sync(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, int]:
    """Download new FIT rides (skips files already in DB; does not overwrite athlete data)."""
    require_athlete_access(session, athlete_id, current_user)
    cookie, cfg = _resolve_tp_cookie_for_user(session, current_user)
    start_d = date(2010, 1, 1)
    end_d = date.today()
    try:
        result = await sync_athlete_window(
            cookie=cookie,
            athlete_id=None,
            athlete_name=None,
            start=start_d,
            end=end_d,
            settings=cfg,
            workspace_id=athlete_id,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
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
    require_athlete_access(session, athlete_id, current_user)
    cookie, cfg = _resolve_tp_cookie_for_user(session, current_user)
    start_d = date(2010, 1, 1)
    end_d = date.today()
    queue: asyncio.Queue[SyncProgress | None] = asyncio.Queue()

    async def on_progress(event: SyncProgress) -> None:
        await queue.put(event)

    async def run() -> None:
        try:
            await sync_athlete_window(
                cookie=cookie,
                athlete_id=None,
                athlete_name=None,
                start=start_d,
                end=end_d,
                settings=cfg,
                workspace_id=athlete_id,
                on_progress=on_progress,
            )
            db_user = session.get(User, current_user.id)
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
