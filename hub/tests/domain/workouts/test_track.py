from __future__ import annotations

import json
from concurrent.futures.process import BrokenProcessPool
from datetime import UTC, datetime
from unittest.mock import ANY, Mock

import pytest
from trainhard.io import ParsedFit, parse_activity_from_bytes
from trainhard_hub.domain.workouts import track as track_module


def test_parse_activity_recreates_broken_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = Mock()
    broken.submit.return_value.result.side_effect = BrokenProcessPool()
    healthy = Mock()
    parsed = ParsedFit()
    healthy.submit.return_value.result.return_value = parsed
    factory = Mock(return_value=healthy)
    monkeypatch.setattr(track_module, "_parse_pool", broken)
    monkeypatch.setattr(track_module, "ProcessPoolExecutor", factory)

    assert track_module.parse_activity_in_process(b"fit") is parsed

    broken.shutdown.assert_called_once_with(wait=False, cancel_futures=True)
    factory.assert_called_once_with(max_workers=1, mp_context=ANY)
    healthy.submit.assert_called_once_with(parse_activity_from_bytes, b"fit")


def test_build_track_data_maps_non_finite_floats_to_none() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    parsed = ParsedFit(
        records=[
            {
                "timestamp": start,
                "position_lat": float("nan"),
                "position_long": 5.0,
                "distance": float("inf"),
                "enhanced_altitude": float("inf"),
                "enhanced_speed": float("-inf"),
                "power": float("nan"),
                "heart_rate": float("inf"),
                "cadence": float("-inf"),
                "temperature": float("nan"),
            }
        ],
        laps=[
            {
                "start_time": start.isoformat(),
                "total_elapsed_time": float("nan"),
                "total_distance": float("inf"),
            }
        ],
        start_time=start,
    )

    data = track_module.build_track_data(parsed)

    point = data["points"][0]
    for metric in ("d", "alt", "speed", "power", "hr", "cadence", "temp", "lat"):
        assert point[metric] is None
    assert data["laps"][0]["duration_s"] is None
    assert data["laps"][0]["end_t"] is None
    assert data["laps"][0]["distance_m"] is None
    assert data["bounds"] is None
    assert data["has_gps"] is False
    assert data["available_metrics"] == []
    json.dumps(data, allow_nan=False)
