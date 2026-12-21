"""Link completed workouts to planned sessions on the same calendar day."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.infrastructure.database.models import PlannedWorkout, Workout


@dataclass(frozen=True)
class MatchCandidate:
    id: int
    title: str | None
    tss: float | None


@dataclass(frozen=True)
class MatchAmbiguity:
    day: date
    plans: tuple[MatchCandidate, ...]
    workouts: tuple[MatchCandidate, ...]


def _plan_title(row: PlannedWorkout) -> str | None:
    snapshot = (row.params or {}).get("snapshot") or {}
    name = snapshot.get("name") if isinstance(snapshot, dict) else None
    if isinstance(name, str) and name.strip():
        return name
    return row.notes


def _plan_candidate(row: PlannedWorkout) -> MatchCandidate:
    return MatchCandidate(id=row.id, title=_plan_title(row), tss=row.estimated_tss)


def _workout_candidate(row: Workout) -> MatchCandidate:
    return MatchCandidate(id=row.workout_id, title=row.title, tss=row.tss_actual)


def match_workouts_to_plans(
    session: Session,
    athlete_id: uuid.UUID,
    workout_ids: list[int],
) -> list[MatchAmbiguity]:
    """Auto-link 1:1 same-day pairs; return days that need a human choice.

    Only days touched by ``workout_ids`` are considered. Already-linked plans
    are left alone. Matching never crosses calendar days.
    """
    if not workout_ids:
        return []
    new_rows = list(
        session.scalars(
            select(Workout).where(
                Workout.athlete_id == athlete_id,
                Workout.workout_id.in_(workout_ids),
                Workout.workout_day.is_not(None),
            )
        ).all()
    )
    days = {row.workout_day for row in new_rows if row.workout_day is not None}
    if not days:
        return []

    linked_ids = set(
        session.scalars(
            select(PlannedWorkout.completed_workout_id).where(
                PlannedWorkout.athlete_id == athlete_id,
                PlannedWorkout.completed_workout_id.is_not(None),
            )
        ).all()
    )
    ambiguities: list[MatchAmbiguity] = []
    for day in sorted(days):
        plans = list(
            session.scalars(
                select(PlannedWorkout)
                .where(PlannedWorkout.athlete_id == athlete_id)
                .where(PlannedWorkout.planned_day == day)
                .where(PlannedWorkout.completed_workout_id.is_(None))
                .order_by(PlannedWorkout.id)
            ).all()
        )
        workouts = list(
            session.scalars(
                select(Workout)
                .where(Workout.athlete_id == athlete_id)
                .where(Workout.workout_day == day)
                .order_by(Workout.workout_id)
            ).all()
        )
        unmatched = [w for w in workouts if w.workout_id not in linked_ids]
        if len(plans) == 1 and len(unmatched) == 1:
            plans[0].completed_workout_id = unmatched[0].workout_id
            linked_ids.add(unmatched[0].workout_id)
            session.flush()
            session.expire(unmatched[0], ["fulfilling_plan"])
            from trainhard_hub.domain.workouts.align import persist_detected_intervals_from_file

            persist_detected_intervals_from_file(session, unmatched[0])
            continue
        if plans and unmatched:
            ambiguities.append(
                MatchAmbiguity(
                    day=day,
                    plans=tuple(_plan_candidate(p) for p in plans),
                    workouts=tuple(_workout_candidate(w) for w in unmatched),
                )
            )
    return ambiguities
