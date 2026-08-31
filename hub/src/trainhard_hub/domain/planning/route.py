"""Validation for persisted planned-workout routes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

MAX_PLANNED_ROUTE_BYTES = 1024 * 1024


class PlannedRouteWaypoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class PlannedRoutePoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    distance_m: float = Field(ge=0)
    elevation_m: float | None = Field(default=None, ge=-500, le=9000)


class PlannedRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1] = 1
    waypoints: list[PlannedRouteWaypoint] = Field(min_length=2, max_length=50)
    points: list[PlannedRoutePoint] = Field(max_length=10_000)
    distance_m: float = Field(ge=0)
    ascent_m: float = Field(ge=0)
    descent_m: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_route(self) -> PlannedRoute:
        previous_distance: float | None = None
        for point in self.points:
            if previous_distance is not None and point.distance_m < previous_distance:
                raise ValueError("route point distances must be monotonically non-decreasing")
            previous_distance = point.distance_m

        payload_size = len(self.model_dump_json(exclude_none=True).encode())
        if payload_size > MAX_PLANNED_ROUTE_BYTES:
            raise ValueError(
                f"planned route payload must not exceed {MAX_PLANNED_ROUTE_BYTES} bytes"
            )
        return self


def parse_planned_route(raw: object) -> PlannedRoute | None:
    if raw is None:
        return None
    try:
        return PlannedRoute.model_validate(raw)
    except ValidationError:
        return None
