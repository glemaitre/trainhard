"""
Parse a GPX activity
====================

``parse_activity`` sniffs FIT vs GPX and returns a common ``ParsedFit`` shape.
"""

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

parsed = parse_activity(GPX)
print(len(parsed.records), "points")
print("distance m:", parsed.records[-1]["distance"])
print("elapsed s:", parsed.session["total_elapsed_time"])
