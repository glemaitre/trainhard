"""Format-agnostic entry point for device files.

TrainingPeaks returns whatever the athlete uploaded — FIT from head units, GPX
from phone apps and Strava exports — so callers sniff here rather than assuming
a format.
"""

from __future__ import annotations

from trainhard.infrastructure.fit import (
    ParsedFit,
    ParsedTrack,
    is_fit_bytes,
    parse_fit_full_from_bytes,
    track_from_parsed,
)
from trainhard.infrastructure.gpx import parse_gpx_full_from_bytes


def parse_activity_from_bytes(data: bytes) -> ParsedFit:
    """Parse FIT or GPX bytes (optionally gzipped) into the common shape."""
    if is_fit_bytes(data):
        return parse_fit_full_from_bytes(data)
    return parse_gpx_full_from_bytes(data)


def parse_activity_track_from_bytes(
    data: bytes, *, max_points: int = 2000
) -> ParsedTrack:
    """Subsample a FIT or GPX file into map/chart-ready points."""
    return track_from_parsed(parse_activity_from_bytes(data), max_points=max_points)
