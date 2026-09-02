from __future__ import annotations

from trainhard_hub.domain.planning.route import PlannedRoute
from trainhard_hub.domain.planning.saved_route import (
    PREVIEW_MAX_POINTS,
    bounds_and_centroid,
    geometry_hash,
    preview_points,
    summary_fields,
)


def _route(**overrides: object) -> PlannedRoute:
    route = {
        "version": 1,
        "waypoints": [{"lat": 45.0, "lng": 6.0}, {"lat": 45.1, "lng": 6.1}],
        "points": [
            {"lat": 45.0, "lng": 6.0, "distance_m": 0, "elevation_m": 500},
            {"lat": 45.1, "lng": 6.1, "distance_m": 1000, "elevation_m": 550},
        ],
        "distance_m": 1000,
        "ascent_m": 50,
        "descent_m": 0,
    }
    route.update(overrides)
    return PlannedRoute.model_validate(route)


def test_geometry_hash_ignores_points_and_rounding() -> None:
    left = _route()
    right = _route(
        points=[
            {"lat": 45.0, "lng": 6.0, "distance_m": 0, "elevation_m": None},
            {"lat": 45.05, "lng": 6.05, "distance_m": 500, "elevation_m": None},
            {"lat": 45.1, "lng": 6.1, "distance_m": 1000, "elevation_m": None},
        ],
        waypoints=[{"lat": 45.0000004, "lng": 6.0}, {"lat": 45.1, "lng": 6.1}],
    )
    assert geometry_hash(left) == geometry_hash(right)


def test_geometry_hash_changes_with_waypoints() -> None:
    left = _route()
    right = _route(waypoints=[{"lat": 46.0, "lng": 6.0}, {"lat": 45.1, "lng": 6.1}])
    assert geometry_hash(left) != geometry_hash(right)


def test_preview_points_downsamples() -> None:
    points = [
        {"lat": 45.0 + i * 0.001, "lng": 6.0, "distance_m": i * 10, "elevation_m": None}
        for i in range(200)
    ]
    route = _route(
        waypoints=[{"lat": 45.0, "lng": 6.0}, {"lat": 45.2, "lng": 6.0}],
        points=points,
        distance_m=1990,
    )
    preview = preview_points(route)
    assert len(preview) <= PREVIEW_MAX_POINTS
    assert preview[0]["lat"] == points[0]["lat"]
    assert preview[-1]["lat"] == points[-1]["lat"]


def test_bounds_and_centroid() -> None:
    south, west, north, east, centroid_lat, centroid_lng = bounds_and_centroid(_route())
    assert (south, west, north, east) == (45.0, 6.0, 45.1, 6.1)
    assert centroid_lat == 45.05
    assert centroid_lng == 6.05


def test_summary_fields_derives_saved_route_values() -> None:
    route = _route()
    fields = summary_fields(route)

    assert fields["geometry_hash"] == geometry_hash(route)
    assert fields["geometry"]["waypoints"] == [
        {"lat": 45.0, "lng": 6.0},
        {"lat": 45.1, "lng": 6.1},
    ]
    assert fields["preview_points"] == [
        {"lat": 45.0, "lng": 6.0},
        {"lat": 45.1, "lng": 6.1},
    ]
    assert fields["distance_m"] == 1000
