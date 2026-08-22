"""Banister / TrainingPeaks Performance Manager (PMC).

Pure computation: take a per-day TSS map and produce daily CTL ("fitness"),
ATL ("fatigue") and TSB ("form") via the standard EWMA recurrence

    next = prev + (tss_today - prev) / tau

where the time constants default to ``tau_ctl = 42`` and ``tau_atl = 7`` —
the values used by TrainingPeaks and originally derived from Banister's
fitness-fatigue impulse-response model.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

# Defaults match TrainingPeaks' Performance Manager.
CTL_TAU_DEFAULT = 42  # days — "fitness" time constant
ATL_TAU_DEFAULT = 7   # days — "fatigue" time constant


@dataclass
class PmcPoint:
    day: date
    tss: float
    ctl: float
    atl: float
    tsb: float


def compute_pmc(
    daily_tss: dict[date, float],
    *,
    start: date,
    end: date,
    initial_ctl: float = 0.0,
    initial_atl: float = 0.0,
    tau_ctl: int = CTL_TAU_DEFAULT,
    tau_atl: int = ATL_TAU_DEFAULT,
) -> list[PmcPoint]:
    """Return one PMC sample per day in ``[start, end]`` inclusive.

    Days not present in ``daily_tss`` contribute ``0`` TSS (rest days).
    Walking from ``start`` to ``end`` is O(n); the EWMA is computed
    incrementally so initial conditions decay with ~5τ days of data.

    For accurate CTL on the first day of the returned window, callers should
    warm up the computation by starting ``start`` ≥ ~5·τ_ctl days before
    the date range they actually want to display, then slice the result.
    """
    if start > end:
        return []
    if tau_ctl <= 0 or tau_atl <= 0:
        raise ValueError("tau_ctl and tau_atl must be positive")

    ctl = float(initial_ctl)
    atl = float(initial_atl)
    out: list[PmcPoint] = []
    cur = start
    while cur <= end:
        tss = float(daily_tss.get(cur, 0.0))
        ctl = ctl + (tss - ctl) / tau_ctl
        atl = atl + (tss - atl) / tau_atl
        out.append(PmcPoint(day=cur, tss=tss, ctl=ctl, atl=atl, tsb=ctl - atl))
        cur += timedelta(days=1)
    return out
