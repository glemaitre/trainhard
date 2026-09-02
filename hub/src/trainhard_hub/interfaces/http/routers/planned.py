"""Workout templates and planned workouts."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from trainhard_hub.domain.athletes.service import threshold_event_effective_on
from trainhard_hub.domain.exceptions import ConflictError, DomainError, NotFoundError
from trainhard_hub.domain.identity.service import require_athlete_access
from trainhard_hub.domain.planning.route import parse_planned_route
from trainhard_hub.domain.planning.saved_route import upsert_from_planned
from trainhard_hub.domain.planning.snapshot import (
    build_snapshot,
    patch_requires_rebuild,
    snapshot_dict,
    source_layout_for_patch,
)
from trainhard_hub.domain.workouts.align import persist_detected_intervals_from_file
from trainhard_hub.domain.workouts.templates import (
    BlockLayout,
    TemplateGroup,
    catalog_sort_key,
    estimate_block_layout,
    expand_block_layout,
    get_template,
    parse_block_layout,
)
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    PlannedWorkout,
    User,
    Workout,
    WorkoutSessionTemplate,
)
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    PlannedWorkoutCreateIn,
    PlannedWorkoutLinkIn,
    PlannedWorkoutListOut,
    PlannedWorkoutOut,
    PlannedWorkoutPatchIn,
    TemplateSegmentOut,
    WorkoutTemplateCreateIn,
    WorkoutTemplateOut,
    WorkoutTemplatePatchIn,
    _athlete_ftp_from_settings,
)

router = APIRouter()


@router.get(
    "/api/workout-templates",
    response_model=list[WorkoutTemplateOut],
)
def list_workout_templates(
    _current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    include_archived: bool = Query(default=False),
) -> list[WorkoutTemplateOut]:
    stmt = select(WorkoutSessionTemplate)
    if not include_archived:
        stmt = stmt.where(WorkoutSessionTemplate.archived_at.is_(None))
    listed = [_template_to_out(row) for row in session.scalars(stmt).all()]
    listed.sort(
        key=lambda row: catalog_sort_key(
            row.name,
            row.group,
            row.default_duration_s or 0,
            row.tss,
        )
    )
    return listed


def _legacy_category(row: WorkoutSessionTemplate) -> str:
    legacy = get_template(row.id)
    if legacy is not None:
        return legacy.category
    return {
        "endurance": "Endurance",
        "sprint": "Sprint",
        "power_interval": "Power interval",
        "cadence_force": "Cadence / force",
    }[row.group]


def _template_to_out(row: WorkoutSessionTemplate) -> WorkoutTemplateOut:
    block_layout = parse_block_layout(row.block_layout)
    steps = expand_block_layout(block_layout, total_duration_s=row.default_duration_s)
    estimate = estimate_block_layout(steps)
    return WorkoutTemplateOut(
        id=row.id,
        template_id=row.id,
        name=row.name,
        group=row.group,
        category=_legacy_category(row),
        description=row.description,
        environment=row.environment,
        default_duration_s=row.default_duration_s,
        default_distance_m=row.default_distance_m,
        block_layout=block_layout,
        archived_at=row.archived_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
        segments=[
            TemplateSegmentOut(
                duration_s=step.duration_s,
                pct_ftp=step.pct_ftp,
            )
            for step in steps
        ],
        duration_h=estimate.duration_s / 3600,
        intensity_factor=estimate.intensity_factor,
        tss=estimate.tss,
    )


def _require_coach(user: User) -> None:
    if not user.is_coach:
        raise HTTPException(status_code=403, detail="Coach role required")


def _get_catalog_template(session: Session, template_id: str) -> WorkoutSessionTemplate:
    row = session.get(WorkoutSessionTemplate, template_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Workout template not found")
    return row


@router.get("/api/workout-templates/{template_id}", response_model=WorkoutTemplateOut)
def get_workout_template(
    template_id: str,
    _current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkoutTemplateOut:
    return _template_to_out(_get_catalog_template(session, template_id))


@router.post("/api/workout-templates", response_model=WorkoutTemplateOut)
def create_workout_template(
    body: WorkoutTemplateCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkoutTemplateOut:
    _require_coach(current_user)
    if session.get(WorkoutSessionTemplate, body.id) is not None:
        raise HTTPException(status_code=409, detail="Workout template id already exists")
    row = WorkoutSessionTemplate(
        id=body.id,
        name=body.name,
        group=body.group,
        description=body.description,
        environment=body.environment,
        default_duration_s=body.default_duration_s,
        default_distance_m=body.default_distance_m,
        block_layout=body.block_layout.model_dump(mode="json", exclude_none=True),
    )
    session.add(row)
    session.flush()
    return _template_to_out(row)


@router.patch("/api/workout-templates/{template_id}", response_model=WorkoutTemplateOut)
def patch_workout_template(
    template_id: str,
    body: WorkoutTemplatePatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkoutTemplateOut:
    _require_coach(current_user)
    row = _get_catalog_template(session, template_id)
    for field in (
        "name",
        "group",
        "description",
        "environment",
        "default_duration_s",
        "default_distance_m",
    ):
        if field in body.model_fields_set:
            setattr(row, field, getattr(body, field))
    if body.block_layout is not None:
        row.block_layout = body.block_layout.model_dump(mode="json", exclude_none=True)
    if body.archived is True:
        row.archived_at = datetime.now(UTC)
    elif body.archived is False:
        row.archived_at = None
    row.updated_at = datetime.now(UTC)
    session.flush()
    return _template_to_out(row)


@router.delete("/api/workout-templates/{template_id}", response_model=WorkoutTemplateOut)
def archive_workout_template(
    template_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> WorkoutTemplateOut:
    _require_coach(current_user)
    row = _get_catalog_template(session, template_id)
    row.archived_at = datetime.now(UTC)
    row.updated_at = row.archived_at
    session.flush()
    return _template_to_out(row)


def _planned_out_values(row: PlannedWorkout, session: Session) -> dict[str, object]:
    catalog = session.get(WorkoutSessionTemplate, row.template_id) if row.template_id else None
    legacy = get_template(row.template_id) if row.template_id else None
    snapshot = snapshot_dict(row.params)
    metadata = snapshot.get("metadata") or {}
    return {
        "id": row.id,
        "athlete_id": row.athlete_id,
        "planned_day": row.planned_day,
        "template_id": row.template_id,
        "completed_workout_id": row.completed_workout_id,
        "estimated_tss": row.estimated_tss,
        "estimated_duration_h": row.estimated_duration_h,
        "estimated_distance_m": row.estimated_distance_m,
        "estimated_if": row.estimated_if,
        "ftp_used": row.ftp_used,
        "map_used": row.map_used,
        "notes": row.notes,
        "created_at": row.created_at,
        "template_name": (catalog.name if catalog is not None else legacy.name if legacy else None),
        "template_category": (
            _legacy_category(catalog)
            if catalog is not None
            else legacy.category
            if legacy is not None
            else None
        ),
        "template_group": metadata.get("group") or (catalog.group if catalog is not None else None),
        "snapshot_name": snapshot.get("name"),
        "snapshot_source_block_layout": snapshot.get("source_block_layout"),
        "snapshot_block_layout": snapshot.get("block_layout"),
        "snapshot_metadata": metadata or None,
    }


def _planned_to_list_out(row: PlannedWorkout, session: Session) -> PlannedWorkoutListOut:
    return PlannedWorkoutListOut(**_planned_out_values(row, session))


def _planned_to_out(row: PlannedWorkout, session: Session) -> PlannedWorkoutOut:
    planned_route = (
        parse_planned_route(row.planned_route) if row.completed_workout_id is None else None
    )
    return PlannedWorkoutOut(
        **_planned_out_values(row, session),
        planned_route=planned_route,
    )


def _threshold_value(
    session: Session,
    athlete: Athlete,
    metric: Literal["ftp", "map"],
    on: date,
) -> float | None:
    event = threshold_event_effective_on(session, athlete.id, metric, on)
    if event is not None and event.value is not None:
        return float(event.value)
    if metric == "ftp":
        return _athlete_ftp_from_settings(athlete)
    return float(athlete.map_watts) if athlete.map_watts is not None else None


def _apply_snapshot(
    session: Session,
    athlete: Athlete,
    planned_day: date,
    template: WorkoutSessionTemplate | None,
    *,
    block_layout: BlockLayout | None = None,
    name: str | None = None,
    group: TemplateGroup | None = None,
    total_duration_s: int | None = None,
    distance_m: float | None = None,
) -> tuple[dict, float, float, float, float | None, float | None, float | None]:
    built = build_snapshot(
        template,
        block_layout=block_layout,
        name=name,
        group=group,
        total_duration_s=total_duration_s,
        distance_m=distance_m,
        ftp_watts=_threshold_value(session, athlete, "ftp", planned_day),
        map_watts=_threshold_value(session, athlete, "map", planned_day),
    )
    return (
        built.params,
        built.estimated_tss,
        built.estimated_duration_h,
        built.estimated_if,
        built.estimated_distance_m,
        built.ftp_used,
        built.map_used,
    )


@router.get(
    "/api/athletes/{athlete_id}/planned-workouts",
    response_model=list[PlannedWorkoutListOut],
)
def list_planned_workouts(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
) -> list[PlannedWorkoutListOut]:
    require_athlete_access(session, athlete_id, current_user)
    stmt = (
        select(PlannedWorkout)
        .where(PlannedWorkout.athlete_id == athlete_id)
        .options(defer(PlannedWorkout.planned_route))
        .order_by(PlannedWorkout.planned_day, PlannedWorkout.id)
    )
    if start is not None:
        stmt = stmt.where(PlannedWorkout.planned_day >= start)
    if end is not None:
        stmt = stmt.where(PlannedWorkout.planned_day <= end)
    rows = session.scalars(stmt).all()
    return [_planned_to_list_out(r, session) for r in rows]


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
    return _planned_to_out(row, session)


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
    template_id = body.template_id
    tpl: WorkoutSessionTemplate | None = None
    if body.template_id:
        tpl = session.get(WorkoutSessionTemplate, body.template_id)
        if tpl is None or tpl.archived_at is not None:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown template_id {body.template_id!r}",
            )
        (
            params,
            tss,
            duration_h,
            intensity,
            distance_m,
            ftp_used,
            map_used,
        ) = _apply_snapshot(
            session,
            ath,
            body.planned_day,
            tpl,
            block_layout=body.block_layout,
            name=body.name,
            total_duration_s=body.total_duration_s,
            distance_m=body.distance_m,
        )
    else:
        (
            params,
            tss,
            duration_h,
            intensity,
            distance_m,
            ftp_used,
            map_used,
        ) = _apply_snapshot(
            session,
            ath,
            body.planned_day,
            None,
            block_layout=body.block_layout,
            name=body.name,
            group=body.group or "endurance",
            total_duration_s=body.total_duration_s,
            distance_m=body.distance_m,
        )
    row = PlannedWorkout(
        athlete_id=athlete_id,
        planned_day=body.planned_day,
        template_id=template_id,
        params=params,
        planned_route=(
            body.planned_route.model_dump(mode="json", exclude_none=True)
            if body.planned_route is not None
            else None
        ),
        estimated_tss=tss,
        estimated_duration_h=duration_h,
        estimated_distance_m=distance_m,
        estimated_if=intensity,
        ftp_used=ftp_used,
        map_used=map_used,
        notes=body.notes if body.notes is not None else (tpl.description or None if tpl else None),
    )
    session.add(row)
    session.flush()
    upsert_from_planned(session, row)
    session.flush()
    return _planned_to_out(row, session)


@router.patch(
    "/api/athletes/{athlete_id}/planned-workouts/{planned_id}",
    response_model=PlannedWorkoutOut,
)
def patch_planned_workout(
    athlete_id: uuid.UUID,
    planned_id: int,
    body: PlannedWorkoutPatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PlannedWorkoutOut:
    athlete = require_athlete_access(session, athlete_id, current_user)
    row = session.get(PlannedWorkout, planned_id)
    if row is None or row.athlete_id != athlete_id:
        raise NotFoundError("Planned workout not found")
    if row.completed_workout_id is not None and "planned_day" in body.model_fields_set:
        raise ConflictError("Linked planned workouts cannot change day")
    if row.completed_workout_id is not None and "planned_route" in body.model_fields_set:
        raise ConflictError("Linked planned workouts cannot change route")

    if "notes" in body.model_fields_set:
        row.notes = body.notes
    if "planned_route" in body.model_fields_set:
        row.planned_route = (
            body.planned_route.model_dump(mode="json", exclude_none=True)
            if body.planned_route is not None
            else None
        )
    if not patch_requires_rebuild(body.model_fields_set):
        session.flush()
        upsert_from_planned(session, row)
        session.flush()
        return _planned_to_out(row, session)

    template_id = body.template_id if "template_id" in body.model_fields_set else row.template_id
    template: WorkoutSessionTemplate | None = None
    switching_catalog = (
        "template_id" in body.model_fields_set
        and template_id != row.template_id
        and template_id is not None
    )
    if template_id is not None:
        template = session.get(WorkoutSessionTemplate, template_id)
        if template is None or (template.archived_at is not None and switching_catalog):
            raise DomainError(f"Unknown template_id {template_id!r}")

    previous = snapshot_dict(row.params)
    block_layout = source_layout_for_patch(
        body_layout=body.block_layout,
        previous_source=previous.get("source_block_layout"),
        switching_catalog=switching_catalog,
    )
    previous_metadata = previous.get("metadata") or {}
    name = (
        body.name
        if "name" in body.model_fields_set
        else None
        if switching_catalog
        else previous.get("name")
    )
    total_duration_s = (
        body.total_duration_s
        if "total_duration_s" in body.model_fields_set
        else None
        if switching_catalog
        else previous_metadata.get("total_duration_s")
    )
    distance_m = (
        body.distance_m
        if "distance_m" in body.model_fields_set
        else None
        if switching_catalog
        else previous_metadata.get("distance_m")
    )
    planned_day = body.planned_day or row.planned_day
    (
        row.params,
        row.estimated_tss,
        row.estimated_duration_h,
        row.estimated_if,
        row.estimated_distance_m,
        row.ftp_used,
        row.map_used,
    ) = _apply_snapshot(
        session,
        athlete,
        planned_day,
        template,
        block_layout=block_layout,
        name=name,
        group=previous_metadata.get("group"),
        total_duration_s=total_duration_s,
        distance_m=distance_m,
    )
    row.template_id = template_id

    if body.planned_day is not None:
        row.planned_day = body.planned_day
    session.flush()
    workout_id = row.completed_workout_id
    if workout_id is not None:
        workout = session.get(Workout, workout_id)
        if workout is not None:
            persist_detected_intervals_from_file(session, workout)
    upsert_from_planned(session, row)
    session.flush()
    return _planned_to_out(row, session)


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
        raise NotFoundError("Planned workout not found")
    workout = session.get(Workout, body.workout_id)
    if workout is None or workout.athlete_id != athlete_id:
        raise DomainError("Workout not found")
    if workout.workout_day != row.planned_day:
        raise DomainError("Workout and planned session must be on the same calendar day")
    if row.completed_workout_id is not None and row.completed_workout_id != body.workout_id:
        raise ConflictError("Unlink the completed workout before linking another")
    if row.completed_workout_id == body.workout_id:
        return _planned_to_out(row, session)
    taken = session.scalar(
        select(PlannedWorkout.id).where(
            PlannedWorkout.completed_workout_id == body.workout_id,
            PlannedWorkout.id != planned_id,
        )
    )
    if taken is not None:
        raise ConflictError("Workout is already linked to a plan")
    row.completed_workout_id = body.workout_id
    try:
        session.flush()
    except IntegrityError as exc:
        raise ConflictError("Workout is already linked to a plan") from exc
    session.expire(workout, ["fulfilling_plan"])
    persist_detected_intervals_from_file(session, workout)
    return _planned_to_out(row, session)


@router.delete(
    "/api/athletes/{athlete_id}/planned-workouts/{planned_id}/link",
    response_model=PlannedWorkoutOut,
)
def unlink_planned_workout(
    athlete_id: uuid.UUID,
    planned_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> PlannedWorkoutOut:
    require_athlete_access(session, athlete_id, current_user)
    row = session.get(PlannedWorkout, planned_id)
    if row is None or row.athlete_id != athlete_id:
        raise NotFoundError("Planned workout not found")
    if row.completed_workout_id is None:
        raise DomainError("Planned workout is not linked")
    workout_id = row.completed_workout_id
    row.completed_workout_id = None
    session.flush()
    workout = session.get(Workout, workout_id)
    if workout is not None:
        session.expire(workout, ["fulfilling_plan"])
        persist_detected_intervals_from_file(session, workout)
    return _planned_to_out(row, session)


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
        raise NotFoundError("Planned workout not found")
    if row.completed_workout_id is not None:
        raise ConflictError("Unlink the completed workout before deleting this plan")
    session.delete(row)
