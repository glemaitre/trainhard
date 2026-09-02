"""Athlete saved-route library."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.domain.identity.service import require_athlete_access
from trainhard_hub.domain.planning.route import parse_planned_route
from trainhard_hub.domain.planning.saved_route import (
    create_saved_route,
    duplicate_saved_route,
    update_saved_route,
)
from trainhard_hub.infrastructure.database.models import SavedRoute, User
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import (
    SavedRouteCreateIn,
    SavedRouteDetailOut,
    SavedRouteDuplicateIn,
    SavedRoutePatchIn,
    SavedRouteSummaryOut,
)

router = APIRouter()


def _summary_out(row: SavedRoute) -> SavedRouteSummaryOut:
    return SavedRouteSummaryOut(
        id=row.id,
        athlete_id=row.athlete_id,
        name=row.name,
        distance_m=row.distance_m,
        ascent_m=row.ascent_m,
        descent_m=row.descent_m,
        south=row.south,
        west=row.west,
        north=row.north,
        east=row.east,
        centroid_lat=row.centroid_lat,
        centroid_lng=row.centroid_lng,
        preview_points=row.preview_points,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _detail_out(row: SavedRoute) -> SavedRouteDetailOut:
    geometry = parse_planned_route(row.geometry)
    if geometry is None:
        raise HTTPException(status_code=500, detail="Saved route geometry is invalid")
    return SavedRouteDetailOut(**_summary_out(row).model_dump(), geometry=geometry)


def _get_row(session: Session, athlete_id: uuid.UUID, route_id: int) -> SavedRoute:
    row = session.get(SavedRoute, route_id)
    if row is None or row.athlete_id != athlete_id:
        raise HTTPException(status_code=404, detail="Saved route not found")
    return row


@router.get(
    "/api/athletes/{athlete_id}/saved-routes",
    response_model=list[SavedRouteSummaryOut],
)
def list_saved_routes(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[SavedRouteSummaryOut]:
    require_athlete_access(session, athlete_id, current_user)
    rows = session.scalars(
        select(SavedRoute)
        .where(SavedRoute.athlete_id == athlete_id)
        .order_by(SavedRoute.updated_at.desc(), SavedRoute.id.desc())
    ).all()
    return [_summary_out(row) for row in rows]


@router.post(
    "/api/athletes/{athlete_id}/saved-routes",
    response_model=SavedRouteDetailOut,
)
def create_route(
    athlete_id: uuid.UUID,
    body: SavedRouteCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SavedRouteDetailOut:
    require_athlete_access(session, athlete_id, current_user)
    row = create_saved_route(session, athlete_id, body.geometry)
    session.flush()
    return _detail_out(row)


@router.get(
    "/api/athletes/{athlete_id}/saved-routes/{route_id}",
    response_model=SavedRouteDetailOut,
)
def get_saved_route(
    athlete_id: uuid.UUID,
    route_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SavedRouteDetailOut:
    require_athlete_access(session, athlete_id, current_user)
    return _detail_out(_get_row(session, athlete_id, route_id))


@router.patch(
    "/api/athletes/{athlete_id}/saved-routes/{route_id}",
    response_model=SavedRouteDetailOut,
)
def patch_saved_route(
    athlete_id: uuid.UUID,
    route_id: int,
    body: SavedRoutePatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SavedRouteDetailOut:
    require_athlete_access(session, athlete_id, current_user)
    row = update_saved_route(_get_row(session, athlete_id, route_id), body.geometry)
    session.flush()
    return _detail_out(row)


@router.post(
    "/api/athletes/{athlete_id}/saved-routes/{route_id}/duplicate",
    response_model=SavedRouteDetailOut,
)
def duplicate_route(
    athlete_id: uuid.UUID,
    route_id: int,
    body: SavedRouteDuplicateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> SavedRouteDetailOut:
    require_athlete_access(session, athlete_id, current_user)
    row = duplicate_saved_route(session, _get_row(session, athlete_id, route_id), body.geometry)
    session.flush()
    return _detail_out(row)


@router.delete("/api/athletes/{athlete_id}/saved-routes/{route_id}", status_code=204)
def delete_saved_route(
    athlete_id: uuid.UUID,
    route_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    require_athlete_access(session, athlete_id, current_user)
    row = _get_row(session, athlete_id, route_id)
    session.delete(row)
    session.flush()
