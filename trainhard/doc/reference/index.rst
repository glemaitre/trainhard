API reference
=============

Parsing
-------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.parse_activity
   trainhard.io.parse_activity_from_bytes
   trainhard.io.parse_activity_track_from_bytes
   trainhard.io.parse_fit_full_from_bytes
   trainhard.io.parse_gpx_full_from_bytes
   trainhard.io.is_fit_bytes
   trainhard.io.ParsedFit
   trainhard.io.ParsedTrack

Analytics
---------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.compute_power_curve
   trainhard.compute_hr_curve
   trainhard.compute_pmc
   trainhard.align_series
   trainhard.align_elastic_segments
   trainhard.summarize_windows
   trainhard.analytics.compute_map
   trainhard.analytics.compute_ftp
   trainhard.analytics.normalized_power
   trainhard.analytics.align_elastic_segments
   trainhard.analytics.series_from_segments
   trainhard.analytics.build_1hz_power_series
   trainhard.analytics.build_1hz_hr_series
   trainhard.analytics.build_1hz_cadence_series
   trainhard.analytics.build_1hz_distance_series
   trainhard.analytics.build_1hz_altitude_series
   trainhard.analytics.SeriesAlignment
   trainhard.analytics.ElasticAlignment
   trainhard.analytics.WindowSummary
   trainhard.analytics.PowerCurvePoint
   trainhard.analytics.HrCurvePoint
   trainhard.analytics.PmcPoint
