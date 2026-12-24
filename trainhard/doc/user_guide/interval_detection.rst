.. _interval_detection_guide:

Interval detection
==================

Interval detection places a prescribed block layout on a ride's 1 Hz power
series. Each placed block becomes a detected interval with a start, an end, and
a summary of the recorded samples. These intervals are aligned to the
prescription; they are not device laps. All data in this page and its figures
are synthetic.

From a block layout to an expected series
------------------------------------------

:func:`trainhard.analytics.series_from_segments` rasterizes ordered segments
into one sample per second. Each segment has a duration and a starting value.
Constant segments repeat that value. With optional end values, a segment ramps
linearly from its start to its end, including both endpoints. A non-finite end
keeps the segment constant, while a non-finite start makes the whole segment
NaN. Non-positive durations produce no samples. Alignment treats NaN target
samples as don't-care rather than as zero power.

.. plot::
   :caption: Constant and ramp segments rasterized into an expected 1 Hz series.
   :include-source:

   import matplotlib.pyplot as plt
   import numpy as np

   from trainhard.analytics import series_from_segments

   durations = [20, 20, 20]
   starts = [100.0, 180.0, 120.0]
   ends = [np.nan, 240.0, np.nan]
   expected = series_from_segments(durations, starts, ends)

   fig, ax = plt.subplots(figsize=(7, 3))
   ax.plot(np.arange(expected.size), expected, color="C0")  # spellchecker:disable-line
   for boundary in (20, 40):
       ax.axvline(boundary, color="0.7", linestyle="--", linewidth=1)
   ax.set(xlabel="Time (s)", ylabel="Expected power (W)", ylim=(80, 260))
   fig.tight_layout()
   plt.show()

Rigid alignment searches one offset
-----------------------------------

:func:`trainhard.align_series` slides the shorter expected series across the
observed series. The lag is the candidate offset in seconds; every block keeps
its prescribed duration. Non-finite target samples and samples excluded by the
optional mask are don't-care. Non-finite observed samples are omitted pairwise
at each lag.

For lag :math:`\ell`, let :math:`I_\ell` contain the usable pairs, with observed
samples :math:`x_{\ell+t}` and target samples :math:`y_t`. The channel score is
the Pearson correlation, with both means computed over :math:`I_\ell`:

.. math::

   r_\ell =
   \frac{\sum_{t\in I_\ell}(x_{\ell+t}-\bar{x}_\ell)(y_t-\bar{y}_\ell)}
        {\sqrt{\sum_{t\in I_\ell}(x_{\ell+t}-\bar{x}_\ell)^2}
         \sqrt{\sum_{t\in I_\ell}(y_t-\bar{y}_\ell)^2}}.

A lag needs at least two pairs and at least half of the usable target samples,
and both sides must have non-zero variance. A target channel with fewer than
two usable samples or no variance is not searched.

Cadence can add a second channel. :func:`trainhard.analytics.build_1hz_cadence_series`
rounds timestamps to seconds, keeps the last valid sample for duplicate seconds,
and accepts values from 0 through :data:`trainhard.analytics.CADENCE_MAX_RPM`
(250 rpm). It forward-fills at most :data:`trainhard.analytics.GAP_FILL_S`
(5 s), leaving longer gaps as NaN so that coasting at 0 rpm remains distinct
from missing data.

When both observed and expected cadence are supplied and the expected cadence
has variance, the combined score at each lag is the arithmetic mean of the
finite channel correlations:

.. math::

   s_\ell = \frac{1}{|C_\ell|}\sum_{c\in C_\ell} r_{\ell,c}.

Here :math:`C_\ell` is the set of channels with a finite correlation at that
lag, so one defined channel is sufficient. The selected offset maximizes
:math:`s_\ell`. ``matched`` is true when the best score is finite and meets
``min_score``, which defaults to :data:`trainhard.analytics.MIN_ALIGN_SCORE`
(0.4). An unmatched result retains the best score but resets ``offset`` to 0.
If no lag can be scored, the score is NaN.

See :doc:`/auto_examples/plot_align_series` for a synthetic ride and a
build-time figure of the target at its detected offset.

Elastic alignment allows duration slack
---------------------------------------

Rigid placement accumulates error when zone changes occur earlier or later than
the prescription: one wrong transition shifts every later clock-cut boundary.
:func:`trainhard.align_elastic_segments` instead keeps the block order but lets
each duration stretch or shrink. Its left-to-right Viterbi search places the
blocks on a ``GRID_S`` (10 s) time grid. It applies a centered rolling mean of
``SMOOTH_S`` (60 s) to observed power for emission scores and the final Pearson
score; boundary evidence uses the raw samples.

For prescribed duration :math:`D_i`, the duration half-width is

.. math::

   h_i = \min\left(h_{\max},\max\left(h_{\min},
         \operatorname{round}(fD_i)\right)\right),

where ``SLACK_FRAC`` gives :math:`f=0.25`, ``MIN_SLACK_S`` gives
:math:`h_{\min}=120` s, and ``MAX_SLACK_S`` gives :math:`h_{\max}=480` s. Before
grid quantization, candidate duration :math:`d_i` lies between
:math:`D_i-h_i` and :math:`D_i+h_i`; the lower bound is at least one grid
interval. Thus short and long blocks have both relative and absolute limits.

The search maximizes an objective, not the reported Pearson score:

.. math::

   J = \sum_{i=1}^{n}\left[
       -\frac{\operatorname{MSE}_i}{\sigma^2}
       -\lambda_d\left(\frac{d_i-D_i}{\max(h_i,1)}\right)^2
       +\lambda_e E_i\right]
       +\lambda_e E_{\mathrm{leave}}.

