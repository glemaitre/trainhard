"""Extract and validate API keys, OIDC cookies, and bearer JWTs."""

from __future__ import annotations

import base64
import binascii
import logging
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Request
from jwt import PyJWKClient
from jwt.exceptions import PyJWTError
from pwdlib import PasswordHash
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.exceptions import UnauthorizedError
from trainhard_hub.domain.identity.api_keys import hash_api_key_secret
from trainhard_hub.infrastructure.database.models import UserApiKey
from trainhard_hub.infrastructure.oidc.configuration import fetch_oidc_config
from trainhard_hub.infrastructure.oidc.idp_service import token_is_active

log = logging.getLogger(__name__)
_password_hash = PasswordHash.recommended()
_jwks_clients: dict[str, PyJWKClient] = {}


def looks_like_api_key(token: str) -> bool:
    if not token or "." in token or token.count(":") != 1:
        return False
    user_part, secret = token.split(":", 1)
    if not user_part or not secret:
        return False
    try:
        base64.b64decode(user_part, validate=True)
    except binascii.Error:
        return False
    return True


def bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split("Bearer ", 1)[1].strip()
        return token or None
    return None


def presented_credential(request: Request) -> str:
    return request.headers.get("X-API-Key") or bearer_token(request) or ""


def _jwks_client(jwks_uri: str) -> PyJWKClient:
    client = _jwks_clients.get(jwks_uri)
    if client is None:
        client = PyJWKClient(jwks_uri)
        _jwks_clients[jwks_uri] = client
    return client


def decode_oidc_token(token: str, settings: Settings, *, check_active: bool = True) -> uuid.UUID:
    oidc = fetch_oidc_config(settings)
    try:
        signing_key = _jwks_client(oidc.jwks_uri).get_signing_key_from_jwt(token)
        # Pin RS256 and verify the audience: Keycloak advertises HS256/384/512 too, and
        # an ID token carries the realm issuer with ``aud`` = client id.
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.idp.client_id.get_secret_value(),
            issuer=oidc.issuer,
        )
    # PyJWTError also covers PyJWKClientError: a key id absent from the JWKS (a Keycloak
    # refresh token) and an unreachable JWKS must be the same 401, not a 500.
    except (PyJWTError, ValueError) as exc:
        raise UnauthorizedError("Could not validate credentials") from exc
    # Keycloak sets ``typ`` to ``Bearer`` on access tokens and ``ID``/``Refresh`` on the others.
    if payload.get("typ") != "Bearer":
        raise UnauthorizedError("Could not validate credentials")
    if check_active and not token_is_active(settings, token):
        raise UnauthorizedError("Could not validate credentials")
    sub = payload.get("sub")
    if not sub:
        raise UnauthorizedError("Could not validate credentials")
    try:
        return uuid.UUID(str(sub))
    except ValueError as exc:
        raise UnauthorizedError("Could not validate credentials") from exc


def decode_api_key_user_id(token: str) -> uuid.UUID:
    user_part, _secret = token.split(":", 1)
    try:
        decoded = base64.b64decode(user_part, validate=True).decode("utf-8")
        return uuid.UUID(decoded)
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise UnauthorizedError("Could not validate credentials") from exc


def _stamp_last_used(session: Session, row: UserApiKey, now: datetime) -> None:
    threshold = now - timedelta(minutes=1)
    if row.last_used_at is not None and row.last_used_at >= threshold:
        return
    session.execute(
        update(UserApiKey)
        .where(
            UserApiKey.id == row.id,
            or_(
                UserApiKey.last_used_at.is_(None),
                UserApiKey.last_used_at < threshold,
            ),
        )
        .values(last_used_at=now)
    )


def verify_api_key(session: Session, token: str) -> uuid.UUID:
    user_id = decode_api_key_user_id(token)
    _user_part, secret = token.split(":", 1)
    now = datetime.now(UTC)
    key_hash = hash_api_key_secret(secret)
    row = session.scalar(
        select(UserApiKey).where(
            UserApiKey.user_id == user_id,
            UserApiKey.key_hash == key_hash,
            UserApiKey.revoked_at.is_(None),
            or_(UserApiKey.expires_at.is_(None), UserApiKey.expires_at > now),
        )
    )
    if row is not None:
        _stamp_last_used(session, row, now)
        return user_id

    rows = session.scalars(
        select(UserApiKey).where(
            UserApiKey.user_id == user_id,
            UserApiKey.key_hash.startswith("$argon2"),
            UserApiKey.revoked_at.is_(None),
            or_(UserApiKey.expires_at.is_(None), UserApiKey.expires_at > now),
        )
    ).all()
    for row in rows:
        try:
            verified = _password_hash.verify(secret, row.key_hash)
        except Exception:
            continue
        if verified:
            session.execute(
                update(UserApiKey).where(UserApiKey.id == row.id).values(key_hash=key_hash)
            )
            _stamp_last_used(session, row, now)
            return user_id
    raise UnauthorizedError("Could not validate credentials")


def resolve_request_user_id(request: Request, session: Session, settings: Settings) -> uuid.UUID:
    header_key = request.headers.get("X-API-Key")
    bearer = bearer_token(request)
    cookie = request.cookies.get("access_token")

    if header_key:
        return verify_api_key(session, header_key)
    if bearer and looks_like_api_key(bearer):
        return verify_api_key(session, bearer)
    if bearer:
        return decode_oidc_token(bearer, settings)
    if cookie:
        return decode_oidc_token(cookie, settings)
    raise UnauthorizedError("Could not validate credentials")
