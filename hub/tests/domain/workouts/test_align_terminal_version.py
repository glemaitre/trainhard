from __future__ import annotations

import hashlib
import json
from unittest.mock import Mock
from uuid import uuid4

from trainhard_hub.domain.workouts import align
from trainhard_hub.domain.workouts.templates import (
    ExpandedBlockLayoutStep,
    PowerTarget,
    TimeEnd,
)
from trainhard_hub.infrastructure.database.models import Ride, Workout


def test_version_1_fingerprint_triggers_terminal_fix_recompute(monkeypatch) -> None:
    step = ExpandedBlockLayoutStep(
        duration_s=300,
        end=TimeEnd(duration_s=300),
        power=PowerTarget(basis="watts", value=200.0),
        resolved_watts=200.0,
        pct_ftp=0.5,
    )
    steps = [step]
    old_payload = {
        "aligner_version": 1,
        "file": 123,
        "steps": [step.model_dump(mode="json")],
        "default_power": None,
        "align_mode": "rigid",
    }
    old_fingerprint = hashlib.sha256(
        json.dumps(old_payload, sort_keys=True, default=str).encode()
    ).hexdigest()
    ride = Ride(
        workout_id=1,
        workout_file_id=123,
        layout_matched=True,
        layout_fingerprint=old_fingerprint,
    )
    workout = Workout(workout_id=1, athlete_id=uuid4(), completed=True)
    monkeypatch.setattr(align, "expanded_steps_for_workout", lambda session, workout: steps)
    monkeypatch.setattr(align, "structured_steps_for_workout", lambda session, workout: steps)
    monkeypatch.setattr(align, "default_power_for_workout", lambda session, workout: None)
    calls = []

    def fake_align(*args):
        calls.append(args)
        return align.LayoutMatch(offset=0, score=1.0, matched=True, mode="rigid")

    monkeypatch.setattr(align, "align_workout_layout", fake_align)
    monkeypatch.setattr(align, "detected_interval_summaries", lambda *args: [])

    align.persist_detected_intervals(Mock(), workout, [], None, ride=ride)

    assert len(calls) == 1
    assert ride.layout_fingerprint != old_fingerprint
    assert ride.layout_fingerprint == align.layout_fingerprint(123, steps)
