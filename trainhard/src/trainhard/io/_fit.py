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
    """Store a complete parsed workout file.

    Hold the session summary, laps, and per-record samples produced by the FIT
    or GPX parser. Records are flat dictionaries with FIT-style keys such as
    ``timestamp``, ``position_lat``, ``position_long``, ``altitude``,
    ``enhanced_altitude``, ``speed``, ``enhanced_speed``, ``power``,
    ``heart_rate``, ``cadence``, ``temperature``, and ``distance``. FIT values
    retain the units supplied by ``fitparse``; GPX distances and altitudes are
    meters, speeds are meters per second, power is watts, heart rate is bpm,
    and cadence is rpm.

    Attributes
    ----------
    session : dict[str, Any]
        Session-summary fields. Times are seconds, distances are meters,
        speeds are meters per second, power is watts, and heart rate is bpm
        when those fields are present.
    laps : list[dict[str, Any]]
        Lap-summary dictionaries in workout-file order. Empty for GPX input.
    records : list[dict[str, Any]]
        Per-record sample dictionaries in workout-file order.
    start_time : datetime or None
        Timestamp of the first FIT record, or the first timestamped GPX track
        point. ``None`` when no usable timestamp is available.
    """

    session: dict[str, Any] = field(default_factory=dict)
    laps: list[dict[str, Any]] = field(default_factory=list)
    records: list[dict[str, Any]] = field(default_factory=list)
    start_time: datetime | None = None


@dataclass
class ParsedRide:
    """Store a FIT ride summary without per-record samples.

    Provide the smaller representation used by callers that need only session
    and lap data.

    Attributes
    ----------
    session : dict[str, Any]
        FIT session-summary fields, with units supplied by ``fitparse``.
    laps : list[dict[str, Any]]
        FIT lap-summary dictionaries in workout-file order.
    """

    session: dict[str, Any] = field(default_factory=dict)
    laps: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ParsedTrack:
    """Store subsampled ride points and map metadata.

    Contain the chart-ready representation shared by FIT and GPX tracks.

    Attributes
    ----------
    points : list[dict[str, Any]]
        Sample dictionaries. ``t`` is seconds from the start, ``d`` and ``alt``
        are meters, ``lat`` and ``lng`` are decimal degrees, ``speed`` is
        meters per second, ``power`` is watts, ``hr`` is bpm, ``cadence`` is
        rpm, and ``temp`` is degrees Celsius. Missing values are ``None``.
    laps : list[dict[str, Any]]
        Lap dictionaries with ``index`` as the zero-based lap number,
        ``start_t`` and ``end_t`` in seconds, ``duration_s`` in seconds, and
        ``distance_m`` in meters.
    has_gps : bool
        Whether at least one sampled point has both latitude and longitude.
    bounds : dict[str, float] or None
        Minimum and maximum latitude and longitude in decimal degrees, or
        ``None`` when no sampled point has a complete GPS position.
    start_time : datetime or None
        Start timestamp copied from the parsed workout file.
    """

    points: list[dict[str, Any]] = field(default_factory=list)
    laps: list[dict[str, Any]] = field(default_factory=list)
    has_gps: bool = False
    bounds: dict[str, float] | None = None
    start_time: datetime | None = None


def _is_gzip(buf: bytes) -> bool:
    return len(buf) >= 2 and buf[0] == 0x1F and buf[1] == 0x8B


