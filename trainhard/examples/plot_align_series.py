"""
Align a planned power profile
=============================

Learn how to locate a prescribed power profile inside a longer ride. Use
:func:`trainhard.align_series` for layouts whose block durations should remain
fixed; the elastic-alignment example covers transitions that drift in time.
"""

# %%
# Define the prescribed blocks
# ----------------------------
#
# :func:`trainhard.analytics.series_from_segments` rasterizes four constant-power
# blocks into a 1 Hz target. The DataFrame shows the prescription before it is
# aligned: each duration is in seconds and each target is in watts.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from trainhard.analytics import align_series, series_from_segments

durations = [30, 20, 30, 20]
targets = [280.0, 140.0, 280.0, 140.0]
template = series_from_segments(durations, targets)
prescription_table = pd.DataFrame(
    {
        "block": [1, 2, 3, 4],
        "duration_s": durations,
        "target_power_w": targets,
    }
)
prescription_table  # noqa: B018

# %%
# Create the observed ride
# ------------------------
#
# The target follows 45 seconds of warm-up and precedes 25 seconds of cool-down.
# Scaling by 0.95 and adding 8 W changes the ridden watts without changing the
# profile's shape. The table shows rows around the warm-up/target boundary.

warmup = np.full(45, 110.0)
cooldown = np.full(25, 100.0)
observed = np.concatenate([warmup, template * 0.95 + 8.0, cooldown])
observed_table = pd.DataFrame({"time_s": np.arange(observed.size), "power_w": observed})
observed_table.iloc[40:50]

# %%
# Find the best rigid offset
# --------------------------
#
# :func:`trainhard.align_series` slides the target across the ride and maximizes
# Pearson correlation. In the native result, ``offset`` is seconds from the ride
# start, ``score`` is the correlation, and ``matched`` records whether the score
# passes the minimum threshold.

fit = align_series(observed, template)
fit  # noqa: B018

# %%
# Compare the target with the ride
# --------------------------------
#
# The gray line is observed power and the colored line is the target placed at
# the detected offset. The dashed line marks that offset; both axes include
# their units so the alignment can be checked directly against the ride.

fig, ax = plt.subplots()
time_s = np.arange(observed.size)
ax.plot(time_s, observed, label="Ride power", color="0.4")
placed = np.full_like(observed, np.nan)
placed[fit.offset : fit.offset + template.size] = template
ax.plot(time_s, placed, label="Aligned target")
ax.axvline(
    fit.offset,
    color="C1",
    linestyle="--",
    label=f"Offset = {fit.offset} s",
)
ax.set_xlabel("Time (s)")
ax.set_ylabel("Power (W)")
ax.set_title("Block layout aligned to the ride")
ax.legend()
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.align_series` finds a fixed-duration placement, while
# :func:`trainhard.analytics.series_from_segments` builds its 1 Hz target. Read
# the `interval-detection guide
# <https://glemaitre.github.io/trainhard/user_guide/interval_detection.html>`_
# for the lag search, score, and matching threshold.
