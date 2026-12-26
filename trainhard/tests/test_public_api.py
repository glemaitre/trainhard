from trainhard import (
    compute_hr_curve,
    compute_pmc,
    compute_power_curve,
    compute_power_curve_after_work,
    parse_activity,
)
from trainhard.analytics import compute_ftp, compute_map
from trainhard.io import parse_activity_from_bytes


def test_top_level_exports() -> None:
    assert parse_activity is parse_activity_from_bytes
    assert callable(compute_power_curve)
    assert callable(compute_power_curve_after_work)
    assert callable(compute_hr_curve)
    assert callable(compute_pmc)
    assert callable(compute_map)
    assert callable(compute_ftp)
