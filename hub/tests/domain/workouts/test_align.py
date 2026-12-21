from __future__ import annotations

import subprocess
import sys

import numpy as np
from trainhard_hub.domain.workouts.align import (
    _watt_levels,
    rasterize_expanded_steps,
    step_group_ids,
    uses_elastic_alignment,
)
from trainhard_hub.domain.workouts.templates import (
    CadenceTarget,
    ExpandedBlockLayoutStep,
    PowerTarget,
    TimeEnd,
)


def _step(
    duration_s: int,
    watts: float | None,
    *,
    watts_end: float | None = None,
    cadence: int | None = None,
) -> ExpandedBlockLayoutStep:
    return ExpandedBlockLayoutStep(
        duration_s=duration_s,
        end=TimeEnd(duration_s=duration_s),
        power=PowerTarget(basis="watts", value=watts or 1.0)
        if watts is not None
        else PowerTarget(basis="free"),
        power_end=None if watts_end is None else PowerTarget(basis="watts", value=watts_end),
        resolved_watts=watts,
        resolved_watts_end=watts_end,
        pct_ftp=0.5,
        cadence=None if cadence is None else CadenceTarget(target=cadence),
    )


def test_rasterize_ramps_and_masks_free_power() -> None:
    power, cadence = rasterize_expanded_steps(
        [
            _step(3, 100.0, watts_end=200.0, cadence=90),
            _step(2, None),
        ]
    )
    np.testing.assert_allclose(power[:3], [100.0, 150.0, 200.0])
    assert np.isnan(power[3:]).all()
    np.testing.assert_allclose(cadence[:3], [90.0, 90.0, 90.0])
    assert np.isnan(cadence[3:]).all()


def test_step_groups_repeat_identical_steps() -> None:
    warmup = _step(600, 150.0)
    effort = _step(60, 300.0)
    recovery = _step(120, 150.0)

    assert step_group_ids([warmup, effort, recovery, effort, recovery]) == [0, 1, 2, 1, 2]


def test_uses_elastic_alignment_for_long_multi_level_blocks() -> None:
    long_i2 = _step(1800, 171.0)
    long_i3 = _step(1200, 210.0)
    long_i4 = _step(600, 240.0)
    short = _step(60, 300.0)
    assert uses_elastic_alignment([long_i2, long_i3, long_i4]) is True
    assert uses_elastic_alignment([long_i2, long_i2]) is False
    assert uses_elastic_alignment([short, _step(240, 150.0)]) is False


def test_watt_levels_counts_ramp_ends_and_skips_free_power() -> None:
    """A ramp has structure to correlate against even as a lone step."""
    assert _watt_levels([_step(600, 200.0)]) == {200.0}
    assert _watt_levels([_step(600, 200.0, watts_end=300.0)]) == {200.0, 300.0}
    assert _watt_levels([_step(600, 200.0), _step(600, 200.0)]) == {200.0}
    assert _watt_levels([_step(600, None)]) == set()


def test_align_imports_before_planning_match() -> None:
    """align must load without priming trainhard_hub.domain.planning.match."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from trainhard_hub.domain.workouts.align import persist_detected_intervals_from_file",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
