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
    if row.expires_at < datetime.now(UTC):
        return None
    return row


def purge_expired_oauth_states(session: Session) -> None:
    session.execute(delete(AuthOauthState).where(AuthOauthState.expires_at < datetime.now(UTC)))
