"""Frozen planned-workout snapshots: create, patch, and parse."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from trainhard_hub.domain.exceptions import DomainError
from trainhard_hub.domain.workouts.templates import (
    BlockLayout,
    SessionEnvironment,
    TemplateGroup,
    estimate_block_layout,
    expand_block_layout,
    parse_block_layout,
)
from trainhard_hub.infrastructure.database.models import WorkoutSessionTemplate

PRESCRIPTION_PATCH_FIELDS = frozenset(
    {
        "block_layout",
        "template_id",
        "name",
        "total_duration_s",
        "distance_m",
        "planned_day",
    }
)


class SnapshotMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    template_id: str | None = None
    group: TemplateGroup | None = None
    description: str = ""
    environment: SessionEnvironment = "unspecified"
    total_duration_s: int | None = None
    distance_m: float | None = None


class PlannedSnapshot(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    source_block_layout: BlockLayout
    block_layout: list[dict[str, Any]] = Field(default_factory=list)
    metadata: SnapshotMetadata = Field(default_factory=SnapshotMetadata)


@dataclass(frozen=True)
class BuiltSnapshot:
    params: dict[str, Any]
    estimated_tss: float
    estimated_duration_h: float
    estimated_if: float
    estimated_distance_m: float | None
    ftp_used: float | None
    map_used: float | None


def snapshot_dict(params: Mapping[str, Any] | None) -> dict[str, Any]:
    raw = (params or {}).get("snapshot")
    return raw if isinstance(raw, dict) else {}


def parse_planned_snapshot(params: Mapping[str, Any] | None) -> PlannedSnapshot | None:
    raw = snapshot_dict(params)
    if not raw:
        return None
    try:
        return PlannedSnapshot.model_validate(raw)
    except Exception:
        return None


def patch_requires_rebuild(fields_set: set[str]) -> bool:
    return bool(fields_set & PRESCRIPTION_PATCH_FIELDS)


def source_layout_for_patch(
    *,
    body_layout: BlockLayout | None,
    previous_source: object,
    switching_catalog: bool,
) -> BlockLayout | None:
    """Reuse the frozen source layout unless the client sent a new one.

    Switching to a different catalog template drops the previous source so the
    new catalog layout is used. Clearing ``template_id`` keeps the source.
    """
    if body_layout is not None:
        return body_layout
    if previous_source is not None and not switching_catalog:
        return parse_block_layout(previous_source)
    return None


def build_snapshot(
    template: WorkoutSessionTemplate | None,
    *,
    block_layout: BlockLayout | None = None,
    name: str | None = None,
    group: TemplateGroup | None = None,
    total_duration_s: int | None = None,
    distance_m: float | None = None,
    ftp_watts: float | None = None,
    map_watts: float | None = None,
) -> BuiltSnapshot:
    source = block_layout or (
        parse_block_layout(template.block_layout) if template is not None else None
    )
    if source is None:
        raise DomainError("A block layout is required")
    default_duration_s = template.default_duration_s if template is not None else None
    default_distance_m = template.default_distance_m if template is not None else None
    try:
        steps = expand_block_layout(
            source,
            ftp_watts=ftp_watts,
            map_watts=map_watts,
            total_duration_s=total_duration_s or default_duration_s,
            require_ftp_for_watts=True,
        )
    except ValueError as exc:
        raise DomainError(str(exc)) from exc
    estimate = estimate_block_layout(steps)
    resolved_distance = distance_m if distance_m is not None else default_distance_m
    snapshot = PlannedSnapshot(
        name=name or (template.name if template is not None else None) or "Planned session",
        source_block_layout=source,
        block_layout=[step.model_dump(mode="json", exclude_none=True) for step in steps],
        metadata=SnapshotMetadata(
            template_id=template.id if template is not None else None,
            group=template.group if template is not None else group,
            description=template.description if template is not None else "",
            environment=template.environment if template is not None else "unspecified",
            total_duration_s=estimate.duration_s,
            distance_m=resolved_distance,
        ),
    )
    return BuiltSnapshot(
        params={"snapshot": snapshot.model_dump(mode="json", exclude_none=True)},
        estimated_tss=estimate.tss,
        estimated_duration_h=estimate.duration_s / 3600,
        estimated_if=estimate.intensity_factor,
        estimated_distance_m=resolved_distance,
        ftp_used=ftp_watts,
        map_used=map_watts,
    )
