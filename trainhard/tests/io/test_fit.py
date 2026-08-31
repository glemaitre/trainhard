from __future__ import annotations

import gzip
from datetime import UTC, datetime

from trainhard.io import ParsedFit, is_fit_bytes, track_from_parsed

GPX = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<gpx version="1.1" creator="StravaGPX"><trk><name>Morning Ride</name>'
    b"</trk></gpx>"
)

# A FIT header is 12+ bytes with the ASCII marker ".FIT" at offset 8.
FIT = b"\x0e\x10\x8b\x08\x30\x00\x00\x00.FITrest-of-file"


def test_detects_plain_and_gzipped_fit() -> None:
    assert is_fit_bytes(FIT)
    assert is_fit_bytes(gzip.compress(FIT))


def test_rejects_gpx_that_trainingpeaks_serves_alongside_fit() -> None:
    assert not is_fit_bytes(GPX)
    assert not is_fit_bytes(gzip.compress(GPX))


def test_rejects_truncated_and_corrupt_input() -> None:
    assert not is_fit_bytes(b"")
    assert not is_fit_bytes(b"\x1f\x8b not really gzip")


def test_track_from_parsed_respects_max_points() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    records = [{"timestamp": start, "power": index} for index in range(11_610)]
    track = track_from_parsed(ParsedFit(records=records, start_time=start), max_points=2000)
    assert len(track.points) <= 2001
    assert track.points[0]["power"] == 0
    assert track.points[-1]["power"] == 11_609
