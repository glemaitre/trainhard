"""Workout templates, athlete session types, and planned workouts."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard.domain.identity.service import require_athlete_access
from trainhard.domain.workouts.templates import (
    TEMPLATES as WORKOUT_TEMPLATES,
)
from trainhard.domain.workouts.templates import (
    estimate_tss,
    get_template,
)
from trainhard.infrastructure.database.models import PlannedWorkout, SessionType, User, Workout
from trainhard.interfaces.http.deps import get_current_active_user, get_session
from trainhard.interfaces.http.schemas import (
    PlannedWorkoutCreateIn,
    PlannedWorkoutLinkIn,
    PlannedWorkoutOut,
    SessionTypeCreateIn,
    SessionTypeOut,
    SessionTypePatchIn,
    TemplateSegmentOut,
    WorkoutTemplateOut,
    _athlete_ftp_from_settings,
)

router = APIRouter()


@router.get(
    "/api/workout-templates",
    response_model=list[WorkoutTemplateOut],
)
def list_workout_templates(
    _current_user: Annotated[User, Depends(get_current_active_user)],
) -> list[WorkoutTemplateOut]:
    out: list[WorkoutTemplateOut] = []
    for t in WORKOUT_TEMPLATES:
        est = estimate_tss(t.segments)
        out.append(
            WorkoutTemplateOut(
                template_id=t.template_id,
                name=t.name,
                tradition=t.tradition,
                category=t.category,
                description=t.description,
                segments=[
                    TemplateSegmentOut(
                        duration_s=s.duration_s,
                        pct_ftp=s.pct_ftp,
                        label=s.label,
                    )
                    for s in t.segments
                ],
                duration_h=est.duration_h,
                intensity_factor=est.if_,
                tss=est.tss,
            )
        )
    return out


def _session_type_to_out(row: SessionType) -> SessionTypeOut:
    return SessionTypeOut(
        id=row.id,
        athlete_id=row.athlete_id,
        name=row.name,
        source_template_id=row.source_template_id,
        estimated_duration_h=row.estimated_duration_h,
        estimated_distance_m=row.estimated_distance_m,
        estimated_tss=row.estimated_tss,
        estimated_if=row.estimated_if,
        notes=row.notes,
        archived_at=row.archived_at,
        created_at=row.created_at,
    )


def _planned_to_out(row: PlannedWorkout) -> PlannedWorkoutOut:
    tpl = get_template(row.template_id) if row.template_id else None
    session_type = row.session_type
    return PlannedWorkoutOut(
        id=row.id,
        athlete_id=row.athlete_id,
        planned_day=row.planned_day,
        template_id=row.template_id,
        session_type_id=row.session_type_id,
        completed_workout_id=row.completed_workout_id,
        estimated_tss=row.estimated_tss,
        estimated_duration_h=row.estimated_duration_h,
        estimated_distance_m=row.estimated_distance_m,
        estimated_if=row.estimated_if,
        ftp_used=row.ftp_used,
        notes=row.notes,
        created_at=row.created_at,
        template_name=tpl.name if tpl else None,
        template_tradition=tpl.tradition if tpl else None,
        template_category=tpl.category if tpl else None,
        session_type_name=session_type.name if session_type is not None else None,
    )


@router.get(
    "/api/athletes/{athlete_id}/session-types",
    response_model=list[SessionTypeOut],
)
def list_session_types(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    include_archived: bool = Query(default=False),
) -> list[SessionTypeOut]:
    require_athlete_access(session, athlete_id, current_user)
    stmt = (
        select(SessionType)
        .where(SessionType.athlete_id == athlete_id)
        .order_by(SessionType.name, SessionType.id)
    )
    if not include_archived:
        stmt = stmt.where(SessionType.archived_at.is_(None))
    return [_session_type_to_out(row) for row in session.scalars(stmt).all()]


@router.post(
    "/api/athletes/{athlete_id}/session-types",
    response_model=SessionTypeOut,
)
def create_session_type(
    athlete_id: uuid.UUID,
    body: SessionTypeCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SessionTypeOut:
    require_athlete_access(session, athlete_id, current_user)
    name = body.name
    duration_h = body.estimated_duration_h
    tss = body.estimated_tss
    intensity = body.estimated_if
    source_id = body.source_template_id
    if source_id:
        tpl = get_template(source_id)
        if tpl is None:
            raise HTTPException(status_code=400, detail=f"Unknown template_id {source_id!r}")
        est = estimate_tss(tpl.segments)
        name = name or tpl.name
        duration_h = duration_h if duration_h is not None else est.duration_h
        tss = tss if tss is not None else est.tss
        intensity = intensity if intensity is not None else est.if_
    if not name or duration_h is None or tss is None:
        raise HTTPException(
            status_code=400,
            detail="Provide name, estimated_duration_h and estimated_tss, or a source_template_id",
        )
    row = SessionType(
        athlete_id=athlete_id,
        name=name,
        source_template_id=source_id,
        estimated_duration_h=duration_h,
        estimated_distance_m=body.estimated_distance_m,
        estimated_tss=tss,
        estimated_if=intensity,
        notes=body.notes,
    )
    session.add(row)
    session.flush()
    return _session_type_to_out(row)


@router.patch(
    "/api/athletes/{athlete_id}/session-types/{session_type_id}",
    response_model=SessionTypeOut,
)
def patch_session_type(
    athlete_id: uuid.UUID,
    session_type_id: int,
    body: SessionTypePatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SessionTypeOut:
    require_athlete_access(session, athlete_id, current_user)
    row = session.get(SessionType, session_type_id)
    if row is None or row.athlete_id != athlete_id:
        raise HTTPException(status_code=404, detail="Session type not found")
    if body.name is not None:
        row.name = body.name
    if body.estimated_duration_h is not None:
        row.estimated_duration_h = body.estimated_duration_h
    if body.estimated_distance_m is not None:
        row.estimated_distance_m = body.estimated_distance_m
    if body.estimated_tss is not None:
        row.estimated_tss = body.estimated_tss
    if body.estimated_if is not None:
        row.estimated_if = body.estimated_if
    if body.notes is not None:
        row.notes = body.notes
    if body.archived is True:
        row.archived_at = datetime.now(UTC)
    elif body.archived is False:
        row.archived_at = None
    session.flush()
    return _session_type_to_out(row)


@router.delete(
    "/api/athletes/{athlete_id}/session-types/{session_type_id}",
    response_model=SessionTypeOut,
)
def delete_session_type(
    athlete_id: uuid.UUID,
    session_type_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SessionTypeOut:
    require_athlete_access(session, athlete_id, current_user)
    row = session.get(SessionType, session_type_id)
    if row is None or row.athlete_id != athlete_id:
        raise HTTPException(status_code=404, detail="Session type not found")
    referenced = session.scalar(
        select(PlannedWorkout.id).where(PlannedWorkout.session_type_id == session_type_id).limit(1)
    )
    if referenced is not None:
        row.archived_at = datetime.now(UTC)
        session.flush()
        return _session_type_to_out(row)
    session.delete(row)
    session.flush()
    return _session_type_to_out(row)


@router.get(
    "/api/athletes/{athlete_id}/planned-workouts",
    response_model=list[PlannedWorkoutOut],
)
def list_planned_workouts(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
) -> list[PlannedWorkoutOut]:
    require_athlete_access(session, athlete_id, current_user)
    stmt = (
        select(PlannedWorkout)
        .where(PlannedWorkout.athlete_id == athlete_id)
        .order_by(PlannedWorkout.planned_day, PlannedWorkout.id)
    )
    if start is not None:
        stmt = stmt.where(PlannedWorkout.planned_day >= start)
    if end is not None:
        stmt = stmt.where(PlannedWorkout.planned_day <= end)
    rows = session.scalars(stmt).all()
    return [_planned_to_out(r) for r in rows]


@router.get(
    "/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
    response_model=PlannedWorkoutOut,
)
def get_planned_workout(
    athlete_id: uuid.UUID,
    planned_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PlannedWorkoutOut:
    require_athlete_access(session, athlete_id, current_user)
    row = session.get(PlannedWorkout, planned_id)
    if row is None or row.athlete_id != athlete_id:
        raise HTTPException(status_code=404, detail="Planned workout not found")
    return _planned_to_out(row)


@router.post(
    "/api/athletes/{athlete_id}/planned-workouts",
    response_model=PlannedWorkoutOut,
)
def create_planned_workout(
    athlete_id: uuid.UUID,
    body: PlannedWorkoutCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PlannedWorkoutOut:
    ath = require_athlete_access(session, athlete_id, current_user)
    session_type: SessionType | None = None
    template_id = body.template_id
    duration_h: float
    tss: float
    intensity: float
    distance_m: float | None = None
    if body.session_type_id is not None:
        session_type = session.get(SessionType, body.session_type_id)
        if session_type is None or session_type.athlete_id != athlete_id:
            raise HTTPException(status_code=400, detail="Unknown session_type_id")
        if session_type.archived_at is not None:
            raise HTTPException(status_code=400, detail="Session type is archived")
        template_id = session_type.source_template_id
        duration_h = session_type.estimated_duration_h
        tss = session_type.estimated_tss
        intensity = session_type.estimated_if or 0.0
        distance_m = session_type.estimated_distance_m
    elif body.template_id:
        tpl = get_template(body.template_id)
        if tpl is None:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown template_id {body.template_id!r}",
            )
        est = estimate_tss(tpl.segments)
        duration_h = est.duration_h
        tss = est.tss
        intensity = est.if_
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide session_type_id or template_id",
        )
    row = PlannedWorkout(
        athlete_id=athlete_id,
        planned_day=body.planned_day,
        template_id=template_id,
        session_type_id=session_type.id if session_type is not None else None,
        params=None,
        estimated_tss=tss,
        estimated_duration_h=duration_h,
        estimated_distance_m=distance_m,
        estimated_if=intensity,
        ftp_used=_athlete_ftp_from_settings(ath),
        notes=body.notes,
    )
    session.add(row)
    session.flush()
    return _planned_to_out(row)


@router.post(
    "/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
    response_model=PlannedWorkoutOut,
)
def link_planned_workout(
    athlete_id: uuid.UUID,
    planned_id: int,
    body: PlannedWorkoutLinkIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PlannedWorkoutOut:
    require_athlete_access(session, athlete_id, current_user)
    row = session.get(PlannedWorkout, planned_id)
    if row is None or row.athlete_id != athlete_id:
        raise HTTPException(status_code=404, detail="Planned workout not found")
    workout = session.get(Workout, body.workout_id)
    if workout is None or workout.athlete_id != athlete_id:
        raise HTTPException(status_code=400, detail="Workout not found")
    taken = session.scalar(
        select(PlannedWorkout.id).where(
            PlannedWorkout.completed_workout_id == body.workout_id,
            PlannedWorkout.id != planned_id,
        )
    )
    if taken is not None:
        raise HTTPException(status_code=409, detail="Workout is already linked to a plan")
    row.completed_workout_id = body.workout_id
    session.flush()
    return _planned_to_out(row)


@router.delete(
    "/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
    status_code=204,
)
def delete_planned_workout(
    athlete_id: uuid.UUID,
    planned_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    require_athlete_access(session, athlete_id, current_user)
    row = session.get(PlannedWorkout, planned_id)
    if row is None or row.athlete_id != athlete_id:
        raise HTTPException(status_code=404, detail="Planned workout not found")
    session.delete(row)
