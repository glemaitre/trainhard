"""FIT file parsing — session + laps + records from a .fit (or .fit.gz)."""

from __future__ import annotations

import gzip
import math
from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from fitparse import FitFile


@dataclass
class ParsedFit:
    """One-pass parse of a FIT file. Holds session + laps + records.

    `records` are flat dicts; the most useful keys per record are
    ``timestamp``, ``position_lat``, ``position_long``, ``altitude``,
    ``enhanced_altitude``, ``speed``, ``enhanced_speed``, ``power``,
    ``heart_rate``, ``cadence``, ``temperature``, ``distance``.
    """

    session: dict[str, Any] = field(default_factory=dict)
    laps: list[dict[str, Any]] = field(default_factory=list)
    records: list[dict[str, Any]] = field(default_factory=list)
    start_time: datetime | None = None


@dataclass
class ParsedRide:
    """Slim view of a FIT file: session summary plus laps, without records."""

    session: dict[str, Any] = field(default_factory=dict)
    laps: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ParsedTrack:
    """Per-record samples (subsampled) plus lap boundaries and map metadata."""

    points: list[dict[str, Any]] = field(default_factory=list)
    laps: list[dict[str, Any]] = field(default_factory=list)
    has_gps: bool = False
    bounds: dict[str, float] | None = None
    start_time: datetime | None = None


def _is_gzip(buf: bytes) -> bool:
    return len(buf) >= 2 and buf[0] == 0x1F and buf[1] == 0x8B


def decompress_if_gzip(data: bytes) -> bytes:
    """TrainingPeaks serves every device file gzipped."""
    return gzip.decompress(data) if _is_gzip(data) else data


def _load_bytes(path: Path) -> bytes:
    return decompress_if_gzip(path.read_bytes())


def _serialize_fields(message: Any) -> dict[str, Any]:
    """Flatten a fitparse DataMessage to a plain JSON-safe dict."""
    out: dict[str, Any] = {}
    for field_data in message:
        value = field_data.value
        if isinstance(value, (list, tuple)):
            value = list(value)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        out[field_data.name] = value
    return out


def is_fit_bytes(data: bytes) -> bool:
    """True when `data` (optionally gzipped) looks like a FIT file.

    TrainingPeaks serves whatever the athlete originally uploaded — GPX and TCX
    files come back from the same endpoint as FIT — so callers must sniff before
    parsing. FIT headers carry the ASCII marker ``.FIT`` at offset 8.
    """
    try:
        if _is_gzip(data):
            with gzip.GzipFile(fileobj=BytesIO(data)) as fh:
                head = fh.read(12)
        else:
            head = data[:12]
    except OSError:
        return False
    return head[8:12] == b".FIT"


def parse_fit_full_from_bytes(data: bytes) -> ParsedFit:
    """Parse session + laps + records from raw FIT bytes (optionally gzip-compressed)."""
    raw = decompress_if_gzip(data)
    fit = FitFile(BytesIO(raw))
    parsed = ParsedFit()

    for msg in fit.get_messages(["session", "lap", "record"]):
        name = msg.name
        if name == "session" and not parsed.session:
            parsed.session = _serialize_fields(msg)
        elif name == "lap":
            parsed.laps.append(_serialize_fields(msg))
        elif name == "record":
            rec: dict[str, Any] = {}
            for f in msg:
                rec[f.name] = f.value
            parsed.records.append(rec)

    for r in parsed.records:
        ts = r.get("timestamp")
        if isinstance(ts, datetime):
            parsed.start_time = ts
            break

    return parsed


def parse_fit_full(path: Path) -> ParsedFit:
    """Parse session + laps + records in a single pass through the file."""
    return parse_fit_full_from_bytes(_load_bytes(path))


def parse_fit(path: Path) -> ParsedRide:
    """Compatibility helper used by the ingest pipeline for the rides table."""
    full = parse_fit_full(path)
    return ParsedRide(session=full.session, laps=full.laps)


_SEMI_TO_DEG = 180.0 / (2**31)


