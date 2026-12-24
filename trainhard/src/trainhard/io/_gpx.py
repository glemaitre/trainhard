"""GPX parsing — TrainingPeaks serves GPX uploads from the same endpoint as FIT.

Track points are mapped onto the same ``ParsedFit`` shape the FIT parser
produces, so rides, tracks and power curves are built by the existing code.
GPX carries no lap structure, so ``laps`` is always empty.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from trainhard.io._fit import ParsedFit, decompress_if_gzip

#: Mean Earth radius in meters, used for haversine distance between GPS fixes.
EARTH_RADIUS_M = 6_371_000.0

# Elevation deltas below this are GPS noise rather than real climbing.
_ASCENT_THRESHOLD_M = 1.0

# Garmin/Strava spell the same sample different ways across extension schemas.
_SAMPLE_TAGS = {
    "ele": "altitude",
    "hr": "heart_rate",
    "heartrate": "heart_rate",
    "cad": "cadence",
    "cadence": "cadence",
    "atemp": "temperature",
    "temp": "temperature",
    "power": "power",
    "powerinwatts": "power",
}


def _local(tag: str) -> str:
    """Strip the XML namespace so we match on element name alone."""
    return tag.rsplit("}", 1)[-1]


def _as_float(text: str | None) -> float | None:
    if text is None:
        return None
    try:
        return float(text.strip())
    except (TypeError, ValueError):
        return None


def _as_time(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.strip())
    except ValueError:
        return None


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_phi = p2 - p1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def _read_point(trkpt: ET.Element) -> dict[str, Any]:
    record: dict[str, Any] = {
        "position_lat": _as_float(trkpt.get("lat")),
        "position_long": _as_float(trkpt.get("lon")),
    }
    for node in trkpt.iter():
        if node is trkpt:
            continue
        name = _local(node.tag).lower()
        if name == "time":
            record["timestamp"] = _as_time(node.text)
        elif name in _SAMPLE_TAGS:
            value = _as_float(node.text)
            if value is not None:
                record[_SAMPLE_TAGS[name]] = value
    return record


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _summarise(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a FIT-style `session` dict. Values must stay JSON-safe."""
    speeds = [r["speed"] for r in records if r.get("speed") is not None]
    powers = [r["power"] for r in records if r.get("power") is not None]
    hrs = [r["heart_rate"] for r in records if r.get("heart_rate") is not None]
    cadences = [r["cadence"] for r in records if r.get("cadence") is not None]

    times = [r["timestamp"] for r in records if isinstance(r.get("timestamp"), datetime)]
    elapsed = (times[-1] - times[0]).total_seconds() if len(times) > 1 else None
    distance = records[-1].get("distance") if records else None

    ascent = descent = 0.0
    previous: float | None = None
    for record in records:
        altitude = record.get("altitude")
        if altitude is None:
            continue
        if previous is not None:
            delta = altitude - previous
            if delta >= _ASCENT_THRESHOLD_M:
                ascent += delta
                previous = altitude
            elif delta <= -_ASCENT_THRESHOLD_M:
                descent += -delta
                previous = altitude
        else:
            previous = altitude

    session: dict[str, Any] = {
        "start_time": times[0].isoformat() if times else None,
        "total_elapsed_time": elapsed,
        "total_timer_time": elapsed,
        "total_distance": distance,
        "avg_speed": (distance / elapsed) if distance and elapsed else _mean(speeds),
        "max_speed": max(speeds) if speeds else None,
        "avg_heart_rate": _mean(hrs),
        "max_heart_rate": max(hrs) if hrs else None,
        "avg_power": _mean(powers),
        "max_power": max(powers) if powers else None,
        "avg_cadence": _mean(cadences),
        "max_cadence": max(cadences) if cadences else None,
        "total_ascent": ascent or None,
        "total_descent": descent or None,
    }
    return session


def parse_gpx_full_from_bytes(data: bytes) -> ParsedFit:
    """Parse GPX bytes into the common parsed-workout representation.

    Convert track points to FIT-style record fields and derive cumulative
    distance and instantaneous speed from consecutive GPS fixes because GPX
    stores neither. Summarize elapsed time, distance, speed, heart rate, power,
    cadence, ascent, and descent in the session dictionary. GPX has no lap
    structure, so the returned laps list is empty.

    Parameters
    ----------
    data : bytes
        Raw or gzip-compressed GPX workout-file contents.

    Returns
    -------
    ParsedFit
        GPX session summary, an empty laps list, track-point records, and the
        first valid track-point timestamp.

    Raises
    ------
    OSError
        If the gzip header is present but the compressed data is invalid.
    EOFError
        If the gzip data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.
    ValueError
        If the GPX document contains no track points.
    xml.etree.ElementTree.ParseError
        If the input is not well-formed XML.

    Examples
    --------
    >>> from trainhard.io import parse_gpx_full_from_bytes
    >>> gpx_bytes = (
    ...     b"<gpx><trk><trkseg><trkpt lat='45' lon='5'/></trkseg></trk></gpx>"
    ... )
    >>> parsed = parse_gpx_full_from_bytes(gpx_bytes)
    >>> parsed.records[0]["position_lat"], parsed.records[0]["distance"]
    (45.0, 0.0)
    >>> parsed.laps
    []
    """
    root = ET.fromstring(decompress_if_gzip(data))

    records: list[dict[str, Any]] = []
    for node in root.iter():
        if _local(node.tag) == "trkpt":
            records.append(_read_point(node))
    if not records:
        raise ValueError("GPX file contains no track points")

    distance = 0.0
    previous: dict[str, Any] | None = None
    for record in records:
        lat, lon = record.get("position_lat"), record.get("position_long")
        if previous is not None and lat is not None and lon is not None:
            prev_lat, prev_lon = previous["position_lat"], previous["position_long"]
            if prev_lat is not None and prev_lon is not None:
                step = _haversine_m(prev_lat, prev_lon, lat, lon)
                distance += step
                start, end = previous.get("timestamp"), record.get("timestamp")
                if isinstance(start, datetime) and isinstance(end, datetime):
                    seconds = (end - start).total_seconds()
                    if seconds > 0:
                        record["speed"] = step / seconds
        record["distance"] = distance
        previous = record

    sport = next(
        (node.text for node in root.iter() if _local(node.tag) == "type" and node.text),
        None,
    )
    session = _summarise(records)
    if sport:
        session["sport"] = sport.strip()

    start_time = next(
        (r["timestamp"] for r in records if isinstance(r.get("timestamp"), datetime)),
        None,
    )
    return ParsedFit(session=session, laps=[], records=records, start_time=start_time)
