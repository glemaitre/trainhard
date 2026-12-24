"""
Compare MAP and FTP estimates
=============================

Learn how one power-duration curve supports maximal aerobic power (MAP) and
four functional threshold power (FTP) estimates. Use
:func:`trainhard.analytics.compute_map` and
:func:`trainhard.analytics.compute_ftp` to compare the methods and inspect the
windows behind their fits.
"""

# %%
# Create a synthetic ride
# -----------------------
#
# The 65-minute ride moves through five steady blocks between 200 and 330 W,
# plus a 20 s sprint at 650 W inside the hardest block. The sprint gives short
# durations their own peak, while the longer blocks keep the MAP and FTP methods
# distinct. Fixed-seed noise makes the example realistic but reproducible.
# :func:`trainhard.compute_power_curve` supplies the duration and peak-power pairs
# used by both threshold estimators.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard import compute_power_curve
from trainhard.analytics import compute_ftp, compute_map

rng = np.random.default_rng(0)
power = np.full(65 * 60, 200.0)
power[10 * 60 : 15 * 60] = 330.0
power[15 * 60 : 25 * 60] = 280.0
power[25 * 60 : 45 * 60] = 250.0
power[45 * 60 :] = 200.0
power[12 * 60 : 12 * 60 + 20] = 650.0
power += rng.normal(0.0, 2.0, size=power.size)

curve = compute_power_curve(power)
points = [(point.duration_s, point.max_power) for point in curve]
curve_table = pd.DataFrame(points, columns=["duration_s", "max_power_w"])
curve_table["max_power_w"] = curve_table["max_power_w"].round(1)
curve_table[curve_table["duration_s"].isin([1, 20, 30, 60, 180, 300, 600, 1200, 1800, 3600])]

# %%
# Estimate maximal aerobic power
# ------------------------------
#
# :func:`trainhard.analytics.compute_map` fits peak power against the logarithm
# of duration from 10 minutes to 4 hours. It then scans the 3--7 minute candidates
# from short to long and selects the first inside the regression band. The band
# spans two residual standard deviations. The table reports MAP, its duration, and
# the fit quality.

map_estimate = compute_map(points)
map_table = pd.DataFrame(
    {
        "map_power_w": [round(map_estimate.map_power, 1)],
        "map_duration_s": [map_estimate.map_duration_s],
        "r_squared": [round(map_estimate.r_squared, 3)],
        "residual_sd_w": [round(map_estimate.residual_sd, 1)],
    }
)
map_table

# %%
# Inspect the MAP candidates
# --------------------------
#
# Each candidate is labelled ``above``, ``below``, or ``in_band`` relative to the
# regression band. The first ``in_band`` row is the selected MAP; later candidates
# remain visible so the decision can be checked rather than treated as a black box.

candidate_table = pd.DataFrame(
    [
        {
            "duration_s": candidate.duration_s,
            "max_power_w": round(candidate.max_power, 1),
            "status": candidate.status,
        }
        for candidate in map_estimate.candidates
    ]
)
candidate_table

# %%
# Compare the four FTP methods
# ----------------------------
#
# :func:`trainhard.analytics.compute_ftp` combines the 20-minute proxy, the direct
# 60-minute effort, and two critical-power models fitted from 3 to 20 minutes.
# The critical-power estimates are converted to FTP with the library's fixed 0.96
# ratio. Their different values show why the method and available durations matter.

ftp_estimate = compute_ftp(points)
ftp_table = pd.DataFrame(
    [
        {"method": "20 min x 0.95", "ftp_w": ftp_estimate.ftp_20min, "r_squared": None},
        {"method": "60 min direct", "ftp_w": ftp_estimate.ftp_60min, "r_squared": None},
        {
            "method": "2-parameter CP",
            "ftp_w": ftp_estimate.ftp_cp2,
            "r_squared": ftp_estimate.cp2.r_squared,
        },
        {
            "method": "3-parameter CP",
            "ftp_w": ftp_estimate.ftp_cp3,
            "r_squared": ftp_estimate.cp3.r_squared,
        },
    ]
)
ftp_table["ftp_w"] = ftp_table["ftp_w"].round(1)
ftp_table["r_squared"] = ftp_table["r_squared"].round(3)
ftp_table

# %%
# Plot the curve and threshold estimates
# --------------------------------------
#
# The left panel marks the MAP regression points, candidate windows, and selected
# MAP on the power-duration curve. The sprint is visible at the shortest durations,
# while the MAP fit still uses the longer efforts. The right panel compares the
# four FTP values. Both vertical axes are in watts; the curve's horizontal axis
# uses a logarithmic duration scale.

fig, (curve_ax, ftp_ax) = plt.subplots(1, 2, figsize=(11, 4))
curve_ax.plot(*zip(*points, strict=True), marker="o", label="Power curve")
curve_ax.scatter(*zip(*map_estimate.fit_points, strict=True), color="C1", label="MAP fit")
curve_ax.scatter(
    [candidate.duration_s for candidate in map_estimate.candidates],
    [candidate.max_power for candidate in map_estimate.candidates],
    color="C2",
    label="MAP candidates",
)
curve_ax.axhline(map_estimate.map_power, color="C2", linestyle="--", alpha=0.7)
curve_ax.set_xscale("log")
curve_ax.set_xlabel("Duration (s)")
curve_ax.set_ylabel("Peak power (W)")
curve_ax.set_title("MAP fit and candidates")
curve_ax.legend(fontsize=8)
curve_ax.grid(True, which="both", alpha=0.3)

ftp_ax.bar(ftp_table["method"], ftp_table["ftp_w"], color="C0")
ftp_ax.set_xlabel("Estimation method")
ftp_ax.set_ylabel("FTP estimate (W)")
ftp_ax.set_title("FTP method comparison")
ftp_ax.tick_params(axis="x", rotation=25)
ftp_ax.grid(axis="y", alpha=0.3)
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.analytics.compute_map` exposes its regression and candidate
# decisions, while :func:`trainhard.analytics.compute_ftp` keeps four FTP methods
# side by side instead of hiding their different assumptions. See
# :doc:`/user_guide/thresholds` for the equations, fitting windows, and limits.
