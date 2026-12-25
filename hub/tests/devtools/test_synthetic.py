"""Unit tests for the synthetic activity generator. No Postgres needed."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from trainhard.analytics import (
    build_1hz_cadence_series,
    build_1hz_hr_series,
    build_1hz_power_series,
    compute_hr_curve,
    compute_power_curve,
    has_hr_data,
    has_power_data,
)
from trainhard.io import parse_activity_from_bytes
from trainhard_hub.devtools.synthetic import RideProfile, generate_gpx
from trainhard_hub.domain.workouts.templates import BlockLayout, parse_block_layout

START = datetime(2026, 3, 12, 7, 0, tzinfo=UTC)


def _profile(**overrides: object) -> RideProfile:
    base: dict[str, object] = {"name": "endurance", "duration_s": 600, "ftp_watts": 250.0}
    return RideProfile(**{**base, **overrides})  # type: ignore[arg-type]


def _repeat_layout() -> BlockLayout:
    """Three 60 s MAP work steps, each followed by a 120 s MAP recovery."""
    return parse_block_layout(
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


def _repeat_profile(**overrides: object) -> RideProfile:
    base: dict[str, object] = {
        "name": "intervals",
        "duration_s": 660,
        "ftp_watts": 250.0,
        "lead_in_s": 120,
        "map_watts": 300.0,
        "block_layout": _repeat_layout(),
    }
    return RideProfile(**{**base, **overrides})  # type: ignore[arg-type]


def test_records_parse_one_per_second() -> None:
    profile = _profile(duration_s=3600)
    parsed = parse_activity_from_bytes(generate_gpx(profile, start=START, seed=1))

    assert len(parsed.records) == profile.duration_s
    # The 45 m / 9 km and 18 m / 3.1 km climbs give about 316 m over 26 km.
    ascent = parsed.session["total_ascent"] or 0.0
    assert 200.0 <= ascent <= 500.0
    times = [record["timestamp"] for record in parsed.records]
    assert times[0] == START
    assert all(
        later - earlier == timedelta(seconds=1)
        for earlier, later in zip(times, times[1:], strict=False)
    )

    first, last = parsed.records[0], parsed.records[-1]
    assert first["position_lat"] == pytest.approx(last["position_lat"], abs=1e-6)
    assert first["position_long"] == pytest.approx(last["position_long"], abs=1e-6)


@pytest.mark.parametrize("duration_s", [1, 2, 30, 31])
def test_short_rides_keep_one_record_per_second(duration_s: int) -> None:
    parsed = parse_activity_from_bytes(
        generate_gpx(_profile(duration_s=duration_s), start=START, seed=1)
    )

    assert len(parsed.records) == duration_s


def test_power_curve_integer_multiple_durations_are_non_increasing() -> None:
    profile = _profile(duration_s=1800)
    parsed = parse_activity_from_bytes(generate_gpx(profile, start=START, seed=7))

    series = build_1hz_power_series(parsed.records, parsed.start_time)
    assert series.size == profile.duration_s
    curve = compute_power_curve(series)
    by_duration = {point.duration_s: point.max_power for point in curve}
    for d1 in by_duration:
        for d2 in by_duration:
            if d2 % d1 == 0:
                assert by_duration[d2] <= by_duration[d1] + 1e-9

    assert by_duration[1] > by_duration[1200]


def test_sprint_peak_is_clearly_above_its_base() -> None:
    profile = _profile(name="sprints", duration_s=600)
    parsed = parse_activity_from_bytes(generate_gpx(profile, start=START, seed=7))
    series = build_1hz_power_series(parsed.records, parsed.start_time)

    curve = compute_power_curve(series)
    peak_5s = next(point.max_power for point in curve if point.duration_s == 5)
    assert peak_5s > 2.0 * profile.ftp_watts


def test_recovery_mean_power_is_below_endurance() -> None:
    recovery = parse_activity_from_bytes(
        generate_gpx(_profile(name="recovery"), start=START, seed=7)
    )
    endurance = parse_activity_from_bytes(generate_gpx(_profile(), start=START, seed=7))
    recovery_power = build_1hz_power_series(recovery.records, recovery.start_time)
    endurance_power = build_1hz_power_series(endurance.records, endurance.start_time)

    assert recovery_power.mean() < endurance_power.mean()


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


def test_non_utc_start_preserves_the_instant_and_uses_utc() -> None:
    start = datetime(2026, 3, 12, 9, 0, tzinfo=timezone(timedelta(hours=2)))
    parsed = parse_activity_from_bytes(generate_gpx(_profile(), start=start, seed=1))
    times = [record["timestamp"] for record in parsed.records]

    assert times[0] == start
    assert times[0] == START
    assert all(timestamp.tzinfo == UTC for timestamp in times)


def test_interval_power_follows_the_layout() -> None:
    parsed = parse_activity_from_bytes(generate_gpx(_repeat_profile(), start=START, seed=5))
    series = build_1hz_power_series(parsed.records, parsed.start_time)

    # First work step is 60 s at 100% MAP, starting after the lead-in.
    assert series[120:180].mean() == pytest.approx(300.0, rel=0.05)
    # Second step is the 60% MAP recovery.
    assert series[180:240].mean() == pytest.approx(180.0, rel=0.05)
    # The lead-in sits below the work step.
    assert series[:120].mean() < 250.0


def test_cadence_is_correlated_with_effort() -> None:
    parsed = parse_activity_from_bytes(generate_gpx(_repeat_profile(), start=START, seed=8))
    cadence = build_1hz_cadence_series(parsed.records, parsed.start_time)

    assert cadence.size == 660
    work = cadence[120:180].mean()
    recovery = cadence[180:240].mean()
    assert work > recovery + 3.0


def _heart_rate_profile() -> RideProfile:
    layout = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "step",
                    "end": {"kind": "time", "duration_s": 60},
                    "power": {"basis": "ftp", "value": 0.6},
                    "cadence": None,
                },
                {
                    "type": "step",
                    "end": {"kind": "time", "duration_s": 300},
                    "power": {"basis": "ftp", "value": 1.0},
                    "cadence": None,
                },
                {
                    "type": "step",
                    "end": {"kind": "time", "duration_s": 300},
                    "power": {"basis": "ftp", "value": 0.5},
                    "cadence": None,
                },
            ],
            "duration_behavior": "fill",
        }
    )
    return _profile(name="intervals", duration_s=660, lead_in_s=0, block_layout=layout)


def test_capped_heart_rate_settles_near_ninety_percent_at_ftp() -> None:
    layout = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "step",
                    "end": {"kind": "time", "duration_s": 1200},
                    "power": {"basis": "ftp", "value": 1.0},
                    "cadence": None,
                }
            ],
            "duration_behavior": "fill",
        }
    )
    profile = _profile(
        name="intervals",
        duration_s=1200,
        lead_in_s=0,
        block_layout=layout,
        hr_max_bpm=180.0,
    )
    parsed = parse_activity_from_bytes(generate_gpx(profile, start=START, seed=9))
    heart_rate = build_1hz_hr_series(parsed.records, parsed.start_time)

    assert heart_rate[-300:].mean() == pytest.approx(0.9 * 180.0, abs=2.0)


def test_heart_rate_lags_a_power_step() -> None:
    parsed = parse_activity_from_bytes(generate_gpx(_heart_rate_profile(), start=START, seed=9))
    heart_rate = build_1hz_hr_series(parsed.records, parsed.start_time)

    step_start = 60
    early = heart_rate[step_start + 1 : step_start + 6].mean()
    mid = heart_rate[step_start + 30 : step_start + 45].mean()
    late = heart_rate[step_start + 240 : step_start + 300].mean()
    # A few seconds after the step up, HR is still far from its steady value.
    assert early < mid - 15.0
    # It keeps rising for tens of seconds rather than jumping to the target.
    assert mid < late


def test_heart_rate_falls_slowly_after_a_power_step() -> None:
    parsed = parse_activity_from_bytes(generate_gpx(_heart_rate_profile(), start=START, seed=9))
    heart_rate = build_1hz_hr_series(parsed.records, parsed.start_time)

    step_down = 360
    early = heart_rate[step_down + 20 : step_down + 25].mean()
    late = heart_rate[step_down + 240 : step_down + 300].mean()
    # Twenty seconds after the step down, HR is still well above its recovered value.
    assert early > late + 20.0


@pytest.mark.parametrize(
    ("profile", "match"),
    [
        pytest.param(
            _repeat_profile(duration_s=150, lead_in_s=120),
            "lead_in_s",
            id="layout-longer-than-ride",
        ),
        pytest.param(_repeat_profile(map_watts=None), "map_watts", id="map-layout-without-map"),
        pytest.param(_profile(ftp_watts=0.0), "ftp_watts", id="zero-or-negative-ftp"),
        pytest.param(_profile(ftp_watts=-50.0), "ftp_watts", id="negative-ftp"),
        pytest.param(_profile(duration_s=0), "duration_s", id="zero-duration"),
        pytest.param(_profile(lead_in_s=-5), "lead_in_s", id="negative-lead-in"),
    ],
)
def test_invalid_profile_raises_value_error(profile: RideProfile, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        generate_gpx(profile, start=START, seed=1)
