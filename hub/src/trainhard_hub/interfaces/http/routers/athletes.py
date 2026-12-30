"""Athlete list/detail/edit and workout summaries."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.athletes import physiology as physiology_service
from trainhard_hub.domain.athletes.service import (
    _CACHE_FIELDS,
    ALL_THRESHOLD_METRICS,
    ThresholdMetric,
    ThresholdUpdate,
    delete_threshold_event,
    threshold_event_effective_on,
    upsert_threshold_events,
)
from trainhard_hub.domain.athletes.teams import set_athlete_team
from trainhard_hub.domain.athletes.triage import roster_triage
from trainhard_hub.domain.identity.service import (
    accessible_athlete_ids,
    coach_integration_permissions,
    integration_permission_from_links,
    integration_permission_state,
    mark_tp_cookie_used,
    require_athlete_access,
    require_integration_access,
    user_display_name,
)
from trainhard_hub.domain.invitations.service import (
    clear_integration_request,
    list_coach_links,
    remove_coach_link,
    request_integration_access,
    set_coach_integration_permission,
)
from trainhard_hub.domain.planning.resolve import resolved_template_id
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    AthleteRecoveryDay,
    AthleteThresholdEvent,
    CoachTeamMember,
    Ride,
    User,
    Workout,
    WorkoutFile,
    WorkoutSessionTemplate,
)
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session, get_settings
from trainhard_hub.interfaces.http.routers.users import _fetch_tp_athletes, _load_tp_cookie
from trainhard_hub.interfaces.http.schemas import (
    AthleteDetailOut,
    AthleteEditIn,
    AthleteOut,
    AthleteTeamIn,
    AthleteTeamOut,
    CoachIntegrationPermissionIn,
    CoachLinkOut,
    EffectiveThresholdOut,
    EffectiveThresholdsOut,
    LabTestCreateIn,
    LabTestOut,
    RecoveryDayOut,
    ThresholdEventOut,
    ThresholdHistoryPageOut,
    TpConnectedByOut,
    TrainingPeaksConnectIn,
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
        select(Athlete, func.count(Workout.workout_id))
        .outerjoin(Workout, Workout.athlete_id == Athlete.id)
        .where(Athlete.id.in_(allowed))
        .group_by(Athlete.id)
        .order_by(Athlete.last_name, Athlete.first_name)
    ).all()
    integration_links = coach_integration_permissions(session, current_user, allowed)
    assignments = dict(
        session.execute(
            select(CoachTeamMember.athlete_id, CoachTeamMember.team_id).where(
                CoachTeamMember.coach_user_id == current_user.id,
                CoachTeamMember.athlete_id.in_(allowed),
            )
        ).all()
    )
    triage = roster_triage(session, allowed)
    return [
        AthleteOut(
            athlete_id=athlete.id,
            tp_athlete_id=athlete.tp_athlete_id,
            first_name=athlete.first_name,
            last_name=athlete.last_name,
            email=athlete.email,
            workout_count=int(count or 0),
            has_owner=athlete.owner_user_id is not None,
            last_ride_day=triage[athlete.id].last_ride_day,
            ftp_watts=athlete.ftp_watts,
            ctl=triage[athlete.id].ctl,
            atl=triage[athlete.id].atl,
            tsb=triage[athlete.id].tsb,
            team_id=assignments.get(athlete.id),
            can_sync=integration_permission_from_links(athlete, current_user.id, integration_links)
            and (
                athlete.tp_athlete_id is not None
                or athlete.polar_access_token_encrypted is not None
            ),
        )
        for athlete, count in rows
    ]


@router.put("/api/athletes/{athlete_id}/team", response_model=AthleteTeamOut)
def put_athlete_team(
    athlete_id: uuid.UUID,
    body: AthleteTeamIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> AthleteTeamOut:
    team_id = set_athlete_team(
        session,
        athlete_id=athlete_id,
        team_id=body.team_id,
        user=current_user,
    )
    return AthleteTeamOut(athlete_id=athlete_id, team_id=team_id)


@router.get("/api/athletes/{athlete_id}", response_model=AthleteDetailOut)
def athlete_detail(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AthleteDetailOut:
    row = require_athlete_access(session, athlete_id, current_user)
    return _athlete_detail_out(
        session,
        row,
        polar_configured=settings.polar_configured,
        caller=current_user,
    )


def _athlete_detail_out(
    session: Session,
    row: Athlete,
    *,
    polar_configured: bool,
    caller: User,
) -> AthleteDetailOut:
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
    cache_fields = {
        field: getattr(row, field)
        for value_field, source_field in _CACHE_FIELDS.values()
        for field in (value_field, source_field)
    }
    return AthleteDetailOut(
        athlete_id=row.id,
        tp_athlete_id=row.tp_athlete_id,
        tp_connected_by=(
            TpConnectedByOut(
                display_name=user_display_name(connector) or connector.email,
                is_caller=connector.id == caller.id,
                needs_reconnect=connector.tp_cookie_rejected_at is not None,
            )
            if connector is not None
            else None
        ),
        polar_configured=polar_configured,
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
        power_zone_reference=row.power_zone_reference,
        hr_zone_reference=row.hr_zone_reference,
        thresholds_updated_at=row.thresholds_updated_at,
        can_manage_integrations=can_manage_integrations,
        integrations_requested_at=integrations_requested_at,
        **cache_fields,
    )


@router.patch("/api/athletes/{athlete_id}", response_model=AthleteDetailOut)
def edit_athlete(
    athlete_id: uuid.UUID,
    body: AthleteEditIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AthleteDetailOut:
    row = require_athlete_access(session, athlete_id, current_user)
    fields = body.model_fields_set

    if "first_name" in fields:
        row.first_name = body.first_name
    if "last_name" in fields:
        row.last_name = body.last_name
    if "email" in fields:
        row.email = body.email

    if body.settings_patch is not None:
        row.settings = {**(row.settings or {}), **body.settings_patch}

    for field in ("power_zone_reference", "hr_zone_reference"):
        if field in fields:
            setattr(row, field, getattr(body, field))

    updates: dict[ThresholdMetric, ThresholdUpdate] = {}
    for metric, (value_field, source_field) in _CACHE_FIELDS.items():
        update: ThresholdUpdate = {}
        if value_field in fields:
            update["value"] = getattr(body, value_field)
        if source_field in fields:
            update["source"] = getattr(body, source_field)
        if update:
            updates[metric] = update
    if updates:
        if body.threshold_effective_on is None:
            raise HTTPException(
                status_code=422,
                detail="threshold_effective_on is required for threshold updates",
            )
        upsert_threshold_events(
            session,
            row,
            body.threshold_effective_on,
            updates,
        )

    session.add(row)
    session.flush()
    session.refresh(row)
    return _athlete_detail_out(
        session,
        row,
        polar_configured=settings.polar_configured,
        caller=current_user,
    )


@router.post("/api/athletes/{athlete_id}/trainingpeaks", response_model=AthleteDetailOut)
async def connect_trainingpeaks(
    athlete_id: uuid.UUID,
    body: TrainingPeaksConnectIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AthleteDetailOut:
    row = require_integration_access(session, athlete_id, current_user)
    db_user = session.get(User, current_user.id)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if not db_user.tp_cookie_encrypted:
        raise HTTPException(
            status_code=400,
            detail="Store a TrainingPeaks cookie before connecting an athlete.",
        )
    cookie = _load_tp_cookie(session, db_user)
    roster = await _fetch_tp_athletes(cookie, user=db_user)
    entry = next(
        (a for a in roster if int(a.get("athleteId", -1)) == body.tp_athlete_id),
        None,
    )
    if entry is None:
        raise HTTPException(
            status_code=404,
            detail="That athlete is not in your TrainingPeaks roster.",
        )
    taken_detail = (
        "That TrainingPeaks athlete is already linked to another workspace. "
        "Ask the coach who keeps that history for a claim link."
    )
    taken = session.scalar(
        select(Athlete.id).where(
            Athlete.tp_athlete_id == body.tp_athlete_id,
            Athlete.id != athlete_id,
        )
    )
    if taken is not None:
        raise HTTPException(status_code=409, detail=taken_detail)
    row.tp_athlete_id = body.tp_athlete_id
    row.tp_connected_by_user_id = current_user.id
    session.add(row)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=taken_detail) from exc
    mark_tp_cookie_used(session, db_user)
    session.refresh(row)
    return _athlete_detail_out(
        session,
        row,
        polar_configured=settings.polar_configured,
        caller=current_user,
    )


@router.delete(
    "/api/athletes/{athlete_id}/trainingpeaks",
    status_code=status.HTTP_204_NO_CONTENT,
)
def disconnect_trainingpeaks(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    row = require_integration_access(session, athlete_id, current_user)
    row.tp_athlete_id = None
    row.tp_connected_by_user_id = None
    session.add(row)
    session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/api/athletes/{athlete_id}/thresholds/effective",
    response_model=EffectiveThresholdsOut,
)
def effective_thresholds(
    athlete_id: uuid.UUID,
    on: date,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> EffectiveThresholdsOut:
    require_athlete_access(session, athlete_id, current_user)
    resolved: dict[ThresholdMetric, EffectiveThresholdOut | None] = {}
    for metric in ALL_THRESHOLD_METRICS:
        event = threshold_event_effective_on(session, athlete_id, metric, on)
        resolved[metric] = (
            EffectiveThresholdOut(
                value=event.value,
                source=event.source,
                effective_on=event.effective_on,
            )
            if event is not None
            else None
        )
    return EffectiveThresholdsOut(**resolved)


@router.get(
    "/api/athletes/{athlete_id}/thresholds/history",
    response_model=ThresholdHistoryPageOut,
)
def threshold_history(
    athlete_id: uuid.UUID,
    metric: ThresholdMetric,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ThresholdHistoryPageOut:
    require_athlete_access(session, athlete_id, current_user)
    filters = (
        AthleteThresholdEvent.athlete_id == athlete_id,
        AthleteThresholdEvent.metric == metric,
    )
    total = session.scalar(select(func.count()).select_from(AthleteThresholdEvent).where(*filters))
    events = session.scalars(
        select(AthleteThresholdEvent)
        .where(*filters)
        .order_by(
            AthleteThresholdEvent.effective_on.desc(),
            AthleteThresholdEvent.updated_at.desc(),
            AthleteThresholdEvent.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ThresholdHistoryPageOut(
        items=[ThresholdEventOut.model_validate(event) for event in events],
        total=int(total or 0),
        page=page,
        page_size=page_size,
    )


@router.delete(
    "/api/athletes/{athlete_id}/thresholds/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_threshold_event(
    athlete_id: uuid.UUID,
    event_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    athlete = require_athlete_access(session, athlete_id, current_user)
    event = session.get(AthleteThresholdEvent, event_id)
    if event is None or event.athlete_id != athlete_id:
        raise HTTPException(status_code=404, detail="Threshold event not found")
    delete_threshold_event(session, athlete, event)
    session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/athletes/{athlete_id}/integrations-request",
    response_model=AthleteDetailOut,
)
def request_athlete_integrations(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AthleteDetailOut:
    row = request_integration_access(session, athlete_id=athlete_id, user=current_user)
    return _athlete_detail_out(
        session,
        row,
        polar_configured=settings.polar_configured,
        caller=current_user,
    )


@router.get("/api/athletes/{athlete_id}/coaches", response_model=list[CoachLinkOut])
def get_coach_links(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[CoachLinkOut]:
    return [
        CoachLinkOut(**item)
        for item in list_coach_links(session, athlete_id=athlete_id, user=current_user)
    ]


@router.put(
    "/api/athletes/{athlete_id}/coaches/{coach_user_id}/integrations",
    response_model=CoachLinkOut,
)
def put_coach_integration_permission(
    athlete_id: uuid.UUID,
    coach_user_id: uuid.UUID,
    body: CoachIntegrationPermissionIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> CoachLinkOut:
    return CoachLinkOut(
        **set_coach_integration_permission(
            session,
            athlete_id=athlete_id,
            coach_user_id=coach_user_id,
            allowed=body.allowed,
            user=current_user,
        )
    )


@router.delete(
    "/api/athletes/{athlete_id}/coaches/{coach_user_id}/integrations-request",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_integration_request(
    athlete_id: uuid.UUID,
    coach_user_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    clear_integration_request(
        session,
        athlete_id=athlete_id,
        coach_user_id=coach_user_id,
        user=current_user,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/api/athletes/{athlete_id}/coaches/{coach_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_coach_link(
    athlete_id: uuid.UUID,
    coach_user_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    remove_coach_link(
        session,
        athlete_id=athlete_id,
        coach_user_id=coach_user_id,
        user=current_user,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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


def _actual_duration_h(workout: Workout, ride: Ride | None) -> float | None:
    if ride is not None and ride.total_elapsed_time_s is not None:
        return ride.total_elapsed_time_s / 3600
    return workout.total_time_actual_h


def _actual_distance_m(workout: Workout, ride: Ride | None) -> float | None:
    if ride is not None and ride.total_distance_m is not None:
        return ride.total_distance_m
    return workout.distance_actual_m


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
    stmt = (
        select(Workout)
        .options(selectinload(Workout.fulfilling_plan))
        .where(Workout.athlete_id == athlete_id)
    )
    if start is not None:
        stmt = stmt.where(Workout.workout_day >= start)
    if end is not None:
        stmt = stmt.where(Workout.workout_day <= end)
    stmt = stmt.order_by(Workout.workout_day)
    rows = session.scalars(stmt).all()
    workout_ids = [w.workout_id for w in rows] or [-1]
    file_workout_ids: set[int] = set(
        session.scalars(
            select(WorkoutFile.workout_id).where(WorkoutFile.workout_id.in_(workout_ids))
        ).all()
    )
    # The recorded ride is the same source the workout detail reports, so a
    # FIT-only workout shows the same duration and distance in both places.
    rides: dict[int, Ride] = {}
    for ride in session.scalars(
        select(Ride).where(Ride.workout_id.in_(workout_ids)).order_by(Ride.id)
    ).all():
        rides.setdefault(ride.workout_id, ride)
    template_ids = {tid for w in rows if (tid := resolved_template_id(w))}
    catalogs: dict[str, WorkoutSessionTemplate] = {}
    if template_ids:
        catalogs = {
            row.id: row
            for row in session.scalars(
                select(WorkoutSessionTemplate).where(WorkoutSessionTemplate.id.in_(template_ids))
            ).all()
        }
    return [
        WorkoutSummaryOut(
            workout_id=w.workout_id,
            workout_day=w.workout_day,
            title=w.title,
            sport=w.sport,
            completed=w.completed,
            total_time_planned_h=w.total_time_planned_h,
            total_time_actual_h=_actual_duration_h(w, rides.get(w.workout_id)),
            distance_planned_m=w.distance_planned_m,
            distance_actual_m=_actual_distance_m(w, rides.get(w.workout_id)),
            tss_planned=w.tss_planned,
            tss_actual=w.tss_actual,
            elevation_gain_m=w.elevation_gain_m,
            has_file=w.workout_id in file_workout_ids,
            template_group=(
                catalogs[tid].group if (tid := resolved_template_id(w)) in catalogs else None
            ),
        )
        for w in rows
    ]


def _recovery_samples(
    row: AthleteRecoveryDay, payload_key: str, samples_key: str
) -> dict[str, float] | None:
    payload = (row.raw or {}).get(payload_key)
    if not isinstance(payload, dict):
        return None
    samples = payload.get(samples_key)
    if not isinstance(samples, dict):
        return None
    parsed = {
        str(time): float(value)
        for time, value in samples.items()
        if isinstance(value, int | float) and not isinstance(value, bool)
    }
    return parsed or None


def _recovery_day_out(row: AthleteRecoveryDay, *, include_samples: bool = False) -> RecoveryDayOut:
    return RecoveryDayOut(
        date=row.date,
        source=row.source,
        sleep_start=row.sleep_start,
        sleep_end=row.sleep_end,
        sleep_duration_s=row.sleep_duration_s,
        sleep_score=row.sleep_score,
        light_sleep_s=row.light_sleep_s,
        deep_sleep_s=row.deep_sleep_s,
        rem_sleep_s=row.rem_sleep_s,
        hypnogram=row.hypnogram,
        nightly_recharge_status=row.nightly_recharge_status,
        ans_charge=row.ans_charge,
        hrv_avg=row.hrv_avg,
        beat_to_beat_avg=row.beat_to_beat_avg,
        overnight_hr_avg=row.overnight_hr_avg,
        breathing_rate_avg=row.breathing_rate_avg,
        heart_rate_samples=(
            _recovery_samples(row, "sleep", "heart_rate_samples") if include_samples else None
        ),
        hrv_samples=(
            _recovery_samples(row, "nightly_recharge", "hrv_samples") if include_samples else None
        ),
        breathing_samples=(
            _recovery_samples(row, "nightly_recharge", "breathing_samples")
            if include_samples
            else None
        ),
        steps=row.steps,
        calories=row.calories,
        active_duration_s=row.active_duration_s,
        daily_activity_score=row.daily_activity_score,
        synced_at=row.synced_at,
    )


@router.get(
    "/api/athletes/{athlete_id}/recovery",
    response_model=list[RecoveryDayOut],
)
def list_recovery_days(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    start: date | None = None,
    end: date | None = None,
) -> list[RecoveryDayOut]:
    require_athlete_access(session, athlete_id, current_user)
    stmt = select(AthleteRecoveryDay).where(AthleteRecoveryDay.athlete_id == athlete_id)
    if start is not None:
        stmt = stmt.where(AthleteRecoveryDay.date >= start)
    if end is not None:
        stmt = stmt.where(AthleteRecoveryDay.date <= end)
    stmt = stmt.order_by(AthleteRecoveryDay.date)
    return [_recovery_day_out(row) for row in session.scalars(stmt).all()]


@router.get(
    "/api/athletes/{athlete_id}/recovery/{day}",
    response_model=RecoveryDayOut,
)
def recovery_day_detail(
    athlete_id: uuid.UUID,
    day: date,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> RecoveryDayOut:
    require_athlete_access(session, athlete_id, current_user)
    row = session.scalar(
        select(AthleteRecoveryDay).where(
            AthleteRecoveryDay.athlete_id == athlete_id,
            AthleteRecoveryDay.date == day,
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Recovery day not found")
    return _recovery_day_out(row, include_samples=True)


@router.get("/api/athletes/{athlete_id}/lab-tests", response_model=list[LabTestOut])
def list_athlete_lab_tests(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[LabTestOut]:
    require_athlete_access(session, athlete_id, current_user)
    return [
        LabTestOut.model_validate(row)
        for row in physiology_service.list_lab_tests(session, athlete_id)
    ]


@router.post(
    "/api/athletes/{athlete_id}/lab-tests",
    response_model=LabTestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_athlete_lab_test(
    athlete_id: uuid.UUID,
    body: LabTestCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> LabTestOut:
    require_athlete_access(session, athlete_id, current_user)
    row = physiology_service.create_lab_test(
        session,
        athlete_id,
        tested_on=body.tested_on,
        test_type=body.test_type,
        protocol=body.protocol,
        stages=body.stages,
        sprint_power_watts=body.sprint_power_watts,
        sprint_duration_s=body.sprint_duration_s,
        sprint_delta_lactate_mmol_l=body.sprint_delta_lactate_mmol_l,
        vo2_max_ml_min=body.vo2_max_ml_min,
        notes=body.notes,
    )
    return LabTestOut.model_validate(row)


@router.delete(
    "/api/athletes/{athlete_id}/lab-tests/{test_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_athlete_lab_test(
    athlete_id: uuid.UUID,
    test_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    require_athlete_access(session, athlete_id, current_user)
    physiology_service.delete_lab_test(session, athlete_id, test_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
