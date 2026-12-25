"""
Power-duration curve
====================

Learn how to turn a 1 Hz power series into mean maximal power (MMP) over fixed
durations. Use :func:`trainhard.compute_power_curve` to compare best efforts
across durations or to build input for threshold estimates.
"""

# %%
# Create a synthetic ride
# -----------------------
#
# The ride lasts 20 minutes at about 250 W, with a five-minute effort at about
# 320 W starting after eight minutes. Random noise makes the rolling efforts
# realistic. This setup cell has no output.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard import compute_power_curve

rng = np.random.default_rng(0)
power = np.full(20 * 60, 250.0)
power[8 * 60 : 13 * 60] = 320.0
power += rng.normal(0.0, 8.0, size=power.size)

# %%
# Inspect the power samples
# -------------------------
#
# The first five rows show the time in seconds and power in watts. Checking the
# input before computing rolling windows helps distinguish the synthetic effort
# from the curve calculated in the next cell.

power_preview = pd.DataFrame({"time_s": np.arange(power.size), "power_w": power}).head()
power_preview

# %%
# Calculate selected curve points
# -------------------------------
#
# :func:`trainhard.compute_power_curve` computes every duration that fits in the
# ride. The table keeps four representative durations and omits the large
# histograms. ``max_power_w`` is the MMP in watts, and ``samples_count`` is the
# number of rolling windows behind that duration.

curve = compute_power_curve(power)
selected_durations = {1, 60, 300, 1200}
curve_table = pd.DataFrame(
    [
        {
            "duration_s": point.duration_s,
            "max_power_w": round(point.max_power, 1),
            "samples_count": point.samples_count,
        }
        for point in curve
        if point.duration_s in selected_durations
    ]
)
curve_table

# %%
# Plot the complete curve
# -----------------------
#
# Each marker is one duration. The logarithmic time axis makes short and long
# efforts readable together; the vertical axis shows MMP in watts. A declining
# curve is expected because a longer window includes more varying effort.

fig, ax = plt.subplots()
durations = [point.duration_s for point in curve]
watts = [point.max_power for point in curve]
ax.plot(durations, watts, marker="o")
ax.set_xscale("log")
ax.set_xlabel("Duration (s)")
ax.set_ylabel("Mean maximal power (W)")
ax.set_title("Power-duration curve")
ax.grid(True, which="both", alpha=0.3)
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.compute_power_curve` returns MMP and a histogram for each
# duration, providing the rolling-window results used for curve aggregation and
# threshold estimation. See :doc:`/user_guide/curves` for the duration ladder,
# histogram storage, and when MMP can rise with duration.
