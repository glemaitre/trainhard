from __future__ import annotations

import numpy as np
import pytest

from trainhard.analytics import align_elastic_segments
from trainhard.analytics._elastic import GRID_S

SPEC = [(1800, 171.0), (1200, 210.0), (600, 240.0)]
DURATIONS = [duration for duration, _ in SPEC]
TARGETS = [watts for _, watts in SPEC]


def _drifted_hour(*, noise: bool) -> np.ndarray:
    durations = [round(duration * 1.10) for duration in DURATIONS]
    observed = np.concatenate(
        [np.full(300, 110.0)]
        + [np.full(duration, watts) for duration, (_, watts) in zip(durations, SPEC, strict=True)]
    )
    if noise:
        observed = np.clip(
            observed + np.random.default_rng(2).normal(0.0, 12.5, observed.size),
            0.0,
            None,
        )
    return observed


def test_terminal_end_is_exact_for_ragged_recording() -> None:
    observed = np.concatenate([_drifted_hour(noise=False), np.full(1, 240.0)])

    fit = align_elastic_segments(observed, DURATIONS, TARGETS, sigma=22.5)

    assert fit.matched
    assert observed.size % GRID_S != 0
    assert fit.bounds.tolist() == [300, 2280, 3600, observed.size]
    assert np.all(fit.bounds[:-1] % GRID_S == 0)


def test_near_target_cooldown_keeps_free_final_edge() -> None:
    effort = _drifted_hour(noise=False)
    observed = np.concatenate([effort, np.full(600, 215.0)])

    fit = align_elastic_segments(observed, DURATIONS, TARGETS, sigma=22.5)

    assert fit.matched
    assert fit.bounds.tolist() == [300, 2280, 3600, effort.size]
    assert fit.bounds[-1] < observed.size


@pytest.mark.parametrize(
    ("finite_tail_samples", "expected_end"),
    [(0, 4200), (1, 4200), (2, 4260)],
)
def test_terminal_extension_requires_two_finite_tail_samples(
    finite_tail_samples: int, expected_end: int
) -> None:
    observed = _drifted_hour(noise=True)
    observed[3900:] = np.nan
    if finite_tail_samples:
        observed[-finite_tail_samples:] = _drifted_hour(noise=True)[-finite_tail_samples:]

    fit = align_elastic_segments(observed, DURATIONS, TARGETS, sigma=22.5)

    assert fit.matched
    assert fit.bounds.tolist() == [300, 2280, 3600, expected_end]
