"""
Align a planned power profile
=============================

``align_series`` slides a rasterized block layout along a ride and picks the
lag with the highest Pearson correlation.
"""

import matplotlib.pyplot as plt
import numpy as np

from trainhard.analytics import align_series, series_from_segments

template = series_from_segments([30, 20, 30, 20], [280.0, 140.0, 280.0, 140.0])
warmup = np.full(45, 110.0)
cooldown = np.full(25, 100.0)
observed = np.concatenate([warmup, template * 0.95 + 8.0, cooldown])

fit = align_series(observed, template)
print(f"offset {fit.offset}s  r={fit.score:.3f}  matched={fit.matched}")

fig, ax = plt.subplots()
ax.plot(observed, label="ride power", color="0.4")
placed = np.full_like(observed, np.nan)
placed[fit.offset : fit.offset + template.size] = template
ax.plot(placed, label="aligned target")
ax.axvline(fit.offset, color="C1", linestyle="--")
ax.set_xlabel("time (s)")
ax.set_ylabel("power (W)")
ax.set_title("Block layout aligned to the ride")
ax.legend()
plt.show()
