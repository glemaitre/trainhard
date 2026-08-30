"""Planning: matching completed rides to planned workouts, frozen snapshots."""

from trainhard_hub.domain.planning.match import match_workouts_to_plans
from trainhard_hub.domain.planning.resolve import resolved_template_id
from trainhard_hub.domain.planning.snapshot import (
    BuiltSnapshot,
    PlannedSnapshot,
    build_snapshot,
    patch_requires_rebuild,
    source_layout_for_patch,
)

__all__ = [
    "BuiltSnapshot",
    "PlannedSnapshot",
    "build_snapshot",
    "match_workouts_to_plans",
    "patch_requires_rebuild",
    "resolved_template_id",
    "source_layout_for_patch",
]
