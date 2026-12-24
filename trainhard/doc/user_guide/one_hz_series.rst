.. _one_hz_series_guide:

1 Hz series and missing data
============================

The analytics use contiguous arrays with one sample per second, not irregular
device records. All builders round timestamps to the nearest second relative to
``start_time``, discard earlier records, sort by second, and keep the last valid
sample when several records round to the same second. The array starts at second
zero and ends at the last valid sample. No valid timestamped samples, or a
missing ``start_time``, produces an empty array. All data below are synthetic.

Fill rules by channel
---------------------

* **Power:** :func:`trainhard.analytics.build_1hz_power_series` accepts numeric
  ``power`` in watts. Its defaults are ``gap_fill_s=0``, ``fill_value=0.0``, and
  ``despike=True``: every gap becomes 0 W, then the Hampel filter runs.
* **Heart rate:** :func:`trainhard.analytics.build_1hz_hr_series` accepts
  ``heart_rate`` or ``hr`` from 40 through 230 bpm inclusive. It forward-fills at
  most :data:`trainhard.analytics.GAP_FILL_S` (5 s), then leaves the rest NaN.
* **Cadence:** :func:`trainhard.analytics.build_1hz_cadence_series` accepts
  ``cadence`` from 0 through :data:`trainhard.analytics.CADENCE_MAX_RPM`
  (250 rpm) inclusive. It forward-fills at most 5 s, then leaves the rest NaN.
* **Distance:** :func:`trainhard.analytics.build_1hz_distance_series` accepts
  finite cumulative ``distance`` in meters. It forward-fills at most 5 s, then
  leaves the rest NaN.
* **Altitude:** :func:`trainhard.analytics.build_1hz_altitude_series` accepts
  finite ``enhanced_altitude``, then ``altitude`` fallback, in meters. It
  forward-fills at most 5 s, then leaves the rest NaN.

A five-second limit fills five consecutive missing seconds, not six. Forward
filling cannot create a value before the first observation. A recorded zero is
a value, so coasting at 0 W or 0 rpm remains distinct from a missing sample.
Distance and altitude use finite values only; heart rate and cadence apply their
ranges before de-duplication.

Power intentionally differs from the other channels. Its default represents
"no power signal" as "no power" so rolling-mean curves remain defined. This can
underestimate a hard effort during a sensor dropout. Setting
``fill_value=None`` preserves unresolved gaps as NaN. A positive ``gap_fill_s``
first carries the last power forward for that many seconds and then applies
``fill_value`` to any remaining gaps. Set ``despike=False`` to isolate gap
filling from the default spike removal described in
:doc:`/user_guide/curves`.

How the choice changes a rolling mean
-------------------------------------

For a complete :math:`t`-second window ending at sample :math:`i`, the rolling
mean is

.. math::

   \overline{x}_t(i) = \frac{1}{t}
   \sum_{j=i-t+1}^{i} x_j.

The example below records 200 W for three seconds, has a five-second dropout,
and then records 100 W. Zero filling makes the five-second means ending at
seconds 7, 8, and 9 equal to 0, 20, and 40 W. Preserving NaN makes those windows
undefined; the first complete post-gap window ends at second 12, when both
choices give 100 W.

.. plot::
   :caption: Zero-filled and gap-preserving power produce different five-second means.
   :include-source:

   from datetime import datetime, timedelta

   import matplotlib.pyplot as plt
   import pandas as pd

   from trainhard.analytics import build_1hz_power_series

   start = datetime(2026, 1, 1, 9, 0)
   records = []
   for second in range(16):
       if 3 <= second <= 7:
           power = None
       else:
           power = 200.0 if second < 3 else 100.0
       records.append({"timestamp": start + timedelta(seconds=second), "power": power})

   zero_power = build_1hz_power_series(records, start, despike=False)
   preserved_power = build_1hz_power_series(
       records, start, despike=False, fill_value=None
   )
   zero_mean = pd.Series(zero_power).rolling(5, min_periods=5).mean()
   preserved_mean = pd.Series(preserved_power).rolling(5, min_periods=5).mean()
   times = range(zero_power.size)

   fig, (power_ax, mean_ax) = plt.subplots(2, 1, sharex=True, figsize=(8, 5))
   power_ax.plot(times, zero_power, label="0 W fill", color="C0")
   power_ax.plot(times, preserved_power, label="NaN preserved", color="C1")
   power_ax.set_ylabel("Power (W)")
   power_ax.legend()
   mean_ax.plot(times, zero_mean, label="0 W fill", color="C0")
   mean_ax.plot(times, preserved_mean, label="NaN preserved", color="C1")
   mean_ax.set(xlabel="Time (s)", ylabel="Five-second mean (W)")
   mean_ax.legend()
   fig.tight_layout()
   plt.show()

Limits and downstream behavior
------------------------------

Rounding can collapse distinct records into one second, with the last valid
record winning. Short forward fills can hide a briefly dropped heart-rate,
cadence, distance, or altitude signal; long gaps remain missing rather than
becoming a fabricated plateau. Heart-rate curve windows containing NaN are
discarded. Power curves normally receive the finite zero-filled default, so
callers preserving power gaps must handle their effect on rolling results.

See :doc:`/auto_examples/plot_build_1hz_series` for power and heart-rate gap
filling, and :doc:`/auto_examples/plot_window_summaries` for summaries built
from these series.

References
----------

* Frank R. Hampel, "The Influence Curve and Its Role in Robust Estimation,"
  *Journal of the American Statistical Association* 69(346), 383--393, 1974,
  `doi:10.1080/01621459.1974.10482962
  <https://doi.org/10.1080/01621459.1974.10482962>`_.
