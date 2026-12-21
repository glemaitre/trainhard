"""Polar OAuth state persistence (separate from the OIDC login state)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from trainhard_hub.infrastructure.database.models import PolarOauthState

_TTL = timedelta(minutes=10)


def save_polar_oauth_state(
    session: Session,
    *,
    state: str,
    athlete_id: UUID,
    user_id: UUID,
) -> None:
    purge_expired_polar_oauth_states(session)
    session.merge(
        PolarOauthState(
            state=state,
            athlete_id=athlete_id,
            user_id=user_id,
            expires_at=datetime.now(UTC) + _TTL,
        )
    )


def pop_polar_oauth_state(session: Session, state: str) -> PolarOauthState | None:
    row = session.scalar(select(PolarOauthState).where(PolarOauthState.state == state))
    if row is None:
        return None
    session.delete(row)
    # Commit here, not in the caller: the callback can raise after this point (Polar
    # not configured, a conflicting link), and session_scope rolls back on error,
    # which would resurrect the row for a replay. The row stays readable because
    # expire_on_commit=False.
    session.commit()
    if row.expires_at < datetime.now(UTC):
        return None
    return row


def purge_expired_polar_oauth_states(session: Session) -> None:
    session.execute(delete(PolarOauthState).where(PolarOauthState.expires_at < datetime.now(UTC)))
