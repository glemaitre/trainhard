"""Workout templates and planned workouts."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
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
from trainhard.infrastructure.database.models import PlannedWorkout, User
from trainhard.interfaces.http.deps import get_current_active_user, get_session
from trainhard.interfaces.http.schemas import (
    PlannedWorkoutCreateIn,
    PlannedWorkoutOut,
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


def _planned_to_out(row: PlannedWorkout) -> PlannedWorkoutOut:
    tpl = get_template(row.template_id)
    return PlannedWorkoutOut(
        id=row.id,
        athlete_id=row.athlete_id,
        planned_day=row.planned_day,
        template_id=row.template_id,
        estimated_tss=row.estimated_tss,
        estimated_duration_h=row.estimated_duration_h,
        estimated_if=row.estimated_if,
        ftp_used=row.ftp_used,
        notes=row.notes,
        created_at=row.created_at,
        template_name=tpl.name if tpl else None,
        template_tradition=tpl.tradition if tpl else None,
        template_category=tpl.category if tpl else None,
    )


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
    tpl = get_template(body.template_id)
    if tpl is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown template_id {body.template_id!r}",
        )
    ath = require_athlete_access(session, athlete_id, current_user)
    est = estimate_tss(tpl.segments)
    row = PlannedWorkout(
        athlete_id=athlete_id,
        planned_day=body.planned_day,
        template_id=body.template_id,
        params=None,
        estimated_tss=est.tss,
        estimated_duration_h=est.duration_h,
        estimated_if=est.if_,
        ftp_used=_athlete_ftp_from_settings(ath),
        notes=body.notes,
    )
    session.add(row)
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
