"""Typer-based CLI: trainhard …"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from collections.abc import Coroutine
from datetime import date
from pathlib import Path
from typing import Any

import click
import httpx
import typer
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import defer
from typer.core import TyperGroup

from trainhard_hub.common.config import DevelopmentDefaultsError, Settings
from trainhard_hub.domain.identity.service import (
    get_user_by_email,
    mark_tp_cookie_rejected_by_id,
    resolve_tp_cookie,
    user_summary,
)
from trainhard_hub.domain.ingest.backfills import run_pending_backfills
from trainhard_hub.domain.ingest.polar_sync import sync_polar_athlete
from trainhard_hub.domain.ingest.sync import (
    backfill_hr_curves,
    backfill_power_curves,
    backfill_tracks,
    sync_athlete_window,
)
from trainhard_hub.domain.invitations.service import create_invitation
from trainhard_hub.infrastructure.database.models import Athlete, User, WorkoutFile
from trainhard_hub.infrastructure.database.session import (
    check_schema_revision,
    get_engine,
    init_schema,
    session_scope,
)
from trainhard_hub.infrastructure.storage import (
    DatabaseFitFileStorage,
    S3FitFileStorage,
    gc_activity_files,
    get_fit_storage,
)
from trainhard_hub.infrastructure.trainingpeaks.client import TPAuthError, TPClient

log = logging.getLogger(__name__)


def _db_error_line(exc: DBAPIError) -> str:
    """One-line reason from the driver's first line; never `str(exc)` (SQL + parameters)."""
    orig = str(exc.orig) if exc.orig is not None else ""
    reason = " ".join(next(iter(orig.splitlines()), "").split()) or type(exc).__name__
    # Text match: psycopg exposes no sqlstate for connect failures, so a miss only adds a hint.
    unreachable = exc.statement is None and "FATAL" not in reason
    hint = "; is `pixi run up` running?" if unreachable else ""
    return f"error: Postgres: {reason}{hint}"


