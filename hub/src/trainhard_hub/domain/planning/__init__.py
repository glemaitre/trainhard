"""Planning: create and link planned workouts, matching and frozen snapshots."""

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


def __getattr__(name: str) -> object:
    # match.py imports workouts.align, which imports this package. Loading match
    # here would re-enter align while it is still initializing.
    if name == "match_workouts_to_plans":
        from trainhard_hub.domain.planning.match import match_workouts_to_plans

        return match_workouts_to_plans
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
