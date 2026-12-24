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
#: Default chronic training-load (fitness) EWMA time constant in days.
CTL_TAU_DEFAULT = 42
#: Default acute training-load (fatigue) EWMA time constant in days.
ATL_TAU_DEFAULT = 7


@dataclass
class PmcPoint:
    """Store Performance Manager Chart values for one calendar day.

    Contain the day's training stress and the exponentially weighted fitness,
    fatigue, and form values after applying that day's training stress.

    Attributes
    ----------
    day : datetime.date
        Calendar day represented by the point.
    tss : float
        Training stress score assigned to the day; missing input days use zero.
    ctl : float
        Chronic training load, or fitness, in TSS units after the daily update.
    atl : float
        Acute training load, or fatigue, in TSS units after the daily update.
    tsb : float
        Training stress balance, or form, in TSS units; equal to ``ctl - atl``.
    """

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

    Parameters
    ----------
    daily_tss : dict[date, float]
        Training stress score per calendar day. Missing days are rest days.
    start : datetime.date
        First calendar day in the inclusive output window.
    end : datetime.date
        Last calendar day in the inclusive output window. If ``start > end``,
        return an empty list.
    initial_ctl : float, optional
        Chronic training load in TSS units on the morning of ``start``. Default
        is 0.0.
    initial_atl : float, optional
        Acute training load in TSS units on the morning of ``start``. Default is
        0.0.
    tau_ctl : int, optional
        Positive chronic-load time constant in days. Default is 42.
    tau_atl : int, optional
        Positive acute-load time constant in days. Default is 7.

    Returns
    -------
    list of PmcPoint
        One point per day with ``tss``, ``ctl``, ``atl``, and ``tsb``.

    Raises
    ------
    ValueError
        If ``tau_ctl`` or ``tau_atl`` is not positive and ``start <= end``.

    Examples
    --------
    >>> from datetime import date
    >>> from trainhard import compute_pmc
    >>> compute_pmc({date(2026, 1, 1): 100.0}, start=date(2026, 1, 1), end=date(2026, 1, 1))[0].tss
    100.0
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
