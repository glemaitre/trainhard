from __future__ import annotations

import pytest
from trainhard_hub.domain.workouts.templates import (
    ASSUMED_SPEED_MPS,
    TEMPLATES,
    BlockLayout,
    BlockLayoutRepeat,
    BlockLayoutStep,
    DistanceEnd,
    OpenEnd,
    PowerTarget,
    TemplateSegment,
    TimeEnd,
    catalog_sort_key,
    estimate_block_layout,
    estimate_tss,
    expand_block_layout,
    get_template,
    parse_block_layout,
)


def test_templates_are_named_and_resolvable() -> None:
    assert TEMPLATES
    first = TEMPLATES[0]
    assert get_template(first.template_id) is first
    assert get_template("does-not-exist") is None


def test_estimate_tss_one_hour_at_ftp() -> None:
    est = estimate_tss([TemplateSegment(3600, 1.0, "FTP")])
    assert est.duration_h == 1.0
    assert round(est.tss) == 100


def test_estimate_tss_empty() -> None:
    est = estimate_tss([])
    assert est.tss == 0.0
    assert est.duration_h == 0.0


def test_catalog_sort_key_orders_endurance_families() -> None:
    rows = [
        ("Rhythm - Long", 7200, 80.0),
        ("Supra-critical Endurance", 14400, 200.0),
        ("Base Endurance - Long", 10800, 120.0),
        ("Recovery", 3600, 20.0),
        ("Critical Endurance - Short", 7200, 90.0),
        ("Rhythm Interval - Short", 5400, 50.0),
        ("Base Endurance - Short", 7200, 80.0),
        ("Critical Endurance - Long", 10800, 140.0),
        ("Rhythm - Short", 5400, 60.0),
    ]
    ordered = [
        name
        for name, _, _ in sorted(
            rows, key=lambda row: catalog_sort_key(row[0], "endurance", row[1], row[2])
        )
    ]
    assert ordered == [
        "Recovery",
        "Base Endurance - Short",
        "Base Endurance - Long",
        "Critical Endurance - Short",
        "Critical Endurance - Long",
        "Supra-critical Endurance",
        "Rhythm Interval - Short",
        "Rhythm - Short",
        "Rhythm - Long",
    ]


def test_block_layout_expands_repeats_and_duration_override() -> None:
    block_layout = BlockLayout(
        nodes=[
            BlockLayoutRepeat(
                count=2,
                nodes=[
                    BlockLayoutStep(
                        duration_s=60,
                        power=PowerTarget(basis="map", value=0.8),
                    )
                ],
            )
        ],
        duration_behavior="fill",
        default_power=PowerTarget(basis="map", value=0.5),
    )

    expanded = expand_block_layout(
        block_layout,
        ftp_watts=300,
        map_watts=400,
        total_duration_s=150,
    )

    assert [step.duration_s for step in expanded] == [60, 60, 30]
    assert [step.resolved_watts for step in expanded] == [320, 320, 200]


def test_power_target_collapses_legacy_band_to_midpoint() -> None:
    target = PowerTarget.model_validate({"basis": "ftp", "min": 0.88, "max": 0.94})
    assert target.value == pytest.approx(0.91)
    assert "min" not in target.model_dump()
    assert "max" not in target.model_dump()

    block_layout = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=TimeEnd(duration_s=3600),
                power=target,
            )
        ],
        duration_behavior="fill",
    )
    expanded = expand_block_layout(block_layout, ftp_watts=250)
    assert expanded[0].pct_ftp == pytest.approx(0.91)
    assert expanded[0].resolved_watts == pytest.approx(227.5)
    assert expanded[0].resolved_watts_min == pytest.approx(227.5)
    assert expanded[0].resolved_watts_max == pytest.approx(227.5)
    assert round(estimate_block_layout(expanded).tss) == round(0.91**2 * 100)


def test_ramp_averages_start_and_end_intensity() -> None:
    block_layout = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=TimeEnd(duration_s=3600),
                power=PowerTarget(basis="ftp", value=0.5),
                power_end=PowerTarget(basis="ftp", value=0.7),
            )
        ],
        duration_behavior="fill",
    )
    expanded = expand_block_layout(block_layout, ftp_watts=200)
    assert expanded[0].pct_ftp == 0.6
    assert expanded[0].resolved_watts == 100
    assert expanded[0].resolved_watts_end == 140


def test_distance_end_uses_assumed_speed_unless_expected_duration() -> None:
    assumed = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=DistanceEnd(distance_m=ASSUMED_SPEED_MPS * 120),
                power=PowerTarget(basis="ftp", value=0.65),
            )
        ],
        duration_behavior="fill",
    )
    expanded = expand_block_layout(assumed)
    assert expanded[0].duration_s == 120

    explicit = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=DistanceEnd(distance_m=10000, expected_duration_s=1800),
                power=PowerTarget(basis="ftp", value=0.65),
            )
        ],
        duration_behavior="fill",
    )
    assert expand_block_layout(explicit)[0].duration_s == 1800


