"""Registered backfills and their per-database completion records."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from trainhard_hub.infrastructure.database.models import Backfill
from trainhard_hub.infrastructure.database.session import session_scope

from .sync import (
    backfill_hr_curves,
    backfill_power_curves,
    backfill_power_curves_after_work,
)

# Names are persistent identifiers; never rename a released entry.
BACKFILLS: tuple[tuple[str, Callable[[], object]], ...] = (
    ("power-curve", backfill_power_curves),
    ("hr-curve", backfill_hr_curves),
    ("power-curve-after-work", backfill_power_curves_after_work),
)


def run_pending_backfills() -> list[str]:
    """Run unrecorded backfills in registration order and record each success."""
    with session_scope() as session:
        completed = set(session.scalars(select(Backfill.name)))

    completed_now: list[str] = []
    for name, backfill in BACKFILLS:
        if name in completed:
            continue
        try:
            backfill()
            with session_scope() as session:
                session.add(Backfill(name=name))
        except DBAPIError:
            raise
        except Exception as exc:
            raise RuntimeError(f"backfill {name!r} failed: {exc}") from exc
        completed_now.append(name)
    return completed_now
