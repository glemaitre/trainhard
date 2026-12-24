"""
Summarize ride windows and normalized power
===========================================

Learn how to compare prescribed or detected ride windows with average power and
normalized power (NP). Use :func:`trainhard.summarize_windows` for per-window
statistics and :func:`trainhard.analytics.normalized_power` for a complete series.
"""

# %%
# Create four synthetic windows
# -----------------------------
#
# Each five-minute window has a different power pattern: steady, hard/easy,
# hard, and a ramp. Heart rate responds to the same synthetic effort. Fixed-seed
# noise makes the comparison realistic while keeping the example reproducible.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard import summarize_windows
from trainhard.analytics import normalized_power

rng = np.random.default_rng(21)
windows = [(0, 300), (300, 600), (600, 900), (900, 1200)]
power = np.concatenate(
    [
        np.full(300, 180.0),
        np.concatenate([np.full(150, 300.0), np.full(150, 120.0)]),
        np.full(300, 300.0),
        np.linspace(120.0, 300.0, 300),
    ]
)
power += rng.normal(0.0, 3.0, size=power.size)
heart_rate = 100.0 + 0.25 * power + rng.normal(0.0, 1.5, size=power.size)

# %%
# Summarize each window
# ---------------------
#
# Window boundaries are start-inclusive and end-exclusive seconds.
# :func:`trainhard.summarize_windows` ignores non-finite samples and returns one
# result per non-empty window. NP uses a 30-second rolling mean followed by the
# fourth-power mean, so it responds more strongly to hard efforts than average
# power does.

summaries = summarize_windows(windows, power=power, hr=heart_rate)
summary_table = pd.DataFrame(
    [
        {
            "window": label,
            "start_s": row.start_s,
            "end_s": row.end_s,
            "avg_power_w": round(row.avg_power, 1),
            "normalized_power_w": round(row.normalized_power, 1),
            "avg_hr_bpm": round(row.avg_heart_rate, 1),
        }
        for label, row in zip(["Steady", "Hard/easy", "Hard", "Ramp"], summaries, strict=True)
    ]
)
summary_table

# %%
# Calculate normalized power directly
# -----------------------------------
#
# :func:`trainhard.analytics.normalized_power` also accepts a complete 1 Hz
# series. The full-ride comparison shows NP beside the ordinary arithmetic mean;
# both are reported in watts.

ride_comparison = pd.DataFrame(
    {
        "metric": ["Average power", "Normalized power"],
        "power_w": [round(float(np.mean(power)), 1), round(normalized_power(power), 1)],
    }
)
ride_comparison

# %%
# Plot power and window boundaries
# --------------------------------
#
# The line shows every synthetic 1 Hz sample, and the dashed lines separate the
# four summarized windows. Time is in seconds and power is in watts, so the table
# can be checked against the efforts that produced it.

fig, ax = plt.subplots()
time_s = np.arange(power.size)
ax.plot(time_s, power, label="Ride power")
for start, _ in windows[1:]:
    ax.axvline(start, color="0.4", linestyle="--", alpha=0.7)
for label, (start, end) in zip(["Steady", "Hard/easy", "Hard", "Ramp"], windows, strict=True):
    ax.text((start + end) / 2, 340, label, ha="center")
ax.set_xlabel("Time (s)")
ax.set_ylabel("Power (W)")
ax.set_title("Synthetic ride windows")
ax.legend()
ax.grid(alpha=0.3)
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.summarize_windows` keeps window statistics aligned with their
# boundaries, and :func:`trainhard.analytics.normalized_power` exposes the same NP
# calculation for an entire ride.
