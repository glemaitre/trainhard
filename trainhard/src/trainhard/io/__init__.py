"""Parse FIT and GPX activity files into a common in-memory shape."""

from trainhard.io._activity import parse_activity_from_bytes, parse_activity_track_from_bytes
from trainhard.io._fit import (
    ParsedFit,
    ParsedRide,
    ParsedTrack,
    decompress_if_gzip,
    is_fit_bytes,
    parse_fit,
    parse_fit_full,
    parse_fit_full_from_bytes,
    parse_track,
    parse_track_from_bytes,
    track_from_parsed,
)
from trainhard.io._gpx import parse_gpx_full_from_bytes

parse_activity = parse_activity_from_bytes

__all__ = [
    "ParsedFit",
    "ParsedRide",
    "ParsedTrack",
    "decompress_if_gzip",
    "is_fit_bytes",
    "parse_activity",
    "parse_activity_from_bytes",
    "parse_activity_track_from_bytes",
    "parse_fit",
    "parse_fit_full",
    "parse_fit_full_from_bytes",
    "parse_gpx_full_from_bytes",
    "parse_track",
    "parse_track_from_bytes",
    "track_from_parsed",
]
