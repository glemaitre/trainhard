.. _thresholds_guide:

Thresholds: MAP and FTP
=======================

:func:`trainhard.analytics.compute_map` estimates maximal aerobic power (MAP)
and :func:`trainhard.analytics.compute_ftp` compares four functional threshold
power (FTP) estimates. Both consume ``(duration_s, max_power)`` points, normally
from :func:`trainhard.compute_power_curve`, and ignore non-positive powers. The
points below are synthetic.

MAP from the record power profile
---------------------------------

The Pinot and Grappe method fits record power against the natural logarithm of
duration in minutes:

.. math::

   P(t) = a\ln(t_{\mathrm{min}}) + b.

By default, :func:`trainhard.analytics.compute_map` uses positive points from
:data:`trainhard.analytics.MAP_FIT_MIN_S` = 600 s through
:data:`trainhard.analytics.MAP_FIT_MAX_S` = 14400 s inclusive (10 min to 4 h).
Fewer than three fit points returns ``None``. For :math:`n` fit points, the
residual standard deviation is

.. math::

   s = \sqrt{\frac{\sum_i\left(P_i-\hat{P}_i\right)^2}{n-2}}.

The regression band is :math:`\hat{P}(t)\pm2s`. The scanner examines positive
candidates from :data:`trainhard.analytics.MAP_CANDIDATE_MIN_S` = 180 s through
:data:`trainhard.analytics.MAP_CANDIDATE_MAX_S` = 420 s inclusive (3--7 min),
from short to long. It labels each candidate ``above``, ``below``, or
``in_band`` and selects the first in-band point as MAP; its duration is TMAP.
If no candidate enters the band, ``map_power`` and ``map_duration_s`` are
``None`` even though the regression result is returned.

This is a field estimate from record powers, not a direct measurement of
:math:`\dot{V}O_{2\max}`. It is unreliable when long-duration points are missing,
efforts are not maximal, the log-linear model fits poorly, or the residual band
is wide. Unlike FTP input handling, MAP does not de-duplicate repeated
durations.

The four FTP estimates
----------------------

:func:`trainhard.analytics.compute_ftp` keeps later duplicate durations and
returns ``None`` for methods whose inputs or valid fits are unavailable.

1. **Twenty-minute proxy.** When an exact 1200 s point exists,

   .. math::

      \mathrm{FTP}_{20} = 0.95\,P_{1200}.

   This assumes a maximal, well-paced 20-minute effort; the 5% reduction is a
   field heuristic, not a physiological constant.

2. **Sixty-minute direct.** When an exact 3600 s point exists,

   .. math::

      \mathrm{FTP}_{60} = P_{3600}.

   This needs a maximal hour-long effort. FTP itself is an approximate field
   construct, so this is not a laboratory threshold measurement.