def _to_degrees(value: Any) -> float | None:
    """Convert a FIT position field to degrees. Some files store semicircles."""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v * _SEMI_TO_DEG if abs(v) > 180.0 else v


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_track_from_bytes(data: bytes, *, max_points: int = 2000) -> ParsedTrack:
    """Read all `record` and `lap` messages from FIT bytes, subsample to `max_points`.

    Returns timestamps as seconds-from-start (`t`) and GPS as decimal degrees.
    """
    return track_from_parsed(parse_fit_full_from_bytes(data), max_points=max_points)


def track_from_parsed(full: ParsedFit, *, max_points: int = 2000) -> ParsedTrack:
    """Subsample an already-parsed activity into map/chart-ready points."""
    raw_records = full.records
    start_time = full.start_time

    if not raw_records:
        return ParsedTrack()

    stride = max(1, math.ceil(len(raw_records) / max_points)) if max_points > 0 else 1
    sampled = raw_records[::stride]
    if sampled and sampled[-1] is not raw_records[-1]:
        sampled.append(raw_records[-1])  # always include final point

    points: list[dict[str, Any]] = []
    min_lat = max_lat = min_lng = max_lng = None
    has_gps = False

    for r in sampled:
        ts = r.get("timestamp")
        t: float | None = None
        if isinstance(ts, datetime) and start_time is not None:
            t = (ts - start_time).total_seconds()

        lat = _to_degrees(r.get("position_lat"))
        lng = _to_degrees(r.get("position_long"))
        if lat is not None and lng is not None:
            has_gps = True
            if min_lat is None or lat < min_lat:
                min_lat = lat
            if max_lat is None or lat > max_lat:
                max_lat = lat
            if min_lng is None or lng < min_lng:
                min_lng = lng
            if max_lng is None or lng > max_lng:
                max_lng = lng

        points.append(
            {
                "t": t,
                "d": _safe_float(r.get("distance")),
                "lat": lat,
                "lng": lng,
                "alt": _safe_float(r.get("enhanced_altitude") or r.get("altitude")),
                "speed": _safe_float(r.get("enhanced_speed") or r.get("speed")),
                "power": _safe_float(r.get("power")),
                "hr": _safe_float(r.get("heart_rate")),
                "cadence": _safe_float(r.get("cadence")),
                "temp": _safe_float(r.get("temperature")),
            }
        )

    laps: list[dict[str, Any]] = []
    for i, lap_dict in enumerate(full.laps):
        lap_start_raw = lap_dict.get("start_time")
        lap_start_dt: datetime | None = None
        if isinstance(lap_start_raw, str):
            try:
                lap_start_dt = datetime.fromisoformat(lap_start_raw)
            except ValueError:
                lap_start_dt = None
        elapsed = _safe_float(lap_dict.get("total_elapsed_time")) or 0.0
        start_t: float | None = None
        if lap_start_dt is not None and start_time is not None:
            start_t = (lap_start_dt - start_time).total_seconds()
        end_t = (start_t + elapsed) if start_t is not None else None
        laps.append(
            {
                "index": i,
                "start_t": start_t,
                "end_t": end_t,
                "duration_s": elapsed,
                "distance_m": _safe_float(lap_dict.get("total_distance")),
            }
        )

    bounds: dict[str, float] | None = None
    if has_gps and None not in (min_lat, max_lat, min_lng, max_lng):
        bounds = {
            "min_lat": min_lat,  # type: ignore[dict-item]
            "max_lat": max_lat,  # type: ignore[dict-item]
            "min_lng": min_lng,  # type: ignore[dict-item]
            "max_lng": max_lng,  # type: ignore[dict-item]
        }

    return ParsedTrack(
        points=points,
        laps=laps,
        has_gps=has_gps,
        bounds=bounds,
        start_time=start_time,
    )


def parse_track(path: Path, *, max_points: int = 2000) -> ParsedTrack:
    """Read all `record` and `lap` messages, subsample to `max_points`.

    Returns timestamps as seconds-from-start (`t`) and GPS as decimal degrees.
    """
    return parse_track_from_bytes(_load_bytes(path), max_points=max_points)
