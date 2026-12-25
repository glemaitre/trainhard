from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session
from trainhard_hub.infrastructure.database.models import UserApiKey


def test_create_list_revoke_api_key(
    client: TestClient, session: Session, registered_user: dict[str, str]
) -> None:
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    created = client.post("/api/users/me/api-keys", headers=headers, json={"name": "sdk"})
    assert created.status_code == 200, created.text
    assert created.json()["api_key"]
    key_id = created.json()["id"]
    secret = created.json()["api_key"]
    stored_hash = session.scalar(select(UserApiKey.key_hash).where(UserApiKey.id == key_id))
    assert stored_hash == hashlib.sha256(secret.split(":", 1)[1].encode()).hexdigest()

    listed = client.get("/api/users/me/api-keys", headers=headers)
    assert listed.status_code == 200
    assert any(row["id"] == key_id for row in listed.json())

    me = client.get("/api/users/me", headers={"X-API-Key": secret})
    assert me.status_code == 200
    assert me.json()["email"] == registered_user["email"]

    deleted = client.delete(f"/api/users/me/api-keys/{key_id}", headers=headers)
    assert deleted.status_code == 204
    blocked = client.get("/api/users/me", headers={"X-API-Key": secret})
    assert blocked.status_code == 401


@pytest.mark.parametrize("hash_kind", ["sha256", "argon2"])
@pytest.mark.parametrize("case", ["revoked", "expired", "wrong", "other_user"])
def test_invalid_api_keys_return_401(
    client: TestClient,
    session: Session,
    make_user: Callable[..., dict[str, str]],
    hash_kind: str,
    case: str,
) -> None:
    user = make_user()
    user_part, secret = user["token"].split(":", 1)
    row = session.scalar(select(UserApiKey).where(UserApiKey.user_id == uuid.UUID(user["id"])))
    assert row is not None
    row.key_hash = (
        hashlib.sha256(secret.encode()).hexdigest()
        if hash_kind == "sha256"
        else PasswordHash.recommended().hash(secret)
    )
    if case == "revoked":
        row.revoked_at = datetime.now(UTC)
    elif case == "expired":
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    session.commit()
    presented = user["token"]
    if case == "wrong":
        presented = f"{user_part}:{secret}wrong"
    elif case == "other_user":
        other_user = make_user()
        other_user_part = other_user["token"].split(":", 1)[0]
        presented = f"{other_user_part}:{secret}"

    response = client.get("/api/users/me", headers={"X-API-Key": presented})

    assert response.status_code == 401
