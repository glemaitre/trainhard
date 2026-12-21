"""OAuth state persistence."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from trainhard_hub.infrastructure.database.models import AuthOauthState

_TTL = timedelta(minutes=10)


def save_oauth_state(
    session: Session,
    *,
    state: str,
    code_verifier: str,
    success_uri: str | None,
    invitation_token_hash: str | None,
) -> None:
    purge_expired_oauth_states(session)
    session.merge(
        AuthOauthState(
            state=state,
            code_verifier=code_verifier,
            success_uri=success_uri,
            invitation_token_hash=invitation_token_hash,
            expires_at=datetime.now(UTC) + _TTL,
        )
    )


def pop_oauth_state(session: Session, state: str) -> AuthOauthState | None:
    row = session.scalar(select(AuthOauthState).where(AuthOauthState.state == state))
    if row is None:
        return None
    session.delete(row)
    # Commit here, not in the caller: every callback path after this point can raise,
    # and session_scope rolls back on error, which would resurrect the row and its
    # verifier for a replay. The row stays readable because expire_on_commit=False.
    session.commit()
    if row.expires_at < datetime.now(UTC):
        return None
    return row


def purge_expired_oauth_states(session: Session) -> None:
    session.execute(delete(AuthOauthState).where(AuthOauthState.expires_at < datetime.now(UTC)))
