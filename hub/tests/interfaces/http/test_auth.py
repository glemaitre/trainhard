from __future__ import annotations

import base64
import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _s256_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def test_login_redirects_to_idp(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        auth_routes,
        "get_authorization_url",
        lambda settings, *, redirect_uri, display_registration=False: (
            "http://localhost:4444/oauth2/auth?state=abc",
            "abc",
            "verifier-abc",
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
            "verifier-1",
        ),
    )
    resp = client.get("/api/auth/login", headers={"Accept": "application/json"})
    assert resp.status_code == 200
    assert resp.json()["authorization_url"] == "http://idp.example/auth"


def test_login_and_callback_round_trip_the_pkce_verifier(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The challenge sent to the IDP is the S256 of the verifier the callback replays."""
    from trainhard_hub.infrastructure.oidc import idp_service
    from trainhard_hub.infrastructure.oidc.idp_service import OAuthToken, UserInfo
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    discovery = type("OIDC", (), {"authorization_endpoint": "http://idp.example/auth"})()
    monkeypatch.setattr(idp_service, "fetch_oidc_config", lambda settings: discovery)

    captured: dict[str, str] = {}

    def fake_exchange(
        settings: object, *, code: str, redirect_uri: str, code_verifier: str
    ) -> OAuthToken:
        captured["code"] = code
        captured["code_verifier"] = code_verifier
        return OAuthToken(access_token="access-1", refresh_token="refresh-1")

    monkeypatch.setattr(auth_routes, "exchange_code_for_token", fake_exchange)
    monkeypatch.setattr(
        auth_routes,
        "fetch_user_info",
        lambda settings, *, access_token: UserInfo(
            sub=str(uuid.uuid4()), email=f"pkce-{uuid.uuid4().hex[:8]}@example.com"
        ),
    )

    login = client.get("/api/auth/login", follow_redirects=False)
    assert login.status_code == 302
    query = parse_qs(urlparse(login.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"]

    callback = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": query["state"][0]},
        follow_redirects=False,
    )

    assert callback.status_code == 302
    assert captured["code"] == "the-code"
    assert _s256_challenge(captured["code_verifier"]) == query["code_challenge"][0]
    assert callback.cookies.get("access_token") == "access-1"


def test_callback_rejects_a_state_without_a_verifier(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.infrastructure.database.models import AuthOauthState
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        auth_routes,
        "exchange_code_for_token",
        lambda *args, **kwargs: pytest.fail("must not exchange a code without a verifier"),
    )
    state = f"state-without-verifier-{uuid.uuid4().hex[:8]}"
    session.add(
        AuthOauthState(
            state=state,
            success_uri=None,
            invitation_token_hash=None,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
    )
    session.commit()

    resp = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Missing PKCE verifier"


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
