"""
Align long endurance blocks with timing slack
=============================================

``align_elastic_segments`` keeps the prescribed I2 → I3 → I4 order but lets
each block stretch or shrink when zone changes are not on the clock.
"""

import matplotlib.pyplot as plt
import numpy as np

from trainhard.analytics import align_elastic_segments, series_from_segments

durations = [1800, 1200, 600]
targets = [171.0, 210.0, 240.0]
prescribed = series_from_segments(durations, targets)
# Same hour, but I2 ran long and I3 / I4 were short.
ridden = series_from_segments([1980, 1080, 540], targets)
warmup = np.full(90, 110.0)
cooldown = np.full(50, 100.0)
observed = np.concatenate([warmup, ridden, cooldown])

fit = align_elastic_segments(observed, durations, targets)
print(f"offset {fit.offset}s  r={fit.score:.3f}  matched={fit.matched}")
print(f"bounds {fit.bounds.tolist()}")

fig, ax = plt.subplots()
ax.plot(observed, label="ride power", color="0.4")
placed = np.full_like(observed, np.nan)
for start, end, watts in zip(fit.bounds[:-1], fit.bounds[1:], targets, strict=True):
    placed[int(start) : int(end)] = watts
ax.plot(placed, label="elastic target")
clock = np.full_like(observed, np.nan)
clock[fit.offset : fit.offset + prescribed.size] = prescribed
ax.plot(clock, linestyle="--", color="C1", alpha=0.7, label="clock-cut target")
ax.set_xlabel("time (s)")
ax.set_ylabel("power (W)")
ax.set_title("Critical-hour blocks with drifted zone lengths")
ax.legend()
plt.show()
