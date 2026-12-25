"""Build the chart-ready track cached on a ride."""

from __future__ import annotations

import math
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from threading import Lock
from typing import Any

from trainhard.io import ParsedFit, parse_activity_from_bytes, track_from_parsed

DEFAULT_TRACK_MAX_POINTS = 2000
_TRACK_METRICS = ("alt", "speed", "power", "hr", "cadence", "temp")
_parse_pool: ProcessPoolExecutor | None = None
_parse_pool_lock = Lock()


def _new_parse_pool() -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("forkserver"))


def _get_parse_pool() -> ProcessPoolExecutor:
    global _parse_pool
    with _parse_pool_lock:
        if _parse_pool is None:
            _parse_pool = _new_parse_pool()
        return _parse_pool


def _restart_parse_pool(broken: ProcessPoolExecutor) -> ProcessPoolExecutor:
    global _parse_pool
    with _parse_pool_lock:
        if _parse_pool is broken:
            broken.shutdown(wait=False, cancel_futures=True)
            _parse_pool = _new_parse_pool()
        assert _parse_pool is not None
        return _parse_pool


def parse_activity_in_process(data: bytes) -> ParsedFit:
    """Parse a fallback workout file without holding the API process's GIL."""
    pool = _get_parse_pool()
    try:
        return pool.submit(parse_activity_from_bytes, data).result()
    except BrokenProcessPool:
        pool = _restart_parse_pool(pool)
        return pool.submit(parse_activity_from_bytes, data).result()


def _finite_json(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, list):
        return [_finite_json(item) for item in value]
    if isinstance(value, dict):
        return {key: _finite_json(item) for key, item in value.items()}
    return value


def build_track_data(
    parsed: ParsedFit, *, max_points: int = DEFAULT_TRACK_MAX_POINTS
) -> dict[str, Any]:
    """Downsample a parsed workout file into the JSON-safe track representation."""
    track = track_from_parsed(parsed, max_points=max_points)
    points = _finite_json(track.points)
    bounds = _finite_json(track.bounds)
    if bounds is not None and any(value is None for value in bounds.values()):
        bounds = None
    available = [
        metric
        for metric in _TRACK_METRICS
        if any(point.get(metric) is not None for point in points)
    ]
    return {
        "points": points,
        "laps": _finite_json(track.laps),
        "has_gps": any(
            point.get("lat") is not None and point.get("lng") is not None for point in points
        ),
        "bounds": bounds,
        "available_metrics": available,
    }
