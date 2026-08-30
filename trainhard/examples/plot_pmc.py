"""
Performance Manager Chart
=========================

``compute_pmc`` turns a per-day TSS map into CTL, ATL, and TSB.
"""

from datetime import date, timedelta

import matplotlib.pyplot as plt

from trainhard import compute_pmc

start = date(2026, 1, 1)
daily_tss = {start + timedelta(days=i): 80.0 if i % 7 not in {5, 6} else 0.0 for i in range(28)}
points = compute_pmc(daily_tss, start=start, end=start + timedelta(days=27))
print("day", "tss", "ctl", "atl", "tsb")
for point in points[::7]:
    print(point.day, f"{point.tss:.0f}", f"{point.ctl:.1f}", f"{point.atl:.1f}", f"{point.tsb:.1f}")

fig, ax = plt.subplots()
ax.plot([p.day for p in points], [p.ctl for p in points], label="CTL")
ax.plot([p.day for p in points], [p.atl for p in points], label="ATL")
ax.plot([p.day for p in points], [p.tsb for p in points], label="TSB")
ax.legend()
ax.set_title("Performance Manager Chart")
plt.show()
