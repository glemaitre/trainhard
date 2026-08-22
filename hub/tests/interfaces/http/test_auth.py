from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def test_register_and_login(client: TestClient) -> None:
    email = f"login-{uuid.uuid4().hex[:8]}@example.com"
    password = "password12"
    created = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "role": "athlete"},
    )
    assert created.status_code == 200
    token = created.json()["access_token"]
    me = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == email

    login = client.post(
        "/api/auth/token",
        data={"username": email, "password": password},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_register_duplicate_email(client: TestClient) -> None:
    body = {
        "email": f"dup-{uuid.uuid4().hex[:8]}@example.com",
        "password": "password12",
        "role": "athlete",
    }
    assert client.post("/api/auth/register", json=body).status_code == 200
    again = client.post("/api/auth/register", json=body)
    assert again.status_code == 400
