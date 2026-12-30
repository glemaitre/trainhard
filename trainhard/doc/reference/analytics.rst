trainhard.analytics
===================

1 Hz series
-----------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.build_1hz_power_series
   trainhard.analytics.build_1hz_hr_series
   trainhard.analytics.build_1hz_cadence_series
   trainhard.analytics.build_1hz_distance_series
   trainhard.analytics.build_1hz_altitude_series

.. py:data:: trainhard.analytics.GAP_FILL_S
   :value: 5

   Maximum number of missing seconds forward-filled in a 1 Hz heart-rate series.

Power curve and thresholds
--------------------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.compute_map
   trainhard.analytics.compute_ftp
   trainhard.analytics.PowerCurvePoint
   trainhard.analytics.AfterWorkPowerCurvePoint
   trainhard.analytics.CpTwoParam
   trainhard.analytics.CpThreeParam
   trainhard.analytics.FtpEstimate
   trainhard.analytics.MapCandidate
   trainhard.analytics.MapEstimate
   trainhard.analytics.hampel_filter
   trainhard.analytics.has_power_data
   trainhard.analytics.enforce_monotonic_decreasing
   trainhard.analytics.outlier_fences
   trainhard.analytics.outlier_rides
   trainhard.analytics.aggregate_histograms
   trainhard.analytics.percentiles_from_hist

The module paths
:func:`trainhard.analytics.compute_power_curve <trainhard.compute_power_curve>`
and
:func:`trainhard.analytics.compute_power_curve_after_work <trainhard.compute_power_curve_after_work>`
link to their canonical top-level pages.

.. py:data:: trainhard.analytics.WORK_STEP_KJ
   :value: 100

   Work step in kilojoules for after-work power curves. This is a storage
   contract: changing it invalidates stored ``ride_power_curve_after_work`` rows.

.. py:data:: trainhard.analytics.DURATIONS_S

   Fixed rolling-window durations in seconds, from 1 second through 4 hours.
   Changing this tuple invalidates every stored power and heart-rate histogram.

.. py:data:: trainhard.analytics.BIN_WIDTH_W
   :value: 10

   Power histogram bin width in watts. Changing it invalidates stored histograms.

.. py:data:: trainhard.analytics.BIN_MAX_W
   :value: 2000

   Upper power histogram edge in watts. Changing it invalidates stored histograms.

.. py:data:: trainhard.analytics.BIN_EDGES

   Power histogram edges in watts: 201 edges from 0 through 2000 in 10 W steps.
   Changing them invalidates stored histograms.

.. py:data:: trainhard.analytics.BIN_CENTERS

   The 200 power histogram bin centers in watts, from 5 through 1995 in 10 W
   steps, used to derive percentile values from cumulative counts.

.. py:data:: trainhard.analytics.NBINS
   :value: 200

   Number of power histogram bins. Changing it invalidates stored histograms.

.. py:data:: trainhard.analytics.MIN_RIDES_FOR_FENCE
   :value: 4

   Minimum number of rides required to compute a duration's Tukey outlier fence.

.. py:data:: trainhard.analytics.MAP_FIT_MIN_S
   :value: 600

   Minimum duration in seconds for points used in the MAP regression.

.. py:data:: trainhard.analytics.MAP_FIT_MAX_S
   :value: 14400

   Maximum duration in seconds for points used in the MAP regression.

.. py:data:: trainhard.analytics.MAP_CANDIDATE_MIN_S
   :value: 180

   Minimum candidate duration in seconds for maximal aerobic power.

.. py:data:: trainhard.analytics.MAP_CANDIDATE_MAX_S
   :value: 420

   Maximum candidate duration in seconds for maximal aerobic power.

.. py:data:: trainhard.analytics.FTP_FIT_MIN_S
   :value: 180

   Minimum duration in seconds for points used to fit critical-power models.

.. py:data:: trainhard.analytics.FTP_FIT_MAX_S
   :value: 1200

   Maximum duration in seconds for points used to fit critical-power models.

.. py:data:: trainhard.analytics.CP_TO_FTP_RATIO
   :value: 0.96

   Dimensionless critical-power-to-FTP conversion factor, multiplying CP by 0.96.

