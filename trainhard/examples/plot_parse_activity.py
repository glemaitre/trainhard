"""
Parse a GPX ride
================

Learn how to parse a synthetic GPX workout file into the common ride
representation. Use :func:`trainhard.parse_activity` when the input bytes may be
FIT or GPX and later steps should not need to know which format they came from.
"""

# %%
# Define the workout file
# -----------------------
#
# This cell stores two GPS fixes ten seconds apart. It only creates the synthetic
# input; the next cell shows the parsed object.

import pandas as pd

from trainhard import parse_activity

GPX = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="example">
  <trk>
    <name>Easy spin</name>
    <trkseg>
      <trkpt lat="45.0" lon="5.0">
        <ele>100.0</ele>
        <time>2021-06-12T09:15:32Z</time>
      </trkpt>
      <trkpt lat="45.0" lon="5.001">
        <ele>110.0</ele>
        <time>2021-06-12T09:15:42Z</time>
      </trkpt>
    </trkseg>
  </trk>
</gpx>
"""

# %%
# Parse the bytes
# ---------------
#
# :func:`trainhard.parse_activity` detects the format and returns a
# :class:`trainhard.io.ParsedFit`. Its native representation contains the ride
# summary, laps, records, and start time. GPX has no device laps, so ``laps`` is
# empty.

parsed = parse_activity(GPX)
parsed

# %%
# Inspect the records
# -------------------
#
# The DataFrame has one row per GPS fix. Angles are in degrees, altitude and
# cumulative distance are in meters, and speed is in meters per second. The
# parser derives distance and speed from consecutive fixes, so the first speed
# is missing.

record_table = pd.DataFrame(parsed.records).rename(
    columns={
        "position_lat": "latitude_deg",
        "position_long": "longitude_deg",
        "altitude": "altitude_m",
        "distance": "distance_m",
        "speed": "speed_m_per_s",
    }
)
record_table[
    ["timestamp", "latitude_deg", "longitude_deg", "altitude_m", "distance_m", "speed_m_per_s"]
]

# %%
# Read the ride summary
# ---------------------
#
# This table collects the record count, elapsed time, distance, ascent, and lap
# count. Elapsed time comes from the timestamps; the parser derives distance and
# ascent from the GPS fixes. Zero laps is expected for GPX.

summary_table = pd.DataFrame(
    {
        "records": [len(parsed.records)],
        "elapsed_time_s": [parsed.session["total_elapsed_time"]],
        "distance_m": [round(parsed.session["total_distance"], 1)],
        "ascent_m": [parsed.session["total_ascent"]],
        "laps": [len(parsed.laps)],
    }
)
summary_table

# %%
# Conclusion
# ----------
#
# :func:`trainhard.parse_activity` returns the common
# :class:`trainhard.io.ParsedFit` shape for FIT and GPX workout files, so later
# parsing and 1 Hz series steps can share one input. See
# :doc:`/user_guide/activity_files` for format detection, derived GPX fields, and
# track subsampling.
