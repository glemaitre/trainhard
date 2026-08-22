from __future__ import annotations

import gzip
from datetime import datetime

import pytest

from trainhard.infrastructure.activity import (
    parse_activity_from_bytes,
    parse_activity_track_from_bytes,
)
from trainhard.infrastructure.gpx import parse_gpx_full_from_bytes

# Two points ~157 m apart (0.001 deg of longitude at ~45 N), 10 s apart.
GPX = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="StravaGPX"
     xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
  <trk>
    <name>Morning Ride</name>
    <type>cycling</type>
    <trkseg>
      <trkpt lat="45.000000" lon="5.000000">
        <ele>100.0</ele>
        <time>2021-06-12T09:15:32Z</time>
        <extensions><gpxtpx:TrackPointExtension>
          <gpxtpx:hr>120</gpxtpx:hr><gpxtpx:cad>85</gpxtpx:cad>
        </gpxtpx:TrackPointExtension></extensions>
      </trkpt>
      <trkpt lat="45.000000" lon="5.001000">
        <ele>110.0</ele>
        <time>2021-06-12T09:15:42Z</time>
        <extensions><gpxtpx:TrackPointExtension>
          <gpxtpx:hr>140</gpxtpx:hr><gpxtpx:cad>90</gpxtpx:cad>
        </gpxtpx:TrackPointExtension></extensions>
      </trkpt>
    </trkseg>
  </trk>
</gpx>
"""


def test_reads_points_positions_and_extensions() -> None:
    parsed = parse_gpx_full_from_bytes(GPX)

    assert len(parsed.records) == 2
    first, second = parsed.records
    assert first["position_lat"] == 45.0
    assert first["position_long"] == 5.0
    assert first["altitude"] == 100.0
    assert first["heart_rate"] == 120.0
    assert first["cadence"] == 85.0
    assert isinstance(first["timestamp"], datetime)
    assert parsed.start_time == first["timestamp"]
    # GPX has no lap structure.
    assert parsed.laps == []
    # Distance accumulates from the GPS fixes; ~0.001 deg lon at 45 N is ~79 m.
    assert second["distance"] == pytest.approx(78.7, abs=1.0)
    assert second["speed"] == pytest.approx(second["distance"] / 10.0, abs=0.1)


def test_session_summary_is_json_safe_and_populated() -> None:
    session = parse_gpx_full_from_bytes(GPX).session

    assert isinstance(session["start_time"], str)
    assert session["total_elapsed_time"] == 10.0
    assert session["total_distance"] == pytest.approx(78.7, abs=1.0)
    assert session["max_heart_rate"] == 140.0
    assert session["avg_heart_rate"] == 130.0
    assert session["total_ascent"] == pytest.approx(10.0)
    assert session["total_descent"] is None
    assert session["sport"] == "cycling"
    # No power in this file, so the power curve stays empty downstream.
    assert session["avg_power"] is None


def test_gzipped_gpx_is_accepted() -> None:
    assert parse_gpx_full_from_bytes(gzip.compress(GPX)).records


def test_rejects_gpx_without_track_points() -> None:
    empty = b'<?xml version="1.0"?><gpx version="1.1"><wpt lat="1" lon="2"/></gpx>'
    with pytest.raises(ValueError, match="no track points"):
        parse_gpx_full_from_bytes(empty)


def test_dispatcher_routes_gpx_and_builds_a_track() -> None:
    assert parse_activity_from_bytes(gzip.compress(GPX)).records

    track = parse_activity_track_from_bytes(GPX)
    assert track.has_gps is True
    assert track.bounds == {
        "min_lat": 45.0,
        "max_lat": 45.0,
        "min_lng": 5.0,
        "max_lng": 5.001,
    }
    assert [p["t"] for p in track.points] == [0.0, 10.0]
    assert track.points[1]["hr"] == 140.0
