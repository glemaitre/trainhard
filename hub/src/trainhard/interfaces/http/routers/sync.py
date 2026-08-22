"""TrainingPeaks refresh and sync triggers."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from trainhard.common.config import Settings
from trainhard.domain.identity.service import (
    mark_tp_cookie_used,
    require_athlete_access,
    resolve_tp_cookie,
)
from trainhard.domain.ingest.sync import (
    refresh_athlete_profile,
    refresh_athlete_zones,
    sync_athlete_window,
)
from trainhard.infrastructure.database.models import User
from trainhard.interfaces.http.deps import get_current_active_user, get_session

router = APIRouter()

def _resolve_tp_cookie_for_user(session: Session, user: User) -> tuple[str, Settings]:
    try:
        cfg = Settings.load(require_secret_key=True)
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


@router.post("/api/athletes/{athlete_id}/refresh-profile")
async def athlete_refresh_profile(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, int]:
    """Re-fetch demographics from TrainingPeaks (no workout download)."""
    require_athlete_access(session, athlete_id, current_user)
    cookie, _cfg = _resolve_tp_cookie_for_user(session, current_user)
    try:
        result = await refresh_athlete_profile(
            cookie, workspace_id=athlete_id
        )
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    db_user = session.get(User, current_user.id)
    if db_user is not None:
        mark_tp_cookie_used(session, db_user)
    return result


@router.post("/api/athletes/{athlete_id}/refresh-zones")
async def athlete_refresh_zones(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, int]:
    """Re-fetch power/HR zones from TrainingPeaks (no workout download)."""
    require_athlete_access(session, athlete_id, current_user)
    cookie, _cfg = _resolve_tp_cookie_for_user(session, current_user)
    try:
        result = await refresh_athlete_zones(
            cookie, workspace_id=athlete_id
        )
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    db_user = session.get(User, current_user.id)
    if db_user is not None:
        mark_tp_cookie_used(session, db_user)
    return result


@router.post("/api/athletes/{athlete_id}/sync")
async def athlete_sync(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, int]:
    """Download workouts + FIT files (all-time window; skips files already in DB)."""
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

