from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from trainhard.analytics import (
    BIN_CENTERS,
    NBINS,
    aggregate_histograms,
    compute_power_curve,
    compute_power_curve_after_work,
    enforce_monotonic_decreasing,
    outlier_fences,
    outlier_rides,
    percentiles_from_hist,
)


def _rows(
    peaks: list[float], duration_s: int = 60
) -> list[tuple[int, list[int], float, int, date]]:
    return [
        (duration_s, [0] * NBINS, p, 100, date(2026, 1, 1) + timedelta(days=i))
        for i, p in enumerate(peaks)
    ]


def test_enforce_monotonic_decreasing() -> None:
    assert enforce_monotonic_decreasing([400.0, 410.0, 300.0]) == [400.0, 400.0, 300.0]
    assert enforce_monotonic_decreasing([]) == []


def test_power_curve_preserves_genuine_increase() -> None:
    curve = compute_power_curve(np.repeat([100.0, 0.0, 100.0], 10), durations=(10, 20, 30))
    assert [round(point.max_power, 1) for point in curve] == [100.0, 50.0, 66.7]


def test_percentiles_from_empty_histogram() -> None:
    hist = [0] * NBINS
    assert percentiles_from_hist(hist, (0.5, 0.9)) == [None, None]


def test_no_fence_below_minimum_rides() -> None:
    assert outlier_fences([(60, 300.0), (60, 310.0), (60, 900.0)]) == {}


def test_fence_drops_spike() -> None:
    peaks = [300.0, 305.0, 295.0, 302.0, 1800.0]
    agg, excluded = aggregate_histograms(
        _rows(peaks),
        fences=outlier_fences([(60, p) for p in peaks]),
    )
    assert excluded[60] == 1
    assert agg[60]["max_power"] == 305.0
    assert agg[60]["ride_count"] == 4
    # Second ride of the group, so the day the 305 W effort was ridden.
    assert agg[60]["best_day"] == date(2026, 1, 2)


def test_nested_window_never_exceeds_enclosing_window() -> None:
    """A window cannot beat a window that contains it (history-wide fences)."""
    recent = [520.0, 300.0, 310.0]
    older = [295.0, 300.0, 305.0, 298.0, 302.0, 297.0, 301.0, 299.0, 303.0]
    fences = outlier_fences([(60, p) for p in recent + older])

    short, _ = aggregate_histograms(_rows(recent), fences=fences)
    full, _ = aggregate_histograms(_rows(recent + older), fences=fences)

    assert full[60]["max_power"] >= short[60]["max_power"]


def test_outlier_rides_keeps_aggregate_monotonic_across_durations() -> None:
    peaks_by_ride = {
        "ride-0": (400.0, 100.0, 90.0),
        "ride-1": (401.0, 200.0, 190.0),
        "ride-2": (402.0, 300.0, 290.0),
        "ride-3": (403.0, 400.0, 390.0),
        "spike": (1000.0, 450.0, 440.0),
    }
    durations = (60, 120, 180)
    history = [
        (ride_id, duration_s, peak)
        for ride_id, peaks in peaks_by_ride.items()
        for duration_s, peak in zip(durations, peaks, strict=True)
    ]
    fences = outlier_fences([(duration_s, peak) for _, duration_s, peak in history])

    def aggregation_rows(ride_ids: set[str]) -> list[tuple[int, list[int], float, int, date]]:
        return [
            (duration_s, [0] * NBINS, peak, 100, date(2026, 1, 1))
            for ride_id, duration_s, peak in history
            if ride_id in ride_ids
        ]

    all_ride_ids = set(peaks_by_ride)
    per_duration, _ = aggregate_histograms(aggregation_rows(all_ride_ids), fences=fences)
    excluded_ride_ids = outlier_rides(history, fences)
    ride_level, _ = aggregate_histograms(
        aggregation_rows(all_ride_ids - excluded_ride_ids), fences=None
    )

    assert excluded_ride_ids == {"spike"}
    assert per_duration[120]["max_power"] > per_duration[60]["max_power"]
    assert per_duration[180]["max_power"] > per_duration[60]["max_power"]
    assert ride_level[180]["max_power"] <= ride_level[120]["max_power"]
    assert ride_level[120]["max_power"] <= ride_level[60]["max_power"]


def test_outlier_rides_ignores_unfenced_durations_and_fence_equality() -> None:
    rows = [
        ("equal", 60, 100.0),
        ("unfenced", 120, 1000.0),
        ("above", 60, 100.1),
    ]
    assert outlier_rides(rows, {60: 100.0}) == {"above"}


def test_percentiles_from_single_bin() -> None:
    hist = [0] * NBINS
    hist[10] = 5
    p50, p90 = percentiles_from_hist(hist, (0.5, 0.9))
    assert p50 == p90 == float(BIN_CENTERS[10])


def test_after_work_constant_power_step_lengths() -> None:
    power = 300.0
    total_s = 1000
    step_kj = 100
    durations = (1, 5, 60)
    curve = compute_power_curve_after_work(np.full(total_s, power), durations, step_kj)

    for point in curve:
        expected = int(power * (total_s - point.duration_s) / (1000 * step_kj)) + 1
        assert len(point.max_power_by_step) == expected
        assert point.max_power_by_step == [power] * expected


def test_after_work_curve_only_drops_with_work() -> None:
    rng = np.random.default_rng(1)
    power = rng.uniform(100.0, 600.0, size=3600)
    curve = compute_power_curve_after_work(power, durations=(1, 60, 600), step_kj=100)

    for point in curve:
        assert point.max_power_by_step
        for earlier, later in zip(
            point.max_power_by_step, point.max_power_by_step[1:], strict=False
        ):
            assert later <= earlier


def test_after_work_index_zero_matches_power_curve() -> None:
    rng = np.random.default_rng(2)
    power = rng.uniform(0.0, 500.0, size=1200)
    durations = (1, 10, 60, 300)
    fresh = {point.duration_s: point.max_power for point in compute_power_curve(power, durations)}
    after_work = compute_power_curve_after_work(power, durations, step_kj=100)

    assert {point.duration_s for point in after_work} == set(fresh)
    for point in after_work:
        assert point.max_power_by_step[0] == pytest.approx(fresh[point.duration_s])


def test_after_work_window_must_start_after_threshold() -> None:
    effort_before = np.concatenate([np.full(30, 500.0), np.full(200, 100.0)])
    effort_after = np.concatenate([np.full(100, 100.0), np.full(30, 500.0)])
    duration = 10

    before = compute_power_curve_after_work(effort_before, (duration,), step_kj=20)[0]
    after = compute_power_curve_after_work(effort_after, (duration,), step_kj=20)[0]

    # 20 kJ is reached after the effort in the first ride, before it in the second.
    assert before.max_power_by_step[1] == pytest.approx(100.0)
    assert after.max_power_by_step[1] == pytest.approx(500.0)
