"""Sync logic: pull workouts + FIT files from TP, parse, upsert into Postgres."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime
from itertools import batched
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, defer
from trainhard.analytics import (
    build_1hz_hr_series,
    build_1hz_power_series,
    compute_hr_curve,
    compute_power_curve,
    has_hr_data,
    has_power_data,
)
from trainhard.io import ParsedFit, parse_activity_from_bytes

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.planning.match import MatchAmbiguity, match_workouts_to_plans
from trainhard_hub.domain.workouts.align import persist_detected_intervals
from trainhard_hub.domain.workouts.track import build_track_data
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideHrCurve,
    RideLap,
    RidePowerCurve,
    Workout,
    WorkoutFile,
)
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.storage import get_fit_storage
from trainhard_hub.infrastructure.trainingpeaks.client import TPClient

log = logging.getLogger(__name__)

ProgressKind = Literal["start", "listed", "item", "done", "error"]


@dataclass(frozen=True)
class SyncProgress:
    kind: ProgressKind
    message: str
    integration: str | None = None
    integrations: tuple[str, ...] | None = None
    current: int | None = None
    total: int | None = None
    athletes: int | None = None
    workouts: int | None = None
    files: int | None = None
    ambiguities: tuple[MatchAmbiguity, ...] | None = None


OnProgress = Callable[[SyncProgress], Awaitable[None]]

TP_INTEGRATION = "TrainingPeaks"
POLAR_INTEGRATION = "Polar"

# Most workouts in a window are already synced, so the run is dominated by the
# read-only `details` round trip. Fetch them a batch at a time; the database work
# that follows stays serial on the single session.
DETAIL_BATCH_SIZE = 8


async def _emit(on_progress: OnProgress | None, event: SyncProgress) -> None:
    if on_progress is not None:
        await on_progress(event)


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


def _find_athlete_by_tp_id(session: Session, tp_athlete_id: int) -> Athlete | None:
    return session.scalar(select(Athlete).where(Athlete.tp_athlete_id == tp_athlete_id))


def upsert_athlete(session: Session, athlete: dict[str, Any]) -> uuid.UUID:
    """Create a workspace from a TP roster entry, seeding identity once.

    If a row with this ``tp_athlete_id`` already exists, return it unchanged.
    """
    tp_id = int(athlete["athleteId"])
    row = _find_athlete_by_tp_id(session, tp_id)
    if row is not None:
        return row.id
    row = Athlete(
        tp_athlete_id=tp_id,
        person_id=athlete.get("personId"),
        first_name=athlete.get("firstName"),
        last_name=athlete.get("lastName"),
        email=athlete.get("email"),
        coached_by=athlete.get("coachedBy"),
    )
    session.add(row)
    session.flush()
    return row.id


def _ensure_workout_stub(
    session: Session, athlete_id: uuid.UUID, w: dict[str, Any]
) -> tuple[int, bool]:
    """Insert a workout stub and fill missing canonical summary values."""
    wid = int(w["workoutId"])
    row = session.get(Workout, wid)
    if row is not None:
        if row.tss_actual is None and w.get("tssActual") is not None:
            row.tss_actual = float(w["tssActual"])
        if row.completed is None and w.get("completed") is not None:
            row.completed = bool(w["completed"])
        return wid, False
    session.add(
        Workout(
            workout_id=wid,
            athlete_id=athlete_id,
            workout_day=_parse_date(w.get("workoutDay") or w.get("startTimePlanned")),
            title=w.get("title"),
            completed=w.get("completed"),
            tss_actual=float(w["tssActual"]) if w.get("tssActual") is not None else None,
        )
    )
    return wid, True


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


def _power_curve_rows(ride: Ride, workout_id: int, parsed: ParsedFit) -> list[RidePowerCurve]:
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


def _hr_curve_rows(ride: Ride, workout_id: int, parsed: ParsedFit) -> list[RideHrCurve]:
    if not has_hr_data(parsed.records):
        return []
    hr_1hz = build_1hz_hr_series(parsed.records, parsed.start_time)
    if hr_1hz.size == 0:
        return []
    return [
        RideHrCurve(
            ride=ride,
            workout_id=workout_id,
            duration_s=point.duration_s,
            max_hr=point.max_hr,
            samples_count=point.samples_count,
            histogram=point.histogram,
        )
        for point in compute_hr_curve(hr_1hz)
    ]


def _copy_ride_metrics_to_workout(session: Session, workout_id: int, ride: Ride) -> None:
    workout = session.get(Workout, workout_id)
    if workout is None:
        return
    if workout.tss_actual is None and ride.training_stress_score is not None:
        workout.tss_actual = ride.training_stress_score
    if ride.max_heart_rate is not None and (
        workout.max_hr is None or ride.max_heart_rate > workout.max_hr
    ):
        workout.max_hr = ride.max_heart_rate
    if ride.avg_heart_rate is not None and workout.avg_hr is None:
        workout.avg_hr = ride.avg_heart_rate


def store_parsed_ride(
    session: Session, workout_id: int, workout_file_id: int, parsed: ParsedFit
) -> Ride:
    """Persist the ride parsed from one workout file, replacing any existing one."""
    # Replace existing ride for this file
    existing = session.scalar(select(Ride).where(Ride.workout_file_id == workout_file_id))
    if existing is not None:
        session.delete(existing)
        session.flush()

    ride = _ride_from_session(parsed.session)
    ride.workout_id = workout_id
    ride.workout_file_id = workout_file_id
    ride.track = build_track_data(parsed)
    for i, lap in enumerate(parsed.laps):
        ride.laps.append(_lap_from_dict(i, lap))
    for pc in _power_curve_rows(ride, workout_id, parsed):
        ride.power_curve.append(pc)
    for row in _hr_curve_rows(ride, workout_id, parsed):
        ride.hr_curve.append(row)
    session.add(ride)
    session.flush()
    workout = session.get(Workout, workout_id)
    if workout is not None:
        persist_detected_intervals(session, workout, parsed.records, parsed.start_time, ride=ride)
    _copy_ride_metrics_to_workout(session, workout_id, ride)
    return ride


def store_activity_file(
    session: Session,
    workout: Workout,
    *,
    file_id: str,
    file_name: str,
    content: bytes,
    content_type: str | None = None,
) -> Ride | None:
    """Store one activity file for a workout and persist everything derived from it."""
    storage = get_fit_storage()
    workout_file = session.scalar(
        select(WorkoutFile).where(
            WorkoutFile.workout_id == workout.workout_id,
            WorkoutFile.file_id == file_id,
        )
    )
    if workout_file is None:
        workout_file = WorkoutFile(workout_id=workout.workout_id, file_id=file_id)
        session.add(workout_file)
    workout_file.file_name = file_name
    workout_file.content_type = content_type
    workout_file.size_bytes = len(content)
    storage.put(workout_file, content)
    session.flush()

    try:
        parsed = parse_activity_from_bytes(content)
    except Exception:
        existing = session.scalar(select(Ride).where(Ride.workout_file_id == workout_file.id))
        if existing is not None:
            session.delete(existing)
            session.flush()
        log.exception(
            "Failed to parse device file %s for workout %s", file_name, workout.workout_id
        )
        return None

    try:
        with session.begin_nested():
            ride = store_parsed_ride(session, workout.workout_id, workout_file.id, parsed)
    except SQLAlchemyError:
        raise
    except Exception:
        log.exception(
            "Failed to derive ride from device file %s for workout %s",
            file_name,
            workout.workout_id,
        )
        existing = session.scalar(select(Ride).where(Ride.workout_file_id == workout_file.id))
        if existing is not None:
            session.delete(existing)
            session.flush()
        return None
    return ride


def backfill_tracks(
    workout_ids: list[int] | None = None,
    *,
    force: bool = False,
) -> dict[str, int]:
    """Rebuild missing default tracks from their stored workout files."""
    stats = {"considered": 0, "computed": 0, "skipped": 0, "missing": 0, "failed": 0}
    storage = get_fit_storage()

    with session_scope() as session:
        stmt = (
            select(Ride, WorkoutFile)
            .join(WorkoutFile, WorkoutFile.id == Ride.workout_file_id)
            .options(defer(WorkoutFile.content))
        )
        if workout_ids:
            stmt = stmt.where(Ride.workout_id.in_(workout_ids))
        if not force:
            skipped_stmt = (
                select(func.count())
                .select_from(Ride)
                .join(WorkoutFile, WorkoutFile.id == Ride.workout_file_id)
                .where(Ride.track.is_not(None))
            )
            if workout_ids:
                skipped_stmt = skipped_stmt.where(Ride.workout_id.in_(workout_ids))
            stats["skipped"] = session.scalar(skipped_stmt) or 0
            stats["considered"] = stats["skipped"]
            stmt = stmt.where(Ride.track.is_(None))
        for ride, wf in session.execute(stmt):
            stats["considered"] += 1
            try:
                raw = storage.get(wf)
            except FileNotFoundError:
                stats["missing"] += 1
                continue
            try:
                parsed = parse_activity_from_bytes(raw)
            except Exception:
                stats["failed"] += 1
                log.exception("parse failed for workout_file %s", wf.id)
                continue
            ride.track = build_track_data(parsed)
            stats["computed"] += 1
    return stats


async def sync_workout_files(
    client: TPClient,
    tp_athlete_id: int,
    workspace_id: uuid.UUID,
    workout_id: int,
    details: dict[str, Any] | None,
    session: Session,
) -> int:
    storage = get_fit_storage()
    infos = _file_infos(details)
    if not infos:
        return 0

    workout = session.get(Workout, workout_id)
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

        store_activity_file(
            session,
            workout,
            file_id=file_id,
            file_name=suggested,
            content=content,
            content_type=content_type,
        )
        stored += 1

    return stored


def backfill_power_curves(
    workout_ids: list[int] | None = None,
    *,
    force: bool = False,
) -> dict[str, int]:
    """Recompute power-curve histograms for already-synced rides.

    Iterates rides that have a FIT blob (DB, legacy disk or S3); if `force` is False,
    skips rides that already have power-curve rows without loading their bytes, so an
    already-computed ride with missing bytes counts as `skipped`, not `missing`.
    Returns counts.
    """
    stats = {"considered": 0, "computed": 0, "skipped": 0, "missing": 0}
    storage = get_fit_storage()

    with session_scope() as session:
        stmt = (
            select(Ride, WorkoutFile)
            .join(WorkoutFile, WorkoutFile.id == Ride.workout_file_id)
            .options(defer(WorkoutFile.content))
        )
        if workout_ids:
            stmt = stmt.where(Ride.workout_id.in_(workout_ids))
        for ride, wf in session.execute(stmt).all():
            stats["considered"] += 1
            if not force and ride.power_curve:
                stats["skipped"] += 1
                continue
            try:
                raw = storage.get(wf)
            except FileNotFoundError:
                stats["missing"] += 1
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


def backfill_hr_curves(
    workout_ids: list[int] | None = None,
    *,
    force: bool = False,
) -> dict[str, int]:
    """Recompute HR curves and copy ride max/avg HR onto the parent workout."""
    stats = {"considered": 0, "computed": 0, "skipped": 0, "missing": 0}
    storage = get_fit_storage()

    with session_scope() as session:
        stmt = (
            select(Ride, WorkoutFile)
            .join(WorkoutFile, WorkoutFile.id == Ride.workout_file_id)
            .options(defer(WorkoutFile.content))
        )
        if workout_ids:
            stmt = stmt.where(Ride.workout_id.in_(workout_ids))
        for ride, wf in session.execute(stmt).all():
            stats["considered"] += 1
            _copy_ride_metrics_to_workout(session, ride.workout_id, ride)
            if not force and ride.hr_curve:
                stats["skipped"] += 1
                continue
            try:
                raw = storage.get(wf)
            except FileNotFoundError:
                stats["missing"] += 1
                continue
            try:
                parsed = parse_activity_from_bytes(raw)
            except Exception:
                log.exception("parse failed for workout_file %s", wf.id)
                continue
            for old in list(ride.hr_curve):
                session.delete(old)
            session.flush()
            for row in _hr_curve_rows(ride, ride.workout_id, parsed):
                ride.hr_curve.append(row)
            stats["computed"] += 1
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
    on_progress: OnProgress | None = None,
) -> dict[str, int]:
    stats = {"athletes": 0, "workouts": 0, "files": 0}
    ambiguities: list[MatchAmbiguity] = []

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
                    raise RuntimeError(f"Workspace {workspace_id} is not linked to TrainingPeaks")
                athlete_id = int(row.tp_athlete_id)

        targets = _resolve_targets(coached, athlete_id, athlete_name)
        if not targets:
            raise RuntimeError("No athletes matched. Use `trainhard athletes list` to see options.")

        await _emit(
            on_progress,
            SyncProgress(
                kind="start",
                message="Syncing TrainingPeaks",
                integration=TP_INTEGRATION,
                integrations=(TP_INTEGRATION,),
            ),
        )

        for athlete in targets:
            tp_id = int(athlete["athleteId"])
            with session_scope() as session:
                if workspace_id is not None:
                    workspace_uuid = workspace_id
                else:
                    found = _find_athlete_by_tp_id(session, tp_id)
                    if found is None:
                        log.info(
                            "Skipping TP athlete %s: not linked to a workspace",
                            tp_id,
                        )
                        continue
                    workspace_uuid = found.id
                stats["athletes"] += 1
                workouts = await client.get_workouts(tp_id, start.isoformat(), end.isoformat())
                pending = [w for w in workouts if w.get("workoutId") is not None]
                log.info(
                    "Athlete %s (tp=%s): %d workouts in range",
                    workspace_uuid,
                    tp_id,
                    len(pending),
                )
                await _emit(
                    on_progress,
                    SyncProgress(
                        kind="listed",
                        message=f"{len(pending)} workouts in range",
                        integration=TP_INTEGRATION,
                        current=0,
                        total=len(pending),
                    ),
                )
                index = 0
                new_workout_ids: list[int] = []
                for batch in batched(pending, DETAIL_BATCH_SIZE):
                    batch_details = await asyncio.gather(
                        *(client.get_workout_details(tp_id, int(w["workoutId"])) for w in batch)
                    )
                    for w, details in zip(batch, batch_details, strict=True):
                        index += 1
                        wid, created = _ensure_workout_stub(session, workspace_uuid, w)
                        if created:
                            new_workout_ids.append(wid)
                        stats["workouts"] += 1
                        session.flush()
                        added = await sync_workout_files(
                            client,
                            tp_id,
                            workspace_uuid,
                            wid,
                            details,
                            session,
                        )
                        stats["files"] += added
                        title = str(w.get("title") or "Workout")
                        day = str(w.get("workoutDay") or w.get("startTimePlanned") or "").split(
                            "T", 1
                        )[0]
                        detail = f"{added} new file(s)" if added else "already synced"
                        label = f"{day} · {title}" if day else title
                        await _emit(
                            on_progress,
                            SyncProgress(
                                kind="item",
                                message=f"{label} — {detail}",
                                integration=TP_INTEGRATION,
                                current=index,
                                total=len(pending),
                            ),
                        )
                ambiguities.extend(
                    match_workouts_to_plans(session, workspace_uuid, new_workout_ids)
                )

            from trainhard_hub.domain.ingest.polar_sync import sync_polar_athlete

            polar_stats = await sync_polar_athlete(
                workspace_uuid, settings, on_progress=on_progress
            )
            stats["recovery_days"] = stats.get("recovery_days", 0) + polar_stats.get("days", 0)

    await _emit(
        on_progress,
        SyncProgress(
            kind="done",
            message=(
                f"Done. athletes={stats['athletes']} "
                f"workouts={stats['workouts']} files={stats['files']}"
            ),
            integration=TP_INTEGRATION,
            athletes=stats["athletes"],
            workouts=stats["workouts"],
            files=stats["files"],
            ambiguities=tuple(ambiguities),
        ),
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
