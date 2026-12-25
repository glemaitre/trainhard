"""Sync logic: pull workouts + FIT files from TP, parse, upsert into Postgres."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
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
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    Ride,
    RideHrCurve,
    RideLap,
    RidePowerCurve,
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


OnProgress = Callable[[SyncProgress], Awaitable[None]]

TP_INTEGRATION = "TrainingPeaks"
POLAR_INTEGRATION = "Polar"

SYNC_CONCURRENCY = 4
DETAIL_BATCH_SIZE = SYNC_CONCURRENCY


class SyncAlreadyRunningError(RuntimeError):
    """Another API process or CLI sync holds this workspace's advisory lock."""


class _IncompleteWorkoutError(RuntimeError):
    pass


@contextmanager
def _workspace_sync_guard(workspace_id: uuid.UUID) -> Iterator[None]:
    connection = get_engine().connect()
    key = str(workspace_id)
    locked = False
    try:
        locked = bool(
            connection.execute(
                select(func.pg_try_advisory_lock(func.hashtextextended(key, 0)))
            ).scalar_one()
        )
        if not locked:
            raise SyncAlreadyRunningError(f"A sync is already running for workspace {workspace_id}")
        yield
    finally:
        if locked:
            connection.execute(select(func.pg_advisory_unlock(func.hashtextextended(key, 0))))
        connection.close()


