from __future__ import annotations

import uuid
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient


def test_login_redirects_to_idp(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        auth_routes,
        "get_authorization_url",
        lambda settings, *, redirect_uri, display_registration=False: (
            "http://localhost:4444/oauth2/auth?state=abc",
            "abc",
        ),
    )
    resp = client.get("/api/auth/login", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["location"].startswith("http://localhost:4444/")


def test_login_json_returns_authorization_url(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        auth_routes,
        "get_authorization_url",
        lambda settings, *, redirect_uri, display_registration=False: (
            "http://idp.example/auth",
            "state-1",
        ),
    )
    resp = client.get("/api/auth/login", headers={"Accept": "application/json"})
    assert resp.status_code == 200
    assert resp.json()["authorization_url"] == "http://idp.example/auth"


def test_me_requires_auth(client: TestClient) -> None:
    assert client.get("/api/users/me").status_code == 401


def test_api_key_authenticates(client: TestClient, registered_user: dict[str, str]) -> None:
    me = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {registered_user['token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == registered_user["email"]


def test_logout_ends_idp_session_before_revoking_tokens(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    events: list[tuple[str, str]] = []
    monkeypatch.setattr(
        auth_routes,
        "end_idp_session",
        lambda settings, *, refresh_token: events.append(("end", refresh_token)),
    )
    monkeypatch.setattr(
        auth_routes,
        "revoke_token",
        lambda settings, *, token: events.append(("revoke", token)),
    )

    client.cookies.set("access_token", "access-1")
    client.cookies.set("refresh_token", "refresh-1")
    resp = client.post("/api/auth/logout")

    assert resp.status_code == 204
    assert events == [
        ("end", "refresh-1"),
        ("revoke", "access-1"),
        ("revoke", "refresh-1"),
    ]
    cleared = resp.headers.get_list("set-cookie")
    assert [c for c in cleared if c.startswith("access_token=") and "Max-Age=0" in c]
    assert [c for c in cleared if c.startswith("refresh_token=") and "Max-Age=0" in c]


def test_logout_without_refresh_cookie_does_not_end_session(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    events: list[str] = []
    monkeypatch.setattr(
        auth_routes,
        "end_idp_session",
        lambda settings, *, refresh_token: events.append(refresh_token),
    )
    monkeypatch.setattr(
        auth_routes, "revoke_token", lambda settings, *, token: events.append(token)
    )

    client.cookies.set("access_token", "access-1")
    resp = client.post("/api/auth/logout")

    assert resp.status_code == 204
    assert events == ["access-1"]


def test_me_accepts_reserved_email_domain(
    client: TestClient, make_user: Callable[..., dict[str, str]]
) -> None:
    user = make_user(email=f"dev-{uuid.uuid4().hex[:8]}@trainhard.local")
    me = client.get("/api/users/me", headers={"Authorization": f"Bearer {user['token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == user["email"]
