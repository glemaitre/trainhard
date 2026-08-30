"""Workout templates, athlete session types, and planned workouts."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from trainhard.domain.athletes.service import threshold_event_effective_on
from trainhard.domain.identity.service import require_athlete_access
from trainhard.domain.workouts.templates import (
    BlockLayout,
    TemplateGroup,
    catalog_sort_key,
    estimate_block_layout,
    expand_block_layout,
    get_template,
    parse_block_layout,
)
from trainhard.infrastructure.database.models import (
    Athlete,
    PlannedWorkout,
    SessionType,
    User,
    Workout,
    WorkoutSessionTemplate,
)
from trainhard.interfaces.http.deps import get_current_active_user, get_session
from trainhard.interfaces.http.schemas import (
    PlannedWorkoutCreateIn,
    PlannedWorkoutLinkIn,
    PlannedWorkoutOut,
    PlannedWorkoutPatchIn,
    SessionTypeCreateIn,
    SessionTypeOut,
    SessionTypePatchIn,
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


def _planned_to_out(row: PlannedWorkout, session: Session) -> PlannedWorkoutOut:
    catalog = session.get(WorkoutSessionTemplate, row.template_id) if row.template_id else None
    legacy = get_template(row.template_id) if row.template_id else None
    snapshot = (row.params or {}).get("snapshot") or {}
    metadata = snapshot.get("metadata") or {}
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
        map_used=row.map_used,
        notes=row.notes,
        created_at=row.created_at,
        template_name=catalog.name if catalog is not None else legacy.name if legacy else None,
        template_category=(
            _legacy_category(catalog)
            if catalog is not None
            else legacy.category
            if legacy is not None
            else None
        ),
        template_group=metadata.get("group") or (catalog.group if catalog is not None else None),
        snapshot_name=snapshot.get("name"),
        snapshot_source_block_layout=snapshot.get("source_block_layout"),
        snapshot_block_layout=snapshot.get("block_layout"),
        snapshot_metadata=metadata or None,
        session_type_name=session_type.name if session_type is not None else None,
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


def _build_snapshot(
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
    source = block_layout or (
        parse_block_layout(template.block_layout) if template is not None else None
    )
    if source is None:
        raise HTTPException(status_code=400, detail="A block layout is required")
    ftp_watts = _threshold_value(session, athlete, "ftp", planned_day)
    map_watts = _threshold_value(session, athlete, "map", planned_day)
    default_duration_s = template.default_duration_s if template is not None else None
    default_distance_m = template.default_distance_m if template is not None else None
    steps = expand_block_layout(
        source,
        ftp_watts=ftp_watts,
        map_watts=map_watts,
        total_duration_s=total_duration_s or default_duration_s,
    )
    estimate = estimate_block_layout(steps)
    resolved_distance = distance_m if distance_m is not None else default_distance_m
    snapshot = {
        "name": name or (template.name if template is not None else None) or "Planned session",
        "source_block_layout": source.model_dump(mode="json", exclude_none=True),
        "block_layout": [step.model_dump(mode="json", exclude_none=True) for step in steps],
        "metadata": {
            "template_id": template.id if template is not None else None,
            "group": template.group if template is not None else group,
            "description": template.description if template is not None else "",
            "environment": template.environment if template is not None else "unspecified",
            "total_duration_s": estimate.duration_s,
            "distance_m": resolved_distance,
        },
    }
    return (
        {"snapshot": snapshot},
        estimate.tss,
        estimate.duration_s / 3600,
        estimate.intensity_factor,
        resolved_distance,
        ftp_watts,
        map_watts,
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
        tpl = session.get(WorkoutSessionTemplate, source_id)
        if tpl is None or tpl.archived_at is not None:
            raise HTTPException(status_code=400, detail=f"Unknown template_id {source_id!r}")
        steps = expand_block_layout(
            parse_block_layout(tpl.block_layout), total_duration_s=tpl.default_duration_s
        )
        est = estimate_block_layout(steps)
        name = name or tpl.name
        duration_h = duration_h if duration_h is not None else est.duration_s / 3600
        tss = tss if tss is not None else est.tss
        intensity = intensity if intensity is not None else est.intensity_factor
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
    return [_planned_to_out(r, session) for r in rows]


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
    session_type: SessionType | None = None
    template_id = body.template_id
    tpl: WorkoutSessionTemplate | None = None
    duration_h: float
    tss: float
    intensity: float
    distance_m: float | None = None
    if body.session_type_id is not None:
        if body.template_id is not None:
            raise HTTPException(status_code=400, detail="Choose session_type_id or template_id")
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
        params = None
        ftp_used = _threshold_value(session, ath, "ftp", body.planned_day)
        map_used = _threshold_value(session, ath, "map", body.planned_day)
    elif body.template_id:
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
        ) = _build_snapshot(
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
        ) = _build_snapshot(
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
        session_type_id=session_type.id if session_type is not None else None,
        params=params,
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
        raise HTTPException(status_code=404, detail="Planned workout not found")
    if row.completed_workout_id is not None:
        raise HTTPException(status_code=409, detail="Linked planned workouts cannot be edited")

    converting_session_type = (
        row.session_type_id is not None and "template_id" in body.model_fields_set
    )
    if (
        row.session_type_id is not None
        and not converting_session_type
        and body.model_fields_set & {"total_duration_s", "distance_m", "block_layout"}
    ):
        raise HTTPException(
            status_code=400, detail="Session-type plans do not support snapshot overrides"
        )

    if row.session_type_id is None or converting_session_type:
        if converting_session_type:
            row.session_type_id = None
        template_id = (
            body.template_id if "template_id" in body.model_fields_set else row.template_id
        )
        template: WorkoutSessionTemplate | None = None
        if template_id is not None:
            template = session.get(WorkoutSessionTemplate, template_id)
            if template is None or template.archived_at is not None:
                raise HTTPException(status_code=400, detail=f"Unknown template_id {template_id!r}")

        previous = (row.params or {}).get("snapshot") or {}
        changing_template = (
            "template_id" in body.model_fields_set and template_id != row.template_id
        )
        source_data = previous.get("source_block_layout")
        block_layout = body.block_layout
        if block_layout is None and source_data is not None and not changing_template:
            block_layout = parse_block_layout(source_data)
        previous_metadata = previous.get("metadata") or {}
        name = (
            body.name
            if "name" in body.model_fields_set
            else None
            if changing_template
            else previous.get("name")
        )
        total_duration_s = (
            body.total_duration_s
            if "total_duration_s" in body.model_fields_set
            else None
            if changing_template
            else previous_metadata.get("total_duration_s")
        )
        distance_m = (
            body.distance_m
            if "distance_m" in body.model_fields_set
            else None
            if changing_template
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
        ) = _build_snapshot(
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
    elif "name" in body.model_fields_set:
        params = dict(row.params or {})
        snapshot = dict(params.get("snapshot") or {})
        snapshot["name"] = body.name.strip() if body.name else None
        params["snapshot"] = snapshot
        row.params = params
        flag_modified(row, "params")

    if body.planned_day is not None:
        row.planned_day = body.planned_day
    if "notes" in body.model_fields_set:
        row.notes = body.notes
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
        raise HTTPException(status_code=404, detail="Planned workout not found")
    session.delete(row)
