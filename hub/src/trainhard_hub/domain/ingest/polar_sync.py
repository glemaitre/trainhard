"""Pull Polar sleep, Nightly Recharge, and daily activity into recovery days."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.ingest.sync import OnProgress, SyncProgress, _emit
from trainhard_hub.infrastructure.crypto import decrypt
from trainhard_hub.infrastructure.database.models import Athlete, AthleteRecoveryDay
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.polar.client import PolarAPIError, PolarAuthError, PolarClient

log = logging.getLogger(__name__)

POLAR_INTEGRATION = "Polar"

_ISO_DURATION = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?"
    r"(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?$"
)


def iso_duration_seconds(value: str | None) -> int | None:
    if not value:
        return None
    match = _ISO_DURATION.match(value.strip())
    if match is None:
        return None
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = float(match.group("seconds") or 0)
    total = days * 86400 + hours * 3600 + minutes * 60 + seconds
    return int(total)


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value).split("T", 1)[0]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    text = str(value)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(str(value))
    except ValueError:
        return None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except ValueError:
        return None


def _activity_windows(today: date) -> list[tuple[date, date]]:
    oldest = today - timedelta(days=364)
    windows: list[tuple[date, date]] = []
    cursor = oldest
    while cursor <= today:
        end = min(cursor + timedelta(days=27), today)
        windows.append((cursor, end))
        cursor = end + timedelta(days=1)
    return windows


def _ensure_day(
    session: Session,
    athlete_id: uuid.UUID,
    day: date,
    cache: dict[date, AthleteRecoveryDay],
) -> AthleteRecoveryDay:
    row = cache.get(day)
    if row is not None:
        return row
    row = session.scalar(
        select(AthleteRecoveryDay).where(
            AthleteRecoveryDay.athlete_id == athlete_id,
            AthleteRecoveryDay.date == day,
        )
    )
    if row is None:
        row = AthleteRecoveryDay(athlete_id=athlete_id, date=day, source="polar", raw={})
        session.add(row)
    cache[day] = row
    return row


def _merge_raw(row: AthleteRecoveryDay, key: str, payload: dict[str, Any]) -> None:
    raw = dict(row.raw or {})
    raw[key] = payload
    row.raw = raw


def apply_sleep(row: AthleteRecoveryDay, night: dict[str, Any]) -> None:
    start = _parse_datetime(night.get("sleep_start_time"))
    end = _parse_datetime(night.get("sleep_end_time"))
    row.sleep_start = start
    row.sleep_end = end
    if start is not None and end is not None:
        row.sleep_duration_s = max(0, int((end - start).total_seconds()))
    row.sleep_score = _as_float(night.get("sleep_score"))
    row.light_sleep_s = _as_int(night.get("light_sleep"))
    row.deep_sleep_s = _as_int(night.get("deep_sleep"))
    row.rem_sleep_s = _as_int(night.get("rem_sleep"))
    hypnogram = night.get("hypnogram")
    row.hypnogram = hypnogram if isinstance(hypnogram, dict) else None
    _merge_raw(row, "sleep", night)


def apply_recharge(row: AthleteRecoveryDay, recharge: dict[str, Any]) -> None:
    row.nightly_recharge_status = _as_int(recharge.get("nightly_recharge_status"))
    row.ans_charge = _as_float(recharge.get("ans_charge"))
    row.hrv_avg = _as_float(recharge.get("heart_rate_variability_avg"))
    row.beat_to_beat_avg = _as_float(recharge.get("beat_to_beat_avg"))
    row.overnight_hr_avg = _as_float(recharge.get("heart_rate_avg"))
    row.breathing_rate_avg = _as_float(recharge.get("breathing_rate_avg"))
    _merge_raw(row, "nightly_recharge", recharge)


def apply_activity(row: AthleteRecoveryDay, activity: dict[str, Any]) -> None:
    row.steps = _as_int(activity.get("steps") or activity.get("active-steps"))
    row.calories = _as_int(activity.get("calories") or activity.get("active-calories"))
    duration = (
        activity.get("active_duration")
        or activity.get("active-duration")
        or activity.get("duration")
    )
    row.active_duration_s = iso_duration_seconds(str(duration)) if duration is not None else None
    row.daily_activity_score = _as_float(
        activity.get("daily_activity") or activity.get("daily-activity")
    )
    _merge_raw(row, "activity", activity)


async def sync_polar_athlete(
    workspace_id: uuid.UUID,
    settings: Settings,
    *,
    on_progress: OnProgress | None = None,
) -> dict[str, int]:
    stats = {"days": 0}
    with session_scope() as session:
        athlete = session.get(Athlete, workspace_id)
        if athlete is None or not athlete.polar_access_token_encrypted:
            return stats
        if athlete.polar_token_expires_at is not None:
            expires = athlete.polar_token_expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=UTC)
            if expires <= datetime.now(UTC):
                await _emit(
                    on_progress,
                    SyncProgress(
                        kind="error",
                        message="Polar access expired. Reconnect Polar in Settings.",
                        integration=POLAR_INTEGRATION,
                    ),
                )
                return stats
        token = decrypt(athlete.polar_access_token_encrypted, settings.require_secret_key())

    await _emit(
        on_progress,
        SyncProgress(
            kind="start",
            message="Syncing Polar",
            integration=POLAR_INTEGRATION,
            integrations=(POLAR_INTEGRATION,),
        ),
    )

    today = date.today()
    try:
        async with PolarClient(token) as client:
            nights = await client.list_sleep()
            recharges = await client.list_nightly_recharge()
            activities: list[dict[str, Any]] = []
            for start, end in _activity_windows(today):
                activities.extend(await client.list_activities(start, end))
    except PolarAuthError as exc:
        await _emit(
            on_progress,
            SyncProgress(kind="error", message=str(exc), integration=POLAR_INTEGRATION),
        )
        raise
    except PolarAPIError as exc:
        await _emit(
            on_progress,
            SyncProgress(kind="error", message=str(exc), integration=POLAR_INTEGRATION),
        )
        raise

    with session_scope() as session:
        cache: dict[date, AthleteRecoveryDay] = {}
        for night in nights:
            day = _parse_date(night.get("date"))
            if day is None:
                continue
            apply_sleep(_ensure_day(session, workspace_id, day, cache), night)
        for recharge in recharges:
            day = _parse_date(recharge.get("date"))
            if day is None:
                continue
            apply_recharge(_ensure_day(session, workspace_id, day, cache), recharge)
        for activity in activities:
            day = _parse_date(activity.get("start_time") or activity.get("date"))
            if day is None:
                continue
            apply_activity(_ensure_day(session, workspace_id, day, cache), activity)
        now = datetime.now(UTC)
        stats["days"] = len(cache)
        for row in cache.values():
            row.synced_at = now
        athlete = session.get(Athlete, workspace_id)
        if athlete is not None:
            athlete.polar_last_synced_at = now

    await _emit(
        on_progress,
        SyncProgress(
            kind="done",
            message=f"Polar recovery days={stats['days']}",
            integration=POLAR_INTEGRATION,
            current=stats["days"],
            total=stats["days"],
        ),
    )
    return stats
