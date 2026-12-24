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
    """Parse FIT or GPX bytes into a common in-memory representation.

    Detect FIT data by its header and send all other input to the GPX parser.
    Gzip-compressed workout files are decompressed by the selected parser. GPX
    track points are converted to FIT-style field names and have no laps.

    Parameters
    ----------
    data : bytes
        Raw FIT or GPX workout-file contents, optionally gzip-compressed.

    Returns
    -------
    ParsedFit
        Parsed session summary, laps, records, and start time. The ``laps``
        list is empty for GPX input.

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
    ValueError
        If GPX input contains no track points.
    xml.etree.ElementTree.ParseError
        If non-FIT input is not well-formed XML.

    Examples
    --------
    >>> from trainhard import parse_activity, parse_activity_from_bytes
    >>> gpx_bytes = (
    ...     b"<gpx><trk><trkseg><trkpt lat='45' lon='5'/></trkseg></trk></gpx>"
    ... )
    >>> parse_activity(gpx_bytes).records[0]["position_lat"]
    45.0
    >>> parse_activity_from_bytes(gpx_bytes).laps
    []
    """
    if is_fit_bytes(data):
        return parse_fit_full_from_bytes(data)
    return parse_gpx_full_from_bytes(data)


def parse_activity_track_from_bytes(data: bytes, *, max_points: int = 2000) -> ParsedTrack:
    """Convert FIT or GPX bytes to subsampled map and chart points.

    Parse the workout file with :func:`parse_activity_from_bytes` and retain at
    most approximately ``max_points`` records, including the final record.

    Parameters
    ----------
    data : bytes
        Raw FIT or GPX workout-file contents, optionally gzip-compressed.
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
    ValueError
        If GPX input contains no track points.
    xml.etree.ElementTree.ParseError
        If non-FIT input is not well-formed XML.

    Examples
    --------
    >>> from trainhard.io import parse_activity_track_from_bytes
    >>> gpx_bytes = (
    ...     b"<gpx><trk><trkseg><trkpt lat='45' lon='5'/></trkseg></trk></gpx>"
    ... )
    >>> track = parse_activity_track_from_bytes(gpx_bytes, max_points=500)
    >>> track.points[0]["lat"], track.points[0]["lng"], track.has_gps
    (45.0, 5.0, True)
    """
    return track_from_parsed(parse_activity_from_bytes(data), max_points=max_points)
