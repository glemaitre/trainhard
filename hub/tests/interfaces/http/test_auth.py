from __future__ import annotations

import base64
import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _s256_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _raise(exc: Exception) -> Callable[..., object]:
    def _raiser(*args: object, **kwargs: object) -> object:
        raise exc

    return _raiser


def _assert_auth_cookies_cleared(resp: httpx.Response) -> None:
    cookies = SimpleCookie()
    for header in resp.headers.get_list("set-cookie"):
        cookies.load(header)
    for name in ("access_token", "refresh_token"):
        assert cookies[name]["max-age"] == "0"
        assert cookies[name]["path"] == "/"


def test_login_redirects_to_idp(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        auth_routes,
        "get_authorization_url",
        lambda settings, *, redirect_uri, display_registration=False: (
            "http://idp.example/oauth2/auth?state=abc",
            "abc",
            "verifier-abc",
        ),
    )
    resp = client.get("/api/auth/login", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["location"].startswith("http://idp.example/")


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

    # The failed callback consumed the state for good: the rollback that follows the
    # 400 must not resurrect the row for a replay.
    replay = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )
    assert replay.status_code == 400
    assert replay.json()["detail"] == "Invalid or expired OAuth state"


def test_callback_rejects_an_expired_state(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.infrastructure.database.models import AuthOauthState
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        auth_routes,
        "exchange_code_for_token",
        lambda *args, **kwargs: pytest.fail("must not exchange an expired state"),
    )
    state = f"expired-state-{uuid.uuid4().hex[:8]}"
    session.add(
        AuthOauthState(
            state=state,
            code_verifier="verifier-1",
            success_uri=None,
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    session.commit()

    resp = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Invalid or expired OAuth state"


def test_a_failed_token_exchange_still_burns_the_state(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.infrastructure.oidc import idp_service
    from trainhard_hub.infrastructure.oidc.idp_service import TokenExchangeError
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    discovery = type("OIDC", (), {"authorization_endpoint": "http://idp.example/auth"})()
    monkeypatch.setattr(idp_service, "fetch_oidc_config", lambda settings: discovery)

    exchanged: list[str] = []

    def failing_exchange(
        settings: object, *, code: str, redirect_uri: str, code_verifier: str
    ) -> object:
        exchanged.append(code_verifier)
        raise TokenExchangeError("Token exchange failed")

    monkeypatch.setattr(auth_routes, "exchange_code_for_token", failing_exchange)

    login = client.get("/api/auth/login", follow_redirects=False)
    assert login.status_code == 302
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]

    first = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )
    assert first.status_code == 503

    replay = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )
    assert replay.status_code == 400
    assert replay.json()["detail"] == "Invalid or expired OAuth state"
    assert len(exchanged) == 1


