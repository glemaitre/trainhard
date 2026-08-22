from __future__ import annotations

from datetime import date, timedelta

import pytest

from trainhard.domain.analytics.pmc import compute_pmc


def test_compute_pmc_rest_days_decay() -> None:
    start = date(2026, 1, 1)
    daily = {start: 100.0}
    points = compute_pmc(daily, start=start, end=start + timedelta(days=2))
    assert len(points) == 3
    assert points[0].tss == 100.0
    assert points[1].tss == 0.0
    assert points[1].ctl < points[0].ctl
    assert points[0].tsb == pytest.approx(points[0].ctl - points[0].atl)


def test_compute_pmc_rejects_non_positive_tau() -> None:
    with pytest.raises(ValueError):
        compute_pmc({}, start=date(2026, 1, 1), end=date(2026, 1, 2), tau_ctl=0)


def test_compute_pmc_empty_when_start_after_end() -> None:
    assert compute_pmc({}, start=date(2026, 1, 2), end=date(2026, 1, 1)) == []
