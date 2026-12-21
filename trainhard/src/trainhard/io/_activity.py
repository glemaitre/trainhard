"""Format-agnostic entry point for device files.

TrainingPeaks returns whatever the athlete uploaded — FIT from head units, GPX
from phone apps and Strava exports — so callers sniff here rather than assuming
a format.
"""

from __future__ import annotations

from trainhard.io._fit import (
    ParsedFit,
    ParsedTrack,
    is_fit_bytes,
    parse_fit_full_from_bytes,
    track_from_parsed,
)
from trainhard.io._gpx import parse_gpx_full_from_bytes


def parse_activity_from_bytes(data: bytes) -> ParsedFit:
    """Parse FIT or GPX bytes (optionally gzipped) into a common shape.

    Parameters
    ----------
    data : bytes
        Raw file contents. Gzip-compressed payloads are accepted.

    Returns
    -------
    ParsedFit
        Session, laps, and records. GPX files have an empty ``laps`` list.

    Examples
    --------
    >>> from trainhard import parse_activity
    >>> parsed = parse_activity(b"not a real file")  # doctest: +SKIP
    """
    if is_fit_bytes(data):
        return parse_fit_full_from_bytes(data)
    return parse_gpx_full_from_bytes(data)


def parse_activity_track_from_bytes(data: bytes, *, max_points: int = 2000) -> ParsedTrack:
    """Subsample a FIT or GPX file into map/chart-ready points."""
    return track_from_parsed(parse_activity_from_bytes(data), max_points=max_points)
