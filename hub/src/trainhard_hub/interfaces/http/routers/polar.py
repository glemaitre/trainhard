"""Polar AccessLink OAuth connect, callback, and disconnect."""

from __future__ import annotations

import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.exceptions import ConflictError, ForbiddenError, UnavailableError
from trainhard_hub.domain.identity.service import (
    require_integration_access,
)
from trainhard_hub.infrastructure.crypto import encrypt
from trainhard_hub.infrastructure.database.models import Athlete, User
from trainhard_hub.infrastructure.polar.client import PolarAuthError, PolarClient, authorization_url
from trainhard_hub.infrastructure.polar.oauth_state import (
    pop_polar_oauth_state,
    save_polar_oauth_state,
)
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session, get_settings
from trainhard_hub.interfaces.http.schemas import PolarConnectOut

log = logging.getLogger(__name__)

router = APIRouter()


def _settings_redirect(settings: Settings, athlete_id: uuid.UUID, **query: str) -> str:
    base = f"{settings.ui_url.rstrip('/')}/athletes/{athlete_id}"
    params = {"section": "settings", **query}
    return f"{base}?{urlencode(params)}#integrations"


@router.get("/api/athletes/{athlete_id}/polar/connect", response_model=PolarConnectOut)
def polar_connect(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PolarConnectOut:
    require_integration_access(session, athlete_id, current_user)
    if not settings.polar_configured:
        raise UnavailableError("Polar AccessLink is not configured on this server.")
    state = secrets.token_urlsafe(32)
    save_polar_oauth_state(session, state=state, athlete_id=athlete_id, user_id=current_user.id)
    return PolarConnectOut(
        authorization_url=authorization_url(
            client_id=settings.polar.client_id.get_secret_value(),
            redirect_uri=settings.polar_redirect_uri(),
            state=state,
        )
    )


@router.get("/oauth2/callback")
async def polar_oauth_callback(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    if not state:
        raise HTTPException(status_code=400, detail="Missing Polar OAuth state")
    stored = pop_polar_oauth_state(session, state)
    if stored is None:
        raise HTTPException(status_code=400, detail="Unknown or expired Polar OAuth state")
    athlete_id = stored.athlete_id
    stored_user = session.get(User, stored.user_id)
    if stored_user is None:
        return RedirectResponse(
            _settings_redirect(settings, athlete_id, polar="error"),
            status_code=303,
        )
    try:
        require_integration_access(session, athlete_id, stored_user)
    except ForbiddenError:
        return RedirectResponse(
            _settings_redirect(settings, athlete_id, polar="error"),
            status_code=303,
        )
    if error or not code:
        return RedirectResponse(
            _settings_redirect(settings, athlete_id, polar="error"),
            status_code=303,
        )
    if not settings.polar_configured:
        raise UnavailableError("Polar AccessLink is not configured on this server.")

    async with PolarClient() as client:
        try:
            token = await client.exchange_authorization_code(
                client_id=settings.polar.client_id.get_secret_value(),
                client_secret=settings.polar.client_secret.get_secret_value(),
                code=code,
                redirect_uri=settings.polar_redirect_uri(),
            )
        except PolarAuthError as exc:
            log.warning("Polar token exchange failed: %s", exc)
            return RedirectResponse(
                _settings_redirect(settings, athlete_id, polar="error"),
                status_code=303,
            )

    taken = session.scalar(
        select(Athlete.id).where(
            Athlete.polar_user_id == token.polar_user_id,
            Athlete.id != athlete_id,
        )
    )
    if taken is not None:
        raise ConflictError("That Polar account is already linked to another workspace.")

    async with PolarClient(token.access_token) as client:
        try:
            await client.register_user(member_id=str(athlete_id))
        except Exception:
            log.exception("Polar user registration failed for athlete %s", athlete_id)
            return RedirectResponse(
                _settings_redirect(settings, athlete_id, polar="error"),
                status_code=303,
            )

    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        raise HTTPException(status_code=404, detail="Athlete not found")
    now = datetime.now(UTC)
    athlete.polar_user_id = token.polar_user_id
    athlete.polar_access_token_encrypted = encrypt(
        token.access_token, settings.require_secret_key()
    )
    athlete.polar_token_expires_at = (
        now + timedelta(seconds=token.expires_in) if token.expires_in > 0 else None
    )
    athlete.polar_connected_at = now
    session.add(athlete)
    session.flush()
    return RedirectResponse(
        _settings_redirect(settings, athlete_id, polar="connected"),
        status_code=303,
    )


@router.delete("/api/athletes/{athlete_id}/polar")
async def polar_disconnect(
    athlete_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    athlete = require_integration_access(session, athlete_id, current_user)
    if athlete.polar_user_id is not None and athlete.polar_access_token_encrypted:
        from trainhard_hub.infrastructure.crypto import decrypt

        try:
            token = decrypt(athlete.polar_access_token_encrypted, settings.require_secret_key())
            async with PolarClient(token) as client:
                await client.deregister_user(athlete.polar_user_id)
        except Exception:
            log.warning("Polar deregister failed for athlete %s", athlete_id, exc_info=True)
    athlete.polar_user_id = None
    athlete.polar_access_token_encrypted = None
    athlete.polar_token_expires_at = None
    athlete.polar_connected_at = None
    athlete.polar_last_synced_at = None
    session.add(athlete)
    session.flush()
    return {"disconnected": True}
