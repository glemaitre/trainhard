Overview
========

``trainhard`` is a small scientific Python library. It parses endurance
activity files and computes ride-level statistics. It does **not** talk to
TrainingPeaks, Postgres, or FastAPI.

What it does
------------

* **Parse** FIT and GPX (plain or gzip) into a shared in-memory shape
  (``ParsedFit``: session dict, laps, records).
* **Resample** records to a 1 Hz series (power or heart rate).
* **Curves** — max mean power / HR over fixed durations, plus histograms for
  aggregation across rides.
* **Thresholds** — MAP (Pinot & Grappe) and FTP (field-test and critical-power
  models) from a power-duration record.
* **PMC** — CTL / ATL / TSB from a map of daily TSS.

What it does not do
-------------------

File editing/writing, workout templates, ingest, auth, and the HTTP SDK belong
to the hub package ``trainhard-hub`` in this repository. Use the library when
you already have bytes on disk or in memory.

Typical flow
------------

.. code-block:: python

   from trainhard import parse_activity, compute_power_curve, compute_pmc
   from trainhard.analytics import build_1hz_power_series

   parsed = parse_activity(raw_bytes)
   series = build_1hz_power_series(parsed.records, parsed.start_time)
   curve = compute_power_curve(series)
