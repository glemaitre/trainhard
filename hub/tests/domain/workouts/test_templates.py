from __future__ import annotations

from trainhard.domain.workouts.templates import (
    TEMPLATES,
    TemplateSegment,
    estimate_tss,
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