def test_open_step_consumes_remaining_total_duration() -> None:
    block_layout = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=TimeEnd(duration_s=600),
                power=PowerTarget(basis="ftp", value=1.0),
            ),
            BlockLayoutStep(
                end=OpenEnd(),
                power=PowerTarget(basis="ftp", value=0.65),
            ),
        ],
        duration_behavior="fill",
    )
    expanded = expand_block_layout(block_layout, total_duration_s=2400)
    assert [step.duration_s for step in expanded] == [600, 1800]


def test_fill_uses_default_power_for_leftover_duration() -> None:
    block_layout = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=TimeEnd(duration_s=600),
                power=PowerTarget(basis="ftp", value=1.0),
            )
        ],
        duration_behavior="fill",
        default_power=PowerTarget(basis="ftp", value=0.55),
    )
    expanded = expand_block_layout(block_layout, ftp_watts=200, total_duration_s=900)
    assert [step.duration_s for step in expanded] == [600, 300]
    assert expanded[1].pct_ftp == pytest.approx(0.55)
    assert expanded[1].resolved_watts == pytest.approx(110)


def test_empty_layout_uses_default_power_for_full_duration() -> None:
    block_layout = BlockLayout(
        nodes=[],
        default_power=PowerTarget(basis="map", value=0.575),
    )
    expanded = expand_block_layout(
        block_layout,
        ftp_watts=300,
        map_watts=400,
        total_duration_s=3600,
    )
    assert [step.duration_s for step in expanded] == [3600]
    assert expanded[0].resolved_watts == pytest.approx(230)
    assert expanded[0].pct_ftp == pytest.approx(230 / 300)


def test_parse_block_layout_drops_legacy_step_labels() -> None:
    parsed = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "step",
                    "label": "Easy recovery spin",
                    "end": {"kind": "time", "duration_s": 3600},
                    "power": {"basis": "map", "value": 0.45},
                }
            ],
            "default_power": {"basis": "map", "value": 0.575},
        }
    )
    assert "label" not in parsed.model_dump(mode="json")["nodes"][0]


def test_measurement_interval_round_trips_through_expansion() -> None:
    parsed = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "step",
                    "end": {"kind": "time", "duration_s": 60},
                    "power": {"basis": "watts", "value": 250},
                    "measurement_interval": {"start_t": 120.5, "end_t": 180.5},
                }
            ],
            "default_power": {"basis": "map", "value": 0.575},
        }
    )

    assert parsed.model_dump(mode="json")["nodes"][0]["measurement_interval"] == {
        "start_t": 120.5,
        "end_t": 180.5,
    }
    expanded = expand_block_layout(parsed, ftp_watts=250)
    assert expanded[0].measurement_interval == parsed.nodes[0].measurement_interval


def test_measurement_interval_requires_an_ordered_positive_range() -> None:
    with pytest.raises(ValueError, match="measurement interval end must follow its start"):
        BlockLayoutStep(
            end=TimeEnd(duration_s=60),
            power=PowerTarget(basis="watts", value=250),
            measurement_interval={"start_t": 180, "end_t": 120},
        )


def test_parse_block_layout_removes_legacy_free_power_blocks() -> None:
    parsed = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "step",
                    "label": "Free",
                    "end": {"kind": "time", "duration_s": 3600},
                    "power": {"basis": "free"},
                }
            ],
            "default_power": {"basis": "map", "value": 0.575},
        }
    )
    assert parsed.nodes == []


def test_parse_block_layout_accepts_legacy_remaining_target() -> None:
    parsed = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "step",
                    "label": "Work",
                    "end": {"kind": "time", "duration_s": 60},
                    "power": {"basis": "ftp", "value": 1.0},
                }
            ],
            "duration_behavior": "fill",
            "remaining_target": {"basis": "ftp", "value": 0.6},
        }
    )
    assert parsed.default_power == PowerTarget(basis="ftp", value=0.6)
    dumped = parsed.model_dump(mode="json")
    assert "remaining_target" not in dumped
    assert dumped["default_power"]["value"] == 0.6


def test_parse_block_layout_replaces_legacy_repeat_and_free_default() -> None:
    parsed = parse_block_layout(
        {
            "nodes": [
                {
                    "type": "step",
                    "label": "Work",
                    "end": {"kind": "time", "duration_s": 60},
                    "power": {"basis": "ftp", "value": 1.0},
                }
            ],
            "duration_behavior": "repeat",
            "default_power": {"basis": "free"},
        }
    )
    assert parsed.duration_behavior == "fill"
    assert parsed.default_power == PowerTarget(basis="map", value=0.575)


def test_expand_watts_without_ftp_raises_when_required() -> None:
    layout = BlockLayout(
        nodes=[
            BlockLayoutStep(
                end=TimeEnd(duration_s=600),
                power=PowerTarget(basis="watts", value=250),
            )
        ]
    )
    silent = expand_block_layout(layout)
    assert silent[0].pct_ftp == 0.0
    with pytest.raises(ValueError, match="absolute watt targets require an FTP"):
        expand_block_layout(layout, require_ftp_for_watts=True)
    ok = expand_block_layout(layout, ftp_watts=250, require_ftp_for_watts=True)
    assert ok[0].pct_ftp == pytest.approx(1.0)
