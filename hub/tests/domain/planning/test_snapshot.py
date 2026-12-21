from __future__ import annotations

from trainhard_hub.domain.planning.snapshot import (
    patch_requires_rebuild,
    source_layout_for_patch,
)
from trainhard_hub.domain.workouts.templates import (
    BlockLayout,
    BlockLayoutStep,
    PowerTarget,
    TimeEnd,
)


def test_notes_only_does_not_require_rebuild() -> None:
    assert patch_requires_rebuild({"notes"}) is False
    assert patch_requires_rebuild({"notes", "name"}) is True


def test_detach_reuses_previous_source_layout() -> None:
    source = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=TimeEnd(duration_s=60),
                power=PowerTarget(basis="ftp", value=0.7),
            )
        ]
    )
    reused = source_layout_for_patch(
        body_layout=None,
        previous_source=source.model_dump(mode="json"),
        switching_catalog=False,
    )
    assert reused is not None
    assert reused.nodes[0].power.value == 0.7

    dropped = source_layout_for_patch(
        body_layout=None,
        previous_source=source.model_dump(mode="json"),
        switching_catalog=True,
    )
    assert dropped is None
