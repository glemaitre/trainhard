"""Roster-wide triage metrics: last ride day and latest PMC values."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import exists, select
from sqlalchemy.orm import Session
from trainhard.analytics import compute_pmc

from trainhard_hub.infrastructure.database.models import Ride, Workout


@dataclass(frozen=True)
class AthleteTriage:
    last_ride_day: date | None = None
    ctl: float | None = None
    atl: float | None = None
    tsb: float | None = None


def roster_triage(
    session: Session,
    athlete_ids: Iterable[uuid.UUID],
    *,
    today: date | None = None,
) -> dict[uuid.UUID, AthleteTriage]:
    """Return latest PMC values and last ride day for every athlete id in one query."""
    ids = list(athlete_ids)
    if not ids:
        return {}
    as_of = today or date.today()
    has_ride = exists(select(Ride.id).where(Ride.workout_id == Workout.workout_id))
    rows = session.execute(
        select(
            Workout.athlete_id,
            Workout.workout_day,
            Workout.completed,
            Workout.tss_actual,
            Workout.tss_planned,
            has_ride,
        )
        .where(Workout.athlete_id.in_(ids))
        .where(Workout.workout_day <= as_of)
    ).all()

    daily_tss: dict[uuid.UUID, dict[date, float]] = defaultdict(dict)
    last_ride: dict[uuid.UUID, date] = {}
    for athlete_id, day, completed, actual, planned, ride_exists in rows:
        if completed is True or ride_exists:
            previous = last_ride.get(athlete_id)
            if previous is None or day > previous:
                last_ride[athlete_id] = day
        tss = actual if actual is not None else (None if completed else planned)
        if tss is None:
            continue
        athlete_days = daily_tss[athlete_id]
        athlete_days[day] = athlete_days.get(day, 0.0) + float(tss)

    result: dict[uuid.UUID, AthleteTriage] = {}
    for athlete_id in ids:
        athlete_days = daily_tss.get(athlete_id)
        if not athlete_days:
            result[athlete_id] = AthleteTriage(last_ride_day=last_ride.get(athlete_id))
            continue
        point = compute_pmc(
            athlete_days,
            start=min(athlete_days),
            end=as_of,
        )[-1]
        result[athlete_id] = AthleteTriage(
            last_ride_day=last_ride.get(athlete_id),
            ctl=point.ctl,
            atl=point.atl,
            tsb=point.tsb,
        )
    return result
