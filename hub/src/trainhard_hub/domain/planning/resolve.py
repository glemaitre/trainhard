"""Resolve a workout's catalog template, preferring a linked plan."""

from __future__ import annotations

from trainhard_hub.infrastructure.database.models import Workout


def resolved_template_id(workout: Workout) -> str | None:
    plan = workout.fulfilling_plan
    if plan is not None:
        return plan.template_id
    return workout.template_id
