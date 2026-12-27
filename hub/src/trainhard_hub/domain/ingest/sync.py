"""Sync logic: pull workouts + FIT files from TP, parse, upsert into Postgres."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
from sqlalchemy import func, select, update
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, defer
from trainhard.analytics import (
    build_1hz_hr_series,
    build_1hz_power_series,
    compute_hr_curve,
    compute_power_curve,
    compute_power_curve_after_work,
    has_hr_data,
    has_power_data,
)
from trainhard.io import ParsedFit, parse_activity_from_bytes

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.identity.service import fetch_tp_roster
from trainhard_hub.domain.planning.match import MatchAmbiguity, match_workouts_to_plans
from trainhard_hub.domain.workouts.align import persist_detected_intervals
from trainhard_hub.domain.workouts.track import build_track_data
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideHrCurve,
    RideLap,
    RidePowerCurve,
    RidePowerCurveAfterWork,
    Workout,
    WorkoutFile,
)
from trainhard_hub.infrastructure.database.session import get_engine, session_scope
from trainhard_hub.infrastructure.storage import get_fit_storage
from trainhard_hub.infrastructure.trainingpeaks.client import TPAuthError, TPClient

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
    failed: int | None = None
    ambiguities: tuple[MatchAmbiguity, ...] | None = None
    trainingpeaks_error: str | None = None


OnProgress = Callable[[SyncProgress], Awaitable[None]]

TP_INTEGRATION = "TrainingPeaks"
POLAR_INTEGRATION = "Polar"


class SyncAlreadyRunningError(RuntimeError):
    """Another API process or CLI sync holds this workspace's advisory lock."""


async def _to_thread[T](func: Callable[..., T], /, *args: Any, **kwargs: Any) -> T:
    task = asyncio.create_task(asyncio.to_thread(func, *args, **kwargs))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


def _acquire_workspace_sync_guard(workspace_id: uuid.UUID) -> tuple[Connection, str]:
    connection = get_engine().connect().execution_options(isolation_level="AUTOCOMMIT")
    key = str(workspace_id)
    locked = bool(
        connection.execute(
            select(func.pg_try_advisory_lock(func.hashtextextended(key, 0)))
        ).scalar_one()
    )
    if not locked:
        connection.close()
        raise SyncAlreadyRunningError(f"A sync is already running for workspace {workspace_id}")
    return connection, key


def _release_workspace_sync_guard(connection: Connection, key: str) -> None:
    try:
        connection.execute(select(func.pg_advisory_unlock(func.hashtextextended(key, 0))))
    finally:
        connection.close()


@asynccontextmanager
async def _workspace_sync_guard(workspace_id: uuid.UUID) -> AsyncIterator[None]:
    connection, key = await _to_thread(_acquire_workspace_sync_guard, workspace_id)
    try:
        yield
    finally:
        await _to_thread(_release_workspace_sync_guard, connection, key)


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
            plan_match_pending=True,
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


def _power_1hz(parsed: ParsedFit) -> np.ndarray:
    """Return the ride's 1 Hz power series, or an empty array without power."""
    if not has_power_data(parsed.records):
        return np.array([], dtype=np.float64)
    return build_1hz_power_series(parsed.records, parsed.start_time)


def _power_curve_rows(ride: Ride, workout_id: int, power_1hz: np.ndarray) -> list[RidePowerCurve]:
    """Compute power-curve histograms from the ride's 1 Hz power series."""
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


