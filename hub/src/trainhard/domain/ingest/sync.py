"""Sync logic: pull workouts + FIT files from TP, parse, upsert into Postgres."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard.infrastructure.trainingpeaks.client import TPClient
from trainhard.common.config import Settings
from trainhard.infrastructure.database.session import session_scope
from trainhard.infrastructure.activity import parse_activity_from_bytes
from trainhard.infrastructure.fit import ParsedFit
from trainhard.infrastructure.database.models import (
    Athlete,
    Ride,
    RideLap,
    RidePowerCurve,
    Workout,
    WorkoutFile,
)
from trainhard.domain.analytics.power_curve import (
    build_1hz_power_series,
    compute_power_curve,
    has_power_data,
)
from trainhard.infrastructure.storage import get_fit_storage

log = logging.getLogger(__name__)

# Reverse of trainingpeaks-mcp's SPORT_TYPE_MAP — sport name from family ID.
_FAMILY_TO_SPORT = {
    1: "Swim", 2: "Bike", 3: "Run", 4: "Brick", 5: "Crosstrain",
    6: "Race", 7: "DayOff", 8: "MtnBike", 9: "Strength", 10: "Custom",
    11: "XCSki", 12: "Rowing", 13: "Walk", 100: "Other",
}


def _safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "file"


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


def _hours_to_seconds_field(value: Any) -> float | None:
    return float(value) if value is not None else None


def _find_athlete_by_tp_id(session: Session, tp_athlete_id: int) -> Athlete | None:
    return session.scalar(
        select(Athlete).where(Athlete.tp_athlete_id == tp_athlete_id)
    )


def upsert_athlete(session: Session, athlete: dict[str, Any]) -> uuid.UUID:
    tp_id = int(athlete["athleteId"])
    row = _find_athlete_by_tp_id(session, tp_id)
    if row is None:
        row = Athlete(tp_athlete_id=tp_id)
        session.add(row)
    row.person_id = athlete.get("personId")
    row.first_name = athlete.get("firstName")
    row.last_name = athlete.get("lastName")
    row.email = athlete.get("email")
    row.coached_by = athlete.get("coachedBy")
    session.flush()
    return row.id


def _store_athlete_settings(
    session: Session, athlete_id: uuid.UUID, settings: dict[str, Any] | None
) -> None:
    """Persist the latest athlete-settings blob (zones, FTP, …)."""
    if settings is None:
        return
    row = session.get(Athlete, athlete_id)
    if row is None:
        return
    row.settings = settings
    row.settings_synced_at = datetime.now(UTC)


_PROFILE_SETTINGS_KEYS = ("age", "gender", "timeZone", "units")
_ZONES_SETTINGS_KEYS = (
    "powerZones",
    "heartRateZones",
    "powerThreshold",
    "maximumHeartRate",
)


def _merge_athlete_settings(
    session: Session,
    athlete_id: uuid.UUID,
    payload: dict[str, Any],
    keys: tuple[str, ...],
) -> bool:
    """Merge selected keys from *payload* into athlete.settings."""
    patch = {k: payload[k] for k in keys if k in payload}
    if not patch:
        return False
    row = session.get(Athlete, athlete_id)
    if row is None:
        return False
    row.settings = {**(row.settings or {}), **patch}
    row.settings_synced_at = datetime.now(UTC)
    return True


async def _resolve_tp_refresh_targets(
    client: TPClient,
    *,
    workspace_id: uuid.UUID | None = None,
    tp_athlete_id: int | None = None,
) -> list[dict[str, Any]]:
    coached = await client.list_athletes()
    if not coached:
        return []
    targets = [a for a in coached if int(a.get("athleteId", -1)) > 0]
    if workspace_id is not None:
        with session_scope() as session:
            row = session.get(Athlete, workspace_id)
            if row is None or row.tp_athlete_id is None:
                raise RuntimeError(
                    f"Workspace {workspace_id} is not linked to TrainingPeaks"
                )
            tp_athlete_id = int(row.tp_athlete_id)
        targets = [a for a in targets if int(a["athleteId"]) == tp_athlete_id]
    elif tp_athlete_id is not None:
        targets = [a for a in targets if int(a["athleteId"]) == tp_athlete_id]
    return targets


def _workspace_uuid_for_tp_athlete(
    session: Session, tp_id: int, *, workspace_id: uuid.UUID | None
) -> uuid.UUID | None:
    if workspace_id is not None:
        return workspace_id
    row = _find_athlete_by_tp_id(session, tp_id)
    return row.id if row is not None else None


def _upsert_workout(session: Session, athlete_id: uuid.UUID, w: dict[str, Any]) -> int:
    wid = int(w["workoutId"])
    row = session.get(Workout, wid)
    if row is None:
        row = Workout(workout_id=wid, athlete_id=athlete_id)
        session.add(row)

    row.workout_day = _parse_date(w.get("workoutDay") or w.get("startTimePlanned"))
    row.title = w.get("title")
    row.description = w.get("description")
    family = w.get("workoutTypeFamilyId")
    row.workout_type_family_id = family
    row.workout_type_value_id = w.get("workoutTypeValueId")
    row.sport = _FAMILY_TO_SPORT.get(family) if family is not None else None
    row.completed = bool(w.get("completed")) if w.get("completed") is not None else None

    row.total_time_planned_h = _hours_to_seconds_field(w.get("totalTimePlanned"))
    row.distance_planned_m = w.get("distancePlanned")
    row.tss_planned = w.get("tssPlanned")
    row.if_planned = w.get("ifPlanned")

    row.total_time_actual_h = _hours_to_seconds_field(w.get("totalTime"))
    row.distance_actual_m = w.get("distance")
    row.tss_actual = w.get("tssActual")
    row.if_actual = w.get("ifActual")
    row.energy_kj = w.get("energy")
    row.elevation_gain_m = w.get("elevationGain")
    row.avg_hr = w.get("heartRateAverage")
    row.max_hr = w.get("heartRateMaximum")
    row.avg_power = w.get("powerAverage")
    row.max_power = w.get("powerMaximum")
    row.normalized_power = w.get("normalizedPower")
    row.avg_cadence = w.get("cadenceAverage")
    row.avg_speed_mps = w.get("velocityAverage")

    row.coach_comments = w.get("coachComments")
    row.athlete_comments = w.get("athleteComments")

    row.raw = w
    return wid


def _file_infos(details: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not details:
        return []
    out: list[dict[str, Any]] = []
    for key in ("workoutDeviceFileInfos", "attachmentFileInfos"):
        for item in details.get(key) or []:
            if isinstance(item, dict) and item.get("fileId") is not None:
                out.append(item)
    return out


def _filename_from_disposition(value: str | None, fallback: str) -> str:
    if not value:
        return fallback
    m = re.search(r'filename="?([^";]+)"?', value)
    if not m:
        return fallback
    return _safe_filename(Path(m.group(1)).name) or fallback


def _ride_from_session(session_data: dict[str, Any]) -> Ride:
    start = session_data.get("start_time")
    start_dt = None
    if isinstance(start, str):
        try:
            start_dt = datetime.fromisoformat(start)
        except ValueError:
            start_dt = None

    return Ride(
        sport=session_data.get("sport"),
        sub_sport=session_data.get("sub_sport"),
        start_time=start_dt,
        total_elapsed_time_s=session_data.get("total_elapsed_time"),
        total_timer_time_s=session_data.get("total_timer_time"),
        total_distance_m=session_data.get("total_distance"),
        avg_speed_mps=session_data.get("avg_speed") or session_data.get("enhanced_avg_speed"),
        max_speed_mps=session_data.get("max_speed") or session_data.get("enhanced_max_speed"),
        avg_heart_rate=session_data.get("avg_heart_rate"),
        max_heart_rate=session_data.get("max_heart_rate"),
        avg_power=session_data.get("avg_power"),
        max_power=session_data.get("max_power"),
        normalized_power=session_data.get("normalized_power"),
        avg_cadence=session_data.get("avg_cadence"),
        max_cadence=session_data.get("max_cadence"),
        total_ascent_m=session_data.get("total_ascent"),
        total_descent_m=session_data.get("total_descent"),
        total_calories_kcal=session_data.get("total_calories"),
        training_stress_score=session_data.get("training_stress_score"),
        intensity_factor=session_data.get("intensity_factor"),
        raw_session=session_data,
    )


def _lap_from_dict(idx: int, lap: dict[str, Any]) -> RideLap:
    start = lap.get("start_time")
    start_dt = None
    if isinstance(start, str):
        try:
            start_dt = datetime.fromisoformat(start)
        except ValueError:
            start_dt = None
    return RideLap(
        lap_index=idx,
        start_time=start_dt,
        total_elapsed_time_s=lap.get("total_elapsed_time"),
        total_timer_time_s=lap.get("total_timer_time"),
        total_distance_m=lap.get("total_distance"),
        avg_speed_mps=lap.get("avg_speed") or lap.get("enhanced_avg_speed"),
        max_speed_mps=lap.get("max_speed") or lap.get("enhanced_max_speed"),
        avg_heart_rate=lap.get("avg_heart_rate"),
        max_heart_rate=lap.get("max_heart_rate"),
        avg_power=lap.get("avg_power"),
        max_power=lap.get("max_power"),
        normalized_power=lap.get("normalized_power"),
        avg_cadence=lap.get("avg_cadence"),
        total_ascent_m=lap.get("total_ascent"),
        total_descent_m=lap.get("total_descent"),
        total_calories_kcal=lap.get("total_calories"),
        raw_lap=lap,
    )


def _power_curve_rows(
    ride: Ride, workout_id: int, parsed: ParsedFit
) -> list[RidePowerCurve]:
    """Compute power-curve histograms from the parsed records, if any."""
    if not has_power_data(parsed.records):
        return []
    power_1hz = build_1hz_power_series(parsed.records, parsed.start_time)
    if power_1hz.size == 0:
        return []
    curve = compute_power_curve(power_1hz)
    return [
        RidePowerCurve(
            ride=ride,
            workout_id=workout_id,
            duration_s=point.duration_s,
            max_power=point.max_power,
            samples_count=point.samples_count,
            histogram=point.histogram,
        )
        for point in curve
    ]


def _store_ride(
    session: Session, workout_id: int, workout_file_id: int, parsed: ParsedFit
) -> None:
    # Replace existing ride for this file
    existing = session.scalar(
        select(Ride).where(Ride.workout_file_id == workout_file_id)
    )
    if existing is not None:
        session.delete(existing)
        session.flush()

    ride = _ride_from_session(parsed.session)
    ride.workout_id = workout_id
    ride.workout_file_id = workout_file_id
    for i, lap in enumerate(parsed.laps):
        ride.laps.append(_lap_from_dict(i, lap))
    for pc in _power_curve_rows(ride, workout_id, parsed):
        ride.power_curve.append(pc)
    session.add(ride)


async def sync_workout_files(
    client: TPClient,
    tp_athlete_id: int,
    workspace_id: uuid.UUID,
    workout_id: int,
    session: Session,
) -> int:
    storage = get_fit_storage()
    details = await client.get_workout_details(tp_athlete_id, workout_id)
    infos = _file_infos(details)
    if not infos:
        return 0

    stored = 0
    for info in infos:
        file_id = str(info["fileId"])
        existing_file = session.scalar(
            select(WorkoutFile).where(
                WorkoutFile.workout_id == workout_id,
                WorkoutFile.file_id == file_id,
            )
        )
        if existing_file is not None and storage.exists(existing_file):
            continue

        content, content_type, content_disposition = await client.download_workout_file(
            tp_athlete_id, workout_id, file_id
        )
        fallback = f"workout_{workout_id}_file_{file_id}.fit.gz"
        suggested = info.get("fileName") or _filename_from_disposition(
            content_disposition, fallback
        )

        if existing_file is None:
            existing_file = WorkoutFile(workout_id=workout_id, file_id=file_id)
            session.add(existing_file)
        existing_file.file_name = suggested
        existing_file.content_type = content_type
        existing_file.size_bytes = len(content)
        storage.put(existing_file, content)
        session.flush()

        try:
            parsed = parse_activity_from_bytes(content)
            _store_ride(session, workout_id, existing_file.id, parsed)
        except Exception:
            log.exception(
                "Failed to parse device file %s for workout %s", suggested, workout_id
            )
        stored += 1

    return stored


def backfill_power_curves(
    workout_ids: list[int] | None = None,
    *,
    force: bool = False,
) -> dict[str, int]:
    """Recompute power-curve histograms for already-synced rides.

    Iterates rides that have a FIT blob (DB or legacy disk); if `force` is False,
    skips rides that already have power-curve rows. Returns counts.
    """
    stats = {"considered": 0, "computed": 0, "skipped": 0, "missing": 0}
    storage = get_fit_storage()

    with session_scope() as session:
        stmt = (
            select(Ride, WorkoutFile)
            .join(
                WorkoutFile,
                WorkoutFile.id == Ride.workout_file_id,
            )
        )
        if workout_ids:
            stmt = stmt.where(Ride.workout_id.in_(workout_ids))
        for ride, wf in session.execute(stmt).all():
            stats["considered"] += 1
            try:
                raw = storage.get(wf)
            except FileNotFoundError:
                stats["missing"] += 1
                continue
            if not force and ride.power_curve:
                stats["skipped"] += 1
                continue
            try:
                parsed = parse_activity_from_bytes(raw)
            except Exception:
                log.exception("parse failed for workout_file %s", wf.id)
                continue
            # Clear any existing rows then recompute.
            for old in list(ride.power_curve):
                session.delete(old)
            session.flush()
            for pc in _power_curve_rows(ride, ride.workout_id, parsed):
                ride.power_curve.append(pc)
            stats["computed"] += 1
    return stats


async def refresh_athlete_settings(
    cookie: str,
    *,
    workspace_id: uuid.UUID | None = None,
    tp_athlete_id: int | None = None,
) -> dict[str, int]:
    """Re-fetch and upsert athlete-settings (zones, FTP, …) without touching
    workouts. Refreshes every coached athlete by default; pass ``workspace_id``
    or ``tp_athlete_id`` to scope to one.

    Also upserts the basic Athlete row so a brand-new athlete can be created
    by this command alone (useful after `db init` on an empty database).
    """
    stats = {"athletes": 0, "updated": 0, "skipped": 0}
    async with TPClient(cookie) as client:
        targets = await _resolve_tp_refresh_targets(
            client, workspace_id=workspace_id, tp_athlete_id=tp_athlete_id
        )
        stats["athletes"] = len(targets)
        for athlete in targets:
            tp_id = int(athlete["athleteId"])
            payload = await client.get_athlete_settings(tp_id)
            with session_scope() as session:
                workspace_uuid = upsert_athlete(session, athlete)
                if payload is None:
                    stats["skipped"] += 1
                else:
                    _store_athlete_settings(session, workspace_uuid, payload)
                    stats["updated"] += 1
    return stats


async def refresh_athlete_profile(
    cookie: str,
    *,
    workspace_id: uuid.UUID | None = None,
    tp_athlete_id: int | None = None,
) -> dict[str, int]:
    """Re-fetch demographics (age, gender, time zone, units) and athlete row."""
    stats = {"athletes": 0, "updated": 0, "skipped": 0}
    async with TPClient(cookie) as client:
        targets = await _resolve_tp_refresh_targets(
            client, workspace_id=workspace_id, tp_athlete_id=tp_athlete_id
        )
        stats["athletes"] = len(targets)
        for athlete in targets:
            tp_id = int(athlete["athleteId"])
            payload = await client.get_athlete_settings(tp_id)
            with session_scope() as session:
                workspace_uuid = upsert_athlete(session, athlete)
                if payload is None or not _merge_athlete_settings(
                    session, workspace_uuid, payload, _PROFILE_SETTINGS_KEYS
                ):
                    stats["skipped"] += 1
                else:
                    stats["updated"] += 1
    return stats


async def refresh_athlete_zones(
    cookie: str,
    *,
    workspace_id: uuid.UUID | None = None,
    tp_athlete_id: int | None = None,
) -> dict[str, int]:
    """Re-fetch power/HR zones and thresholds without touching demographics."""
    stats = {"athletes": 0, "updated": 0, "skipped": 0}
    async with TPClient(cookie) as client:
        targets = await _resolve_tp_refresh_targets(
            client, workspace_id=workspace_id, tp_athlete_id=tp_athlete_id
        )
        stats["athletes"] = len(targets)
        for athlete in targets:
            tp_id = int(athlete["athleteId"])
            payload = await client.get_athlete_settings(tp_id)
            with session_scope() as session:
                workspace_uuid = _workspace_uuid_for_tp_athlete(
                    session, tp_id, workspace_id=workspace_id
                )
                if workspace_uuid is None:
                    stats["skipped"] += 1
                    continue
                if payload is None or not _merge_athlete_settings(
                    session, workspace_uuid, payload, _ZONES_SETTINGS_KEYS
                ):
                    stats["skipped"] += 1
                else:
                    stats["updated"] += 1
    return stats


async def sync_athlete_window(
    cookie: str,
    athlete_id: int | None,
    athlete_name: str | None,
    start: date,
    end: date,
    settings: Settings,
    *,
    workspace_id: uuid.UUID | None = None,
) -> dict[str, int]:
    stats = {"athletes": 0, "workouts": 0, "files": 0}

    async with TPClient(cookie) as client:
        coached = await client.list_athletes()
        if not coached:
            raise RuntimeError(
                "No athletes returned from TrainingPeaks. Is your account a coach account?"
            )

        if workspace_id is not None:
            with session_scope() as session:
                row = session.get(Athlete, workspace_id)
                if row is None or row.tp_athlete_id is None:
                    raise RuntimeError(
                        f"Workspace {workspace_id} is not linked to TrainingPeaks"
                    )
                athlete_id = int(row.tp_athlete_id)

        targets = _resolve_targets(coached, athlete_id, athlete_name)
        if not targets:
            raise RuntimeError(
                "No athletes matched. Use `trainhard athletes list` to see options."
            )

        for athlete in targets:
            tp_id = int(athlete["athleteId"])
            settings_payload = await client.get_athlete_settings(tp_id)
            with session_scope() as session:
                workspace_uuid = upsert_athlete(session, athlete)
                _store_athlete_settings(session, workspace_uuid, settings_payload)
                stats["athletes"] += 1
                workouts = await client.get_workouts(
                    tp_id, start.isoformat(), end.isoformat()
                )
                log.info(
                    "Athlete %s (tp=%s): %d workouts in range",
                    workspace_uuid,
                    tp_id,
                    len(workouts),
                )
                for w in workouts:
                    if w.get("workoutId") is None:
                        continue
                    wid = _upsert_workout(session, workspace_uuid, w)
                    stats["workouts"] += 1
                    session.flush()
                    stats["files"] += await sync_workout_files(
                        client,
                        tp_id,
                        workspace_uuid,
                        wid,
                        session,
                    )
    return stats


def _resolve_targets(
    coached: list[dict[str, Any]],
    athlete_id: int | None,
    athlete_name: str | None,
) -> list[dict[str, Any]]:
    if athlete_id is not None:
        return [a for a in coached if int(a.get("athleteId", -1)) == athlete_id]
    if athlete_name:
        needle = athlete_name.lower().strip()
        matched = []
        for a in coached:
            first = (a.get("firstName") or "").lower()
            last = (a.get("lastName") or "").lower()
            full = f"{first} {last}".strip()
            if needle in (first, last, full):
                matched.append(a)
        return matched
    return list(coached)
