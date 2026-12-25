"""
Aggregate power curves across rides
===================================

Learn how to combine per-ride histograms, estimate percentiles, and exclude
sensor spikes with Tukey fences. Use
:func:`trainhard.analytics.aggregate_histograms`,
:func:`trainhard.analytics.percentiles_from_hist`,
:func:`trainhard.analytics.outlier_fences`, and
:func:`trainhard.analytics.outlier_rides` together across a ride history.
"""

# %%
# Create eight synthetic rides
# ----------------------------
#
# Every ride has a different hard block: durations span 60--270 s and targets
# vary from 360 to 420 W around a rising baseline. The eighth ride also contains
# a 60 s sensor spike at 1200 W. The varying efforts separate the duration curves
# and upper percentiles. Fixed-seed noise keeps the example reproducible.

from datetime import date, timedelta

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard import compute_power_curve
from trainhard.analytics import (
    aggregate_histograms,
    outlier_fences,
    outlier_rides,
    percentiles_from_hist,
)

rng = np.random.default_rng(7)
durations = (60, 180, 300)
rows = []
peak_rows = []
for ride_index in range(8):
    power = np.full(20 * 60, 220.0 + 5 * ride_index)
    block_start = 300 + 20 * ride_index
    block_duration = 60 + 30 * ride_index
    block_power = 360.0 + 20.0 * (ride_index % 4)
    power[block_start : block_start + block_duration] = block_power
    power += rng.normal(0.0, 4.0, size=power.size)
    if ride_index == 7:
        power[400:460] = 1200.0

    day = date(2026, 1, 1) + timedelta(days=ride_index)
    curve = compute_power_curve(power, durations=durations)
    for point in curve:
        rows.append(
            (
                ride_index,
                point.duration_s,
                point.histogram,
                point.max_power,
                point.samples_count,
                day,
            )
        )
        peak_rows.append((ride_index, point.duration_s, point.max_power, day))

peak_table = pd.DataFrame(peak_rows, columns=["ride_id", "duration_s", "max_power_w", "day"])
peak_table["max_power_w"] = peak_table["max_power_w"].round(1)
peak_table[peak_table["duration_s"] == 60]

# %%
# Calculate history-wide outlier fences
# -------------------------------------
#
# :func:`trainhard.analytics.outlier_fences` groups ride peaks by duration and
# computes ``Q3 + 1.5 * IQR``. At least four rides are required. The spiked ride
# lies above at least one fence, while the seven ordinary rides remain below them.

fences = outlier_fences(
    [(duration_s, max_power) for _ride_id, duration_s, max_power, _day in peak_rows]
)
fence_table = pd.DataFrame(
    [
        {"duration_s": duration_s, "upper_fence_w": round(fence, 1)}
        for duration_s, fence in sorted(fences.items())
    ]
)
fence_table

# %%
# Exclude outlier rides at every duration
# ---------------------------------------
#
# :func:`trainhard.analytics.outlier_rides` returns the key of each ride above a
# fence at any duration. Filtering by ride before aggregation keeps the ride set
# fixed; filtering each duration independently can make a longer duration's MMP
# exceed a shorter one.

excluded_ride_ids = outlier_rides(
    [(ride_id, duration_s, max_power) for ride_id, duration_s, max_power, _day in peak_rows],
    fences,
)
kept_rows = [row for row in rows if row[0] not in excluded_ride_ids]
pd.DataFrame({"excluded_ride_id": sorted(excluded_ride_ids)})

# %%
# Aggregate the retained histograms
# ---------------------------------
#
# :func:`trainhard.analytics.aggregate_histograms` sums bin counts across the
# retained rides for each duration. Passing ``fences=None`` keeps the ride-level
# exclusion applied above. The result reports kept ride counts, the best
# retained peak, and its day.

aggregate, _ = aggregate_histograms(
    [
        (duration_s, histogram, max_power, samples_count, day)
        for _ride_id, duration_s, histogram, max_power, samples_count, day in kept_rows
    ],
    fences=None,
)
aggregate_table = pd.DataFrame(
    [
        {
            "duration_s": duration_s,
            "rides_kept": aggregate[duration_s]["ride_count"],
            "best_power_w": round(aggregate[duration_s]["max_power"], 1),
            "best_day": aggregate[duration_s]["best_day"],
        }
        for duration_s in durations
    ]
)
aggregate_table

# %%
# Estimate percentiles from the bins
# ----------------------------------
#
# :func:`trainhard.analytics.percentiles_from_hist` reads the aggregated cumulative
# counts and returns bin-center estimates. The different block lengths and targets
# spread the upper percentiles instead of collapsing them onto the baseline.
# Resolution is one 10 W power bin, not the precision of the original samples.

quantiles = (0.5, 0.9, 0.95, 0.99)
percentile_table = pd.DataFrame(
    [
        {
            "duration_s": duration_s,
            "p50_w": values[0],
            "p90_w": values[1],
            "p95_w": values[2],
            "p99_w": values[3],
        }
        for duration_s in durations
        for values in [percentiles_from_hist(aggregate[duration_s]["histogram"], quantiles)]
    ]
)
percentile_table

# %%
# Plot the fence and aggregated histogram
# ---------------------------------------
#
# The left panel shows each ride's 60-second peak and its upper fence; red points
# belong to rides excluded at every duration. The right panel shows the retained
# rolling-window counts in each non-empty 10 W bin for the same duration. Both
# power axes are in watts.

fig, (peak_ax, hist_ax) = plt.subplots(1, 2, figsize=(11, 4))
sixty_second_rows = [row for row in peak_rows if row[1] == 60]
sixty_second_peaks = np.array(
    [max_power for _ride_id, _duration_s, max_power, _day in sixty_second_rows]
)
peak_ax.scatter(
    [day for _ride_id, _duration_s, _max_power, day in sixty_second_rows],
    sixty_second_peaks,
    c=[
        "C3" if ride_id in excluded_ride_ids else "C0"
        for ride_id, _duration_s, _max_power, _day in sixty_second_rows
    ],
)
peak_ax.axhline(fences[60], color="C3", linestyle="--", label="Upper fence")
peak_ax.set_xlabel("Ride day")
peak_ax.set_ylabel("60 s peak power (W)")
peak_ax.set_title("History-wide outlier fence")
peak_ax.legend()
peak_ax.grid(alpha=0.3)

histogram = np.asarray(aggregate[60]["histogram"])
nonempty_bins = np.flatnonzero(histogram)
bin_centers = (nonempty_bins + 0.5) * 10
hist_ax.bar(bin_centers, histogram[nonempty_bins], width=10)
hist_ax.set_xlabel("Rolling-mean power bin center (W)")
hist_ax.set_ylabel("Rolling-window count")
hist_ax.set_title("Aggregated 60 s power histogram")
hist_ax.grid(axis="y", alpha=0.3)
fig.autofmt_xdate()
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.analytics.outlier_fences` sets history-wide thresholds,
# :func:`trainhard.analytics.outlier_rides` excludes flagged rides at every
# duration, :func:`trainhard.analytics.aggregate_histograms` combines the
# retained rides, and :func:`trainhard.analytics.percentiles_from_hist`
# summarizes their shared histogram without storing every rolling window. See
# :doc:`/user_guide/curves` for the aggregation, fence, and percentile equations.
