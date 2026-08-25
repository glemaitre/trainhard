from __future__ import annotations

import pytest
from trainhard.domain.workouts.templates import (
    ASSUMED_SPEED_MPS,
    TEMPLATES,
    DistanceEnd,
    OpenEnd,
    PowerTarget,
    PrescriptionRepeat,
    PrescriptionStep,
    TemplateSegment,
    TimeEnd,
    WorkoutPrescription,
    estimate_prescription,
    estimate_tss,
    expand_prescription,
    get_template,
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


def test_prescription_expands_repeats_and_duration_override() -> None:
    prescription = WorkoutPrescription(
        nodes=[
            PrescriptionRepeat(
                count=2,
                nodes=[
                    PrescriptionStep(
                        duration_s=60,
                        label="Work",
                        power=PowerTarget(basis="map", value=0.8),
                    )
                ],
            )
        ],
        duration_behavior="repeat",
        remaining_target=PowerTarget(basis="map", value=0.5),
    )

    expanded = expand_prescription(
        prescription,
        ftp_watts=300,
        map_watts=400,
        total_duration_s=150,
    )

    assert [step.duration_s for step in expanded] == [60, 60, 30]
    assert all(step.resolved_watts == 320 for step in expanded)


def test_power_band_uses_midpoint_for_tss() -> None:
    prescription = WorkoutPrescription(
        nodes=[
            PrescriptionStep(
                label="Sweet spot",
                end=TimeEnd(duration_s=3600),
                power=PowerTarget(basis="ftp", min=0.88, max=0.94),
            )
        ],
        duration_behavior="repeat",
    )
    expanded = expand_prescription(prescription, ftp_watts=250)
    assert expanded[0].pct_ftp == pytest.approx(0.91)
    assert expanded[0].resolved_watts == pytest.approx(227.5)
    assert expanded[0].resolved_watts_min == pytest.approx(220.0)
    assert expanded[0].resolved_watts_max == pytest.approx(235.0)
    assert round(estimate_prescription(expanded).tss) == round(0.91**2 * 100)


def test_ramp_averages_start_and_end_intensity() -> None:
    prescription = WorkoutPrescription(
        nodes=[
            PrescriptionStep(
                label="Warmup",
                end=TimeEnd(duration_s=3600),
                power=PowerTarget(basis="ftp", value=0.5),
                power_end=PowerTarget(basis="ftp", value=0.7),
            )
        ],
        duration_behavior="repeat",
    )
    expanded = expand_prescription(prescription, ftp_watts=200)
    assert expanded[0].pct_ftp == 0.6
    assert expanded[0].resolved_watts == 100
    assert expanded[0].resolved_watts_end == 140


def test_distance_end_uses_assumed_speed_unless_expected_duration() -> None:
    assumed = WorkoutPrescription(
        nodes=[
            PrescriptionStep(
                label="Endurance",
                end=DistanceEnd(distance_m=ASSUMED_SPEED_MPS * 120),
                power=PowerTarget(basis="ftp", value=0.65),
            )
        ],
        duration_behavior="repeat",
    )
    expanded = expand_prescription(assumed)
    assert expanded[0].duration_s == 120

    explicit = WorkoutPrescription(
        nodes=[
            PrescriptionStep(
                label="Endurance",
                end=DistanceEnd(distance_m=10000, expected_duration_s=1800),
                power=PowerTarget(basis="ftp", value=0.65),
            )
        ],
        duration_behavior="repeat",
    )
    assert expand_prescription(explicit)[0].duration_s == 1800


def test_open_step_consumes_remaining_total_duration() -> None:
    prescription = WorkoutPrescription(
        nodes=[
            PrescriptionStep(
                label="Work",
                end=TimeEnd(duration_s=600),
                power=PowerTarget(basis="ftp", value=1.0),
            ),
            PrescriptionStep(
                label="Until home",
                end=OpenEnd(),
                power=PowerTarget(basis="ftp", value=0.65),
            ),
        ],
        duration_behavior="repeat",
    )
    expanded = expand_prescription(prescription, total_duration_s=2400)
    assert [step.duration_s for step in expanded] == [600, 1800]
    assert expanded[1].label == "Until home"