:math:`\operatorname{MSE}_i` is the mean squared deviation from target
:math:`\mu_i` over finite smoothed samples; windows with fewer than half of
their samples finite are heavily penalized. By default,

.. math::

   \sigma = \max\left(20\ \mathrm{W},
   f_\sigma\operatorname{median}|\mu|\right),

where ``SIGMA_FRAC`` gives :math:`f_\sigma=0.08` for finite targets; with no
finite target, :math:`\sigma=20\ \mathrm{W}`. A non-finite target is don't-care
and has zero emission cost. The duration weight :math:`\lambda_d` is
``DURATION_LAMBDA`` (0.35). The boundary weight :math:`\lambda_e` is
``EDGE_LAMBDA`` (4.0);
:math:`E_i` and :math:`E_{\mathrm{leave}}` measure saturated edge evidence on
both sides of a boundary over ``EDGE_S`` (30 s, or the grid spacing when
larger), with saturation scale ``EDGE_SATURATION`` (12.0).

After maximizing :math:`J`, the returned ``score`` is the Pearson correlation
between the warped target and smoothed observed power inside the selected
bounds. ``matched`` again uses ``MIN_ALIGN_SCORE`` (0.4). ``bounds`` contains
one more edge than there are blocks, and ``offset`` is its first edge. An
unmatched result has empty bounds and offset 0 but retains its score.

A matched fit can subsequently move only the final bound to the exact recording
end. This stays within the last block's existing slack band, requires at least
two finite raw samples on each side, and depends on a relative mean-shift test.
The extension is kept only if its Pearson score still meets ``min_score``;
internal bounds remain on the search grid.

See :doc:`/auto_examples/plot_align_elastic` for a synthetic comparison of
elastic boundaries with a fixed-duration, clock-cut target.

How the application chooses and summarizes intervals
----------------------------------------------------

The hub's ``uses_elastic_alignment`` adds an elastic candidate only for at least
two structured steps, each at least ``MIN_ELASTIC_STEP_S`` (300 s) long, with at
least two distinct resolved starting-power levels. When MAP is known, the hub
passes :math:`\sigma = 0.075 \times \mathrm{MAP}` (``SIGMA_OVER_MAP``) to the
elastic fit, so the library default ``sigma`` does not apply there.
``align_workout_layout`` always computes rigid alignment and adds that elastic
candidate when eligible.
If both candidates match, it compares them on a common loss over the union of
their prescribed spans: squared error is normalized by observed variance for
power and, when the prescription has at least two finite levels, cadence.
Regions outside a candidate's span use their local observed mean. Elastic wins
only when its mean improvement exceeds the per-sample standard error of the
paired loss difference; a near tie stays rigid. If only one candidate matches,
that candidate wins. See the `planning and alignment architecture map
<https://github.com/glemaitre/trainhard/blob/main/docs/architecture/planning-and-alignment.md>`_
for the application flow rather than duplicating its internals here.

After a successful alignment, each placed block becomes a :math:`[start,end)`
window. Rigid windows use the offset and prescribed durations; elastic windows
use the fitted bounds. The hub also summarizes regions before and after the
prescription without a step group. :func:`trainhard.summarize_windows` clips
windows to the longest supplied series, skips empty clips, pads shorter channels
with NaN, and ignores non-finite samples. It reports average and maximum power,
normalized power, average and maximum heart rate, average cadence, distance,
speed, and ascent. Missing or undefined channels are ``None``.

Normalized power applies a 30 s rolling mean and then the fourth-power mean:

.. math::

   \mathrm{NP} = \left(\operatorname{mean}\left(\overline{P}_{30}^4\right)
   \right)^{1/4}.

It requires at least ``NP_MIN_SAMPLES`` (30) finite power samples and at least
one complete finite rolling window. Ascent sums altitude increases of at least
:data:`trainhard.analytics.ASCENT_THRESHOLD_M` (1.0 m).

Limits and score interpretation
-------------------------------

* **Missing power:** the hub requests ``fill_value=None`` and a 5 s gap fill for
  alignment, unlike the 0 W default used for power curves. Longer gaps stay
  NaN. Too few finite pairs make a rigid lag unscored, and sparse elastic
  windows are penalized.
* **Free riding:** power usually has variance, so Pearson is defined. The risk
  is a low score, or a chance score of at least 0.4 that produces a false match.
* **Constant power:** Pearson is undefined when either side has zero variance.
  A single-level prescription is a special case: the hub returns
  ``matched=True`` at offset 0 with a NaN score because there is no lag to
  search.
* **Very short blocks:** few paired samples can make a lag unscored or its
  correlation unstable. A target longer than the observed series has no valid
  lag. The hub also withholds elastic alignment unless every structured step
  meets the 300 s minimum.
* **What the score does not tell you:** correlation measures shape, not absolute
  watt accuracy; positive scaling and shifting can leave it unchanged.
  It does not identify the workout, prove that the best offset is unique, or
  give a probability of correctness. Repeated similar blocks can produce
  ambiguous high scores. The elastic objective and the hub's candidate-selection
  loss are different quantities and cannot be compared with the Pearson score.

References
----------

* Lawrence R. Rabiner, "A Tutorial on Hidden Markov Models and Selected
  Applications in Speech Recognition," *Proceedings of the IEEE* 77(2),
  257--286, 1989, `doi:10.1109/5.18626 <https://doi.org/10.1109/5.18626>`_.
* Hunter Allen and Andrew Coggan, *Training and Racing with a Power Meter*,
  2nd ed., VeloPress, 2010, ISBN 978-1-934030-55-4.
