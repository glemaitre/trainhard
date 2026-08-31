from __future__ import annotations

import pytest
from pydantic import ValidationError
from trainhard_hub.domain.planning import route as route_module
from trainhard_hub.domain.planning.route import PlannedRoute, parse_planned_route


def _route(**overrides: object) -> dict:
    route = {
        "version": 1,
        "waypoints": [{"lat": 45.0, "lng": 6.0}, {"lat": 45.1, "lng": 6.1}],
        "points": [
            {"lat": 45.0, "lng": 6.0, "distance_m": 0, "elevation_m": 500},
            {"lat": 45.1, "lng": 6.1, "distance_m": 1000, "elevation_m": None},
        ],
        "distance_m": 1000,
        "ascent_m": 50,
        "descent_m": 0,
    }
    route.update(overrides)
    return route


def test_planned_route_accepts_valid_versioned_geometry() -> None:
    route = PlannedRoute.model_validate(_route())

    assert route.version == 1
    assert route.points[-1].distance_m == 1000


@pytest.mark.parametrize(
    "overrides",
    [
        {"waypoints": [{"lat": 45.0, "lng": 6.0}]},
        {"waypoints": [{"lat": 45.0, "lng": 6.0}] * 51},
        {"waypoints": [{"lat": 91.0, "lng": 6.0}, {"lat": 45.1, "lng": 6.1}]},
        {"points": [{"lat": 45.0, "lng": 6.0, "distance_m": 0, "elevation_m": None}] * 10_001},
        {
            "points": [
                {"lat": 45.0, "lng": 6.0, "distance_m": 1000, "elevation_m": 500},
                {"lat": 45.1, "lng": 6.1, "distance_m": 999, "elevation_m": 550},
            ]
        },
        {"version": 2},
    ],
)
def test_planned_route_rejects_invalid_geometry(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        PlannedRoute.model_validate(_route(**overrides))


def test_planned_route_accepts_points_with_missing_elevation() -> None:
    raw = _route()
    for point in raw["points"]:
        del point["elevation_m"]

    dumped = PlannedRoute.model_validate(raw).model_dump(mode="json", exclude_none=True)

    parsed = parse_planned_route(dumped)
    assert parsed is not None
    assert all(point.elevation_m is None for point in parsed.points)


def test_planned_route_rejects_oversized_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(route_module, "MAX_PLANNED_ROUTE_BYTES", 100)

    with pytest.raises(ValidationError, match="payload"):
        PlannedRoute.model_validate(_route())
