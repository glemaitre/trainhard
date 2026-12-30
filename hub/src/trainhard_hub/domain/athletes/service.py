"""Date-effective athlete threshold history operations."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime
from typing import Literal, TypedDict, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.infrastructure.database.models import Athlete, AthleteThresholdEvent

ThresholdMetric = Literal[
    "ftp",
    "map",
    "hr_max",
    "weight_kg",
    "lthr",
    "lt1_watts",
    "lt1_hr",
    "lt2_watts",
    "lt2_hr",
    "vt1_watts",
    "vt1_hr",
    "vt2_watts",
    "vt2_hr",
]


class ThresholdUpdate(TypedDict, total=False):
    value: float | None
    source: str | None


_CACHE_FIELDS: dict[ThresholdMetric, tuple[str, str]] = {
    "ftp": ("ftp_watts", "ftp_source"),
    "map": ("map_watts", "map_source"),
    "hr_max": ("hr_max_bpm", "hr_source"),
    "weight_kg": ("weight_kg", "weight_source"),
    "lthr": ("lthr_bpm", "lthr_source"),
    "lt1_watts": ("lt1_watts", "lt1_watts_source"),
    "lt1_hr": ("lt1_hr_bpm", "lt1_hr_source"),
    "lt2_watts": ("lt2_watts", "lt2_watts_source"),
    "lt2_hr": ("lt2_hr_bpm", "lt2_hr_source"),
    "vt1_watts": ("vt1_watts", "vt1_watts_source"),
    "vt1_hr": ("vt1_hr_bpm", "vt1_hr_source"),
    "vt2_watts": ("vt2_watts", "vt2_watts_source"),
    "vt2_hr": ("vt2_hr_bpm", "vt2_hr_source"),
}
ALL_THRESHOLD_METRICS: tuple[ThresholdMetric, ...] = tuple(_CACHE_FIELDS)


def threshold_event_effective_on(
    session: Session,
    athlete_id: uuid.UUID,
    metric: ThresholdMetric,
    on: date,
    *,
    fallback_to_earliest: bool = True,
) -> AthleteThresholdEvent | None:
    event = session.scalar(
        select(AthleteThresholdEvent)
        .where(
            AthleteThresholdEvent.athlete_id == athlete_id,
            AthleteThresholdEvent.metric == metric,
            AthleteThresholdEvent.effective_on <= on,
        )
        .order_by(
            AthleteThresholdEvent.effective_on.desc(),
            AthleteThresholdEvent.id.desc(),
        )
        .limit(1)
    )
    if event is not None or not fallback_to_earliest:
        return event
    return session.scalar(
        select(AthleteThresholdEvent)
        .where(
            AthleteThresholdEvent.athlete_id == athlete_id,
            AthleteThresholdEvent.metric == metric,
        )
        .order_by(
            AthleteThresholdEvent.effective_on.asc(),
            AthleteThresholdEvent.id.asc(),
        )
        .limit(1)
    )


def weights_on(
    session: Session,
    athlete_id: uuid.UUID,
    days: Iterable[date],
) -> dict[date, float | None]:
    """Resolve body weight for each day with one threshold-event query."""
    requested_days = set(days)
    if not requested_days:
        return {}
    events = list(
        session.scalars(
            select(AthleteThresholdEvent)
            .where(
                AthleteThresholdEvent.athlete_id == athlete_id,
                AthleteThresholdEvent.metric == "weight_kg",
            )
            .order_by(AthleteThresholdEvent.effective_on, AthleteThresholdEvent.id)
        ).all()
    )
    if not events:
        return {day: None for day in requested_days}

    resolved: dict[date, float | None] = {}
    event_index = 0
    current = events[0]
    for day in sorted(requested_days):
        while event_index < len(events) and events[event_index].effective_on <= day:
            current = events[event_index]
            event_index += 1
        resolved[day] = current.value
    return resolved


def recompute_threshold_cache(
    session: Session,
    athlete: Athlete,
    metrics: set[ThresholdMetric],
) -> None:
    for metric in metrics:
        latest = session.scalar(
            select(AthleteThresholdEvent)
            .where(
                AthleteThresholdEvent.athlete_id == athlete.id,
                AthleteThresholdEvent.metric == metric,
            )
            .order_by(
                AthleteThresholdEvent.effective_on.desc(),
                AthleteThresholdEvent.id.desc(),
            )
            .limit(1)
        )
        value_field, source_field = _CACHE_FIELDS[metric]
        setattr(athlete, value_field, latest.value if latest is not None else None)
        setattr(athlete, source_field, latest.source if latest is not None else None)


def upsert_threshold_events(
    session: Session,
    athlete: Athlete,
    effective_on: date,
    updates: dict[ThresholdMetric, ThresholdUpdate],
    *,
    event_ids: Mapping[ThresholdMetric, int] | None = None,
) -> None:
    mutation_time = datetime.now(UTC)
    for metric, update in updates.items():
        event = session.scalar(
            select(AthleteThresholdEvent).where(
                AthleteThresholdEvent.athlete_id == athlete.id,
                AthleteThresholdEvent.metric == metric,
                AthleteThresholdEvent.effective_on == effective_on,
            )
        )
        if event is None:
            previous = threshold_event_effective_on(
                session,
                athlete.id,
                metric,
                effective_on,
                fallback_to_earliest=False,
            )
            event = AthleteThresholdEvent(
                id=event_ids.get(metric) if event_ids is not None else None,
                athlete_id=athlete.id,
                metric=metric,
                value=previous.value if previous is not None else None,
                source=previous.source if previous is not None else None,
                effective_on=effective_on,
            )
            session.add(event)
        if "value" in update:
            event.value = update["value"]
        if "source" in update:
            event.source = update["source"]
        event.updated_at = mutation_time

    session.flush()
    recompute_threshold_cache(session, athlete, set(updates))
    athlete.thresholds_updated_at = mutation_time
    session.add(athlete)


def delete_threshold_event(
    session: Session,
    athlete: Athlete,
    event: AthleteThresholdEvent,
) -> None:
    metric = cast(ThresholdMetric, event.metric)
    session.delete(event)
    session.flush()
    recompute_threshold_cache(session, athlete, {metric})
    athlete.thresholds_updated_at = datetime.now(UTC)
    session.add(athlete)
