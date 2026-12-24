.. _activity_files_guide:

Activity files and the common shape
===================================

Parsing turns FIT or GPX bytes into one in-memory shape so that later analytics
do not need to know the source format. All data in this page and its figure are
synthetic.

Format detection and gzip
-------------------------

:func:`trainhard.parse_activity` is the canonical entry point;
:func:`trainhard.parse_activity_from_bytes <trainhard.parse_activity>` is its
alias. :func:`trainhard.io.is_fit_bytes` recognizes FIT by the ``.FIT`` marker
at byte offset 8 in the 12-byte header. It reads that header after decompression
when the first two bytes are the gzip magic number ``1f 8b``. Input without the
FIT marker goes to the GPX XML parser; this is FIT-versus-GPX dispatch, not
support for every activity format.

The selected parser decompresses gzip input before parsing. FIT parsing keeps
the first FIT ``session`` message, every ``lap`` message, and every ``record``
message in workout-file order. GPX parsing requires at least one track point.
Malformed XML, invalid FIT data, and broken gzip streams raise parser or
compression errors rather than returning an empty ride.

The common parsed shape
-----------------------

Both parsers return :class:`trainhard.io.ParsedFit`:

* ``session`` is a dictionary of ride-summary fields. FIT retains the fields
  supplied by ``fitparse``; GPX constructs a FIT-style summary.
* ``laps`` contains device-lap dictionaries in file order. GPX has no device-lap
  structure, so this list is always empty; detected intervals are a separate
  concept.
* ``records`` contains one flat dictionary per FIT record or GPX track point,
  using FIT-style names such as ``timestamp``, ``position_lat``, ``distance``,
  ``power``, and ``heart_rate``.
* ``start_time`` is the first usable FIT record timestamp or the first valid
  GPX track-point timestamp, and is ``None`` when no usable timestamp exists.

Distances and altitudes are meters, speeds are meters per second, power is
watts, heart rate is beats per minute, and cadence is revolutions per minute
when those fields are present. GPX power, heart rate, and cadence depend on
extensions in the input; the parser recognizes common extension tag names but
cannot invent channels that the workout file does not contain.

How GPX derives distance, speed, and time
-----------------------------------------

For consecutive fixes with valid coordinates, GPX distance uses the haversine
formula. With latitude :math:`\varphi` and longitude :math:`\lambda` in radians,

.. math::

   a = \sin^2\left(\frac{\Delta\varphi}{2}\right)
       + \cos(\varphi_1)\cos(\varphi_2)
         \sin^2\left(\frac{\Delta\lambda}{2}\right),
   \qquad
   d = 2R\arcsin\left(\sqrt{a}\right),

where :math:`R` is :math:`6{,}371{,}000` m. The parser adds each :math:`d` to
cumulative distance. It also derives instantaneous speed as :math:`d/\Delta t`
only when both timestamps are valid and :math:`\Delta t>0`; the first point has
no derived speed. GPS noise therefore accumulates in distance, and a pause
still counts in elapsed time.

Elapsed time and timer time are both the last valid timestamp minus the first.
Summary distance is the final cumulative distance. Average speed is distance
divided by elapsed time when both are non-zero, otherwise the mean of available
speed samples. Ascent and descent sum altitude changes of at least 1 m; smaller
changes do not move the comparison altitude.

.. plot::
   :caption: Synthetic GPX fixes parsed into cumulative distance and derived speed.
   :include-source:

   import matplotlib.pyplot as plt

   from trainhard import parse_activity

   gpx = b"""<gpx><trk><trkseg>
     <trkpt lat="45.0" lon="5.0"><time>2026-01-01T09:00:00Z</time></trkpt>
     <trkpt lat="45.0" lon="5.001"><time>2026-01-01T09:00:10Z</time></trkpt>
     <trkpt lat="45.001" lon="5.001"><time>2026-01-01T09:00:20Z</time></trkpt>
     <trkpt lat="45.001" lon="5.002"><time>2026-01-01T09:00:30Z</time></trkpt>
   </trkseg></trk></gpx>"""
   parsed = parse_activity(gpx)
   times = [10 * i for i in range(len(parsed.records))]
   distances = [record["distance"] for record in parsed.records]
   speeds = [record.get("speed") for record in parsed.records]

   fig, (distance_ax, speed_ax) = plt.subplots(2, 1, sharex=True, figsize=(7, 5))
   distance_ax.plot(times, distances, marker="o")
   distance_ax.set_ylabel("Cumulative distance (m)")
   speed_ax.plot(times, speeds, marker="o", color="C1")
   speed_ax.set(xlabel="Elapsed time (s)", ylabel="Speed (m/s)")
   fig.tight_layout()
   plt.show()

Track subsampling
-----------------

:func:`trainhard.io.parse_activity_track_from_bytes` parses the same bytes and
returns :class:`trainhard.io.ParsedTrack` for maps and charts. Its ``max_points``
default is 2000. For :math:`N` records and a positive target :math:`M`, it uses
stride :math:`\max(1,\lceil N/M\rceil)`, selects every stride-th record, and
appends the final record if selection omitted it. The result can therefore
contain :math:`M+1` points. Values below one disable subsampling.

Track points use short chart-field names (``t``, ``d``, ``alt``, ``lat``,
``lng``, ``speed``, ``power``, ``hr``, ``cadence``, and ``temp``), with missing
values set to ``None``. The result also carries lap boundaries, GPS bounds, a
``has_gps`` flag, and the start time. Subsampling is for display, not for curve
or threshold computation; those analytics use the full 1 Hz series.

See :doc:`/auto_examples/plot_parse_activity` for a runnable parsing example and
:doc:`/user_guide/one_hz_series` for the next transformation.

References
----------

* Roger W. Sinnott, "Virtues of the Haversine," *Sky and Telescope* 68(2),
  1984.
