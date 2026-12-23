from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from trainhard.analytics import (
    build_1hz_altitude_series,
    normalized_power,
    summarize_windows,
)


def test_two_step_split_averages_power() -> None:
    power = np.concatenate([np.full(10, 100.0), np.full(10, 200.0)])
    rows = summarize_windows([(0, 10), (10, 20)], power=power)
    assert [(row.start_s, row.end_s) for row in rows] == [(0.0, 10.0), (10.0, 20.0)]
    assert [row.total_elapsed_time_s for row in rows] == [10.0, 10.0]
    assert [row.avg_power for row in rows] == [100.0, 200.0]
    assert [row.max_power for row in rows] == [100.0, 200.0]


def test_normalized_power_on_constant_effort() -> None:
    power = np.full(40, 200.0)
    (row,) = summarize_windows([(0, 40)], power=power)
    assert row.normalized_power == 200.0


def test_public_normalized_power_matches_window_summary() -> None:
    power = np.linspace(120.0, 260.0, 600)
    (row,) = summarize_windows([(0, 600)], power=power)
    assert normalized_power(power) == row.normalized_power
    assert normalized_power(np.full(20, 250.0)) is None


def test_short_window_normalized_power_is_none() -> None:
    (row,) = summarize_windows([(0, 20)], power=np.full(20, 250.0))
    assert row.normalized_power is None
    assert row.avg_power == 250.0


def test_ascent_ignores_sub_metre_steps() -> None:
    altitude = np.array([100.0, 100.4, 101.5, 101.2, 104.0])
    (row,) = summarize_windows([(0, 5)], altitude_m=altitude)
    np.testing.assert_allclose(row.total_ascent_m, 1.1 + 2.8)


def test_clip_skips_empty_and_trims_past_end() -> None:
    power = np.full(20, 90.0)
    rows = summarize_windows([(15, 25), (20, 30), (-2, 4)], power=power)
    assert [(row.start_s, row.end_s) for row in rows] == [(15.0, 20.0), (0.0, 4.0)]
    assert [row.total_elapsed_time_s for row in rows] == [5.0, 4.0]
    assert rows[0].avg_power == 90.0
    assert rows[1].avg_power == 90.0


def test_distance_speed_and_altitude_series() -> None:
    start = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)
    records = [
        {
            "timestamp": start + timedelta(seconds=t),
            "distance": float(t * 10),
            "altitude": 100.0 + t,
        }
        for t in range(5)
    ]
    alt = build_1hz_altitude_series(records, start)
    np.testing.assert_allclose(alt, [100.0, 101.0, 102.0, 103.0, 104.0])
    (row,) = summarize_windows(
        [(1, 4)],
        distance_m=[0.0, 10.0, 20.0, 30.0, 40.0],
        altitude_m=alt,
    )
    assert row.total_distance_m == 20.0
    assert row.avg_speed_mps == 20.0 / 3.0
    assert row.total_ascent_m == 2.0
