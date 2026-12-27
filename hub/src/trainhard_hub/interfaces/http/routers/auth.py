"""OAuth login, callback, refresh, and logout."""

from __future__ import annotations

import logging
import uuid
from typing import Annotated
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.identity.service import (
    hash_invite_token,
    provision_user_from_oidc,
)
from trainhard_hub.domain.invitations.service import accept_invitation
from trainhard_hub.infrastructure.auth.oauth_state import pop_oauth_state, save_oauth_state
from trainhard_hub.infrastructure.database.models import Invitation
from trainhard_hub.infrastructure.oidc.idp_service import (
    TokenExchangeError,
    end_idp_session,
    exchange_code_for_token,
    fetch_user_info,
    get_authorization_url,
    refresh_access_token,
    revoke_token,
)
from trainhard_hub.interfaces.http.deps import get_session, get_settings

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRedirectOut(BaseModel):
    authorization_url: str


class RefreshOut(BaseModel):
    expires_at: str | None = None


def set_auth_cookies(
    settings: Settings, response: Response, access_token: str, refresh_token: str | None
) -> None:
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=settings.cookie.httponly,
        secure=settings.cookie.secure,
        samesite=settings.cookie.samesite,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=settings.cookie.httponly,
            secure=settings.cookie.secure,
            samesite=settings.cookie.samesite,
            path="/",
        )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")


def _token_failure(exc: TokenExchangeError, *, clear_cookies: bool = False) -> JSONResponse:
    """Map rejected grants, temporary outages, and malformed upstream responses."""
    if exc.invalid_grant:
        status_code = 401
    elif exc.retryable:
        status_code = 503
    else:
        status_code = 502
    response = JSONResponse(
        status_code=status_code,
        content={"detail": str(exc)},
    )
    if clear_cookies and exc.invalid_grant:
        clear_auth_cookies(response)
    return response


def _safe_success_uri(settings: Settings, success_uri: str | None) -> str:
    fallback = settings.ui_url.rstrip("/") + "/"
    if not success_uri:
        return fallback
    parsed = urlparse(success_uri)
    if parsed.scheme and parsed.netloc:
        allowed = {urlparse(settings.ui_url).netloc, urlparse(settings.api_url).netloc}
        if parsed.netloc not in allowed:
            return fallback
        return success_uri
    if success_uri.startswith("/"):
        return settings.ui_url.rstrip("/") + success_uri
    return fallback


@router.get("/login")
def oauth_login(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    success_uri: str | None = None,
    invitation: str | None = None,
    display_registration: bool = False,
) -> Response:
    redirect_uri = f"{settings.api_url.rstrip('/')}/api/auth/callback"
    try:
        authorization_url, state, code_verifier = get_authorization_url(
            settings,
            redirect_uri=redirect_uri,
            display_registration=display_registration,
        )
    except Exception as exc:
        log.exception("Failed to start OAuth login")
        raise HTTPException(status_code=502, detail="Identity provider unavailable") from exc
    save_oauth_state(
        session,
        state=state,
        code_verifier=code_verifier,
        success_uri=_safe_success_uri(settings, success_uri),
        invitation_token_hash=hash_invite_token(invitation) if invitation else None,
    )
    accept = request.headers.get("accept", "")
    if "application/json" in accept:
        return JSONResponse(LoginRedirectOut(authorization_url=authorization_url).model_dump())
    return RedirectResponse(authorization_url, status_code=status.HTTP_302_FOUND)


@router.get("/callback")
def oauth_callback(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> Response:
    if error:
        raise HTTPException(status_code=400, detail=error)
    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code or state")
    stored = pop_oauth_state(session, state)
    if stored is None:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")
    if not stored.code_verifier:
        raise HTTPException(status_code=400, detail="Missing PKCE verifier")
    redirect_uri = f"{settings.api_url.rstrip('/')}/api/auth/callback"
    try:
        token = exchange_code_for_token(
            settings, code=code, redirect_uri=redirect_uri, code_verifier=stored.code_verifier
        )
        info = fetch_user_info(settings, access_token=token.access_token)
        user = provision_user_from_oidc(
            session,
            user_id=uuid.UUID(info.sub),
            email=info.email,
            first_name=info.first_name,
            last_name=info.last_name,
            email_verified=info.email_verified,
        )
        if stored.invitation_token_hash:
            invitation = session.scalar(
                select(Invitation).where(Invitation.token_hash == stored.invitation_token_hash)
            )
            if invitation is not None:
                accept_invitation(session, invitation=invitation, user=user)
    except TokenExchangeError as exc:
        return _token_failure(exc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    success_uri = stored.success_uri or _safe_success_uri(settings, None)
    response = RedirectResponse(success_uri, status_code=status.HTTP_302_FOUND)
    set_auth_cookies(settings, response, token.access_token, token.refresh_token)
    return response


@router.post("/token/refresh", response_model=RefreshOut)
def oauth_refresh(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response | RefreshOut:
    refresh = request.cookies.get("refresh_token")
    if not refresh:
        raise HTTPException(status_code=401, detail="Missing refresh token")
    try:
        token = refresh_access_token(settings, refresh_token=refresh)
    except TokenExchangeError as exc:
        if exc.invalid_grant:
            # The UI's follow-up logout no longer has the refresh cookie to end SSO.
            end_idp_session(settings, refresh_token=refresh)
        # The injected response is discarded when an exception propagates, so the
        # deletion headers must ride on the response that is actually returned.
        return _token_failure(exc, clear_cookies=True)
    set_auth_cookies(settings, response, token.access_token, token.refresh_token or refresh)
    expires_at = token.expires_at.isoformat() if token.expires_at else None
    return RefreshOut(expires_at=expires_at)


@router.post("/logout", status_code=204)
def oauth_logout(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    refresh = request.cookies.get("refresh_token")
    access = request.cookies.get("access_token")
    # End-session first: it needs a still-valid refresh token, and without that cookie
    # nothing ends the SSO session, so the next authorization request silently re-authenticates.
    if refresh:
        end_idp_session(settings, refresh_token=refresh)
    for token in (access, refresh):
        if token:
            revoke_token(settings, token=token)
    clear_auth_cookies(response)
