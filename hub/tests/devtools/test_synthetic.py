"""Unit tests for the synthetic activity generator. No Postgres needed."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from trainhard.analytics import (
    build_1hz_hr_series,
    build_1hz_power_series,
    compute_hr_curve,
    compute_power_curve,
    has_hr_data,
    has_power_data,
)
from trainhard.io import parse_activity_from_bytes
from trainhard_hub.devtools.synthetic import RideProfile, generate_gpx
from trainhard_hub.domain.workouts.templates import parse_block_layout

START = datetime(2026, 3, 12, 7, 0, tzinfo=timezone.utc)


def _profile(**overrides: object) -> RideProfile:
    base: dict[str, object] = {"name": "endurance", "duration_s": 600, "ftp_watts": 250.0}
    return RideProfile(**{**base, **overrides})  # type: ignore[arg-type]


def test_records_parse_one_per_second() -> None:
    profile = _profile()
    parsed = parse_activity_from_bytes(generate_gpx(profile, start=START, seed=1))

    assert len(parsed.records) == profile.duration_s
    assert parsed.session["total_ascent"] > 0
    times = [record["timestamp"] for record in parsed.records]
    assert times[0] == START
    assert all(later - earlier == timedelta(seconds=1) for earlier, later in zip(times, times[1:]))

    first, last = parsed.records[0], parsed.records[-1]
    assert first["position_lat"] == pytest.approx(last["position_lat"], abs=1e-6)
    assert first["position_long"] == pytest.approx(last["position_long"], abs=1e-6)


def test_power_curve_is_non_increasing_and_peaks_at_one_second() -> None:
    profile = _profile(duration_s=1800)
    parsed = parse_activity_from_bytes(generate_gpx(profile, start=START, seed=7))

    series = build_1hz_power_series(parsed.records, parsed.start_time)
    assert series.size == profile.duration_s
    curve = compute_power_curve(series)
    maxima = [point.max_power for point in curve]
    assert maxima == sorted(maxima, reverse=True)

    by_duration = {point.duration_s: point.max_power for point in curve}
    assert by_duration[1] > by_duration[1200]


def test_no_power_flag_gives_empty_power_curve() -> None:
    parsed = parse_activity_from_bytes(
        generate_gpx(_profile(include_power=False), start=START, seed=3)
    )

    assert not has_power_data(parsed.records)
    series = build_1hz_power_series(parsed.records, parsed.start_time)
    assert series.size == 0
    assert compute_power_curve(series) == []
    assert has_hr_data(parsed.records)


def test_no_heart_rate_flag_gives_empty_hr_curve() -> None:
    parsed = parse_activity_from_bytes(
        generate_gpx(_profile(include_heart_rate=False), start=START, seed=4)
    )

    assert not has_hr_data(parsed.records)
    series = build_1hz_hr_series(parsed.records, parsed.start_time)
    assert series.size == 0
    assert compute_hr_curve(series) == []
    assert has_power_data(parsed.records)


def test_same_seed_is_byte_identical() -> None:
    same = generate_gpx(_profile(), start=START, seed=11)
    again = generate_gpx(_profile(), start=START, seed=11)
    other = generate_gpx(_profile(), start=START, seed=12)

    assert same == again
    assert same != other
    # gzip MTIME must stay zero, or the bytes would depend on the wall clock.
    assert same[4:8] == b"\x00\x00\x00\x00"


def test_start_must_be_timezone_aware() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        generate_gpx(_profile(), start=datetime(2026, 3, 12, 7, 0), seed=1)


def test_interval_power_follows_the_layout() -> None:
    layout = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "repeat",
                    "count": 3,
                    "nodes": [
                        {
                            "type": "step",
                            "end": {"kind": "time", "duration_s": 60},
                            "power": {"basis": "map", "value": 1.0},
                            "cadence": None,
                        },
                        {
                            "type": "step",
                            "end": {"kind": "time", "duration_s": 120},
                            "power": {"basis": "map", "value": 0.6},
                            "cadence": None,
                        },
                    ],
                }
            ],
            "duration_behavior": "fill",
        }
    )
    profile = _profile(
        name="intervals", duration_s=660, lead_in_s=120, map_watts=300.0, block_layout=layout
    )
    parsed = parse_activity_from_bytes(generate_gpx(profile, start=START, seed=5))
    series = build_1hz_power_series(parsed.records, parsed.start_time)

    # First work step is 60 s at 100% MAP, starting after the lead-in.
    assert series[120:180].mean() == pytest.approx(300.0, rel=0.05)
    # Second step is the 60% MAP recovery.
    assert series[180:240].mean() == pytest.approx(180.0, rel=0.05)
    # The lead-in sits below the work step.
    assert series[:120].mean() < 250.0
