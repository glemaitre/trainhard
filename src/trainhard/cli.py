"""Typer-based CLI: trainhard …"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import date

import typer

from trainhard.client import TPClient
from trainhard.config import Settings
from trainhard.db import init_schema, session_scope
from trainhard.accounts import create_invitation
from trainhard.auth import (
    RoleChoice,
    create_user_with_roles,
    get_password_hash,
    get_user_by_email,
    user_summary,
)
from trainhard.ingest import (
    backfill_power_curves,
    refresh_athlete_settings,
    sync_athlete_window,
)
from trainhard.models import Athlete, User
from sqlalchemy import func, select

app = typer.Typer(
    no_args_is_help=True, add_completion=False, pretty_exceptions_show_locals=False
)
db_app = typer.Typer(no_args_is_help=True, help="Database lifecycle helpers")
athletes_app = typer.Typer(no_args_is_help=True, help="Coached athletes")
pc_app = typer.Typer(no_args_is_help=True, help="Power-curve maintenance")
users_app = typer.Typer(no_args_is_help=True, help="Local user accounts")


def _load_settings(require_cookie: bool) -> Settings:
    try:
        return Settings.load(require_cookie=require_cookie)
    except RuntimeError as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None

app.add_typer(db_app, name="db")
app.add_typer(athletes_app, name="athletes")
app.add_typer(pc_app, name="power-curve")
app.add_typer(users_app, name="users")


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
        refresh_athlete_settings(cfg.tp_auth_cookie, tp_athlete_id=aid)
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


@users_app.command("create")
def users_create(
    email: str = typer.Option(..., "--email"),
    role: RoleChoice = typer.Option("both", "--role", help="coach | athlete | both"),
) -> None:
    """Create a local trainhard user (bootstrap the first account)."""
    init_schema()
    password = typer.prompt("Password", hide_input=True, confirmation_prompt=True)
    try:
        with session_scope() as session:
            user = create_user_with_roles(
                session, email=email, password=password, role=role
            )
            summary = user_summary(session, user)
    except ValueError as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None
    typer.echo(f"Created user {summary.email} (id={summary.id})")


@users_app.command("set-password")
def users_set_password(
    email: str = typer.Option(..., "--email"),
) -> None:
    """Reset a user's password (prompts for the new value)."""
    init_schema()
    password = typer.prompt("New password", hide_input=True, confirmation_prompt=True)
    with session_scope() as session:
        user = get_user_by_email(session, email)
        if user is None:
            typer.secho(f"error: no user with email {email!r}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2)
        user.hashed_password = get_password_hash(password)
    typer.echo(f"Password updated for {email.lower()}")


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
