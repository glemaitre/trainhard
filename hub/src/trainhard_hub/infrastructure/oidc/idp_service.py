"""OIDC client (sync)."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from base64 import b64encode, urlsafe_b64encode
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx

from trainhard_hub.common.config import Settings
from trainhard_hub.infrastructure.oidc.configuration import fetch_oidc_config

log = logging.getLogger(__name__)


class TokenExchangeError(RuntimeError):
    def __init__(
        self, message: str, *, invalid_grant: bool = False, retryable: bool = True
    ) -> None:
        super().__init__(message)
        self.invalid_grant = invalid_grant
        self.retryable = retryable


@dataclass
class OAuthToken:
    access_token: str
    token_type: str = "bearer"
    refresh_token: str | None = None
    expires_in: int = 3600
    expires_at: datetime | None = None
    id_token: str | None = None
    scope: str | None = None


@dataclass
class UserInfo:
    sub: str
    email: str
    first_name: str | None = None
    last_name: str | None = None
    email_verified: bool = False


def _basic_auth_headers(settings: Settings) -> dict[str, str]:
    raw = (
        f"{settings.idp.client_id.get_secret_value()}:"
        f"{settings.idp.client_secret.get_secret_value()}"
    )
    b64 = b64encode(raw.encode()).decode("utf-8")
    return {
        "Authorization": f"Basic {b64}",
        "Content-Type": "application/x-www-form-urlencoded",
    }


def _token_from_response(response: httpx.Response) -> OAuthToken:
    payload = response.json()
    expires_in = int(payload.get("expires_in") or 3600)
    return OAuthToken(
        access_token=payload["access_token"],
        token_type=payload.get("token_type", "bearer"),
        refresh_token=payload.get("refresh_token"),
        expires_in=expires_in,
        expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
        id_token=payload.get("id_token"),
        scope=payload.get("scope"),
    )


def _raise_for_token_error(response: httpx.Response, message: str) -> None:
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as err:
        invalid_grant = False
        try:
            body = err.response.json()
        except Exception:
            body = {}
        if isinstance(body, dict) and body.get("error") == "invalid_grant":
            invalid_grant = True
        log.warning("%s: %s", message, err.response.text)
        raise TokenExchangeError(
            "Session expired or authorization invalid" if invalid_grant else message,
            invalid_grant=invalid_grant,
        ) from err


def _pkce_pair() -> tuple[str, str]:
    """Return a PKCE (verifier, S256 challenge) pair per RFC 7636."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def get_authorization_url(
    settings: Settings,
    *,
    redirect_uri: str,
    display_registration: bool = False,
) -> tuple[str, str, str]:
    """Return the authorization URL, the state, and the PKCE verifier to store."""
    oidc = fetch_oidc_config(settings)
    state = str(uuid.uuid4())
    code_verifier, code_challenge = _pkce_pair()
    params = {
        "response_type": "code",
        "client_id": settings.idp.client_id.get_secret_value(),
        "redirect_uri": redirect_uri,
        "scope": settings.idp.scope,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    if display_registration:
        params["prompt"] = "create"
    return f"{oidc.authorization_endpoint}?{urlencode(params)}", state, code_verifier


def exchange_code_for_token(
    settings: Settings, *, code: str, redirect_uri: str, code_verifier: str
) -> OAuthToken:
    try:
        oidc = fetch_oidc_config(settings)
        with httpx.Client(timeout=15.0) as client:
            response = client.post(
                oidc.token_endpoint,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "code_verifier": code_verifier,
                },
                headers=_basic_auth_headers(settings),
            )
        _raise_for_token_error(response, "Token exchange failed")
        return _token_from_response(response)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Token exchange failed: %s", exc)
        raise TokenExchangeError("Token exchange failed") from exc


def refresh_access_token(settings: Settings, *, refresh_token: str) -> OAuthToken:
    try:
        oidc = fetch_oidc_config(settings)
        with httpx.Client(timeout=15.0) as client:
            response = client.post(
                oidc.token_endpoint,
                data={"grant_type": "refresh_token", "refresh_token": refresh_token},
                headers=_basic_auth_headers(settings),
            )
        _raise_for_token_error(response, "Token refresh failed")
        return _token_from_response(response)
    except (httpx.HTTPError, ValueError) as exc:
        # An unreachable or timed-out provider is retryable, so it must not read as a dead session.
        log.warning("Token refresh failed: %s", exc)
        raise TokenExchangeError("Token refresh failed") from exc


def revoke_token(settings: Settings, *, token: str) -> None:
    oidc = fetch_oidc_config(settings)
    if not oidc.revocation_endpoint:
        return
    with httpx.Client(timeout=10.0) as client:
        try:
            client.post(
                oidc.revocation_endpoint,
                data={"token": token},
                headers=_basic_auth_headers(settings),
            )
        except httpx.HTTPError:
            log.warning("Token revocation failed", exc_info=True)


def token_is_active(settings: Settings, token: str) -> bool:
    """Ask the identity provider whether ``token`` is still active (not revoked or expired)."""
    oidc = fetch_oidc_config(settings)
    if not oidc.introspection_endpoint:
        log.warning("Introspection endpoint missing from discovery; rejecting token")
        return False
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.post(
                oidc.introspection_endpoint,
                data={"token": token, "token_type_hint": "access_token"},
                headers=_basic_auth_headers(settings),
            )
            response.raise_for_status()
    except httpx.HTTPError:
        log.warning("Token introspection failed", exc_info=True)
        return False
    payload = response.json()
    return isinstance(payload, dict) and payload.get("active") is True


def end_idp_session(settings: Settings, *, refresh_token: str) -> None:
    """End the SSO session server-to-server so the IDP cannot silently re-authenticate."""
    try:
        oidc = fetch_oidc_config(settings)
        if not oidc.end_session_endpoint:
            log.warning("End-session endpoint missing from discovery; SSO session left alive")
            return
        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                oidc.end_session_endpoint,
                data={"refresh_token": refresh_token},
                headers=_basic_auth_headers(settings),
            )
    except httpx.HTTPError:
        log.warning("Could not reach the identity provider to end the session", exc_info=True)
        return
    if response.status_code not in (200, 204):
        log.warning("Failed to end identity provider session: %s", response.text)


def fetch_user_info(settings: Settings, *, access_token: str) -> UserInfo:
    try:
        oidc = fetch_oidc_config(settings)
        with httpx.Client(timeout=10.0) as client:
            response = client.get(
                oidc.userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        log.warning("Userinfo request failed: %s", exc)
        raise TokenExchangeError("Userinfo request failed") from exc
    sub = payload.get("sub")
    email = payload.get("email")
    if not sub or not email:
        raise TokenExchangeError("Userinfo response missing sub or email", retryable=False)
    given_name = payload.get("given_name")
    family_name = payload.get("family_name")
    return UserInfo(
        sub=str(sub),
        email=str(email).lower(),
        first_name=str(given_name) if given_name else None,
        last_name=str(family_name) if family_name else None,
        email_verified=payload.get("email_verified") is True,
    )
