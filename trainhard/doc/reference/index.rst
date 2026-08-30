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
   trainhard.analytics.compute_map
   trainhard.analytics.compute_ftp
   trainhard.analytics.build_1hz_power_series
   trainhard.analytics.build_1hz_hr_series
   trainhard.analytics.PowerCurvePoint
   trainhard.analytics.HrCurvePoint
   trainhard.analytics.PmcPoint