Unified physiology capacity
---------------------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.fit_capacity_model
   trainhard.analytics.predict_capacity_power
   trainhard.analytics.decompose_power_curve
   trainhard.analytics.compute_domain_work
   trainhard.analytics.compute_w_prime_balance
   trainhard.analytics.ParameterEstimate
   trainhard.analytics.ThresholdPriors
   trainhard.analytics.LactateStage
   trainhard.analytics.LactateStepTest
   trainhard.analytics.CpetStage
   trainhard.analytics.CpetTest
   trainhard.analytics.DurabilityDecay
   trainhard.analytics.PowerDecompositionPoint
   trainhard.analytics.DomainWorkSummary
   trainhard.analytics.CapacityProfile

Mader metabolic calibration
---------------------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.mader_lactate_rates
   trainhard.analytics.calibrate_metabolic_model
   trainhard.analytics.MetabolicProfile

.. py:data:: trainhard.analytics.MADER_KS1
   :value: 0.0635

   Oxidative phosphorylation ADP affinity in mmol²/L².

.. py:data:: trainhard.analytics.MADER_KS2
   :value: 1.331

   Glycolytic PFK ADP affinity in mmol³/L³.

.. py:data:: trainhard.analytics.MADER_OX_PER_VO2

   Lactate combustion per mL/(min*kg) of VO2 in mmol/(L*s).

Heart-rate curve
----------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.HrCurvePoint
   trainhard.analytics.has_hr_data

The module path
:func:`trainhard.analytics.compute_hr_curve <trainhard.compute_hr_curve>`
links to its canonical top-level page.

.. py:data:: trainhard.analytics.HR_MIN_BPM
   :value: 40.0

   Minimum accepted heart-rate sample in beats per minute (bpm).

.. py:data:: trainhard.analytics.HR_MAX_BPM
   :value: 230.0

   Maximum accepted heart-rate sample in beats per minute (bpm).

.. py:data:: trainhard.analytics.HR_BIN_WIDTH_BPM
   :value: 1

   Heart-rate histogram bin width in bpm. Changing it invalidates stored histograms.

.. py:data:: trainhard.analytics.BIN_MAX_BPM
   :value: 250

   Upper heart-rate histogram edge in bpm. Changing it invalidates stored
   histograms.

.. py:data:: trainhard.analytics.HR_BIN_EDGES

   Heart-rate histogram edges in bpm: 251 edges from 0 through 250 in 1 bpm steps.
   Changing them invalidates stored histograms.

.. py:data:: trainhard.analytics.HR_BIN_CENTERS

   The 250 heart-rate histogram bin centers in bpm, from 0.5 through 249.5 in
   1 bpm steps.

.. py:data:: trainhard.analytics.HR_NBINS
   :value: 250

   Number of heart-rate histogram bins. Changing it invalidates stored histograms.

PMC
---

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.PmcPoint

The module path
:func:`trainhard.analytics.compute_pmc <trainhard.compute_pmc>`
links to its canonical top-level page.

.. py:data:: trainhard.analytics.CTL_TAU_DEFAULT
   :value: 42

   Default chronic training-load (fitness) EWMA time constant in days.

.. py:data:: trainhard.analytics.ATL_TAU_DEFAULT
   :value: 7

   Default acute training-load (fatigue) EWMA time constant in days.

Alignment
---------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.series_from_segments
   trainhard.analytics.SeriesAlignment
   trainhard.analytics.ElasticAlignment

The module paths
:func:`trainhard.analytics.align_series <trainhard.align_series>` and
:func:`trainhard.analytics.align_elastic_segments <trainhard.align_elastic_segments>`
link to their canonical top-level pages.

.. py:data:: trainhard.analytics.CADENCE_MAX_RPM
   :value: 250.0

   Maximum accepted cadence sample in revolutions per minute (rpm).

.. py:data:: trainhard.analytics.MIN_ALIGN_SCORE
   :value: 0.4

   Default minimum dimensionless Pearson correlation accepted as a rigid
   alignment match.

Window summaries
----------------

.. autosummary::
   :toctree: generated/
   :nosignatures:

   trainhard.analytics.normalized_power
   trainhard.analytics.WindowSummary

The module path
:func:`trainhard.analytics.summarize_windows <trainhard.summarize_windows>`
links to its canonical top-level page.

.. py:data:: trainhard.analytics.ASCENT_THRESHOLD_M
   :value: 1.0

   Minimum altitude increase in meters counted as ascent in window summaries.
