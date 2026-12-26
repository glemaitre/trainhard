"""API key create / list / revoke."""

from __future__ import annotations

import base64
import hashlib
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.domain.exceptions import NotFoundError
from trainhard_hub.infrastructure.database.models import User, UserApiKey


def hash_api_key_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def generate_api_key(user_id: uuid.UUID) -> tuple[str, str]:
    secret = base64.b64encode(secrets.token_bytes(64)).decode("utf-8")
    hashed = hash_api_key_secret(secret)
    encoded_user_id = base64.b64encode(str(user_id).encode()).decode()
    return f"{encoded_user_id}:{secret}", hashed


def create_api_key(
    session: Session,
    user: User,
    *,
    name: str | None = None,
    expires_at: datetime | None = None,
) -> tuple[UserApiKey, str]:
    if expires_at is not None:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            raise ValueError("expires_at must be in the future")
    cleartext, hashed = generate_api_key(user.id)
    row = UserApiKey(user_id=user.id, name=name, key_hash=hashed, expires_at=expires_at)
    session.add(row)
    session.flush()
    return row, cleartext


def list_api_keys(session: Session, user_id: uuid.UUID) -> list[UserApiKey]:
    return list(
        session.scalars(
            select(UserApiKey)
            .where(UserApiKey.user_id == user_id, UserApiKey.revoked_at.is_(None))
            .order_by(UserApiKey.created_at.desc())
        ).all()
    )


def revoke_api_key(session: Session, user_id: uuid.UUID, key_id: int) -> None:
    row = session.get(UserApiKey, key_id)
    if row is None or row.user_id != user_id or row.revoked_at is not None:
        raise NotFoundError("API key not found")
    row.revoked_at = datetime.now(UTC)