def _after_work_curve_rows(
    ride: Ride, workout_id: int, power_1hz: np.ndarray
) -> list[RidePowerCurveAfterWork]:
    """Compute after-work power curves from the ride's 1 Hz power series."""
    if power_1hz.size == 0:
        return []
    return [
        RidePowerCurveAfterWork(
            ride=ride,
            workout_id=workout_id,
            duration_s=point.duration_s,
            max_power_by_step=point.max_power_by_step,
        )
        for point in compute_power_curve_after_work(power_1hz)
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
    power_1hz = _power_1hz(parsed)
    for pc in _power_curve_rows(ride, workout_id, power_1hz):
        ride.power_curve.append(pc)
    for pc in _after_work_curve_rows(ride, workout_id, power_1hz):
        ride.power_curve_after_work.append(pc)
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
            for pc in _power_curve_rows(ride, ride.workout_id, _power_1hz(parsed)):
                ride.power_curve.append(pc)
            stats["computed"] += 1
    return stats


def backfill_power_curves_after_work(
    workout_ids: list[int] | None = None,
    *,
    force: bool = False,
) -> dict[str, int]:
    """Recompute after-work power curves for rides that lack them.

    Iterates rides with a workout file; without ``force``, skips rides that
    already have after-work rows so an already-computed ride with missing bytes
    counts as skipped. Rides whose file cannot be read count as missing.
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
            if not force and ride.power_curve_after_work:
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
            for old in list(ride.power_curve_after_work):
                session.delete(old)
            session.flush()
            for pc in _after_work_curve_rows(ride, ride.workout_id, _power_1hz(parsed)):
                ride.power_curve_after_work.append(pc)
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


_DownloadedFile = tuple[str, str, str | None, bytes]


def _missing_file_infos(workout_id: int, details: dict[str, Any] | None) -> list[dict[str, Any]]:
    with session_scope() as session:
        rows = session.scalars(
            select(WorkoutFile)
            .where(WorkoutFile.workout_id == workout_id)
            .options(defer(WorkoutFile.content))
        ).all()
        existing = {row.file_id: row for row in rows}
        storage = get_fit_storage()
        pending: list[dict[str, Any]] = []
        seen: set[str] = set()
        for info in _file_infos(details):
            file_id = str(info["fileId"])
            if file_id in seen:
                continue
            seen.add(file_id)
            row = existing.get(file_id)
            if row is None or not storage.exists(row):
                pending.append(info)
        return pending


def _commit_workout(
    workspace_id: uuid.UUID,
    workout_data: dict[str, Any],
    files: list[_DownloadedFile],
) -> int:
    with session_scope() as session:
        workout_id, _ = _ensure_workout_stub(session, workspace_id, workout_data)
        session.flush()
        workout = session.get(Workout, workout_id)
        assert workout is not None
        for file_id, file_name, content_type, content in files:
            store_activity_file(
                session,
                workout,
                file_id=file_id,
                file_name=file_name,
                content=content,
                content_type=content_type,
            )
    return len(files)


def _match_pending_workouts(workspace_id: uuid.UUID) -> list[MatchAmbiguity]:
    with session_scope() as session:
        workout_ids = list(
            session.scalars(
                select(Workout.workout_id).where(
                    Workout.athlete_id == workspace_id,
                    Workout.plan_match_pending.is_(True),
                )
            )
        )
        if not workout_ids:
            return []
        ambiguities = match_workouts_to_plans(session, workspace_id, workout_ids)
        session.execute(
            update(Workout)
            .where(
                Workout.athlete_id == workspace_id,
                Workout.workout_id.in_(workout_ids),
            )
            .values(plan_match_pending=False)
        )
        return ambiguities


def _workout_label(workout: dict[str, Any]) -> str:
    title = str(workout.get("title") or "Workout")
    day = str(workout.get("workoutDay") or workout.get("startTimePlanned") or "").split("T", 1)[0]
    return f"{day} · {title}" if day else title


async def _process_workout(
    client: TPClient,
    tp_athlete_id: int,
    workspace_id: uuid.UUID,
    workout: dict[str, Any],
) -> tuple[int, str | None]:
    workout_id = int(workout["workoutId"])
    try:
        details = await client.get_workout_details(tp_athlete_id, workout_id)
    except TPAuthError:
        raise
    except Exception as exc:
        log.warning("Failed to fetch workout %s: %s", workout_id, exc)
        return 0, f"failed: {exc}"

    infos = await _to_thread(_missing_file_infos, workout_id, details)
    files: list[_DownloadedFile] = []
    try:
        for info in infos:
            file_id = str(info["fileId"])
            content, content_type, disposition = await client.download_workout_file(
                tp_athlete_id, workout_id, file_id
            )
            fallback = f"workout_{workout_id}_file_{file_id}.fit.gz"
            file_name = info.get("fileName") or _filename_from_disposition(disposition, fallback)
            files.append((file_id, file_name, content_type, content))
    except TPAuthError:
        raise
    except Exception as exc:
        log.warning("Failed to download workout %s: %s", workout_id, exc)
        return 0, f"failed: {exc}"

    added = await _to_thread(_commit_workout, workspace_id, workout, files)
    return added, None


async def _sync_linked_workspace(
    client: TPClient,
    tp_athlete_id: int,
    workspace_id: uuid.UUID,
    start: date,
    end: date,
    settings: Settings,
    stats: dict[str, int],
    on_progress: OnProgress | None,
) -> list[MatchAmbiguity]:
    async with _workspace_sync_guard(workspace_id):
        stats["athletes"] += 1
        workouts = await client.get_workouts(tp_athlete_id, start.isoformat(), end.isoformat())
        pending = [w for w in workouts if w.get("workoutId") is not None]
        log.info(
            "Athlete %s (tp=%s): %d workouts in range",
            workspace_id,
            tp_athlete_id,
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
        for index, workout in enumerate(pending, start=1):
            added, failure = await _process_workout(client, tp_athlete_id, workspace_id, workout)
            stats["workouts"] += 1
            stats["files"] += added
            if failure is not None:
                stats["failed"] += 1
            detail = failure or (f"{added} new file(s)" if added else "already synced")
            await _emit(
                on_progress,
                SyncProgress(
                    kind="item",
                    message=f"{_workout_label(workout)} — {detail}",
                    integration=TP_INTEGRATION,
                    current=index,
                    total=len(pending),
                    failed=stats["failed"],
                ),
            )

        ambiguities = await _to_thread(_match_pending_workouts, workspace_id)
        from trainhard_hub.domain.ingest.polar_sync import sync_polar_athlete

        polar_stats = await sync_polar_athlete(workspace_id, settings, on_progress=on_progress)
        stats["recovery_days"] = stats.get("recovery_days", 0) + polar_stats.get("days", 0)
        return ambiguities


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
    stats = {"athletes": 0, "workouts": 0, "files": 0, "failed": 0}
    ambiguities: list[MatchAmbiguity] = []

    async with TPClient(cookie) as client:
        coached = await fetch_tp_roster(client)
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
                        log.info("Skipping TP athlete %s: not linked to a workspace", tp_id)
                        continue
                    workspace_uuid = found.id

            ambiguities.extend(
                await _sync_linked_workspace(
                    client,
                    tp_id,
                    workspace_uuid,
                    start,
                    end,
                    settings,
                    stats,
                    on_progress,
                )
            )

    await _emit(
        on_progress,
        SyncProgress(
            kind="done",
            message=(
                f"Done. athletes={stats['athletes']} "
                f"workouts={stats['workouts']} files={stats['files']} "
                f"failed={stats['failed']}"
            ),
            integration=TP_INTEGRATION,
            athletes=stats["athletes"],
            workouts=stats["workouts"],
            files=stats["files"],
            failed=stats["failed"],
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
