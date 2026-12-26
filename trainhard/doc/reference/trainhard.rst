trainhard
=========

Version
-------

.. py:data:: trainhard.__version__

   Package version string from installed metadata or the VERSION.txt fallback
   (0.1.dev0 in the source tree).

Parsing
-------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.parse_activity

The alias :func:`trainhard.parse_activity_from_bytes <trainhard.parse_activity>`
links to the same canonical page.

Power curve and thresholds
--------------------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.compute_power_curve
   trainhard.compute_power_curve_after_work

Heart-rate curve
----------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.compute_hr_curve

PMC
---

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.compute_pmc

Alignment
---------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.align_series
   trainhard.align_elastic_segments

Window summaries
----------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.summarize_windows
