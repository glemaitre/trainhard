"""
Heart-rate-duration curve
=========================

Learn how to turn a 1 Hz heart-rate series into peak rolling-mean heart rate
over fixed durations. Use :func:`trainhard.compute_hr_curve` to compare best
efforts across durations with the same curve representation used for power.
"""

# %%
# Create a synthetic ride
# -----------------------
#
# The ride lasts 20 minutes with a 135 bpm baseline and two target efforts of
# 165 and 175 bpm. A 25 s exponential filter makes heart rate rise and decay
# gradually instead of jumping to each target. Random noise with a standard
# deviation of 1 bpm adds small fluctuations, so the shortest peak can slightly
# exceed the 175 bpm target. This setup cell has no output.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard import compute_hr_curve

rng = np.random.default_rng(11)
target_hr = np.full(20 * 60, 135.0)
target_hr[4 * 60 : 7 * 60] = 165.0
target_hr[11 * 60 : 14 * 60] = 175.0
heart_rate = pd.Series(target_hr).ewm(alpha=0.04, adjust=False).mean().to_numpy()
heart_rate = heart_rate + rng.normal(0.0, 1.0, size=heart_rate.size)

# %%
# Inspect the heart-rate samples
# ------------------------------
#
# The rows around the first effort show the underlying filtered rise over several
# seconds, with small fluctuations, rather than an instant step. Time is in seconds
# and heart rate is in beats per minute.

hr_preview = (
    pd.DataFrame({"time_s": np.arange(heart_rate.size), "heart_rate_bpm": heart_rate})
    .iloc[4 * 60 - 5 : 4 * 60 + 6]
    .round(1)
)
hr_preview

# %%
# Calculate selected curve points
# -------------------------------
#
# :func:`trainhard.compute_hr_curve` computes every duration that fits in the
# ride. The table keeps four representative durations and omits the large
# histograms. ``max_hr_bpm`` is the peak rolling mean, and ``samples_count`` is
# the number of rolling windows behind that duration.

curve = compute_hr_curve(heart_rate)
selected_durations = {1, 60, 300, 1200}
curve_table = pd.DataFrame(
    [
        {
            "duration_s": point.duration_s,
            "max_hr_bpm": round(point.max_hr, 1),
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
# efforts readable together; the vertical axis shows peak rolling-mean heart
# rate in beats per minute.

fig, ax = plt.subplots()
durations = [point.duration_s for point in curve]
peak_hr = [point.max_hr for point in curve]
ax.plot(durations, peak_hr, marker="o")
ax.set_xscale("log")
ax.set_xlabel("Duration (s)")
ax.set_ylabel("Peak rolling-mean heart rate (bpm)")
ax.set_title("Heart-rate-duration curve")
ax.grid(True, which="both", alpha=0.3)
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.compute_hr_curve` returns a peak and a histogram for each
# duration, providing the same rolling-window representation as a power curve.
# See :doc:`/user_guide/curves` for rolling windows, histograms, and aggregation.
