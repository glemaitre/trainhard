from __future__ import annotations

import numpy as np
from trainhard.analytics import align_elastic_segments
from trainhard.analytics import _elastic

DURATIONS = [1800, 1200, 600]
TARGETS = [171.0, 210.0, 240.0]


def _raw_sensitive_observed() -> np.ndarray:
    effort = np.concatenate(
        [
            np.full(300, 110.0),
            np.full(1800, 171.0),
            np.full(1200, 210.0),
            np.full(600, 240.0),
        ]
    )
    tail = np.concatenate([np.full(30, 120.0), np.full(30, 360.0)])
    return np.concatenate([effort, tail])


def test_terminal_decision_uses_raw_samples() -> None:
    observed = _raw_sensitive_observed()

    fit = align_elastic_segments(observed, DURATIONS, TARGETS, sigma=22.5)

    assert fit.matched
    assert fit.unextended_bounds.tolist() == [300, 2100, 3300, 3900]
    assert fit.bounds.tolist() == [300, 2100, 3300, observed.size]


def test_low_extended_pearson_keeps_unextended_matched_fit(monkeypatch) -> None:
    observed = _raw_sensitive_observed()
    calls = 0

    def high_then_low_score(observed, template):
        nonlocal calls
        calls += 1
        return 1.0 if calls == 1 else 0.0

    monkeypatch.setattr(_elastic, "_pearson", high_then_low_score)

    fit = align_elastic_segments(observed, DURATIONS, TARGETS, sigma=22.5)

    assert calls == 2
    assert fit.matched
    assert fit.score == 1.0
    assert fit.bounds.tolist() == [300, 2100, 3300, 3900]
    assert np.array_equal(fit.bounds, fit.unextended_bounds)
    assert fit.unextended_score == 1.0
