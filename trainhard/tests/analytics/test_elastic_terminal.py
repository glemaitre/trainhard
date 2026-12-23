from __future__ import annotations

import numpy as np

from trainhard.analytics import align_elastic_segments, series_from_segments
from trainhard.analytics._elastic import GRID_S


def _hour(i2: int, i3: int, i4: int) -> np.ndarray:
    return series_from_segments([i2, i3, i4], [171.0, 210.0, 240.0])


def test_terminal_closure_ignores_noise_at_recording_end() -> None:
    rng = np.random.default_rng(2026)
    observed = np.concatenate([np.full(300, 110.0), _hour(1800, 1200, 600)])
    observed = np.clip(observed + rng.normal(0.0, 12.5, observed.size), 0.0, None)

    fit = align_elastic_segments(observed, [1800, 1200, 600], [171.0, 210.0, 240.0])

    assert fit.matched
    assert fit.bounds[-1] == observed.size


def test_ceiling_bin_supports_ragged_recording_length() -> None:
    observed = np.concatenate([np.full(90, 110.0), _hour(1800, 1200, 600), np.full(1, 240.0)])

    fit = align_elastic_segments(observed, [1800, 1200, 600], [171.0, 210.0, 240.0])

    assert fit.matched
    assert observed.size % GRID_S != 0
    assert fit.bounds[-1] == ((observed.size + GRID_S - 1) // GRID_S) * GRID_S


def test_real_cooldown_keeps_free_final_edge() -> None:
    observed = np.concatenate(
        [
            np.full(30, 110.0),
            series_from_segments([300, 300], [171.0, 240.0]),
            np.full(600, 125.0),
        ]
    )

    fit = align_elastic_segments(
        observed,
        [300, 300],
        [171.0, 240.0],
        min_slack_s=60,
        max_slack_s=120,
        smooth_s=1,
        sigma=20.0,
    )

    assert fit.matched
    assert abs(int(fit.bounds[-1]) - 630) <= GRID_S
    assert fit.bounds[-1] < observed.size
