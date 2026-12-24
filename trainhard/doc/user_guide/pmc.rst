.. _pmc_guide:

Training load: the PMC
======================

The Performance Manager Chart (PMC) turns daily training stress score (TSS) into
chronic training load (CTL, fitness), acute training load (ATL, fatigue), and
training stress balance (TSB, form). :func:`trainhard.compute_pmc` performs this
recurrence; it does not calculate TSS from power. All data in the figure are
synthetic.

Daily recurrence
----------------

For calendar day :math:`d`, with the previous day's loads on the right-hand
side, :func:`trainhard.compute_pmc` applies

.. math::

   \mathrm{CTL}_d = \mathrm{CTL}_{d-1}
   + \frac{\mathrm{TSS}_d-\mathrm{CTL}_{d-1}}{\tau_{CTL}},

.. math::

   \mathrm{ATL}_d = \mathrm{ATL}_{d-1}
   + \frac{\mathrm{TSS}_d-\mathrm{ATL}_{d-1}}{\tau_{ATL}},

.. math::

   \mathrm{TSB}_d = \mathrm{CTL}_d-\mathrm{ATL}_d.

Each update is an exponentially weighted average with weight
:math:`1/\tau` on the new day. Default time constants are
:data:`trainhard.analytics.CTL_TAU_DEFAULT` = 42 days and
:data:`trainhard.analytics.ATL_TAU_DEFAULT` = 7 days, commonly used in
TrainingPeaks PMC displays rather than fitted to an individual athlete. CTL
therefore moves slowly, ATL responds faster, and TSB rises when fitness exceeds
fatigue. Their numerical units are those of daily TSS, commonly displayed as
TSS/day. This function computes TSB from same-day CTL and ATL; TrainingPeaks
shows Form as yesterday's CTL minus yesterday's ATL, so its displayed TSB is
lagged by one day relative to this function's value.

Input days and initial conditions
---------------------------------

``daily_tss`` maps :class:`datetime.date` objects to numeric TSS. The output
contains one :class:`trainhard.analytics.PmcPoint` per day in the inclusive
``[start, end]`` window. A day absent from the mapping contributes 0 TSS, so an
unknown day and a rest day are treated identically. If ``start > end``, the
result is empty; for a non-empty window, non-positive time constants raise
``ValueError``.

``initial_ctl`` and ``initial_atl`` are the loads on the morning of ``start``
and both default to 0.0. After :math:`n` days, an initial condition is multiplied
by

.. math::

   \left(1-\frac{1}{\tau}\right)^n.

Starting with zero therefore creates an artificial warm-up: early CTL and ATL
are too low when earlier training exists. After roughly :math:`5\tau`, less than
1% of the initial difference remains. Start at least about 210 days before the
desired CTL display (or 35 days for ATL), with those earlier days present in
``daily_tss``, then slice the returned points, or supply reliable initial loads.
Passing the athlete's full history is the simplest way to avoid an arbitrary
warm-up. The figure below uses 252 days, leaving 224 days of history before its
final 28-day display window and exceeding the 210-day CTL guidance.

.. plot::
   :caption: A zero initial state changes early PMC values compared with prior history.
   :include-source:

   from datetime import date, timedelta

   import matplotlib.pyplot as plt

   from trainhard import compute_pmc

   start = date(2026, 1, 1)
   days = [start + timedelta(days=i) for i in range(252)]
   daily_tss = {day: 80.0 if day.weekday() < 5 else 0.0 for day in days}
   full = compute_pmc(daily_tss, start=days[0], end=days[-1])
   short = compute_pmc(daily_tss, start=days[224], end=days[-1])
   displayed = full[224:]

   fig, (history_ax, warmup_ax) = plt.subplots(1, 2, figsize=(11, 4))
   history_ax.plot(days, [point.ctl for point in full], label="CTL")
   history_ax.plot(days, [point.atl for point in full], label="ATL")
   history_ax.plot(days, [point.tsb for point in full], label="TSB")
   history_ax.set(ylabel="PMC rate (TSS/day)", title="With prior history")
   history_ax.legend()

   warmup_ax.plot(days[224:], [point.ctl for point in displayed], label="CTL with history")
   warmup_ax.plot(days[224:], [point.atl for point in displayed], label="ATL with history")
   warmup_ax.plot(days[224:], [point.ctl for point in short], "--", label="CTL from zero")
   warmup_ax.plot(days[224:], [point.atl for point in short], "--", label="ATL from zero")
   warmup_ax.set(ylabel="PMC rate (TSS/day)", title="Last 28 days")
   warmup_ax.legend(fontsize=8)
   fig.autofmt_xdate()
   fig.tight_layout()
   plt.show()

Interpretation limits
---------------------

CTL, ATL, and TSB are smoothed training-load indicators, not direct measurements
of fitness, fatigue, or future performance. The time constants are fixed
defaults, daily TSS already depends on its own threshold and power assumptions,
and zero-filling missing dates assumes no training. TSB can be positive while
accumulated fatigue is still high in absolute terms. Use the trends alongside
the underlying rides rather than as a stand-alone diagnosis.

See :doc:`/auto_examples/plot_pmc` for a runnable synthetic history.

References
----------

* E. W. Banister, T. W. Calvert, M. V. Savage, and T. M. Bach, "A Systems Model
  of Training for Athletic Performance," *Australian Journal of Sports Medicine*
  7(3), 57--61, 1975.
* Hunter Allen and Andrew Coggan, *Training and Racing with a Power Meter*, 2nd
  ed., VeloPress, 2010, ISBN 978-1-934030-55-4.
