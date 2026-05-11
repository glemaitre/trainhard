"""Typer-based CLI: trainhard …"""

from __future__ import annotations

import asyncio
import logging
from datetime import date

import typer

from trainhard.client import TPClient
from trainhard.config import Settings
from trainhard.db import init_schema
from trainhard.ingest import (
    backfill_power_curves,
    refresh_athlete_settings,
    sync_athlete_window,
)

app = typer.Typer(
    no_args_is_help=True, add_completion=False, pretty_exceptions_show_locals=False
)
db_app = typer.Typer(no_args_is_help=True, help="Database lifecycle helpers")
athletes_app = typer.Typer(no_args_is_help=True, help="Coached athletes")
pc_app = typer.Typer(no_args_is_help=True, help="Power-curve maintenance")


def _load_settings(require_cookie: bool) -> Settings:
    try:
        return Settings.load(require_cookie=require_cookie)
    except RuntimeError as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None

app.add_typer(db_app, name="db")
app.add_typer(athletes_app, name="athletes")
app.add_typer(pc_app, name="power-curve")


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@db_app.command("init")
def db_init() -> None:
    """Create tables in the configured database."""
    init_schema()
    typer.echo("Schema created.")


@athletes_app.command("list")
def athletes_list() -> None:
    """List athletes you coach."""
    settings = _load_settings(require_cookie=True)

    async def _run() -> None:
        async with TPClient(settings.tp_auth_cookie) as client:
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

    asyncio.run(_run())


@athletes_app.command("refresh")
def athletes_refresh(
    athlete: str | None = typer.Option(
        None, "--athlete", help="Refresh only this athlete (numeric ID)"
    ),
) -> None:
    """Refetch athlete settings (FTP, threshold HR, zones) without re-syncing
    workouts. Useful to backfill zones for already-synced athletes.
    """
    cfg = _load_settings(require_cookie=True)
    init_schema()
    aid: int | None = None
    if athlete is not None:
        try:
            aid = int(athlete)
        except ValueError:
            raise typer.BadParameter("--athlete must be a numeric ID") from None
    stats = asyncio.run(
        refresh_athlete_settings(cfg.tp_auth_cookie, athlete_id=aid)
    )
    typer.echo(
        f"athletes={stats['athletes']} updated={stats['updated']} "
        f"skipped={stats['skipped']}"
    )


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


@app.command("serve")
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
    reload: bool = typer.Option(False, "--reload", help="Auto-reload on code changes"),
) -> None:
    """Start the FastAPI backend that the Vue frontend talks to."""
    from trainhard.api import serve as run_serve

    run_serve(host=host, port=port, reload=reload)


@app.command("sync")
def sync(
    start: str = typer.Option(..., "--start", help="Start date YYYY-MM-DD"),
    end: str = typer.Option(..., "--end", help="End date YYYY-MM-DD"),
    athlete: str | None = typer.Option(
        None, "--athlete", help="Athlete name (first/last/full) or athlete_id"
    ),
    all_athletes: bool = typer.Option(
        False, "--all", help="Sync every athlete you coach"
    ),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
) -> None:
    """Download workouts + FIT files for the date range and parse into Postgres."""
    _configure_logging(verbose)

    if not all_athletes and not athlete:
        raise typer.BadParameter("Provide --athlete <name|id> or --all.")
    if all_athletes and athlete:
        raise typer.BadParameter("Use either --athlete or --all, not both.")

    start_d = date.fromisoformat(start)
    end_d = date.fromisoformat(end)
    if end_d < start_d:
        raise typer.BadParameter("--end must be >= --start")

    settings = _load_settings(require_cookie=True)
    # Make sure schema exists (idempotent) so the user can run sync without a
    # separate `db init` call after the first time.
    init_schema()

    athlete_id: int | None = None
    athlete_name: str | None = None
    if athlete is not None:
        try:
            athlete_id = int(athlete)
        except ValueError:
            athlete_name = athlete

    stats = asyncio.run(
        sync_athlete_window(
            cookie=settings.tp_auth_cookie,
            athlete_id=athlete_id,
            athlete_name=athlete_name,
            start=start_d,
            end=end_d,
            settings=settings,
        )
    )

    typer.echo(
        f"Done. athletes={stats['athletes']} "
        f"workouts={stats['workouts']} files={stats['files']}"
    )


if __name__ == "__main__":
    app()