3. **Two-parameter critical power.** For duration :math:`t` in seconds,

   .. math::

      P(t) = \frac{W'}{t} + \mathrm{CP},
      \qquad \mathrm{FTP}_{CP2} = 0.96\,\mathrm{CP}.

   :class:`trainhard.analytics.CpTwoParam` stores CP in watts and :math:`W'` in
   joules. Least squares fits power against :math:`1/t` using positive points
   from :data:`trainhard.analytics.FTP_FIT_MIN_S` = 180 s through
   :data:`trainhard.analytics.FTP_FIT_MAX_S` = 1200 s inclusive. At least two
   points are required, and a fit with non-positive CP or :math:`W'` is rejected.

4. **Three-parameter critical power.** The Morton model adds a negative time
   parameter :math:`k`:

   .. math::

      P(t) = \frac{W'}{t-k} + \mathrm{CP},
      \qquad \mathrm{FTP}_{CP3} = 0.96\,\mathrm{CP}.

   :class:`trainhard.analytics.CpThreeParam` also stores ``k_s`` in seconds. At
   least three points in the same 180--1200 s window are required. For each
   candidate :math:`k`, linear least squares fits :math:`W'` and CP; the search
   minimizes residual sum of squares over 200 grid values from -300 through -1
   s, followed by two local 200-point refinement passes. Non-positive CP or
   :math:`W'` is rejected.

The shared conversion uses :data:`trainhard.analytics.CP_TO_FTP_RATIO` = 0.96.
It is a library heuristic, not a universal equivalence between CP and FTP.

.. plot::
   :caption: Synthetic MAP regression and four FTP estimates from one point set.
   :include-source:

   import matplotlib.pyplot as plt
   import numpy as np

   from trainhard.analytics import compute_ftp, compute_map

   durations = [180, 210, 240, 270, 300, 330, 360, 390, 420, 600, 1200, 1800, 2700, 3600]
   powers = [340, 330, 322, 315, 297, 293, 290, 287, 284, 270, 240, 225, 210, 200]
   points = list(zip(durations, powers, strict=True))
   map_estimate = compute_map(points)
   ftp_estimate = compute_ftp(points)

   fit_durations = [duration for duration, _ in map_estimate.fit_points]
   fitted = [map_estimate.slope * np.log(d / 60) + map_estimate.intercept for d in fit_durations]
   band = 2 * map_estimate.residual_sd

   fig, (map_ax, ftp_ax) = plt.subplots(1, 2, figsize=(11, 4))
   map_ax.plot(durations, powers, marker="o", label="Record powers")
   map_ax.plot(fit_durations, fitted, color="C1", label="MAP regression")
   map_ax.plot(fit_durations, [p + band for p in fitted], color="C1", linestyle="--")
   map_ax.plot(fit_durations, [p - band for p in fitted], color="C1", linestyle="--")
   map_ax.scatter(map_estimate.map_duration_s, map_estimate.map_power, color="C3", label="MAP")
   map_ax.set(xscale="log", xlabel="Duration (s)", ylabel="Power (W)")
   map_ax.legend(fontsize=8)

   labels = ["20 min", "60 min", "CP2", "CP3"]
   estimates = [
       ftp_estimate.ftp_20min,
       ftp_estimate.ftp_60min,
       ftp_estimate.ftp_cp2,
       ftp_estimate.ftp_cp3,
   ]
   ftp_ax.bar(labels, estimates, color="C0")
   ftp_ax.set(ylabel="FTP estimate (W)")
   fig.tight_layout()
   plt.show()

When the estimates are unreliable
---------------------------------

Critical-power models are normally fitted to separate maximal efforts or
time-to-exhaustion trials. Here they fit rolling record maxima, which can come
from one ride and are correlated; that is an approximation, not the original
experimental protocol. Short efforts still include anaerobic contribution, and
extra flexibility in the three-parameter model can overfit a small or noisy
point set. Predictions outside the 3--20 min fitting window are extrapolations.

The four FTP values answer different questions and need not agree. In particular,
the fixed 0.96 conversion hides athlete- and protocol-dependent differences:
Karsten et al. reported wide limits of agreement and cautioned against using CP
and FTP interchangeably. Inspect ``fit_points``, candidate classifications, and
:math:`R^2`, and treat a missing fit as insufficient information rather than zero.

See :doc:`/auto_examples/plot_threshold_estimates` for a complete synthetic ride
and :doc:`/user_guide/curves` for how the input peaks and histograms are built.

References
----------

* Julien Pinot and Frederic Grappe, "Determination of Maximal Aerobic Power on
  the Field in Cycling," *Journal of Science and Cycling* 3(1), 26--32, 2014,
  `article and PDF <https://jsc-journal.com/index.php/JSC/article/view/59>`_.
* Hugues Monod and J. Scherrer, "The Work Capacity of a Synergic Muscular
  Group," *Ergonomics* 8(3), 329--338, 1965,
  `doi:10.1080/00140136508930810 <https://doi.org/10.1080/00140136508930810>`_.
* R. Hugh Morton, "A 3-Parameter Critical Power Model," *Ergonomics* 39(4),
  611--619, 1996,
  `doi:10.1080/00140139608964484 <https://doi.org/10.1080/00140139608964484>`_.
* Hunter Allen and Andrew Coggan, *Training and Racing with a Power Meter*, 2nd
  ed., VeloPress, 2010, ISBN 978-1-934030-55-4.
* Bettina Karsten, Luca Petrigna, Andreas Klose, Antonino Bianco, Nathan
  Townsend, and Christoph Triska, "Relationship Between the Critical Power Test
  and a 20-min Functional Threshold Power Test in Cycling," *Frontiers in
  Physiology* 11, 613151, 2021,
  `doi:10.3389/fphys.2020.613151 <https://doi.org/10.3389/fphys.2020.613151>`_.