def decompress_if_gzip(data: bytes) -> bytes:
    """Decompress gzip workout-file bytes when a gzip header is present.

    Return the input unchanged when its first two bytes are not the gzip magic
    number. TrainingPeaks may serve device files either compressed or raw.

    Parameters
    ----------
    data : bytes
        Raw or gzip-compressed workout-file contents.

    Returns
    -------
    bytes
        Decompressed contents, or the original bytes when not gzipped.

    Raises
    ------
    OSError
        If the gzip header is present but the compressed data is invalid.
    EOFError
        If the compressed data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.

    Examples
    --------
    >>> decompress_if_gzip(gzip.compress(b"workout")) == b"workout"
    True
    """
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
    """Return whether bytes contain a FIT workout file.

    Inspect the ASCII marker ``.FIT`` at offset 8 in the FIT header. Read the
    header after decompression when the gzip magic number is present. Callers
    must sniff the format because TrainingPeaks serves FIT, GPX, and TCX uploads
    through the same endpoint.

    Parameters
    ----------
    data : bytes
        Raw or gzip-compressed workout-file contents.

    Returns
    -------
    bool
        ``True`` when the FIT marker is present; ``False`` for other formats,
        short inputs, and gzip headers that raise ``OSError``.

    Raises
    ------
    EOFError
        If the gzip data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.

    Examples
    --------
    >>> is_fit_bytes(b"not a FIT file")
    False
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
    """Parse a complete FIT workout file from bytes.

    Read the first session message, every lap message, and every record message
    in one pass. Preserve record values as supplied by ``fitparse`` and use the
    first record timestamp as the start time.

    Parameters
    ----------
    data : bytes
        Raw or gzip-compressed FIT workout-file contents.

    Returns
    -------
    ParsedFit
        Session summary, laps, records, and the first record timestamp.

    Raises
    ------
    fitparse.FitParseError
        If the FIT data is invalid.
    OSError
        If the gzip header is present but the compressed data is invalid.
    EOFError
        If the gzip data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.

    Examples
    --------
    >>> from trainhard.io import parse_fit_full_from_bytes
    >>> fit_bytes = bytes.fromhex(
    ...     "0c1000000c0000002e46495440000014000107028400c8007c95"
    ... )
    >>> parsed = parse_fit_full_from_bytes(fit_bytes)
    >>> parsed.records
    [{'power': 200}]
    """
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
    """Parse a complete FIT workout file from a path.

    Read the file, decompress it when necessary, and extract the session,
    laps, and records in one pass.

    Parameters
    ----------
    path : pathlib.Path
        Path to a raw or gzip-compressed FIT workout file.

    Returns
    -------
    ParsedFit
        Session summary, laps, records, and the first record timestamp.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    fitparse.FitParseError
        If the FIT data is invalid.
    OSError
        If the gzip header is present but the compressed data is invalid.
    EOFError
        If the gzip data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.

    Examples
    --------
    Replace ``ride.fit`` with the path to your FIT file. To parse bytes instead,
    use :func:`parse_fit_full_from_bytes`.

    >>> parsed = parse_fit_full(Path("ride.fit"))  # doctest: +SKIP
    """
    return parse_fit_full_from_bytes(_load_bytes(path))


def parse_fit(path: Path) -> ParsedRide:
    """Parse only the session and lap summaries from a FIT file.

    Provide the compatibility representation used by the ingest pipeline for
    ride rows. Per-record samples are parsed and then discarded.

    Parameters
    ----------
    path : pathlib.Path
        Path to a raw or gzip-compressed FIT workout file.

    Returns
    -------
    ParsedRide
        Session summary and laps without per-record samples.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    fitparse.FitParseError
        If the FIT data is invalid.
    OSError
        If the gzip header is present but the compressed data is invalid.
    EOFError
        If the gzip data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.

    Examples
    --------
    Replace ``ride.fit`` with the path to your FIT file.

    >>> ride = parse_fit(Path("ride.fit"))  # doctest: +SKIP
    """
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
    """Convert FIT bytes to subsampled map and chart points.

    Parse all record and lap messages, then select evenly spaced records while
    always retaining the final record. Point timestamps are seconds from the
    first record and GPS positions are decimal degrees.

    Parameters
    ----------
    data : bytes
        Raw or gzip-compressed FIT workout-file contents.
    max_points : int, optional
        Target maximum number of points. Values less than one disable
        subsampling. Default is 2000.

    Returns
    -------
    ParsedTrack
        Subsampled points, lap boundaries, GPS bounds, and start time.

    Raises
    ------
    fitparse.FitParseError
        If the FIT data is invalid.
    OSError
        If the gzip header is present but the compressed data is invalid.
    EOFError
        If the gzip data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.

    Examples
    --------
    >>> from trainhard.io import parse_track_from_bytes
    >>> fit_bytes = bytes.fromhex(
    ...     "0c1000000c0000002e46495440000014000107028400c8007c95"
    ... )
    >>> track = parse_track_from_bytes(fit_bytes, max_points=500)
    >>> track.points[0]["power"], len(track.points)
    (200.0, 1)
    """
    return track_from_parsed(parse_fit_full_from_bytes(data), max_points=max_points)


def track_from_parsed(full: ParsedFit, *, max_points: int = 2000) -> ParsedTrack:
    """Convert a parsed workout file to subsampled map and chart points.

    Select evenly spaced records with a stride derived from ``max_points`` and
    always append the final record when sampling omitted it. Convert FIT
    semicircle coordinates to decimal degrees and compute elapsed times and lap
    boundaries relative to the first record. Return an empty track when the
    parsed workout file has no records.

    Parameters
    ----------
    full : ParsedFit
        Complete parsed workout file containing records and optional laps.
    max_points : int, optional
        Target maximum number of points. Values less than one disable
        subsampling. Default is 2000.

    Returns
    -------
    ParsedTrack
        Subsampled points, lap boundaries, GPS bounds, and start time. The
        point count can exceed ``max_points`` by one to include the final record.

    Examples
    --------
    >>> from trainhard.io import ParsedFit, track_from_parsed
    >>> full = ParsedFit(records=[{"power": 200}])
    >>> track = track_from_parsed(full, max_points=500)
    >>> track.points[0]["power"]
    200.0
    """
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
    """Convert a FIT workout file to subsampled map and chart points.

    Read and decompress the file, parse all record and lap messages, and select
    evenly spaced records. Point timestamps are seconds from the first record
    and GPS positions are decimal degrees.

    Parameters
    ----------
    path : pathlib.Path
        Path to a raw or gzip-compressed FIT workout file.
    max_points : int, optional
        Target maximum number of points. Values less than one disable
        subsampling. Default is 2000.

    Returns
    -------
    ParsedTrack
        Subsampled points, lap boundaries, GPS bounds, and start time.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    fitparse.FitParseError
        If the FIT data is invalid.
    OSError
        If the gzip header is present but the compressed data is invalid.
    EOFError
        If the gzip data ends prematurely.
    zlib.error
        If the gzip deflate data is invalid.

    Examples
    --------
    Replace ``ride.fit`` with the path to your FIT file. To parse bytes instead,
    use :func:`parse_track_from_bytes`.

    >>> track = parse_track(Path("ride.fit"), max_points=500)  # doctest: +SKIP
    """
    return parse_track_from_bytes(_load_bytes(path), max_points=max_points)
