"""Athlete list/detail/edit and workout summaries."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trainhard.domain.identity.service import (
    accessible_athlete_ids,
    require_athlete_access,
)
from trainhard.infrastructure.database.models import Athlete, User, Workout, WorkoutFile
from trainhard.interfaces.http.deps import get_current_active_user, get_session
from trainhard.interfaces.http.schemas import (
    AthleteDetailOut,
    AthleteEditIn,
    AthleteOut,
    WorkoutSummaryOut,
)

router = APIRouter()


@router.get("/api/athletes", response_model=list[AthleteOut])
def list_athletes(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[AthleteOut]:
    allowed = accessible_athlete_ids(session, current_user)
    if not allowed:
        return []
    rows = session.execute(
        select(
            Athlete.id,
            Athlete.tp_athlete_id,
            Athlete.first_name,
            Athlete.last_name,
            Athlete.email,
            func.count(Workout.workout_id),
        )
        .outerjoin(Workout, Workout.athlete_id == Athlete.id)
        .where(Athlete.id.in_(allowed))
        .group_by(Athlete.id)
        .order_by(Athlete.last_name, Athlete.first_name)
    ).all()
    return [
        AthleteOut(
            athlete_id=aid,
            tp_athlete_id=tp_id,
            first_name=first,
            last_name=last,
            email=email,
            workout_count=int(count or 0),
        )
        for aid, tp_id, first, last, email, count in rows
    ]


@router.get("/api/athletes/{athlete_id}", response_model=AthleteDetailOut)
def athlete_detail(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> AthleteDetailOut:
    row = require_athlete_access(session, athlete_id, current_user)
    workout_count = (
        session.scalar(
            select(func.count(Workout.workout_id)).where(Workout.athlete_id == athlete_id)
        )
        or 0
    )
    last_workout_synced_at = session.scalar(
        select(func.max(Workout.synced_at)).where(Workout.athlete_id == athlete_id)
    )
    return AthleteDetailOut(
        athlete_id=row.id,
        tp_athlete_id=row.tp_athlete_id,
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
        thresholds_updated_at=row.thresholds_updated_at,
    )


def _athlete_detail_out(session: Session, row: Athlete) -> AthleteDetailOut:
    workout_count = (
        session.scalar(select(func.count(Workout.workout_id)).where(Workout.athlete_id == row.id))
        or 0
    )
    last_workout_synced_at = session.scalar(
        select(func.max(Workout.synced_at)).where(Workout.athlete_id == row.id)
    )
    return AthleteDetailOut(
        athlete_id=row.id,
        tp_athlete_id=row.tp_athlete_id,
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
        thresholds_updated_at=row.thresholds_updated_at,
    )


@router.patch("/api/athletes/{athlete_id}", response_model=AthleteDetailOut)
def edit_athlete(
    athlete_id: uuid.UUID,
    body: AthleteEditIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> AthleteDetailOut:
    row = require_athlete_access(session, athlete_id, current_user)
    fields = body.model_fields_set

    if "first_name" in fields:
        row.first_name = body.first_name
    if "last_name" in fields:
        row.last_name = body.last_name
    if "email" in fields:
        row.email = body.email

    if "tp_athlete_id" in fields and body.tp_athlete_id != "unchanged":
        new_tp_id = body.tp_athlete_id
        if new_tp_id is not None:
            taken = session.scalar(
                select(Athlete.id).where(
                    Athlete.tp_athlete_id == new_tp_id,
                    Athlete.id != athlete_id,
                )
            )
            if taken is not None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "That TrainingPeaks athlete id is already linked to another workspace."
                    ),
                )
        row.tp_athlete_id = new_tp_id

    if body.settings_patch is not None:
        row.settings = {**(row.settings or {}), **body.settings_patch}

    threshold_fields = (
        "ftp_watts",
        "map_watts",
        "ftp_source",
        "map_source",
        "hr_max_bpm",
        "hr_source",
    )
    if fields & set(threshold_fields):
        if "ftp_watts" in fields:
            row.ftp_watts = body.ftp_watts
        if "map_watts" in fields:
            row.map_watts = body.map_watts
        if "ftp_source" in fields:
            row.ftp_source = body.ftp_source
        if "map_source" in fields:
            row.map_source = body.map_source
        if "hr_max_bpm" in fields:
            row.hr_max_bpm = body.hr_max_bpm
        if "hr_source" in fields:
            row.hr_source = body.hr_source
        row.thresholds_updated_at = datetime.now(UTC)

    session.add(row)
    try:
        session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail=("That TrainingPeaks athlete id is already linked to another workspace."),
        ) from exc

    session.refresh(row)
    return _athlete_detail_out(session, row)


@router.get("/api/athletes/{athlete_id}/activity-years", response_model=list[int])
def athlete_activity_years(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[int]:
    require_athlete_access(session, athlete_id, current_user)
    year_expr = func.extract("year", Workout.workout_day)
    rows = session.execute(
        select(year_expr)
        .where(Workout.athlete_id == athlete_id)
        .where(Workout.workout_day.is_not(None))
        .distinct()
        .order_by(year_expr.desc())
    ).all()
    return [int(y) for (y,) in rows]


@router.get(
    "/api/athletes/{athlete_id}/workouts",
    response_model=list[WorkoutSummaryOut],
)
def athlete_workouts(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
) -> list[WorkoutSummaryOut]:
    require_athlete_access(session, athlete_id, current_user)
    stmt = select(Workout).where(Workout.athlete_id == athlete_id)
    if start is not None:
        stmt = stmt.where(Workout.workout_day >= start)
    if end is not None:
        stmt = stmt.where(Workout.workout_day <= end)
    stmt = stmt.order_by(Workout.workout_day)
    rows = session.scalars(stmt).all()
    file_workout_ids: set[int] = set(
        session.scalars(
            select(WorkoutFile.workout_id).where(
                WorkoutFile.workout_id.in_([w.workout_id for w in rows] or [-1])
            )
        ).all()
    )
    return [
        WorkoutSummaryOut(
            workout_id=w.workout_id,
            workout_day=w.workout_day,
            title=w.title,
            sport=w.sport,
            completed=w.completed,
            total_time_planned_h=w.total_time_planned_h,
            total_time_actual_h=w.total_time_actual_h,
            distance_planned_m=w.distance_planned_m,
            distance_actual_m=w.distance_actual_m,
            tss_planned=w.tss_planned,
            tss_actual=w.tss_actual,
            elevation_gain_m=w.elevation_gain_m,
            has_file=w.workout_id in file_workout_ids,
        )
        for w in rows
    ]
