.. _physiology_capacity_guide:

Unified physiological capacity
==============================

:func:`trainhard.analytics.fit_capacity_model` fits one power-duration curve
with a three-system model. Level 1 uses power alone. Level 2 adds LT1/LT2 or
VT1/VT2 anchors. The resulting :class:`trainhard.analytics.CapacityProfile`
contains critical power (CP), W prime, peak power, maximal aerobic power (MAP),
and derived coaching thresholds. Levels 1--2 are field estimates; Level 3
combines those estimates with laboratory measurements and remains a model.

The power-duration model
------------------------

For positive duration :math:`t` in seconds, define the prolonged fade and the
numerically guarded anaerobic ceiling and capacity as

.. math::

   F(t) = A\max(0,\ln(t/1800)), \qquad
   D = \max(10^{-6},P_{max}-CP), \qquad
   W_*' = \max(10^{-6},W').

The exact omni-domain total is

.. math::

   W_{eff}(t) = W'\left(1-e^{-tD/W_*'}\right), \qquad
   P_{total}(t) = \max\left(0,CP+\frac{W_{eff}(t)}{t}-F(t)\right).

Thus :math:`P_{total}` approaches :math:`P_{max}` as :math:`t` approaches zero
and is non-increasing for physiological parameters. Its decomposition is

.. math::

   P_{aero,raw} = \max(0,CP-F(t))(1-e^{-t/25}), \qquad
   P_{aero} = \min(P_{total},P_{aero,raw}),

.. math::

   P_{an} = \max(0,P_{total}-P_{aero}), \qquad
   P_{alac} = P_{an}e^{-t/10}, \qquad
   P_{lac} = P_{an}-P_{alac}.

The three reported components therefore add up to total power. The fit
minimizes relative residuals so a sprint and an endurance effort have
comparable influence. At least three finite, positive points are required.
Missing short, severe, or endurance regions and flat curves produce warnings
because their parameters are weakly identified.

The alactic energy is work over a maximal 10 s effort, not an integral of mean
power over duration. With :math:`W_{eff,10}=W'(1-e^{-10D/W_*'})`, it is

