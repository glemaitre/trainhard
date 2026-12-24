"""
Align long endurance blocks with timing slack
=============================================

Learn how to align ordered endurance blocks when their ridden durations differ
from the prescription. Use :func:`trainhard.align_elastic_segments` for long,
multi-level layouts whose zone changes are not exactly on the clock.
"""

# %%
# Compare prescribed and ridden blocks
# ------------------------------------
#
# The prescription is 30, 20, and 10 minutes at three power targets. The synthetic
# ride stretches the first block and shortens the next two, with warm-up and
# cool-down around it. The DataFrame compares durations in seconds and targets in
# watts without dumping the full 1 Hz arrays.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard.analytics import align_elastic_segments, series_from_segments

durations = [1800, 1200, 600]
ridden_durations = [1980, 1080, 540]
targets = [171.0, 210.0, 240.0]
prescribed = series_from_segments(durations, targets)
ridden = series_from_segments(ridden_durations, targets)
warmup = np.full(90, 110.0)
cooldown = np.full(50, 100.0)
observed = np.concatenate([warmup, ridden, cooldown])
comparison_table = pd.DataFrame(
    {
        "block": ["I2", "I3", "I4"],
        "prescribed_duration_s": durations,
        "ridden_duration_s": ridden_durations,
        "target_power_w": targets,
    }
)
comparison_table  # noqa: B018

# %%
# Fit the elastic alignment
# -------------------------
#
# :func:`trainhard.align_elastic_segments` keeps the block order but allows each
# duration to stretch or shrink within its slack band. The native result reports
# the offset in seconds, Pearson score, match decision, and block boundaries.

fit = align_elastic_segments(observed, durations, targets)
fit  # noqa: B018

# %%
# Read the aligned block boundaries
# ---------------------------------
#
# Each row is one placed block. Start and end are seconds from the beginning of
# the ride, while ``duration_s`` shows how much the elastic fit stretched or
# shortened that block relative to the prescription.

bounds_table = pd.DataFrame(
    {
        "block": ["I2", "I3", "I4"],
        "start_s": fit.bounds[:-1],
        "end_s": fit.bounds[1:],
        "duration_s": np.diff(fit.bounds),
        "target_power_w": targets,
    }
)
bounds_table  # noqa: B018

# %%
# Compare elastic and clock-cut targets
# -------------------------------------
#
# The solid colored line uses the fitted boundaries; the dashed line keeps every
# block at its prescribed duration. Their separation shows why timing slack
# matters. Time is in seconds and power is in watts.

fig, ax = plt.subplots()
time_s = np.arange(observed.size)
ax.plot(time_s, observed, label="Ride power", color="0.4")
placed = np.full_like(observed, np.nan)
for start, end, watts in zip(fit.bounds[:-1], fit.bounds[1:], targets, strict=True):
    placed[int(start) : int(end)] = watts
ax.plot(time_s, placed, label="Elastic target")
clock = np.full_like(observed, np.nan)
clock[fit.offset : fit.offset + prescribed.size] = prescribed
ax.plot(time_s, clock, linestyle="--", color="C1", alpha=0.7, label="Clock-cut target")
ax.set_xlabel("Time (s)")
ax.set_ylabel("Power (W)")
ax.set_title("Endurance blocks with drifted zone lengths")
ax.legend()
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.align_elastic_segments` warps block durations, and
# :func:`trainhard.analytics.series_from_segments` builds the clock-cut target.
# Read the `interval-detection guide
# <https://glemaitre.github.io/trainhard/user_guide/interval_detection.html>`_
# for slack limits, ordered placement, and score interpretation.
