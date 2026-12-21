trainhard
=========

Parse FIT and GPX activity files and compute endurance statistics
(power-duration curves, heart-rate curves, MAP/FTP, and PMC).

This package has **no** FastAPI, database, or TrainingPeaks dependency.
The coach hub that stores workouts is a separate install, ``trainhard-hub``,
in the same repository.

Installation
------------

From this repository::

   pip install ./trainhard

In the pixi workspace the library is already an editable dependency.
Runtime requirements are ``fitparse``, ``numpy``, and ``pandas`` only.

Quick start
-----------

.. code-block:: python

   from pathlib import Path

   from trainhard import parse_activity, compute_power_curve, compute_pmc
   from trainhard.analytics import build_1hz_power_series

   parsed = parse_activity(Path("ride.fit").read_bytes())
   power = build_1hz_power_series(parsed.records, parsed.start_time)
   curve = compute_power_curve(power)

``parse_activity`` accepts FIT or GPX bytes (optionally gzip-compressed) and
returns a common ``ParsedFit`` shape (session, laps, records).

Public surface
--------------

* ``trainhard.parse_activity`` / ``trainhard.io`` — sniff and parse device files
* ``trainhard.compute_power_curve`` / ``trainhard.analytics`` — MMP histograms,
  MAP, FTP, heart-rate curves, Banister PMC

Names listed in each package ``__all__`` are the supported API. Modules
prefixed with ``_`` are private.

Documentation
-------------

Sphinx (numpydoc + example gallery)::

   pixi run docs

HTML is written to ``trainhard/doc/_build/html``. Tests (no database)::

   pixi run test-lib
