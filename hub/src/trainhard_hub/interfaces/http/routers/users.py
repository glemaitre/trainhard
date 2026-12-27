"""User profile routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.identity.service import (
    UserSummary,
    create_workspace,
    fetch_tp_roster,
    find_athlete_for_user,
    integration_permission_state,
    mark_tp_cookie_used,
    require_integration_access,
    resolve_tp_cookie,
    user_display_name,
    user_summary,
)
from trainhard_hub.domain.ingest.sync import upsert_athlete
from trainhard_hub.infrastructure.crypto import encrypt
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    CoachAthlete,
    User,
    Workout,
)
from trainhard_hub.infrastructure.trainingpeaks.client import TPAuthError, TPClient
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import AthleteDetailOut, TpConnectedByOut

router = APIRouter(prefix="/api/users", tags=["users"])


class RolesPatchIn(BaseModel):
    is_coach: bool | None = None
    is_athlete: bool | None = None


class TpCredentialsOut(BaseModel):
    connected: bool
    set_at: datetime | None
    last_used_at: datetime | None
    tp_user_id: int | None
    tp_user_email: str | None


class TpCredentialsIn(BaseModel):
    cookie: str = Field(min_length=10)


class TpAthleteOut(BaseModel):
    tp_athlete_id: int
    first_name: str | None
    last_name: str | None
    email: str | None
    workspace_id: uuid.UUID | None
    coached_by_me: bool


def _tp_credentials_out(user: User) -> TpCredentialsOut:
    return TpCredentialsOut(
        connected=user.tp_cookie_encrypted is not None,
        set_at=user.tp_cookie_set_at,
        last_used_at=user.tp_cookie_last_used_at,
        tp_user_id=user.tp_user_id,
        tp_user_email=user.tp_user_email,
    )


def _require_coach(user: User) -> None:
    if not user.is_coach:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coach role required",
        )


def _load_tp_cookie(session: Session, user: User) -> str:
    try:
        cfg = Settings.load()
        cfg.require_secret_key()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    db_user = session.get(User, user.id)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        return resolve_tp_cookie(db_user, cfg.secret_key)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _athlete_detail_out(session: Session, row: Athlete, *, caller: User) -> AthleteDetailOut:
    workout_count = (
        session.scalar(select(func.count(Workout.workout_id)).where(Workout.athlete_id == row.id))
        or 0
    )
    last_workout_synced_at = session.scalar(
        select(func.max(Workout.synced_at)).where(Workout.athlete_id == row.id)
    )
    connector = (
        session.get(User, row.tp_connected_by_user_id)
        if row.tp_connected_by_user_id is not None
        else None
    )
    can_manage_integrations, integrations_requested_at = integration_permission_state(
        session, row, caller
    )
    return AthleteDetailOut(
        athlete_id=row.id,
        tp_athlete_id=row.tp_athlete_id,
        tp_connected_by=(
            TpConnectedByOut(
                display_name=user_display_name(connector) or connector.email,
                is_caller=connector.id == caller.id,
            )
            if connector is not None
            else None
        ),
        polar_configured=Settings.load().polar_configured,
        polar_user_id=row.polar_user_id,
        polar_connected_at=row.polar_connected_at,
        polar_last_synced_at=row.polar_last_synced_at,
        first_name=row.first_name,
        last_name=row.last_name,
        email=row.email,
        workout_count=int(workout_count),
        settings=row.settings,
        settings_synced_at=row.settings_synced_at,
        last_workout_synced_at=last_workout_synced_at,
        ftp_watts=row.ftp_watts,
        map_watts=row.map_watts,
        ftp_source=row.ftp_source,
        map_source=row.map_source,
        hr_max_bpm=row.hr_max_bpm,
        hr_source=row.hr_source,
        weight_kg=row.weight_kg,
        weight_source=row.weight_source,
        thresholds_updated_at=row.thresholds_updated_at,
        can_manage_integrations=can_manage_integrations,
        integrations_requested_at=integrations_requested_at,
    )


def _tp_athlete_out(
    session: Session,
    *,
    user_id: uuid.UUID,
    tp_payload: dict[str, Any],
) -> TpAthleteOut:
    tp_id = int(tp_payload["athleteId"])
    row = session.scalar(select(Athlete).where(Athlete.tp_athlete_id == tp_id))
    coached_by_me = False
    workspace_id: uuid.UUID | None = None
    if row is not None:
        workspace_id = row.id
        coached_by_me = session.get(CoachAthlete, (user_id, row.id)) is not None
    return TpAthleteOut(
        tp_athlete_id=tp_id,
        first_name=tp_payload.get("firstName"),
        last_name=tp_payload.get("lastName"),
        email=tp_payload.get("email"),
        workspace_id=workspace_id,
        coached_by_me=coached_by_me,
    )


async def _fetch_tp_athletes(cookie: str) -> list[dict[str, Any]]:
    try:
        async with TPClient(cookie) as client:
            return await fetch_tp_roster(client)
    except TPAuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"TrainingPeaks request failed: {exc}",
        ) from exc


@router.get("/me", response_model=UserSummary)
def read_users_me(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> UserSummary:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user_summary(session, user)


@router.patch("/me/roles", response_model=UserSummary)
def patch_user_roles(
    body: RolesPatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> UserSummary:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    new_coach = user.is_coach if body.is_coach is None else body.is_coach
    new_athlete = user.is_athlete if body.is_athlete is None else body.is_athlete
    if not new_coach and not new_athlete:
        raise HTTPException(status_code=400, detail="At least one role required")

    if user.is_coach and not new_coach:
        count = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(CoachAthlete.coach_user_id == user.id)
        )
        if count and count > 0:
            raise HTTPException(
                status_code=409,
                detail="Remove coach links before disabling coach role",
            )

    user.is_coach = new_coach
    user.is_athlete = new_athlete

    if new_athlete and find_athlete_for_user(session, user) is None:
        create_workspace(session, owner_user_id=user.id)

    session.flush()
    return user_summary(session, user)


@router.get("/me/tp-credentials", response_model=TpCredentialsOut)
def get_tp_credentials(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TpCredentialsOut:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return _tp_credentials_out(user)


@router.put("/me/tp-credentials", response_model=TpCredentialsOut)
async def put_tp_credentials(
    body: TpCredentialsIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> TpCredentialsOut:
    try:
        cfg = Settings.load()
        cfg.require_secret_key()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    cookie = body.cookie.strip()
    try:
        async with TPClient(cookie) as client:
            tp_user = await client.get_user()
    except TPAuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"TrainingPeaks validation failed: {exc}",
        ) from exc

    tp_user_id = tp_user.get("userId") or tp_user.get("id")
    tp_user_email = tp_user.get("email") or tp_user.get("username")

    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user.tp_cookie_encrypted = encrypt(cookie, cfg.secret_key)
    user.tp_cookie_set_at = datetime.now(UTC)
    user.tp_cookie_last_used_at = None
    user.tp_user_id = int(tp_user_id) if tp_user_id is not None else None
    user.tp_user_email = str(tp_user_email) if tp_user_email else None
    session.flush()
    return _tp_credentials_out(user)


@router.delete("/me/tp-credentials", status_code=status.HTTP_204_NO_CONTENT)
def delete_tp_credentials(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user.tp_cookie_encrypted = None
    user.tp_cookie_set_at = None
    user.tp_cookie_last_used_at = None
    user.tp_user_id = None
    user.tp_user_email = None


@router.get("/me/tp-athletes", response_model=list[TpAthleteOut])
async def list_tp_athletes(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[TpAthleteOut]:
    cookie = _load_tp_cookie(session, current_user)
    coached = await _fetch_tp_athletes(cookie)
    db_user = session.get(User, current_user.id)
    if db_user is not None:
        mark_tp_cookie_used(session, db_user)
    return [
        _tp_athlete_out(
            session,
            user_id=current_user.id,
            tp_payload=athlete,
        )
        for athlete in coached
    ]


@router.post(
    "/me/tp-athletes/{tp_id}/import",
    response_model=AthleteDetailOut,
)
async def import_tp_athlete(
    tp_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> AthleteDetailOut:
    _require_coach(current_user)
    cookie = _load_tp_cookie(session, current_user)
    coached = await _fetch_tp_athletes(cookie)
    tp_payload = next(
        (a for a in coached if int(a.get("athleteId", -1)) == tp_id),
        None,
    )
    if tp_payload is None:
        raise HTTPException(
            status_code=404,
            detail="That athlete is not in your TrainingPeaks roster.",
        )

    db_user = session.get(User, current_user.id)
    if db_user is not None:
        mark_tp_cookie_used(session, db_user)
    workspace_uuid = upsert_athlete(session, tp_payload)
    athlete = session.get(Athlete, workspace_uuid, with_for_update=True, populate_existing=True)
    if athlete is None:
        raise HTTPException(status_code=500, detail="Failed to import athlete")
    link = session.get(CoachAthlete, (current_user.id, workspace_uuid))
    if link is None:
        other_coach = session.scalar(
            select(CoachAthlete.coach_user_id)
            .where(CoachAthlete.athlete_id == workspace_uuid)
            .limit(1)
        )
        if athlete.owner_user_id is not None or other_coach is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Workspace is already managed by an owner or another coach",
            )
        session.add(
            CoachAthlete(
                coach_user_id=current_user.id,
                athlete_id=workspace_uuid,
                can_manage_integrations=True,
            )
        )
        session.flush()
    if athlete.tp_connected_by_user_id is None:
        require_integration_access(session, workspace_uuid, current_user)
        athlete.tp_connected_by_user_id = current_user.id
        session.flush()
    return _athlete_detail_out(session, athlete, caller=current_user)
