"""
Power-duration curve
====================

From a 1 Hz power series, compute max mean power at several durations.
"""

import matplotlib.pyplot as plt
import numpy as np

from trainhard import compute_power_curve

rng = np.random.default_rng(0)
power = np.full(20 * 60, 250.0)
power[8 * 60 : 13 * 60] = 320.0
power += rng.normal(0.0, 8.0, size=power.size)

curve = compute_power_curve(power)
durations = [point.duration_s for point in curve]
watts = [point.max_power for point in curve]
for point in curve:
    if point.duration_s in {1, 60, 300, 1200}:
        print(f"{point.duration_s:>5}s  {point.max_power:.0f} W")

fig, ax = plt.subplots()
ax.plot(durations, watts, marker="o")
ax.set_xscale("log")
ax.set_xlabel("duration (s)")
ax.set_ylabel("max mean power (W)")
ax.set_title("Power-duration curve")
plt.show()
