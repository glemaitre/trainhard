"""Build the chart-ready track cached on a ride."""

from __future__ import annotations

import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from trainhard.io import ParsedFit, track_from_parsed

DEFAULT_TRACK_MAX_POINTS = 2000
_TRACK_METRICS = ("alt", "speed", "power", "hr", "cadence", "temp")
_parse_pool = ProcessPoolExecutor(
    max_workers=1, mp_context=multiprocessing.get_context("forkserver")
)


def parse_activity_in_process(data: bytes) -> ParsedFit:
    """Parse a fallback workout file without holding the API process's GIL."""
    from trainhard.io import parse_activity_from_bytes

    return _parse_pool.submit(parse_activity_from_bytes, data).result()


def build_track_data(
    parsed: ParsedFit, *, max_points: int = DEFAULT_TRACK_MAX_POINTS
) -> dict[str, Any]:
    """Downsample a parsed workout file into the JSON-safe track representation."""
    track = track_from_parsed(parsed, max_points=max_points)
    available = [
        metric
        for metric in _TRACK_METRICS
        if any(point.get(metric) is not None for point in track.points)
    ]
    return {
        "points": track.points,
        "laps": track.laps,
        "has_gps": track.has_gps,
        "bounds": track.bounds,
        "available_metrics": available,
    }