class _DbErrorGroup(TyperGroup):
    """Map an escaping Postgres `DBAPIError` to the CLI's one-line error contract."""

    def invoke(self, ctx: click.Context) -> Any:
        try:
            return super().invoke(ctx)
        except DBAPIError as exc:
            log.debug("CLI command failed", exc_info=True)
            typer.secho(_db_error_line(exc), fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from None


app = typer.Typer(
    cls=_DbErrorGroup,
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,
)
db_app = typer.Typer(no_args_is_help=True, help="Database lifecycle helpers")
athletes_app = typer.Typer(no_args_is_help=True, help="Coached athletes")
pc_app = typer.Typer(no_args_is_help=True, help="Power-curve maintenance")
hr_app = typer.Typer(no_args_is_help=True, help="Heart-rate curve maintenance")
track_app = typer.Typer(no_args_is_help=True, help="Track cache maintenance")
users_app = typer.Typer(no_args_is_help=True, help="User accounts")
files_app = typer.Typer(no_args_is_help=True, help="FIT file storage maintenance")


def _run_async[T](awaitable: Coroutine[Any, Any, T]) -> T:
    try:
        return asyncio.run(awaitable)
    except (RuntimeError, httpx.HTTPError) as exc:
        log.debug("CLI command failed", exc_info=True)
        message = " ".join(str(exc).split()) or type(exc).__name__
        typer.secho(f"error: {message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None


def _load_settings() -> Settings:
    try:
        return Settings.load()
    except RuntimeError as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None


def _resolve_cookie(cookie: str | None, *, email: str | None) -> str:
    """Explicit --cookie wins; otherwise decrypt the stored cookie for --email."""
    if cookie:
        return cookie.strip()
    if not email:
        typer.secho(
            "error: provide --email of a user with stored TrainingPeaks credentials, "
            "or --cookie for a one-shot override.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=2)
    settings = _load_settings()
    try:
        secret = settings.require_secret_key()
    except RuntimeError as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None
    with session_scope() as session:
        user = get_user_by_email(session, email)
        if user is None:
            typer.secho(f"error: no user with email {email!r}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2)
        try:
            return resolve_tp_cookie(user, secret)
        except RuntimeError as exc:
            typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2) from None


def _polar_workspace_ids(
    *,
    workspace_uuid: uuid.UUID | None,
    tp_athlete_id: int | None,
    athlete_name: str | None,
    all_athletes: bool,
) -> list[uuid.UUID]:
    with session_scope() as session:
        stmt = select(Athlete).where(Athlete.polar_access_token_encrypted.is_not(None))
        rows = list(session.scalars(stmt))
    if all_athletes:
        return [row.id for row in rows]
    if workspace_uuid is not None:
        return [workspace_uuid] if any(row.id == workspace_uuid for row in rows) else []
    if tp_athlete_id is not None:
        return [row.id for row in rows if row.tp_athlete_id == tp_athlete_id]
    if athlete_name:
        needle = athlete_name.casefold()
        matched: list[uuid.UUID] = []
        for row in rows:
            full = " ".join(part for part in (row.first_name, row.last_name) if part).casefold()
            if needle in full or needle == (row.first_name or "").casefold():
                matched.append(row.id)
        return matched
    return []


app.add_typer(db_app, name="db")
app.add_typer(athletes_app, name="athletes")
app.add_typer(pc_app, name="power-curve")
app.add_typer(hr_app, name="hr-curve")
app.add_typer(track_app, name="track")
app.add_typer(users_app, name="users")
app.add_typer(files_app, name="files")


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Transport logs can expose response headers and URL query secrets.
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


@app.callback()
def main(
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Log at DEBUG instead of INFO"),
) -> None:
    """TrainingPeaks mirror: sync, analyse, serve."""
    _configure_logging(verbose)
    try:
        Settings.load().require_no_development_defaults()
    except DevelopmentDefaultsError as exc:
        for problem in str(exc).splitlines():
            typer.secho(f"error: {problem}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None


@db_app.command("init")
def db_init() -> None:
    """Apply Alembic migrations (alembic upgrade head)."""
    init_schema()
    typer.echo("Schema migrated to head.")


@db_app.command("post-deploy")
def db_post_deploy() -> None:
    """Run every registered backfill not yet completed on this database."""
    try:
        check_schema_revision()
        completed = run_pending_backfills()
    except DBAPIError:
        raise
    except RuntimeError as exc:
        log.debug("db post-deploy failed", exc_info=True)
        message = " ".join(str(exc).split()) or type(exc).__name__
        typer.secho(f"error: {message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None
    typer.echo(f"completed={','.join(completed) if completed else 'none'}")


@db_app.command("seed")
def db_seed(
    reset: bool = typer.Option(
        False,
        "--reset",
        help="Delete demo athletes and reserved demo rows in the dev workspace first",
    ),
) -> None:
    """Create the local demo dataset with rides, plans, routes and recovery days.

    Rides cover the 365 days ending on the run date. A second run on the same
    date creates nothing new and changes nothing. On a later date the existing
    demo rows are kept as they are, so only --reset refreshes their dates.
    --reset deletes demo rows only, and any S3 object it leaves behind is an
    orphan that `trainhard files gc` collects.
    """
    settings = _load_settings()
    if settings.env != "local":
        typer.secho(
            f"error: db seed only seeds a local database; TRAINHARD__ENV is "
            f"{settings.env!r}, not 'local'.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=2)
    # Dev-only tooling, kept out of this module's import time.
    from trainhard_hub.devtools.seed import seed_demo_dataset

    init_schema()
    try:
        summary = seed_demo_dataset(date.today(), reset=reset)
    except RuntimeError as exc:
        log.debug("db seed failed", exc_info=True)
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None
    if reset:
        typer.echo("reset: demo rows deleted and rebuilt")
    typer.echo(
        f"users={summary.users} athletes={summary.athletes} workouts={summary.workouts} "
        f"files={summary.files} elapsed={summary.elapsed_s:.1f}s"
    )


def _ensure_workout_files_blob_columns() -> None:
    """Idempotent DDL for databases created before BYTEA storage."""
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE workout_files ADD COLUMN IF NOT EXISTS content BYTEA"))
        conn.execute(
            text(
                "ALTER TABLE workout_files ADD COLUMN IF NOT EXISTS "
                "storage_backend VARCHAR(16) NOT NULL DEFAULT 'file'"
            )
        )
        conn.execute(text("ALTER TABLE workout_files ALTER COLUMN file_path DROP NOT NULL"))


@files_app.command("migrate-to-db")
def files_migrate_to_db(
    delete_source: bool = typer.Option(
        False,
        "--delete-source",
        help="Remove on-disk .fit files after copying into Postgres",
    ),
) -> None:
    """Copy legacy on-disk FIT files into workout_files.content (BYTEA)."""
    init_schema()
    _ensure_workout_files_blob_columns()
    # Copying into Postgres is this command's job, whatever the configured write backend is.
    storage = DatabaseFitFileStorage()
    stats = {"migrated": 0, "missing": 0, "skipped": 0}

    with session_scope() as session:
        rows = session.scalars(
            select(WorkoutFile).where(
                WorkoutFile.content.is_(None),
                WorkoutFile.file_path.is_not(None),
            )
        ).all()
        for wf in rows:
            path = Path(wf.file_path or "")
            if not path.exists():
                stats["missing"] += 1
                continue
            if wf.content is not None:
                stats["skipped"] += 1
                continue
            old_path = wf.file_path
            data = path.read_bytes()
            storage.put(wf, data)
            session.flush()
            if delete_source and old_path:
                Path(old_path).unlink(missing_ok=True)
            stats["migrated"] += 1

    typer.echo(
        f"migrated={stats['migrated']} missing={stats['missing']} skipped={stats['skipped']}"
    )


@files_app.command("migrate-to-s3")
def files_migrate_to_s3(
    batch_size: int = typer.Option(
        50, "--batch-size", min=1, help="Maximum workout files to process per batch"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Count eligible workout files without copying them"
    ),
) -> None:
    """Copy Postgres and legacy on-disk workout files into S3."""
    try:
        init_schema()
        eligible = WorkoutFile.storage_backend.in_(("db", "file"))
        if dry_run:
            with session_scope() as session:
                count = session.scalar(
                    select(func.count()).select_from(WorkoutFile).where(eligible)
                )
            typer.echo(f"would_migrate={count or 0}")
            return

        settings = Settings.load()
        reader = get_fit_storage()
        destination = S3FitFileStorage(settings)
        # Distinguish an unavailable destination from a bad individual workout file.
        destination.client.head_bucket(Bucket=settings.storage.bucket)
        stats = {"migrated": 0, "skipped": 0, "missing": 0, "failed": 0}
        last_id = 0

        while True:
            with session_scope() as session:
                rows = session.scalars(
                    select(WorkoutFile)
                    .options(defer(WorkoutFile.content))
                    .where(WorkoutFile.id > last_id, eligible)
                    .order_by(WorkoutFile.id)
                    .limit(batch_size)
                ).all()
                if not rows:
                    break

                for wf in rows:
                    try:
                        data = reader.get(wf)
                    except FileNotFoundError:
                        stats["missing"] += 1
                        continue
                    except Exception as exc:
                        stats["failed"] += 1
                        log.warning("workout_file %s: %s", wf.id, " ".join(str(exc).split()))
                        continue

                    # Destination errors are fatal: a broken bucket must not look like bad rows.
                    key = destination.upload(data)
                    head = destination.client.head_object(Bucket=settings.storage.bucket, Key=key)
                    if head["ContentLength"] != len(data):
                        stats["failed"] += 1
                        log.warning(
                            "workout_file %s: S3 object size does not match the source", wf.id
                        )
                        continue
                    object_data = destination.client.get_object(
                        Bucket=settings.storage.bucket, Key=key
                    )["Body"].read()
                    if hashlib.sha256(object_data).digest() != hashlib.sha256(data).digest():
                        stats["failed"] += 1
                        log.warning(
                            "workout_file %s: S3 object SHA-256 does not match the source", wf.id
                        )
                        continue

                    wf.storage_backend = "s3"
                    wf.storage_key = key
                    wf.content = None
                    wf.file_path = None
                    stats["migrated"] += 1

            # The context manager has committed; only now advance the keyset cursor.
            last_id = rows[-1].id
    except Exception as exc:
        log.debug("CLI command failed", exc_info=True)
        message = " ".join(str(exc).split()) or type(exc).__name__
        typer.secho(f"error: {message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None

    typer.echo(
        f"migrated={stats['migrated']} skipped={stats['skipped']} "
        f"missing={stats['missing']} failed={stats['failed']}"
    )
    if stats["failed"] > 0:
        raise typer.Exit(code=1)


@files_app.command("gc")
def files_gc(
    min_age: int = typer.Option(
        24,
        "--min-age",
        min=0,
        help="Keep objects newer than this many whole hours (grace period)",
    ),
    delete: bool = typer.Option(
        False, "--delete", help="Delete eligible objects; without it the command only reports"
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Override empty-database and shared-Postgres safety checks",
    ),
) -> None:
    """Delete S3 objects under activity-files/ that no workout_files row references.

    A dry run unless --delete is passed. Objects younger than --min-age hours are
    kept. If no row references any object, --delete is refused unless --force is
    passed, so an empty or misconfigured database cannot empty the bucket. Local
    deletion also requires --force when other databases exist on the Postgres
    server, because their S3 references cannot be checked.
    """

    def referenced_for(keys: list[str]) -> set[str]:
        with session_scope() as session:
            return set(
                session.scalars(
                    select(WorkoutFile.storage_key)
                    .where(WorkoutFile.storage_key.in_(keys))
                    .distinct()
                )
            )

    try:
        init_schema()
        settings = Settings.load()
        with session_scope() as session:
            referenced = set(
                session.scalars(
                    select(WorkoutFile.storage_key)
                    .where(WorkoutFile.storage_key.is_not(None))
                    .distinct()
                )
            )
            if delete and not force and settings.env == "local":
                excluded = {
                    settings.db.name,
                    "postgres",
                    "template0",
                    "template1",
                    "trainhard_test",
                }
                other_databases = sorted(
                    set(session.execute(text("SELECT datname FROM pg_database")).scalars())
                    - excluded
                )
                if other_databases:
                    names = ", ".join(other_databases)
                    raise RuntimeError(
                        f"other databases exist on this Postgres server ({names}); "
                        "their S3 references cannot be checked; refusing --delete without --force"
                    )
        if delete and not referenced and not force:
            raise RuntimeError(
                "no workout_files row references an S3 object; refusing --delete without --force"
            )
        stats = gc_activity_files(
            S3FitFileStorage(settings).client,
            settings.storage.bucket,
            referenced,
            referenced_for,
            min_age_hours=min_age,
            delete=delete,
        )
    except Exception as exc:
        log.debug("CLI command failed", exc_info=True)
        message = " ".join(str(exc).split()) or type(exc).__name__
        typer.secho(f"error: {message}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None
    label = "deleted" if delete else "would_delete"
    typer.echo(f"{label}={stats['count']} bytes={stats['bytes']}")


@athletes_app.command("list")
def athletes_list(
    cookie: str | None = typer.Option(
        None,
        "--cookie",
        help="Production_tpAuth cookie (one-shot override)",
    ),
    email: str | None = typer.Option(
        None,
        "--email",
        help="User whose stored TrainingPeaks cookie should be used",
    ),
) -> None:
    """List athletes you coach."""
    resolved_cookie = _resolve_cookie(cookie, email=email)

    async def _run() -> None:
        async with TPClient(resolved_cookie) as client:
            athletes = await client.list_athletes()
            if not athletes:
                typer.echo("No coached athletes found.")
                return
            typer.echo(f"{'athlete_id':>10}  name")
            typer.echo("-" * 60)
            for a in athletes:
                aid = a.get("athleteId")
                name = f"{a.get('firstName', '')} {a.get('lastName', '')}".strip()
                typer.echo(f"{aid!s:>10}  {name}")

    _run_async(_run())


@pc_app.command("backfill")
def power_curve_backfill(
    force: bool = typer.Option(
        False, "--force", help="Recompute even for rides that already have a curve"
    ),
) -> None:
    """Compute power curves for already-synced rides with a FIT file on disk."""
    init_schema()
    stats = backfill_power_curves(force=force)
    typer.echo(
        f"considered={stats['considered']} computed={stats['computed']} "
        f"skipped={stats['skipped']} missing={stats['missing']}"
    )


@hr_app.command("backfill")
def hr_curve_backfill(
    force: bool = typer.Option(
        False, "--force", help="Recompute even for rides that already have a curve"
    ),
) -> None:
    """Compute HR curves for already-synced rides and copy max HR onto workouts."""
    init_schema()
    stats = backfill_hr_curves(force=force)
    typer.echo(
        f"considered={stats['considered']} computed={stats['computed']} "
        f"skipped={stats['skipped']} missing={stats['missing']}"
    )


@track_app.command("backfill")
def track_backfill(
    force: bool = typer.Option(
        False, "--force", help="Recompute even for rides that already have a track"
    ),
) -> None:
    """Compute default tracks for already-synced rides."""
    init_schema()
    stats = backfill_tracks(force=force)
    typer.echo(
        f"considered={stats['considered']} computed={stats['computed']} "
        f"skipped={stats['skipped']} missing={stats['missing']} failed={stats['failed']}"
    )


@app.command("serve")
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
    reload: bool = typer.Option(False, "--reload", help="Auto-reload on code changes"),
) -> None:
    """Start the FastAPI backend that the Vue frontend talks to."""
    from trainhard_hub.interfaces.http.app import serve as run_serve

    run_serve(host=host, port=port, reload=reload)


@app.command("sync")
def sync(
    cookie: str | None = typer.Option(
        None,
        "--cookie",
        help="Production_tpAuth cookie (one-shot override)",
    ),
    email: str | None = typer.Option(
        None,
        "--email",
        help="User whose stored TrainingPeaks cookie should be used",
    ),
    start: str = typer.Option(..., "--start", help="Start date YYYY-MM-DD"),
    end: str = typer.Option(..., "--end", help="End date YYYY-MM-DD"),
    athlete: str | None = typer.Option(
        None, "--athlete", help="Athlete name (first/last/full) or athlete_id"
    ),
    all_athletes: bool = typer.Option(False, "--all", help="Sync every athlete you coach"),
) -> None:
    """Download workouts + FIT files for the date range and parse into Postgres.

    Polar-linked workspaces also ingest sleep / Nightly Recharge / daily activity.
    """
    if not all_athletes and not athlete:
        raise typer.BadParameter("Provide --athlete <name|id> or --all.")
    if all_athletes and athlete:
        raise typer.BadParameter("Use either --athlete or --all, not both.")

    try:
        start_d = date.fromisoformat(start)
        end_d = date.fromisoformat(end)
    except ValueError:
        raise typer.BadParameter("--start and --end must be YYYY-MM-DD") from None
    if end_d < start_d:
        raise typer.BadParameter("--end must be >= --start")

    cookie_value = cookie.strip() if cookie else None
    has_tp_creds = bool(cookie_value or email)
    resolved_cookie = _resolve_cookie(cookie_value, email=email) if has_tp_creds else None
    settings = _load_settings()
    # Make sure schema exists (idempotent) so the user can run sync without a
    # separate `db init` call after the first time.
    init_schema()

    athlete_id: int | None = None
    athlete_name: str | None = None
    workspace_uuid: uuid.UUID | None = None
    if athlete is not None:
        try:
            workspace_uuid = uuid.UUID(athlete)
        except ValueError:
            try:
                athlete_id = int(athlete)
            except ValueError:
                athlete_name = athlete

    if resolved_cookie is not None:

        async def run_sync():
            try:
                return await sync_athlete_window(
                    cookie=resolved_cookie,
                    athlete_id=athlete_id,
                    athlete_name=athlete_name,
                    start=start_d,
                    end=end_d,
                    settings=settings,
                    workspace_id=workspace_uuid,
                )
            except TPAuthError:
                if email and not cookie_value:
                    with session_scope() as session:
                        user = get_user_by_email(session, email)
                    if user is not None:
                        mark_tp_cookie_rejected_by_id(user.id)
                raise

        stats = _run_async(run_sync())
        recovery = stats.get("recovery_days", 0)
        typer.echo(
            f"Done. athletes={stats['athletes']} workouts={stats['workouts']} "
            f"files={stats['files']} failed={stats.get('failed', 0)} "
            f"recovery_days={recovery}"
        )
        return

    polar_ids = _polar_workspace_ids(
        workspace_uuid=workspace_uuid,
        tp_athlete_id=athlete_id,
        athlete_name=athlete_name,
        all_athletes=all_athletes,
    )
    if not polar_ids:
        typer.secho(
            "error: provide --email of a user with stored TrainingPeaks credentials, "
            "or --cookie, or link Polar on the workspace first.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=2)

    days = 0
    for workspace_id in polar_ids:
        polar_stats = _run_async(sync_polar_athlete(workspace_id, settings))
        days += polar_stats.get("days", 0)
    typer.echo(f"Done. athletes={len(polar_ids)} recovery_days={days}")


@users_app.command("list")
def users_list() -> None:
    """List local users and role flags."""
    init_schema()
    with session_scope() as session:
        rows = session.scalars(select(User).order_by(User.email)).all()
        if not rows:
            typer.echo("No users.")
            return
        typer.echo(f"{'email':<32}  coach  athlete  owned_workspace")
        typer.echo("-" * 72)
        for user in rows:
            summary = user_summary(session, user)
            owned = str(summary.owned_athlete_id or "-")
            typer.echo(
                f"{user.email:<32}  "
                f"{'yes' if user.is_coach else 'no':>5}  "
                f"{'yes' if user.is_athlete else 'no':>7}  "
                f"{owned}"
            )


@users_app.command("invite")
def users_invite(
    as_role: str = typer.Option(
        ...,
        "--as",
        help="Invitation kind: coach (athlete invites coach) or athlete (coach invites athlete)",
    ),
    athlete: str | None = typer.Option(
        None, "--athlete", help="Workspace UUID or athlete display name fragment"
    ),
    email: str | None = typer.Option(None, "--email", help="Optional invitee email"),
    inviter_email: str = typer.Option(..., "--inviter", help="Email of the sending user"),
) -> None:
    """Create an invitation and print the accept URL."""
    init_schema()
    if as_role not in ("coach", "athlete"):
        raise typer.BadParameter("--as must be coach or athlete")
    kind = "athlete_invites_coach" if as_role == "coach" else "coach_invites_athlete"

    with session_scope() as session:
        inviter = session.scalar(select(User).where(User.email == inviter_email.lower()))
        if inviter is None:
            raise typer.BadParameter(f"No user with email {inviter_email!r}")

        athlete_id: uuid.UUID | None = None
        if athlete is not None:
            try:
                athlete_id = uuid.UUID(athlete)
            except ValueError:
                needle = athlete.lower().strip()
                row = session.scalar(
                    select(Athlete).where(
                        func.lower(
                            func.concat(
                                func.coalesce(Athlete.first_name, ""),
                                " ",
                                func.coalesce(Athlete.last_name, ""),
                            )
                        ).contains(needle)
                    )
                )
                if row is None:
                    raise typer.BadParameter(f"No athlete matched {athlete!r}") from None
                athlete_id = row.id

        invitation, raw_token = create_invitation(
            session,
            inviter=inviter,
            kind=kind,  # type: ignore[arg-type]
            athlete_id=athlete_id,
            invitee_email=email,
            expires_in_days=7,
        )
        typer.echo(f"Invitation {invitation.id}")
        typer.echo(f"Accept URL: /invite/{raw_token}")
        typer.echo(f"Raw token (shown once): {raw_token}")


if __name__ == "__main__":
    app()
