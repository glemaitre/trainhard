from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard_hub.infrastructure.auth import token_handlers
from trainhard_hub.infrastructure.auth.token_handlers import looks_like_api_key, verify_api_key
from trainhard_hub.infrastructure.database.models import UserApiKey


def test_looks_like_api_key_rejects_jwt() -> None:
    assert looks_like_api_key("aaa.bbb.ccc") is False


def test_looks_like_api_key_accepts_b64_user_secret() -> None:
    assert looks_like_api_key("dXNlcg==:secretvalue") is True


def test_sha256_api_key_authenticates_without_argon2(
    client: TestClient,
    session: Session,
    registered_user: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = registered_user["token"].split(":", 1)[1]
    row = session.scalar(
        select(UserApiKey).where(UserApiKey.user_id == uuid.UUID(registered_user["id"]))
    )
    assert row is not None
    row.key_hash = hashlib.sha256(secret.encode()).hexdigest()
    session.commit()
    argon2_verify = Mock(return_value=False)
    monkeypatch.setattr(token_handlers._password_hash, "verify", argon2_verify)

    response = client.get("/api/users/me", headers={"X-API-Key": registered_user["token"]})

    assert response.status_code == 200
    argon2_verify.assert_not_called()


def test_legacy_api_key_is_rehashed_then_authenticates_without_argon2(
    client: TestClient,
    session: Session,
    registered_user: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = registered_user["token"].split(":", 1)[1]
    row = session.scalar(
        select(UserApiKey).where(UserApiKey.user_id == uuid.UUID(registered_user["id"]))
    )
    assert row is not None
    row.key_hash = PasswordHash.recommended().hash(secret)
    session.commit()
    argon2_verify = Mock(wraps=token_handlers._password_hash.verify)
    monkeypatch.setattr(token_handlers._password_hash, "verify", argon2_verify)

    first = client.get("/api/users/me", headers={"X-API-Key": registered_user["token"]})

    assert first.status_code == 200
    assert argon2_verify.call_count == 1
    session.expire_all()
    stored_hash = session.scalar(select(UserApiKey.key_hash).where(UserApiKey.id == row.id))
    assert stored_hash == hashlib.sha256(secret.encode()).hexdigest()

    argon2_verify = Mock(return_value=False)
    monkeypatch.setattr(token_handlers._password_hash, "verify", argon2_verify)
    second = client.get("/api/users/me", headers={"X-API-Key": registered_user["token"]})

    assert second.status_code == 200
    argon2_verify.assert_not_called()


def test_last_used_at_is_written_once_per_minute(
    session: Session,
    make_user: Callable[..., dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = make_user()
    secret = user["token"].split(":", 1)[1]
    row = session.scalar(select(UserApiKey).where(UserApiKey.user_id == uuid.UUID(user["id"])))
    assert row is not None
    row.key_hash = PasswordHash.recommended().hash(secret)
    row.last_used_at = None
    session.commit()
    first_now = datetime(2026, 1, 1, tzinfo=UTC)

    class Clock:
        current = first_now

        @classmethod
        def now(cls, tz: object) -> datetime:
            assert tz is UTC
            return cls.current

    monkeypatch.setattr(token_handlers, "datetime", Clock)

    assert verify_api_key(session, user["token"]) == uuid.UUID(user["id"])
    session.expire_all()
    first_used = session.scalar(select(UserApiKey.last_used_at).where(UserApiKey.id == row.id))
    assert first_used == first_now

    Clock.current = first_now + timedelta(seconds=30)
    assert verify_api_key(session, user["token"]) == uuid.UUID(user["id"])
    session.expire_all()
    last_used = session.scalar(select(UserApiKey.last_used_at).where(UserApiKey.id == row.id))
    assert last_used == first_used

    Clock.current = first_now + timedelta(minutes=2)
    assert verify_api_key(session, user["token"]) == uuid.UUID(user["id"])
    session.expire_all()
    last_used = session.scalar(select(UserApiKey.last_used_at).where(UserApiKey.id == row.id))
    assert last_used == Clock.current