def test_login_purges_expired_states(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy import select
    from trainhard_hub.infrastructure.database.models import AuthOauthState
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        auth_routes,
        "get_authorization_url",
        lambda settings, *, redirect_uri, display_registration=False: (
            "http://idp.example/auth",
            f"state-{uuid.uuid4().hex[:8]}",
            "verifier-1",
        ),
    )
    expired = f"expired-{uuid.uuid4().hex[:8]}"
    session.add(
        AuthOauthState(
            state=expired,
            success_uri=None,
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    session.commit()

    assert client.get("/api/auth/login", follow_redirects=False).status_code == 302

    assert session.scalar(select(AuthOauthState).where(AuthOauthState.state == expired)) is None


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
    _assert_auth_cookies_cleared(resp)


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


def _stub_idp(
    monkeypatch: pytest.MonkeyPatch,
    *,
    token_status: int = 200,
    token_payload: dict[str, object] | None = None,
    token_content: bytes | None = None,
    token_error: Exception | None = None,
    userinfo_status: int = 200,
    userinfo_payload: dict[str, object] | None = None,
    userinfo_error: Exception | None = None,
    discovery_error: Exception | None = None,
    end_session_error: Exception | None = None,
) -> list[httpx.Request]:
    """Route the real ``idp_service`` calls through an HTTP transport stub."""
    from trainhard_hub.infrastructure.oidc import idp_service

    config = SimpleNamespace(
        authorization_endpoint="http://idp.example/auth",
        token_endpoint="http://idp.example/token",
        userinfo_endpoint="http://idp.example/userinfo",
        end_session_endpoint="http://idp.example/logout",
    )
    monkeypatch.setattr(
        idp_service,
        "fetch_oidc_config",
        _raise(discovery_error) if discovery_error else lambda settings: config,
    )
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/token":
            if token_error is not None:
                raise token_error
            if token_content is not None:
                return httpx.Response(token_status, content=token_content)
            payload = {"access_token": "access-1"} if token_payload is None else token_payload
            return httpx.Response(token_status, json=payload)
        if request.url.path == "/userinfo":
            if userinfo_error is not None:
                raise userinfo_error
            return httpx.Response(userinfo_status, json=userinfo_payload)
        if request.url.path == "/logout":
            if end_session_error is not None:
                raise end_session_error
            return httpx.Response(204)
        raise AssertionError(f"Unexpected IDP request: {request.url}")

    transport = httpx.MockTransport(handle)
    client_class = httpx.Client
    monkeypatch.setattr(
        idp_service.httpx,
        "Client",
        lambda **kwargs: client_class(transport=transport, **kwargs),
    )
    return requests


def _http_status_error() -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "http://idp.example/discovery")
    return httpx.HTTPStatusError(
        "discovery unavailable",
        request=request,
        response=httpx.Response(503, request=request),
    )


def _refresh_cookies(client: TestClient) -> None:
    client.cookies.set("access_token", "access-1")
    client.cookies.set("refresh_token", "refresh-1")


def _callback_with_state(client: TestClient, session: Session) -> httpx.Response:
    from trainhard_hub.infrastructure.database.models import AuthOauthState

    state = f"state-{uuid.uuid4().hex[:8]}"
    session.add(
        AuthOauthState(
            state=state,
            code_verifier="verifier-1",
            success_uri=None,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
    )
    session.commit()
    return client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )


def test_an_invalid_grant_on_refresh_attempts_sso_logout_and_clears_both_cookies(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests = _stub_idp(
        monkeypatch,
        token_status=400,
        token_payload={"error": "invalid_grant"},
        end_session_error=httpx.ConnectError("end-session unavailable"),
    )
    _refresh_cookies(client)

    resp = client.post("/api/auth/token/refresh")

    assert resp.status_code == 401
    assert resp.json() == {"detail": "Session expired or authorization invalid"}
    logout_requests = [request for request in requests if request.url.path == "/logout"]
    assert len(logout_requests) == 1
    assert parse_qs(logout_requests[0].content.decode()) == {"refresh_token": ["refresh-1"]}
    _assert_auth_cookies_cleared(resp)


@pytest.mark.parametrize(
    ("status_code", "payload"),
    [(400, {"error": "unauthorized_client"}), (500, {"error": "server_error"})],
)
def test_any_other_provider_failure_on_refresh_is_retryable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, status_code: int, payload: dict[str, str]
) -> None:
    _stub_idp(monkeypatch, token_status=status_code, token_payload=payload)
    _refresh_cookies(client)

    resp = client.post("/api/auth/token/refresh")

    assert resp.status_code == 503
    assert resp.json() == {"detail": "Token refresh failed"}
    assert resp.headers.get_list("set-cookie") == []


def test_an_unreachable_idp_on_refresh_is_retryable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_idp(monkeypatch, token_error=httpx.ConnectError("connection refused"))
    _refresh_cookies(client)

    resp = client.post("/api/auth/token/refresh")

    assert resp.status_code == 503
    assert resp.headers.get_list("set-cookie") == []


def test_a_discovery_outage_on_refresh_is_retryable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_idp(monkeypatch, discovery_error=_http_status_error())
    _refresh_cookies(client)

    resp = client.post("/api/auth/token/refresh")

    assert resp.status_code == 503
    assert resp.json() == {"detail": "Token refresh failed"}
    assert resp.headers.get_list("set-cookie") == []


def test_a_non_json_token_response_on_refresh_is_retryable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_idp(monkeypatch, token_content=b"<html>temporarily unavailable</html>")
    _refresh_cookies(client)

    resp = client.post("/api/auth/token/refresh")

    assert resp.status_code == 503
    assert resp.json() == {"detail": "Token refresh failed"}
    assert resp.headers.get_list("set-cookie") == []


def test_a_discovery_outage_on_callback_is_retryable(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_idp(monkeypatch, discovery_error=_http_status_error())

    resp = _callback_with_state(client, session)

    assert resp.status_code == 503
    assert resp.json() == {"detail": "Token exchange failed"}


def test_an_unreachable_idp_during_code_exchange_is_retryable(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_idp(monkeypatch, token_error=httpx.ConnectError("connection refused"))

    resp = _callback_with_state(client, session)

    assert resp.status_code == 503
    assert resp.json() == {"detail": "Token exchange failed"}


@pytest.mark.parametrize(
    ("userinfo_status", "userinfo_error"),
    [(200, httpx.ConnectError("connection refused")), (503, None)],
)
def test_a_userinfo_outage_on_callback_is_retryable(
    client: TestClient,
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    userinfo_status: int,
    userinfo_error: Exception | None,
) -> None:
    _stub_idp(
        monkeypatch,
        userinfo_status=userinfo_status,
        userinfo_payload={"error": "server_error"},
        userinfo_error=userinfo_error,
    )

    resp = _callback_with_state(client, session)

    assert resp.status_code == 503
    assert resp.json() == {"detail": "Userinfo request failed"}


def test_a_userinfo_response_without_required_claims_is_a_bad_gateway(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_idp(monkeypatch, userinfo_payload={"sub": str(uuid.uuid4())})

    resp = _callback_with_state(client, session)

    assert resp.status_code == 502
    assert resp.json() == {"detail": "Userinfo response missing sub or email"}


def test_callback_treats_a_rejected_code_as_a_dead_session(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.infrastructure.oidc import idp_service
    from trainhard_hub.infrastructure.oidc.idp_service import TokenExchangeError
    from trainhard_hub.interfaces.http.routers import auth as auth_routes

    monkeypatch.setattr(
        idp_service,
        "fetch_oidc_config",
        lambda settings: SimpleNamespace(authorization_endpoint="http://idp.example/auth"),
    )
    monkeypatch.setattr(
        auth_routes,
        "exchange_code_for_token",
        _raise(TokenExchangeError("Session expired or authorization invalid", invalid_grant=True)),
    )

    login = client.get("/api/auth/login", follow_redirects=False)
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]

    resp = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )

    assert resp.status_code == 401
    assert resp.json() == {"detail": "Session expired or authorization invalid"}


def test_callback_stores_sign_up_names_and_verified_email(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.domain.identity.api_keys import create_api_key
    from trainhard_hub.infrastructure.database.models import User

    user_id = uuid.uuid4()
    email = f"names-{uuid.uuid4().hex[:8]}@example.com"
    _stub_idp(
        monkeypatch,
        userinfo_payload={
            "sub": str(user_id),
            "email": email,
            "given_name": "Ada",
            "family_name": "Lovelace",
            "email_verified": True,
        },
    )

    resp = _callback_with_state(client, session)

    assert resp.status_code == 302
    session.expire_all()
    user = session.get(User, user_id)
    assert user is not None
    assert (user.first_name, user.last_name, user.email_verified) == ("Ada", "Lovelace", True)
    _row, cleartext = create_api_key(session, user, name="test")
    session.commit()
    me = client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {cleartext}"},
    )
    assert me.status_code == 200
    body = me.json()
    assert body["first_name"] == "Ada"
    assert body["last_name"] == "Lovelace"
    assert body["email_verified"] is True


def test_a_later_login_refreshes_stored_profile_claims(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.infrastructure.database.models import User

    user_id = uuid.uuid4()
    email = f"refresh-{uuid.uuid4().hex[:8]}@example.com"
    payload: dict[str, object] = {
        "sub": str(user_id),
        "email": email,
        "given_name": "Ada",
        "family_name": "Byron",
        "email_verified": False,
    }
    _stub_idp(monkeypatch, userinfo_payload=payload)
    assert _callback_with_state(client, session).status_code == 302
    session.expire_all()
    user = session.get(User, user_id)
    assert user is not None
    assert (user.first_name, user.last_name, user.email_verified) == ("Ada", "Byron", False)

    payload["family_name"] = "Lovelace"
    payload["email_verified"] = True
    assert _callback_with_state(client, session).status_code == 302

    session.expire_all()
    user = session.get(User, user_id)
    assert user is not None
    assert (user.first_name, user.last_name, user.email_verified) == ("Ada", "Lovelace", True)


def test_callback_without_profile_claims_still_logs_in(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.infrastructure.database.models import User

    user_id = uuid.uuid4()
    email = f"missing-claims-{uuid.uuid4().hex[:8]}@example.com"
    _stub_idp(monkeypatch, userinfo_payload={"sub": str(user_id), "email": email})

    resp = _callback_with_state(client, session)

    assert resp.status_code == 302
    assert resp.cookies.get("access_token") == "access-1"
    session.expire_all()
    user = session.get(User, user_id)
    assert user is not None
    assert (user.first_name, user.last_name, user.email_verified) == (None, None, False)


def test_callback_accepts_keycloak_maximum_length_names(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trainhard_hub.infrastructure.database.models import User

    user_id = uuid.uuid4()
    email = f"long-names-{uuid.uuid4().hex[:8]}@example.com"
    first_name = "A" * 255
    last_name = "B" * 255
    _stub_idp(
        monkeypatch,
        userinfo_payload={
            "sub": str(user_id),
            "email": email,
            "given_name": first_name,
            "family_name": last_name,
            "email_verified": True,
        },
    )

    resp = _callback_with_state(client, session)

    assert resp.status_code == 302
    session.expire_all()
    user = session.get(User, user_id)
    assert user is not None
    assert (user.first_name, user.last_name) == (first_name, last_name)


def test_callback_no_longer_accepts_an_invitation(
    client: TestClient,
    session: Session,
    make_user: Callable[..., dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy import func, select
    from trainhard_hub.infrastructure.database.models import CoachAthlete, Invitation, User

    coach = make_user(role="coach")
    invitee_email = f"invitee-{uuid.uuid4().hex[:8]}@example.com"
    created = client.post(
        "/api/invitations",
        headers={"Authorization": f"Bearer {coach['token']}"},
        json={
            "kind": "coach_invites_athlete",
            "invitee_email": invitee_email,
            "expires_in_days": 7,
        },
    )
    assert created.status_code == 200, created.text
    invitation_id = uuid.UUID(created.json()["invitation_id"])
    raw = created.json()["raw_token"]

    user_id = uuid.uuid4()
    _stub_idp(
        monkeypatch,
        userinfo_payload={
            "sub": str(user_id),
            "email": invitee_email,
            "email_verified": True,
        },
    )
    login = client.get(
        "/api/auth/login",
        params={"success_uri": f"http://localhost:5173/invite/{raw}", "invitation": raw},
        follow_redirects=False,
    )
    assert login.status_code == 302
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]

    callback = client.get(
        "/api/auth/callback",
        params={"code": "the-code", "state": state},
        follow_redirects=False,
    )

    assert callback.status_code == 302
    assert callback.headers["location"] == f"http://localhost:5173/invite/{raw}"
    session.expire_all()
    invitation = session.get(Invitation, invitation_id)
    assert invitation is not None
    assert invitation.accepted_at is None
    assert invitation.declined_at is None
    user = session.get(User, user_id)
    assert user is not None
    assert user.is_athlete is False
    links = session.scalar(
        select(func.count())
        .select_from(CoachAthlete)
        .where(CoachAthlete.coach_user_id == uuid.UUID(coach["id"]))
    )
    assert links == 0
