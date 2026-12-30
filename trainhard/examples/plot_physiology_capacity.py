"""
Fit a unified physiological capacity profile
=============================================

Learn how :func:`trainhard.analytics.fit_capacity_model` turns a synthetic
power-duration curve into CP, W prime, MAP, and a three-system decomposition.
The example progresses from power-only Level 1 through threshold-anchored
Level 2 to Mader lab-calibrated Level 3.
"""

# %%
# Build a synthetic power-duration curve
# --------------------------------------
#
# The exact omni-domain curve combines CP, finite anaerobic work, and prolonged
# fade. These known inputs make the fitted values easy to inspect without using
# a real workout file.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard.analytics import (
    CpetStage,
    CpetTest,
    LactateStage,
    LactateStepTest,
    ThresholdPriors,
    decompose_power_curve,
    fit_capacity_model,
    mader_lactate_rates,
)

durations = np.array(
    [1, 5, 10, 20, 30, 60, 120, 180, 240, 300, 360, 420, 600, 1200, 1800, 3600],
    dtype=float,
)
cp = 300.0
w_prime_j = 20_000.0
p_max = 1000.0
endurance_decay = 25.0
fade = endurance_decay * np.maximum(0.0, np.log(durations / 1800.0))
ceiling = max(1e-6, p_max - cp)
w_eff = w_prime_j * (-np.expm1(-durations * ceiling / max(1e-6, w_prime_j)))
powers = np.maximum(0.0, cp + w_eff / durations - fade)

profile = fit_capacity_model(durations, powers, weight_kg=72.0)
summary = pd.DataFrame(
    {
        "parameter": ["CP (W)", "W prime (kJ)", "Pmax (W)", "MAP (W)"],
        "estimate": [
            profile.cp.value,
            profile.w_prime_kj.value,
            profile.p_max.value,
            profile.map_watts.value,
        ],
    }
)
summary["estimate"] = summary["estimate"].round(2)
summary

# %%
# Compare the three calibration levels
# ------------------------------------
#
# Level 2 adds measured threshold anchors. Level 3 adds synthetic CPET and a
# six-stage, 180 s lactate test with a 15 s sprint, then invokes the Mader solver.
# The table makes the change in provenance and uncertainty visible.

level2 = fit_capacity_model(
    durations,
    powers,
    weight_kg=72.0,
    thresholds=ThresholdPriors(lt1_watts=240.0, lt2_watts=290.0),
)
stage_powers = np.array([80.0, 130.0, 180.0, 230.0, 280.0, 330.0])
stage_durations = np.full(stage_powers.shape, 180.0)
formation, oxidation = mader_lactate_rates(
    (350.0 + 10.8 * stage_powers) / 72.0,
    (350.0 + 10.8 * 360.0) / 72.0,
    0.5,
)
submax_ratio = np.minimum(1.0, formation / np.maximum(oxidation, 1e-6)) ** 2
cum_excess = np.cumsum(np.maximum(0.0, formation - oxidation) * stage_durations)
lactate_values = 1.1 + 1.8 * submax_ratio + 0.15 * cum_excess
lactate_test = LactateStepTest(
    tuple(
        LactateStage(float(power), float(lactate), 180)
        for power, lactate in zip(stage_powers, lactate_values, strict=True)
    ),
    sprint_duration_s=15.0,
    sprint_delta_lactate_mmol_l=5.75,
)
cpet_test = CpetTest(
    tuple(CpetStage(power, 350.0 + 10.8 * power) for power in (100.0, 200.0, 300.0)),
    vo2_max_ml_min=350.0 + 10.8 * 360.0,
)
level3 = fit_capacity_model(
    durations,
    powers,
    weight_kg=72.0,
    lactate_test=lactate_test,
    cpet_test=cpet_test,
)
assert 0.45 <= level3.vlamax_mmol_l_s.value <= 0.55
assert level3.lt1.value < level3.lt2.value <= level3.cp.value < level3.map_watts.value
progression = pd.DataFrame(
    [
        {
            "level": item.calibration_level,
            "label": item.calibration_label,
            "CP_W": item.cp.value,
            "LT2_W": item.lt2.value,
            "VLamax": item.vlamax_mmol_l_s.value,
            "VO2max_ml_min_kg": item.vo2_max_ml_min_kg.value,
            "CP_stderr_W": item.cp.stderr,
        }
        for item in (profile, level2, level3)
    ]
)
progression.round(3)

# %%
# Decompose the fitted curve
# --------------------------
#
# :func:`trainhard.analytics.decompose_power_curve` reports aerobic, lactic,
# and alactic power at each duration. The components sum to total power, and
# the confidence bounds retain the uncertainty of the lab-calibrated fit.

points = decompose_power_curve(level3, durations)
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.stackplot(
    [point.duration_s for point in points],
    [point.aerobic_watts for point in points],
    [point.lactic_watts for point in points],
    [point.alactic_watts for point in points],
    labels=["Aerobic", "Lactic", "Alactic"],
    alpha=0.85,
)
ax.set(xscale="log", xlabel="Duration (s)", ylabel="Power (W)")
ax.legend()
ax.grid(True, which="both", alpha=0.25)
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# The profile keeps fitted values, provenance, uncertainty, and warnings
# together. See :doc:`/user_guide/physiology_capacity` for the equations and
# limits, and :func:`trainhard.analytics.compute_w_prime_balance` for dynamic
# ride calculations.
