from __future__ import annotations

import numpy as np

from trainhard.analytics import align_elastic_segments, series_from_segments


def _hour(
    i2: int,
    i3: int,
    i4: int,
    *,
    i2_w: float = 171.0,
    i3_w: float = 210.0,
    i4_w: float = 240.0,
) -> np.ndarray:
    return series_from_segments([i2, i3, i4], [i2_w, i3_w, i4_w])


def test_elastic_exact_critical_hour_keeps_prescription() -> None:
    block = _hour(1800, 1200, 600)
    observed = np.concatenate([np.full(90, 110.0), block, np.full(40, 110.0)])
    fit = align_elastic_segments(observed, [1800, 1200, 600], [171.0, 210.0, 240.0])
    assert fit.matched
    assert fit.offset == 90
    np.testing.assert_array_equal(fit.bounds, [90, 1890, 3090, 3690])


def test_elastic_recovers_stretched_and_shrunk_zones() -> None:
    observed = np.concatenate(
        [
            np.full(50, 110.0),
            _hour(1620, 1380, 540),
            np.full(30, 110.0),
        ]
    )
    fit = align_elastic_segments(observed, [1800, 1200, 600], [171.0, 210.0, 240.0])
    assert fit.matched
    assert fit.offset == 50
    lengths = np.diff(fit.bounds)
    assert lengths.tolist() == [1620, 1380, 540]


def test_elastic_absorbs_accumulated_hourly_drift() -> None:
    hours = [
        _hour(1980, 1200, 600),
        _hour(1980, 1200, 600),
        _hour(1980, 1200, 600),
    ]
    observed = np.concatenate([np.full(80, 100.0), *hours, np.full(60, 100.0)])
    durations = [1800, 1200, 600] * 3
    targets = [171.0, 210.0, 240.0] * 3
    fit = align_elastic_segments(observed, durations, targets)
    assert fit.matched
    assert fit.offset == 80
    lengths = np.diff(fit.bounds)
    assert lengths[0] == 1980
    assert lengths[3] == 1980
    assert lengths[6] == 1980
    assert int(fit.bounds[-1]) == 80 + 3 * (1980 + 1200 + 600)


def test_elastic_puts_boundary_inside_a_zone_ramp() -> None:
    i2 = np.full(1800, 171.0)
    ramp = np.linspace(171.0, 210.0, 120, dtype=np.float64)
    i3 = np.full(1080, 210.0)
    i4 = np.full(600, 240.0)
    observed = np.concatenate([np.full(40, 100.0), i2, ramp, i3, i4])
    fit = align_elastic_segments(observed, [1800, 1200, 600], [171.0, 210.0, 240.0])
    assert fit.matched
    boundary = int(fit.bounds[1])
    ramp_start = 40 + 1800
    ramp_end = ramp_start + 120
    assert ramp_start < boundary < ramp_end


def test_elastic_prefers_matching_levels_over_sharp_edges() -> None:
    """Coasting before a surge is a sharp edge that explains no prescribed level.

    The decoy blocks below have the prescribed durations and a dropout on every
    boundary, so each edge looks like a large improvement, but their bodies sit
    nowhere near the targets. Scoring edges without a bound lets three such
    boundaries outweigh the whole body fit and the real hour is skipped.
    """
    decoy = np.concatenate(
        [
            part
            for duration in (1800, 1200, 600)
            for part in (np.full(40, 20.0), np.full(duration - 40, 250.0))
        ]
        + [np.full(40, 20.0)]
    )
    observed = np.concatenate([decoy, _hour(1800, 1200, 600), np.full(60, 110.0)])
    fit = align_elastic_segments(observed, [1800, 1200, 600], [171.0, 210.0, 240.0])
    assert fit.matched
    assert fit.offset == decoy.size
    np.testing.assert_array_equal(np.diff(fit.bounds), [1800, 1200, 600])


def test_elastic_unstructured_ride_is_unmatched() -> None:
    fit = align_elastic_segments(
        np.full(5000, 200.0),
        [1800, 1200, 600],
        [171.0, 210.0, 240.0],
    )
    assert fit.matched is False
    assert fit.offset == 0
    assert fit.bounds.size == 0


def test_elastic_empty_inputs_are_unmatched() -> None:
    fit = align_elastic_segments(np.array([]), [1800], [171.0])
    assert fit.matched is False
