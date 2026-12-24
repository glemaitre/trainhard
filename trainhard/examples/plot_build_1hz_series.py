"""
Build 1 Hz power and heart-rate series
======================================

Learn how parsed records become contiguous per-second arrays and how missing
samples are filled. Use :func:`trainhard.analytics.build_1hz_power_series` and
:func:`trainhard.analytics.build_1hz_hr_series` before computing curves or window
summaries.
"""

# %%
# Create records with short and long gaps
# ---------------------------------------
#
# The synthetic records span 24 seconds. Both channels are missing at seconds
# 3--4 (a short gap) and 10--16 (a long gap). Fixed-seed noise provides realistic
# values without requiring a workout file or a hub generator. Samples are rounded
# to one decimal to keep the tables readable.

from datetime import UTC, datetime, timedelta

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard.analytics import build_1hz_hr_series, build_1hz_power_series

rng = np.random.default_rng(42)
start = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
power_samples = (180.0 + rng.normal(0.0, 5.0, size=24)).round(1)
hr_samples = (150.0 + rng.normal(0.0, 2.0, size=24)).round(1)
missing = {3, 4}.union(range(10, 17))
records = [
    {
        "timestamp": start + timedelta(seconds=second),
        "power": None if second in missing else float(power_samples[second]),
        "heart_rate": None if second in missing else float(hr_samples[second]),
    }
    for second in range(24)
]
record_table = pd.DataFrame(records)
record_table

# %%
# Build both contiguous series
# ----------------------------
#
# :func:`trainhard.analytics.build_1hz_power_series` fills every missing second
# with 0 W by default; ``despike=False`` isolates gap filling from spike removal
# in this example. :func:`trainhard.analytics.build_1hz_hr_series` forward-fills
# at most five seconds and leaves the rest of a longer gap as NaN.

power_1hz = build_1hz_power_series(records, start, despike=False)
hr_1hz = build_1hz_hr_series(records, start)
gap_table = pd.DataFrame(
    {
        "time_s": np.arange(24),
        "recorded_power_w": [row["power"] for row in records],
        "power_1hz_w": power_1hz,
        "recorded_hr_bpm": [row["heart_rate"] for row in records],
        "hr_1hz_bpm": hr_1hz,
    }
)
gap_table

# %%
# Compare recorded and filled samples
# -----------------------------------
#
# Markers show recorded values and lines show the contiguous series. Power drops
# to zero throughout both gaps. Heart rate carries the last observation through
# the short gap and five seconds of the long gap, then remains missing until new
# data arrives.

fig, (power_ax, hr_ax) = plt.subplots(2, 1, sharex=True, figsize=(9, 6))
time_s = np.arange(24)
power_ax.scatter(time_s, [row["power"] for row in records], label="Recorded", color="C0")
power_ax.plot(time_s, power_1hz, label="1 Hz series", color="C1")
power_ax.set_ylabel("Power (W)")
power_ax.set_title("Power gaps fill with 0 W")
power_ax.legend()
power_ax.grid(alpha=0.3)

hr_ax.scatter(time_s, [row["heart_rate"] for row in records], label="Recorded", color="C0")
hr_ax.plot(time_s, hr_1hz, label="1 Hz series", color="C1")
hr_ax.set_xlabel("Time (s)")
hr_ax.set_ylabel("Heart rate (bpm)")
hr_ax.set_title("Heart-rate gaps forward-fill for at most 5 s")
hr_ax.legend()
hr_ax.grid(alpha=0.3)
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.analytics.build_1hz_power_series` treats missing power as 0 W
# by default, whereas :func:`trainhard.analytics.build_1hz_hr_series` limits
# forward filling and preserves longer gaps as missing data. See
# :doc:`/user_guide/one_hz_series` for every channel's fill rule and the effect
# on rolling means.
