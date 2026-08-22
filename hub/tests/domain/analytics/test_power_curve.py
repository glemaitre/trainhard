from __future__ import annotations

from trainhard.domain.analytics.power_curve import (
    BIN_CENTERS,
    NBINS,
    enforce_monotonic_decreasing,
    percentiles_from_hist,
)


def test_enforce_monotonic_decreasing() -> None:
    assert enforce_monotonic_decreasing([400.0, 410.0, 300.0]) == [400.0, 400.0, 300.0]
    assert enforce_monotonic_decreasing([]) == []


def test_percentiles_from_empty_histogram() -> None:
    hist = [0] * NBINS
    assert percentiles_from_hist(hist, (0.5, 0.9)) == [None, None]


def test_percentiles_from_single_bin() -> None:
    hist = [0] * NBINS
    hist[10] = 5
    p50, p90 = percentiles_from_hist(hist, (0.5, 0.9))
    assert p50 == p90 == float(BIN_CENTERS[10])