async def _to_thread[T](func: Callable[..., T], /, *args: Any, **kwargs: Any) -> T:
    task = asyncio.create_task(asyncio.to_thread(func, *args, **kwargs))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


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
    parsed_fit: ParsedFit | None = None,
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
        parsed = parsed_fit if parsed_fit is not None else parse_activity_from_bytes(content)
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
    pending = []
    for info in infos:
        file_id = str(info["fileId"])
        existing_file = session.scalar(
            select(WorkoutFile)
            .where(
                WorkoutFile.workout_id == workout_id,
                WorkoutFile.file_id == file_id,
            )
            .options(defer(WorkoutFile.content))
        )
        if existing_file is None or not storage.exists(existing_file):
            pending.append(info)

    stored = 0
    for start in range(0, len(pending), SYNC_CONCURRENCY):
        batch = pending[start : start + SYNC_CONCURRENCY]
        downloads = await asyncio.gather(
            *(
                client.download_workout_file(tp_athlete_id, workout_id, str(info["fileId"]))
                for info in batch
            )
        )
        for info, (content, content_type, content_disposition) in zip(
            batch, downloads, strict=True
        ):
            file_id = str(info["fileId"])
            fallback = f"workout_{workout_id}_file_{file_id}.fit.gz"
            suggested = info.get("fileName") or _filename_from_disposition(
                content_disposition, fallback
            )
            # The caller awaits each write, so this SQLAlchemy session is never concurrent.
            await _to_thread(
                store_activity_file,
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


@dataclass(frozen=True)
class _SpooledFile:
    file_id: str
    file_name: str
    content_type: str | None
    path: Path


def _missing_file_infos(
    workspace_id: uuid.UUID, workout_id: int, details: dict[str, Any] | None
) -> list[dict[str, Any]]:
    with session_scope() as session:
        workout = session.get(Workout, workout_id)
        if workout is not None and workout.athlete_id != workspace_id:
            raise RuntimeError(f"Workout {workout_id} belongs to another workspace")
        rows = session.scalars(
            select(WorkoutFile)
            .where(WorkoutFile.workout_id == workout_id)
            .options(defer(WorkoutFile.content))
        ).all()
        existing = {row.file_id: row for row in rows}
        storage = get_fit_storage()
        pending: dict[str, dict[str, Any]] = {}
        for info in _file_infos(details):
            file_id = str(info["fileId"])
            row = existing.get(file_id)
            if row is None or not storage.exists(row):
                pending[file_id] = info
        return list(pending.values())


def _parse_spooled_files(
    files: list[_SpooledFile],
) -> list[tuple[_SpooledFile, ParsedFit]]:
    parsed: list[tuple[_SpooledFile, ParsedFit]] = []
    for workout_file in files:
        content = workout_file.path.read_bytes()
        parsed.append((workout_file, parse_activity_from_bytes(content)))
    return parsed


def _commit_workout(
    workspace_id: uuid.UUID,
    workout_data: dict[str, Any],
    files: list[tuple[_SpooledFile, ParsedFit]],
) -> int:
    with session_scope() as session:
        workout_id, _ = _ensure_workout_stub(session, workspace_id, workout_data)
        session.flush()
        workout = session.get(Workout, workout_id)
        assert workout is not None
        for workout_file, parsed in files:
            ride = store_activity_file(
                session,
                workout,
                file_id=workout_file.file_id,
                file_name=workout_file.file_name,
                content=workout_file.path.read_bytes(),
                content_type=workout_file.content_type,
                parsed_fit=parsed,
            )
            if ride is None:
                raise _IncompleteWorkoutError(
                    f"Failed to derive ride from {workout_file.file_name}"
                )
    return len(files)


def _match_workout_window(workspace_id: uuid.UUID, start: date, end: date) -> list[MatchAmbiguity]:
    with session_scope() as session:
        workout_ids = list(
            session.scalars(
                select(Workout.workout_id).where(
                    Workout.athlete_id == workspace_id,
                    Workout.workout_day >= start,
                    Workout.workout_day <= end,
                )
            )
        )
        return match_workouts_to_plans(session, workspace_id, workout_ids)


def _workout_label(workout: dict[str, Any]) -> str:
    title = str(workout.get("title") or "Workout")
    day = str(workout.get("workoutDay") or workout.get("startTimePlanned") or "").split("T", 1)[0]
    return f"{day} · {title}" if day else title


async def _process_workout(
    client: TPClient,
    request_limit: asyncio.Semaphore,
    database_lock: asyncio.Lock,
    tp_athlete_id: int,
    workspace_id: uuid.UUID,
    workout: dict[str, Any],
) -> tuple[int, str | None]:
    workout_id = int(workout["workoutId"])
    try:
        async with request_limit:
            details = await client.get_workout_details(tp_athlete_id, workout_id)
        infos = await _to_thread(_missing_file_infos, workspace_id, workout_id, details)
    except TPAuthError:
        raise
    except Exception as exc:
        log.warning("Failed to fetch workout %s: %s", workout_id, exc)
        return 0, f"failed: {exc}"

    if not infos:
        async with database_lock:
            await _to_thread(_commit_workout, workspace_id, workout, [])
        return 0, None

    try:
        with TemporaryDirectory(prefix="trainhard-sync-") as temp_dir:
            spooled: list[_SpooledFile] = []
            for index, info in enumerate(infos):
                file_id = str(info["fileId"])
                async with request_limit:
                    content, content_type, disposition = await client.download_workout_file(
                        tp_athlete_id, workout_id, file_id
                    )
                fallback = f"workout_{workout_id}_file_{file_id}.fit.gz"
                file_name = info.get("fileName") or _filename_from_disposition(
                    disposition, fallback
                )
                path = Path(temp_dir) / str(index)
                await _to_thread(path.write_bytes, content)
                del content
                spooled.append(
                    _SpooledFile(
                        file_id=file_id,
                        file_name=file_name,
                        content_type=content_type,
                        path=path,
                    )
                )
            parsed = await _to_thread(_parse_spooled_files, spooled)
            async with database_lock:
                added = await _to_thread(_commit_workout, workspace_id, workout, parsed)
            return added, None
    except TPAuthError:
        raise
    except _IncompleteWorkoutError as exc:
        log.warning("Workout %s was not committed: %s", workout_id, exc)
        return 0, f"failed: {exc}"
    except SQLAlchemyError:
        raise
    except Exception as exc:
        log.warning("Failed to download or parse workout %s: %s", workout_id, exc)
        return 0, f"failed: {exc}"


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
                        log.info("Skipping TP athlete %s: not linked to a workspace", tp_id)
                        continue
                    workspace_uuid = found.id

            with _workspace_sync_guard(workspace_uuid):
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
                request_limit = asyncio.Semaphore(SYNC_CONCURRENCY)
                database_lock = asyncio.Lock()
                next_index = 0
                completed = 0

                async def worker(
                    pending: list[dict[str, Any]] = pending,
                    request_limit: asyncio.Semaphore = request_limit,
                    database_lock: asyncio.Lock = database_lock,
                    tp_id: int = tp_id,
                    workspace_uuid: uuid.UUID = workspace_uuid,
                ) -> None:
                    nonlocal next_index, completed
                    while next_index < len(pending):
                        index = next_index
                        next_index += 1
                        workout = pending[index]
                        added, failure = await _process_workout(
                            client,
                            request_limit,
                            database_lock,
                            tp_id,
                            workspace_uuid,
                            workout,
                        )
                        stats["workouts"] += 1
                        stats["files"] += added
                        if failure is not None:
                            stats["failed"] += 1
                        completed += 1
                        detail = failure or (f"{added} new file(s)" if added else "already synced")
                        await _emit(
                            on_progress,
                            SyncProgress(
                                kind="item",
                                message=f"{_workout_label(workout)} — {detail}",
                                integration=TP_INTEGRATION,
                                current=completed,
                                total=len(pending),
                                failed=stats["failed"],
                            ),
                        )

                workers = [
                    asyncio.create_task(worker())
                    for _ in range(min(SYNC_CONCURRENCY, len(pending)))
                ]
                try:
                    await asyncio.gather(*workers)
                except BaseException:
                    for task in workers:
                        task.cancel()
                    await asyncio.gather(*workers, return_exceptions=True)
                    raise

                ambiguities.extend(
                    await _to_thread(_match_workout_window, workspace_uuid, start, end)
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