.. math::

   E_{alac} = \min\left(\frac{W'}{1000},
   \frac{\min(0.6W',W_{eff,10}e^{-1})}{1000}\right)\ \mathrm{kJ}.

This keeps the estimate positive for a non-zero capacity and no greater than
W prime.

Calibration levels and derived values
-------------------------------------

Level 1, labelled ``Power-only``, fits CP, W prime, peak power, and the
long-duration aerobic fade :math:`A`. Level 2, labelled
``Threshold-anchored``, adds a relative Gaussian residual around
:math:`CP=LT2/0.96` (or VT2). An initial fit estimates relative curve RMS with
a 2 percent floor; the refit z-scales curve residuals and uses a 3 percent
prior scale. Curve and prior Jacobian blocks are combined with their respective
empirical curve variance and 3 percent prior variance when computing posterior
standard errors. LT1/VT1 anchors the
moderate-to-heavy transition directly. Thresholds must be finite, positive,
and strictly ordered within each lactate or ventilatory pair. Measured anchors
have ``measured`` provenance; anchored fit parameters have ``prior_guided``
provenance.

MAP is evaluated at the first duration from 240 through 420 seconds where the
aerobic fraction reaches 85 percent, falling back to 360 seconds. When body
mass is supplied, VO2 max uses gross efficiency 0.215 and 20.9 kJ per litre of
oxygen. LT2 is the measured anchor or :math:`0.96CP`; FTP equals LT2, Fatmax is
85 percent of LT1, and the LT1 ratio decreases as the VLamax estimate rises.
The VLamax proxy increases with both :math:`W'/(60CP)` and
:math:`(P_{max}-CP)/CP`. It is refined by :math:`LT1/LT2` only when both
thresholds are measured; an LT1-only prior does not narrow its standard error.
The standard errors of fitted parameters come from the Jacobian covariance.
They describe field-fit uncertainty, not measurement error from a lab test.

Level 3: Mader lab calibration
------------------------------

Passing a :class:`trainhard.analytics.LactateStepTest` or
:class:`trainhard.analytics.CpetTest` to
:func:`trainhard.analytics.fit_capacity_model` automatically selects Level 3,
``Lab-calibrated``. :func:`trainhard.analytics.calibrate_metabolic_model` first
fits the absolute VO2-power relation. CPET stages use bounded least squares
with a 150--700 mL/min intercept and an 8.5--13.5 mL/(min*W) slope. Gross
efficiency at median stage power is

.. math::

   GE = \frac{60P}{20.9\,\dot VO_2(P)},

clamped to 0.16--0.27. Without CPET, the population relation is
:math:`\dot VO_2=350+10.8P` mL/min and GE is 0.215. Missing body mass uses
70 kg and emits an explicit warning.

For relative oxygen uptake :math:`v` and maximal uptake :math:`v_{max}`, the
Mader (2003) rates are

.. math::

   ADP = \sqrt{\frac{0.0635v}{\max(10^{-6},v_{max}-v)}}, \qquad
   v_{La,ss} = \frac{VLa_{max}}{1+1.331/\max(10^{-12},ADP^3)}, \qquad
   v_{La,ox} = \frac{0.02049}{0.45\cdot60}v.

:func:`trainhard.analytics.mader_lactate_rates` exposes these rates directly.
A sprint estimates :math:`VLa_{max}=\Delta La/(t-3.5)` after the phosphagen
delay. With at least three lactate stages, the solver jointly fits VLamax,
baseline lactate, submaximal scale (0.5--3.5 mmol/L), and distribution scale
(0.15--1.5). The submaximal formation/oxidation ratio is capped at one, while
supra-MLSS accumulation is the cumulative positive formation-minus-oxidation
work. Stage residuals use a 0.35 mmol/L scale and the sprint prior uses its
0.06 mmol/(L*s) scale, so both are z-scores. CPET-only calibration uses the
power-curve VLamax prior or solves VLamax so MLSS matches :math:`0.96CP`.

MLSS is the brentq root of :math:`v_{La,ss}-v_{La,ox}=0` over the aerobic
power domain. LT1 is the root of :math:`v_{La,ss}/v_{La,ox}=0.25` below MLSS.
FatMax maximizes :math:`\max(0,v_{La,ox}-v_{La,ss})` with bounded scalar
minimization. A reporting guard keeps FatMax below LT1. Carbohydrate oxidation
uses the MLSS metabolic power, GE, an 85% CHO share, and 17 kJ/g without an
artificial intake-style ceiling; total oxidation scales with power. Fat
oxidation uses the uncovered aerobic fraction and 39 kJ/g. Lab-fit Jacobian
errors and root sensitivities propagate uncertainty with a 1 W floor and no
artificial upper cap. The returned profile uses the metabolic VO2max, VLamax,
GE, LT1, MLSS/LT2, FatMax, and CHO values, then refits CP with
:math:`MLSS/0.96` as a 2.5% Gaussian anchor.

Durability and ride helpers
---------------------------

``after_work_curves`` maps work in kJ/kg to another ``(durations_s, powers)``
curve. At least three usable levels are needed. The fit estimates nonnegative
exponential CP and W prime decay rates and a shared onset in kJ/kg.
:func:`trainhard.analytics.predict_capacity_power` applies that decay at a
requested work level, while
:func:`trainhard.analytics.decompose_power_curve` returns the three components
and confidence bounds.

:func:`trainhard.analytics.compute_domain_work` integrates one-hertz samples
into moderate (:math:`P<LT1`), heavy (:math:`LT1\leq P\leq LT2`), and severe
(:math:`P>LT2`) work. :func:`trainhard.analytics.compute_w_prime_balance`
uses linear depletion above CP and exponential Skiba recovery at or below CP,
with :math:`d_{CP}=CP-P` in the recovery time constant. Negative and non-finite
power samples are clamped to zero before work and balance calculations. The
helper can reduce CP and available W prime as cumulative work increases.
Fatigue-aware decay requires both a fitted durability surface and body mass.

.. plot::
   :caption: Synthetic unified capacity decomposition.
   :include-source:

   import numpy as np
   import matplotlib.pyplot as plt
   from trainhard.analytics import decompose_power_curve, fit_capacity_model

   durations = np.array([1, 5, 10, 20, 30, 60, 120, 180, 300, 600, 1200, 1800])
   cp, w_prime, p_max = 300.0, 20_000.0, 1000.0
   fade = 25.0 * np.maximum(0.0, np.log(durations / 1800.0))
   ceiling = max(1e-6, p_max - cp)
   w_eff = w_prime * (-np.expm1(-durations * ceiling / max(1e-6, w_prime)))
   powers = np.maximum(0.0, cp + w_eff / durations - fade)
   profile = fit_capacity_model(durations, powers)
   points = decompose_power_curve(profile, durations)

   fig, ax = plt.subplots(figsize=(8, 4))
   ax.stackplot(
       [point.duration_s for point in points],
       [point.aerobic_watts for point in points],
       [point.lactic_watts for point in points],
       [point.alactic_watts for point in points],
       labels=["Aerobic", "Lactic", "Alactic"],
   )
   ax.set(xscale="log", xlabel="Duration (s)", ylabel="Power (W)")
   ax.legend()
   plt.show()

Passing either lab container upgrades the same power-curve fit to Level 3;
the previous deferred-calibration warnings are no longer emitted. See
:doc:`/auto_examples/plot_physiology_capacity` for a runnable Level 1, Level 2,
and Level 3 comparison.

References
----------

* Mader, A., "A model of the human aerobic and anaerobic energy metabolism
  during exercise of different intensities," *European Journal of Applied
  Physiology* 88, 317--338, 2003.
* Puchowicz et al., work on human bioenergetics and cycling, 2020.
* Skiba et al., "Characterization of the Power-Duration Relationship and
  W' Balance in Cycling," 2015.
* Pinot and Grappe, "Determination of Maximal Aerobic Power on the Field in
  Cycling," *Journal of Science and Cycling* 3(1), 26--32, 2014.
