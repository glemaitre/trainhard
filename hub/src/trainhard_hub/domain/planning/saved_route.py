"""Athlete saved-route library: summaries, hashes, and upsert from planned routes."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.domain.planning.route import PlannedRoute, PlannedRoutePoint
from trainhard_hub.domain.planning.snapshot import snapshot_dict
from trainhard_hub.infrastructure.database.models import PlannedWorkout, SavedRoute

PREVIEW_MAX_POINTS = 80
UNNAMED_ROUTE = "Unnamed route"


def geometry_hash(route: PlannedRoute) -> str:
    payload = [[round(waypoint.lat, 6), round(waypoint.lng, 6)] for waypoint in route.waypoints]
    encoded = json.dumps(payload, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def preview_points(
    route: PlannedRoute, max_points: int = PREVIEW_MAX_POINTS
) -> list[dict[str, float]]:
    source = route.points or []
    if not source:
        source = [
            PlannedRoutePoint(lat=w.lat, lng=w.lng, distance_m=0, elevation_m=None)
            for w in route.waypoints
        ]
    if len(source) <= max_points:
        sampled = source
    else:
        last = len(source) - 1
        indexes = sorted({round(i * last / (max_points - 1)) for i in range(max_points)})
        sampled = [source[i] for i in indexes]
    return [{"lat": point.lat, "lng": point.lng} for point in sampled]


def bounds_and_centroid(
    route: PlannedRoute,
) -> tuple[float, float, float, float, float, float]:
    coords = [(p.lat, p.lng) for p in route.points] or [(w.lat, w.lng) for w in route.waypoints]
    lats = [lat for lat, _ in coords]
    lngs = [lng for _, lng in coords]
    south, north = min(lats), max(lats)
    west, east = min(lngs), max(lngs)
    centroid_lat = sum(lats) / len(lats)
    centroid_lng = sum(lngs) / len(lngs)
    return south, west, north, east, centroid_lat, centroid_lng


def display_name(name: str | None) -> str:
    if isinstance(name, str) and name.strip():
        return name.strip()[:120]
    return UNNAMED_ROUTE


def name_from_planned(row: PlannedWorkout) -> str:
    raw = snapshot_dict(row.params).get("name")
    return display_name(raw if isinstance(raw, str) else None)


def summary_fields(route: PlannedRoute) -> dict[str, Any]:
    south, west, north, east, centroid_lat, centroid_lng = bounds_and_centroid(route)
    return {
        "distance_m": route.distance_m,
        "ascent_m": route.ascent_m,
        "descent_m": route.descent_m,
        "south": south,
        "west": west,
        "north": north,
        "east": east,
        "centroid_lat": centroid_lat,
        "centroid_lng": centroid_lng,
        "preview_points": preview_points(route),
        "geometry": route.model_dump(mode="json", exclude_none=True),
        "geometry_hash": geometry_hash(route),
    }


def upsert_saved_route(
    session: Session,
    athlete_id: uuid.UUID,
    route: PlannedRoute,
    name: str | None,
) -> SavedRoute:
    fields = summary_fields(route)
    existing = session.scalar(
        select(SavedRoute)
        .where(
            SavedRoute.athlete_id == athlete_id,
            SavedRoute.geometry_hash == fields["geometry_hash"],
        )
        .order_by(SavedRoute.id)
        .limit(1)
    )
    label = display_name(name)
    if existing is not None:
        existing.name = label
        existing.distance_m = fields["distance_m"]
        existing.ascent_m = fields["ascent_m"]
        existing.descent_m = fields["descent_m"]
        existing.south = fields["south"]
        existing.west = fields["west"]
        existing.north = fields["north"]
        existing.east = fields["east"]
        existing.centroid_lat = fields["centroid_lat"]
        existing.centroid_lng = fields["centroid_lng"]
        existing.preview_points = fields["preview_points"]
        existing.geometry = fields["geometry"]
        return existing
    row = SavedRoute(
        athlete_id=athlete_id,
        name=label,
        **fields,
    )
    session.add(row)
    return row


def update_saved_route(row: SavedRoute, route: PlannedRoute) -> SavedRoute:
    for field, value in summary_fields(route).items():
        setattr(row, field, value)
    return row


def create_saved_route(
    session: Session,
    athlete_id: uuid.UUID,
    route: PlannedRoute,
    name: str | None = None,
) -> SavedRoute:
    row = SavedRoute(
        athlete_id=athlete_id,
        name=display_name(name),
        **summary_fields(route),
    )
    session.add(row)
    return row


def duplicate_saved_route(
    session: Session,
    row: SavedRoute,
    route: PlannedRoute,
) -> SavedRoute:
    return create_saved_route(session, row.athlete_id, route, f"Copy of {row.name}")


def upsert_from_planned(session: Session, row: PlannedWorkout) -> SavedRoute | None:
    from trainhard_hub.domain.planning.route import parse_planned_route

    parsed = parse_planned_route(row.planned_route)
    if parsed is None:
        return None
    return upsert_saved_route(session, row.athlete_id, parsed, name_from_planned(row))
