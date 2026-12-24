"""
Performance Manager Chart
=========================

Learn how daily training stress becomes fitness (CTL), fatigue (ATL), and form
(TSB). Use :func:`trainhard.compute_pmc` when you have a day-to-TSS mapping and
want to inspect training load over time.
"""

# %%
# Create a synthetic training history
# -----------------------------------
#
# Four weeks contain 80 TSS on five days per week and zero TSS on the other two
# days. This setup cell only builds the mapping; the next cell displays it.

from datetime import date, timedelta

import matplotlib.pyplot as plt
import pandas as pd

from trainhard import compute_pmc

start = date(2026, 1, 1)
daily_tss = {start + timedelta(days=i): 80.0 if i % 7 not in {5, 6} else 0.0 for i in range(28)}

# %%
# Inspect the daily training stress
# ---------------------------------
#
# Each DataFrame row is one calendar day, and ``training_stress_tss`` is that
# day's training stress score. Rest days remain explicit zeroes in this synthetic
# history; :func:`trainhard.compute_pmc` also treats missing days as zero.

daily_table = pd.DataFrame(
    [(day, daily_tss[day]) for day in sorted(daily_tss)],
    columns=["day", "training_stress_tss"],
)
daily_table

# %%
# Calculate PMC samples
# ---------------------
#
# :func:`trainhard.compute_pmc` returns one sample per day. This compact table
# keeps every seventh day: CTL is the 42-day fitness average, ATL is the 7-day
# fatigue average, and TSB is CTL minus ATL. Daily training stress is measured
# in TSS; CTL, ATL, and TSB are rates in TSS per day (TSS/d).

points = compute_pmc(daily_tss, start=start, end=start + timedelta(days=27))
pmc_table = pd.DataFrame(
    [
        {
            "day": point.day,
            "training_stress_tss": point.tss,
            "ctl_tss_per_day": round(point.ctl, 1),
            "atl_tss_per_day": round(point.atl, 1),
            "tsb_tss_per_day": round(point.tsb, 1),
        }
        for point in points[::7]
    ]
)
pmc_table

# %%
# Plot fitness, fatigue, and form
# -------------------------------
#
# The lines use every daily sample rather than the weekly table above. CTL moves
# slowly, ATL responds faster, and TSB rises when fitness exceeds fatigue. The
# vertical axis gives these rates in TSS per day (TSS/d).

fig, ax = plt.subplots()
days = [point.day for point in points]
ax.plot(days, [point.ctl for point in points], label="CTL")
ax.plot(days, [point.atl for point in points], label="ATL")
ax.plot(days, [point.tsb for point in points], label="TSB")
ax.set_xlabel("Date")
ax.set_ylabel("PMC rate (TSS/d)")
ax.set_title("Performance Manager Chart")
ax.legend()
ax.grid(alpha=0.3)
fig.autofmt_xdate()
fig.tight_layout()
plt.show()

# %%
# Conclusion
# ----------
#
# :func:`trainhard.compute_pmc` turns daily TSS into CTL, ATL, and TSB rates,
# with missing days contributing zero training stress. See
# :doc:`/user_guide/pmc` for the recurrence, defaults, and warm-up behavior.
