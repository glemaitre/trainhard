from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from trainhard.analytics import (
    align_series,
    build_1hz_cadence_series,
    series_from_segments,
)


def test_series_from_segments_constant_and_ramp() -> None:
    assert series_from_segments([2, 2], [100.0, 200.0]).tolist() == [100.0, 100.0, 200.0, 200.0]
    ramp = series_from_segments([3], [100.0], [200.0])
    np.testing.assert_allclose(ramp, [100.0, 150.0, 200.0])


def test_delayed_copy_matches_offset() -> None:
    template = series_from_segments([8, 8], [250.0, 120.0])
    observed = np.concatenate([np.full(15, 80.0), template, np.full(10, 80.0)])
    result = align_series(observed, template)
    assert result.matched
    assert result.offset == 15
    assert result.score == 1.0


def test_affine_observed_power_keeps_offset() -> None:
    template = series_from_segments([8, 8], [250.0, 120.0])
    delayed = np.concatenate([np.full(12, 90.0), 0.8 * template + 40.0, np.full(6, 90.0)])
    result = align_series(delayed, template)
    assert result.matched
    assert result.offset == 12
    assert result.score > 0.99


def test_cadence_breaks_a_power_tie() -> None:
    template = series_from_segments([5, 5, 5], [320.0, 220.0, 120.0])
    cadence_t = series_from_segments([5, 5, 5], [100.0, 80.0, 55.0])
    gap = np.full(10, 90.0)
    observed = np.concatenate([np.full(4, 90.0), template, gap, template])
    cadence_decoy = series_from_segments([5, 5, 5], [55.0, 80.0, 100.0])
    observed_cadence = np.concatenate(
        [np.full(4, 70.0), cadence_decoy, np.full(10, 70.0), cadence_t]
    )
    power_only = align_series(observed, template)
    both = align_series(
        observed,
        template,
        observed_aux=observed_cadence,
        template_aux=cadence_t,
    )
    assert power_only.offset == 4
    assert both.matched
    assert both.offset == 4 + 15 + 10


def test_masked_free_samples_ignored() -> None:
    template = np.array([200.0, 200.0, np.nan, np.nan, 100.0, 100.0])
    garbage = np.array([9.0, 9.0, 999.0, 12.0, 9.0, 9.0])
    observed = np.concatenate([garbage, np.array([200.0, 200.0, 50.0, 80.0, 100.0, 100.0])])
    result = align_series(observed, template)
    assert result.matched
    assert result.offset == 6


def test_constant_template_is_unmatched() -> None:
    template = np.full(20, 180.0)
    observed = np.concatenate([np.full(10, 100.0), template, np.full(10, 220.0)])
    result = align_series(observed, template)
    assert result.matched is False
    assert result.offset == 0
    assert np.isnan(result.score)


def test_weak_peak_is_unmatched() -> None:
    template = series_from_segments([10, 10], [400.0, 100.0])
    observed = np.full(80, 200.0)
    result = align_series(observed, template, min_score=0.4)
    assert result.matched is False
    assert result.offset == 0


def test_score_below_threshold_stays_unmatched() -> None:
    template = series_from_segments([8, 8], [250.0, 120.0])
    observed = np.concatenate([np.full(9, 80.0), template, np.full(5, 80.0)])
    result = align_series(observed, template, min_score=1.01)
    assert result.matched is False
    assert result.offset == 0
    assert result.score == 1.0


def test_template_longer_than_ride_is_unmatched() -> None:
    result = align_series(np.arange(10, dtype=float), np.arange(20, dtype=float))
    assert result.matched is False
    assert result.offset == 0


def test_ramp_template_finds_linear_observed() -> None:
    template = series_from_segments([11], [100.0], [200.0])
    observed = np.concatenate([np.full(7, 80.0), template, np.full(5, 80.0)])
    result = align_series(observed, template)
    assert result.matched
    assert result.offset == 7


def test_build_1hz_cadence_leaves_gaps_nan() -> None:
    start = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)
    records = [
        {"timestamp": start, "cadence": 90.0},
        {"timestamp": start + timedelta(seconds=10), "cadence": 80.0},
    ]
    series = build_1hz_cadence_series(records, start)
    assert series[0] == 90.0
    assert np.isnan(series[6])
    assert series[10] == 80.0
