.. _curves_guide:

Power and heart-rate curves
===========================

A curve summarizes rolling means over a shared duration ladder. It stores both
the peak and the distribution of all rolling means, which supports ride
comparison and aggregation across rides. All data in the figure are synthetic.

Rolling windows and the duration ladder
---------------------------------------

:data:`trainhard.analytics.DURATIONS_S` contains 25 durations in seconds: 1, 5,
10, 20, 30, 60, 120, 180, 210, 240, 270, 300, 330, 360, 390, 420, 600, 1200,
1800, 2700, 3600, 5400, 7200, 10800, and 14400 (4 h). For each duration :math:`t`
that fits the input, :func:`trainhard.compute_power_curve` and
:func:`trainhard.compute_hr_curve` evaluate

.. math::

   \overline{x}_t(i) = \frac{1}{t}
   \sum_{j=i-t+1}^{i} x_j.

Power uses a cumulative-sum difference. Heart rate uses a complete rolling
window and discards every window containing NaN. A duration with no finite
window produces no point. The peak is the maximum rolling mean: mean maximal
power (MMP) for power and peak rolling-mean heart rate for heart rate.
``samples_count`` counts the windows behind the point.

For heart-rate values ordered by ascending duration,
:func:`trainhard.analytics.enforce_monotonic_decreasing` caps each peak at the
preceding capped value:

.. math::

   y'_1 = y_1, \qquad y'_i = \min(y_i, y'_{i-1}).

The heart-rate curve builder applies this cap before returning. Power peaks are
not capped: ``max_power`` remains the true maximum rolling mean.

MMP is guaranteed to be non-increasing only when the longer duration is an
integer multiple of the shorter one. Efforts separated by rest can make it rise
between other durations. For example, 10 s at 100 W, 10 s at 0 W, and 10 s at
100 W produce 100 W at 10 s, 50 W at 20 s, and 66.7 W at 30 s. The 30 s window
contains both efforts, while every 20 s window averages 50 W.

Why each ride stores a histogram
--------------------------------

Each :class:`trainhard.analytics.PowerCurvePoint` or
:class:`trainhard.analytics.HrCurvePoint` stores the peak, sample count, and a
fixed-bin histogram of the whole rolling-mean series. Power uses
:data:`trainhard.analytics.NBINS` = 200 bins of
:data:`trainhard.analytics.BIN_WIDTH_W` = 10 W from 0 through
:data:`trainhard.analytics.BIN_MAX_W` = 2000 W; bin centers run from 5 through
1995 W. Heart rate uses :data:`trainhard.analytics.HR_NBINS` = 250 bins of
:data:`trainhard.analytics.HR_BIN_WIDTH_BPM` = 1 bpm from 0 through
:data:`trainhard.analytics.BIN_MAX_BPM` = 250 bpm, with centers from 0.5 through
249.5 bpm.

Peaks alone cannot produce percentile bands, while storing every rolling window
costs much more space. Fixed durations and edges let rides share one storage
contract; changing them invalidates stored histograms and requires a backfill.
See `ADR 0003 <https://github.com/glemaitre/trainhard/blob/main/docs/adr/2026-12-21-per-ride-histogram-curves.md>`_.
Values outside the histogram range do not contribute to its bins, although they
can still affect the peak and sample count.

.. plot::
   :caption: Hampel cleaning limits an isolated spike before curve computation.
   :include-source:

   import matplotlib.pyplot as plt
   import numpy as np

   from trainhard import compute_power_curve
   from trainhard.analytics import hampel_filter

   power = [200.0] * 180
   for second in range(60, 120):
       power[second] = 300.0
   power[90] = 1500.0
   cleaned = hampel_filter(np.asarray(power))
   curve = compute_power_curve(cleaned, durations=(1, 5, 30, 60, 120, 180))
   times = range(len(power))

   fig, (series_ax, curve_ax) = plt.subplots(1, 2, figsize=(10, 4))
   series_ax.plot(times, power, label="Raw", color="C0", alpha=0.6)
   series_ax.plot(times, cleaned, label="Hampel cleaned", color="C1")
   series_ax.set(xlabel="Time (s)", ylabel="Power (W)")
   series_ax.legend()
   curve_ax.plot(
       [point.duration_s for point in curve],
       [point.max_power for point in curve],
       marker="o",
   )
   curve_ax.set(xlabel="Duration (s)", ylabel="Mean maximal power (W)")
   fig.tight_layout()
   plt.show()

Aggregation and percentiles
---------------------------

:func:`trainhard.analytics.aggregate_histograms` groups rows by duration and
adds corresponding bins. For ride :math:`r`, duration :math:`d`, and bin
:math:`b`,

.. math::

   H_{d,b} = \sum_r h_{r,d,b}.

It also sums sample counts, counts retained rides, and selects the maximum
retained ride peak and its day. Its ``fences=None`` default keeps every ride.
The hub excludes upper outliers by default by removing flagged rides before
aggregation. The `library and analytics architecture map
<https://github.com/glemaitre/trainhard/blob/main/docs/architecture/library-and-analytics.md>`_
describes that application boundary. The shared ladder and edges make addition
valid; independently binned rides would not aggregate this way.

:func:`trainhard.analytics.outlier_fences` computes an upper Tukey fence from
ride peaks at each duration:

.. math::

   U_d = Q_{3,d} + k\,(Q_{3,d}-Q_{1,d}),

where :math:`k` is ``iqr_k=1.5`` by default. At least
:data:`trainhard.analytics.MIN_RIDES_FOR_FENCE` = 4 rides are required;
otherwise that duration has no fence.

:func:`trainhard.analytics.outlier_rides` compares ``(ride_key, duration_s,
peak)`` rows with these fences. A peak strictly above :math:`U_d` flags its
ride; a duration without a fence never flags one. Remove every flagged ride at
every duration before calling ``aggregate_histograms(fences=None)``. This keeps
the ride set fixed across durations. Supplying fences directly to
``aggregate_histograms`` instead filters each duration independently and can
make :math:`\mathrm{MMP}(kt) > \mathrm{MMP}(t)`.

Compute fences from full history so a requested date window does not change how
the same ride is classified. Exclusion can also remove a genuine exceptional
ride, so retained and excluded counts matter.

:func:`trainhard.analytics.percentiles_from_hist` estimates a quantile
:math:`q` between 0 and 1 from the first bin whose cumulative count reaches
:math:`q` times the total:

.. math::

   b_q = \min\left\{b:\sum_{j\leq b}H_{d,j}\geq q\sum_j H_{d,j}\right\},
   \qquad \hat{x}_q = c_{b_q},

where :math:`c_b` is the bin center. The estimate has one-bin resolution, not
the precision of the original samples, and an empty histogram returns ``None``.

Power curves after work done
----------------------------

:func:`trainhard.compute_power_curve_after_work` answers how a duration's
power holds up after a given amount of work. Work done is cumulative energy
since the start of the ride, ``cumsum(power_1hz) / 1000`` kJ, because samples
are 1 Hz. A window counts for effort level :math:`i` only when it **starts**
at or after the first second where cumulative work reaches
:math:`i \cdot` :data:`trainhard.analytics.WORK_STEP_KJ` kJ. A window that
overlaps earlier work still counts; only its start matters.

Later levels select a subset of the windows of earlier levels, so each
duration's list can only drop as work grows, and index 0 equals the fresh
:func:`trainhard.compute_power_curve` peak. The list stops at the first level
where no full window fits, so a duration near the ride length has fewer levels
than a short one. Work steps are a storage contract; changing
:data:`trainhard.analytics.WORK_STEP_KJ` invalidates stored after-work curves.

Hampel spike removal
--------------------

:func:`trainhard.analytics.hampel_filter` uses a centered rolling median
:math:`m_i` and deviations :math:`d_j=|x_j-m_j|`, where each :math:`d_j` uses
its own window median :math:`m_j`. For centered window :math:`W_i`, it defines
:math:`s_i` as the median of those deviations. With default ``window=7`` samples
and ``k=5.0``, it replaces :math:`x_i` by :math:`m_i` when

.. math::

   d_j = |x_j-m_j|,
   \qquad
   s_i = \operatorname{median}_{j\in W_i}(d_j),
   \qquad
   d_i > k\,(1.4826)\,s_i.

This differs from the textbook Hampel identifier, which computes
:math:`\operatorname{median}_{j\in W_i}|x_j-m_i|` around the single center
:math:`m_i` rather than using each sample's own :math:`m_j`. The factor 1.4826
scales MAD to approximate a standard deviation for normal data. Edge windows
are shortened, missing inputs remain NaN, and zero MAD makes any non-zero
deviation an outlier. This limits isolated sensor spikes but can also flatten
real short efforts.

See :doc:`/auto_examples/plot_power_curve`,
:doc:`/auto_examples/plot_hr_curve`, and
:doc:`/auto_examples/plot_aggregate_curves` for runnable examples. Threshold
estimates that consume these peaks are described in
:doc:`/user_guide/thresholds`.

References
----------

* John W. Tukey, *Exploratory Data Analysis*, Addison-Wesley, 1977.
* Frank R. Hampel, "The Influence Curve and Its Role in Robust Estimation,"
  *Journal of the American Statistical Association* 69(346), 383--393, 1974,
  `doi:10.1080/01621459.1974.10482962
  <https://doi.org/10.1080/01621459.1974.10482962>`_.
