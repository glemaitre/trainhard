from __future__ import annotations

import base64
import hashlib
import re
import time
from html import unescape
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse

import httpx
import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientError
from trainhard_hub.common.config import Settings
from trainhard_hub.domain.exceptions import UnauthorizedError
from trainhard_hub.infrastructure.auth import token_handlers
from trainhard_hub.infrastructure.oidc import idp_service
from trainhard_hub.infrastructure.oidc.configuration import clear_oidc_cache

_REALM = "http://localhost:9090/realms/trainhard"
_INTROSPECTION_ENDPOINT = f"{_REALM}/protocol/openid-connect/token/introspect"
_REDIRECT_URI = "http://localhost:8000/api/auth/callback"
_DEV_USER = "dev@trainhard.local"
_DEV_PASSWORD = "dev-password"
_CLIENT_ID = "trainhard-local"
_CLIENT_SECRET = "trainhard-local-secret"


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict[str, object] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "error",
                request=httpx.Request("POST", _INTROSPECTION_ENDPOINT),
                response=httpx.Response(self.status_code),
            )

    def json(self) -> dict[str, object]:
        return self._payload


def _fake_oidc(**overrides: object) -> object:
    fields: dict[str, object] = {
        "issuer": _REALM,
        "authorization_endpoint": f"{_REALM}/protocol/openid-connect/auth",
        "token_endpoint": f"{_REALM}/protocol/openid-connect/token",
        "userinfo_endpoint": f"{_REALM}/protocol/openid-connect/userinfo",
        "jwks_uri": f"{_REALM}/protocol/openid-connect/certs",
        "introspection_endpoint": _INTROSPECTION_ENDPOINT,
        "revocation_endpoint": f"{_REALM}/protocol/openid-connect/revoke",
        "end_session_endpoint": f"{_REALM}/protocol/openid-connect/logout",
    }
    fields.update(overrides)
    return type("OIDC", (), fields)()


@pytest.fixture
def discovered(monkeypatch: pytest.MonkeyPatch):
    def install(**overrides: object) -> object:
        config = _fake_oidc(**overrides)
        monkeypatch.setattr(idp_service, "fetch_oidc_config", lambda settings: config)
        return config

    return install


def test_token_is_active_when_the_idp_says_so(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch, discovered
) -> None:
    discovered()
    seen: dict[str, str] = {}

    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str], headers: dict[str, str]) -> _FakeResponse:
            seen["url"] = url
            seen["auth"] = headers["Authorization"]
            assert data["token"] == "access-1"
            return _FakeResponse(200, {"active": True})

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    assert idp_service.token_is_active(test_config, "access-1") is True
    assert seen["url"] == _INTROSPECTION_ENDPOINT
    assert seen["auth"].startswith("Basic ")


def test_token_is_inactive_after_revoke(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch, discovered
) -> None:
    discovered()

    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str], headers: dict[str, str]) -> _FakeResponse:
            return _FakeResponse(200, {"active": False})

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    assert idp_service.token_is_active(test_config, "access-1") is False


def test_token_is_inactive_when_introspection_fails(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch, discovered
) -> None:
    discovered()

    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str], headers: dict[str, str]) -> _FakeResponse:
            raise httpx.HTTPError("down")

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    assert idp_service.token_is_active(test_config, "access-1") is False


def test_token_is_inactive_when_the_endpoint_is_missing(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch, discovered
) -> None:
    discovered(introspection_endpoint=None)
    monkeypatch.setattr(
        idp_service.httpx, "Client", lambda **_: pytest.fail("must not call the IdP")
    )
    assert idp_service.token_is_active(test_config, "access-1") is False


def test_end_idp_session_posts_the_refresh_token(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch, discovered
) -> None:
    discovered()
    seen: dict[str, str] = {}

    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str], headers: dict[str, str]) -> _FakeResponse:
            seen["url"] = url
            seen["refresh_token"] = data["refresh_token"]
            seen["auth"] = headers["Authorization"]
            return _FakeResponse(204)

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    idp_service.end_idp_session(test_config, refresh_token="refresh-1")
    assert seen["url"] == f"{_REALM}/protocol/openid-connect/logout"
    assert seen["refresh_token"] == "refresh-1"
    credentials = (
        f"{test_config.idp.client_id.get_secret_value()}:"
        f"{test_config.idp.client_secret.get_secret_value()}"
    )
    assert seen["auth"] == f"Basic {base64.b64encode(credentials.encode()).decode()}"


def _s256_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def test_authorization_url_uses_prompt_create(test_config: Settings, discovered) -> None:
    config = discovered()
    url, state, verifier = idp_service.get_authorization_url(
        test_config, redirect_uri=_REDIRECT_URI, display_registration=True
    )
    assert url.startswith(config.authorization_endpoint)
    assert "prompt=create" in url
    assert "prompt=registration" not in url
    assert state

    query = parse_qs(urlparse(url).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"] == [_s256_challenge(verifier)]
    assert 43 <= len(verifier) <= 128


def test_exchange_code_for_token_sends_the_verifier(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch, discovered
) -> None:
    discovered()
    seen: dict[str, str] = {}

    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str], headers: dict[str, str]) -> _FakeResponse:
            seen.update(data)
            return _FakeResponse(200, {"access_token": "access-1", "expires_in": 60})

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    token = idp_service.exchange_code_for_token(
        test_config, code="code-1", redirect_uri=_REDIRECT_URI, code_verifier="verifier-1"
    )
    assert seen["code"] == "code-1"
    assert seen["code_verifier"] == "verifier-1"
    assert token.access_token == "access-1"


@pytest.fixture(scope="module")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def verifiable_tokens(monkeypatch: pytest.MonkeyPatch, signing_key: rsa.RSAPrivateKey) -> None:
    config = _fake_oidc()
    monkeypatch.setattr(token_handlers, "fetch_oidc_config", lambda settings: config)
    monkeypatch.setattr(
        token_handlers,
        "_jwks_client",
        lambda uri: type(
            "C",
            (),
            {
                "get_signing_key_from_jwt": lambda self, t: type(
                    "K", (), {"key": signing_key.public_key()}
                )()
            },
        )(),
    )
    monkeypatch.setattr(token_handlers, "token_is_active", lambda settings, token: True)


def _access_token(signing_key: rsa.RSAPrivateKey, **claims: object) -> str:
    now = int(time.time())
    payload: dict[str, object] = {
        "iss": _REALM,
        "aud": _CLIENT_ID,
        "sub": "9e57b8e0-8339-4992-a5cb-75c3ca7a201c",
        "typ": "Bearer",
        "iat": now,
        "exp": now + 300,
    }
    payload.update(claims)
    return pyjwt.encode(payload, signing_key, algorithm="RS256")


def test_decode_oidc_token_accepts_a_bearer_access_token(
    test_config: Settings, signing_key: rsa.RSAPrivateKey, verifiable_tokens: None
) -> None:
    user_id = token_handlers.decode_oidc_token(_access_token(signing_key), test_config)
    assert str(user_id) == "9e57b8e0-8339-4992-a5cb-75c3ca7a201c"


def test_decode_oidc_token_rejects_an_id_token_as_a_bearer(
    test_config: Settings, signing_key: rsa.RSAPrivateKey, verifiable_tokens: None
) -> None:
    with pytest.raises(UnauthorizedError):
        token_handlers.decode_oidc_token(_access_token(signing_key, typ="ID"), test_config)


def test_decode_oidc_token_rejects_a_refresh_token_as_a_bearer(
    test_config: Settings, signing_key: rsa.RSAPrivateKey, verifiable_tokens: None
) -> None:
    with pytest.raises(UnauthorizedError):
        token_handlers.decode_oidc_token(_access_token(signing_key, typ="Refresh"), test_config)


def test_decode_oidc_token_rejects_a_foreign_audience(
    test_config: Settings, signing_key: rsa.RSAPrivateKey, verifiable_tokens: None
) -> None:
    with pytest.raises(UnauthorizedError):
        token_handlers.decode_oidc_token(
            _access_token(signing_key, aud="other-client"), test_config
        )


def test_decode_oidc_token_rejects_an_hs_signed_token(
    test_config: Settings, verifiable_tokens: None
) -> None:
    # Defence in depth: without the RS256 pin PyJWT would try HMAC with the RSA key
    # and raise an uncaught TypeError. A real Keycloak refresh token is rejected
    # before this by its unknown kid (see the test below).
    now = int(time.time())
    token = pyjwt.encode(
        {
            "iss": _REALM,
            "aud": _CLIENT_ID,
            "sub": "9e57b8e0-8339-4992-a5cb-75c3ca7a201c",
            "typ": "Bearer",
            "iat": now,
            "exp": now + 300,
        },
        "shared-secret" * 8,
        algorithm="HS512",
    )
    with pytest.raises(UnauthorizedError):
        token_handlers.decode_oidc_token(token, test_config)


def test_decode_oidc_token_rejects_a_refresh_token_with_an_unknown_kid(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real Keycloak refresh token is HS512 with a kid absent from the JWKS."""
    monkeypatch.setattr(token_handlers, "fetch_oidc_config", lambda settings: _fake_oidc())

    def _unknown_kid(self: object, token: str) -> object:
        raise PyJWKClientError("Unable to find a signing key that matches")

    monkeypatch.setattr(
        token_handlers,
        "_jwks_client",
        lambda uri: type("C", (), {"get_signing_key_from_jwt": _unknown_kid})(),
    )
    now = int(time.time())
    token = pyjwt.encode(
        {
            "iss": _REALM,
            "aud": _REALM,
            "sub": "9e57b8e0-8339-4992-a5cb-75c3ca7a201c",
            "typ": "Refresh",
            "iat": now,
            "exp": now + 300,
        },
        "shared-secret" * 8,
        algorithm="HS512",
        headers={"kid": "not-in-the-jwks"},
    )
    with pytest.raises(UnauthorizedError):
        token_handlers.decode_oidc_token(token, test_config)


def test_decode_oidc_token_rejects_revoked_jwt(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        token_handlers,
        "fetch_oidc_config",
        lambda settings: type(
            "OIDC",
            (),
            {
                "jwks_uri": "http://localhost:9090/realms/trainhard/protocol/openid-connect/certs",
                "issuer": _REALM,
            },
        )(),
    )
    monkeypatch.setattr(
        token_handlers,
        "_jwks_client",
        lambda uri: type(
            "C", (), {"get_signing_key_from_jwt": lambda self, t: type("K", (), {"key": "k"})()}
        )(),
    )
    monkeypatch.setattr(
        token_handlers.jwt,
        "decode",
        lambda *args, **kwargs: {
            "sub": "9e57b8e0-8339-4992-a5cb-75c3ca7a201c",
            "typ": "Bearer",
        },
    )
    monkeypatch.setattr(token_handlers, "token_is_active", lambda settings, token: False)
    with pytest.raises(UnauthorizedError):
        token_handlers.decode_oidc_token("header.payload.sig", test_config)


def test_decode_oidc_token_can_skip_introspection(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        token_handlers,
        "fetch_oidc_config",
        lambda settings: type(
            "OIDC",
            (),
            {
                "jwks_uri": "http://localhost:9090/realms/trainhard/protocol/openid-connect/certs",
                "issuer": _REALM,
            },
        )(),
    )
    monkeypatch.setattr(
        token_handlers,
        "_jwks_client",
        lambda uri: type(
            "C", (), {"get_signing_key_from_jwt": lambda self, t: type("K", (), {"key": "k"})()}
        )(),
    )
    monkeypatch.setattr(
        token_handlers.jwt,
        "decode",
        lambda *args, **kwargs: {
            "sub": "9e57b8e0-8339-4992-a5cb-75c3ca7a201c",
            "typ": "Bearer",
        },
    )
    called: list[bool] = []
    monkeypatch.setattr(
        token_handlers,
        "token_is_active",
        lambda settings, token: called.append(True) or True,
    )
    user_id = token_handlers.decode_oidc_token(
        "header.payload.sig", test_config, check_active=False
    )
    assert str(user_id) == "9e57b8e0-8339-4992-a5cb-75c3ca7a201c"
    assert called == []


def _keycloak_reachable() -> bool:
    try:
        response = httpx.get(f"{_REALM}/.well-known/openid-configuration", timeout=2.0)
    except httpx.HTTPError:
        return False
    return response.status_code == 200


def _remember_cookies(store: dict[str, str], response: httpx.Response) -> None:
    for header in response.headers.get_list("set-cookie"):
        pair = header.split(";", 1)[0]
        if "=" in pair:
            name, value = pair.split("=", 1)
            store[name.strip()] = value.strip()


def _cookie_header(store: dict[str, str]) -> dict[str, str]:
    return {"Cookie": "; ".join(f"{k}={v}" for k, v in store.items())}


def _form_action(html_body: str) -> str:
    match = re.search(r'action="([^"]+)"', html_body)
    assert match, "no form action in the Keycloak page"
    return unescape(match.group(1))


def _login_code(auth_url: str) -> tuple[str, dict[str, str]]:
    """Drive the Keycloak login form and return the authorization code and SSO cookies."""
    cookies: dict[str, str] = {}
    page = httpx.get(auth_url, follow_redirects=False, timeout=10.0)
    assert page.status_code == 200, page.text[:500]
    _remember_cookies(cookies, page)
    login = httpx.post(
        _form_action(page.text),
        data={"username": _DEV_USER, "password": _DEV_PASSWORD},
        headers=_cookie_header(cookies),
        follow_redirects=False,
        timeout=10.0,
    )
    assert login.status_code == 302, login.text[:500]
    _remember_cookies(cookies, login)
    return parse_qs(urlparse(login.headers["location"]).query)["code"][0], cookies


@pytest.mark.keycloak
def test_logout_post_ends_the_sso_session(test_config: Settings) -> None:
    """Drive a real Keycloak login, then assert the logout POST ends the SSO session.

    The refresh-token logout returns a silent 204 even when it ends nothing, so the
    assertion is a second authorization request: it must stop re-authenticating.
    """
    if not _keycloak_reachable():
        pytest.skip("Keycloak is not running")
    clear_oidc_cache()
    auth_url = f"{_REALM}/protocol/openid-connect/auth"
    # Use the application's own authorization URL, PKCE included, so the realm's
    # client policy is exercised as the app sends it.
    authorization_url, _state, verifier = idp_service.get_authorization_url(
        test_config, redirect_uri=_REDIRECT_URI
    )
    params = dict(parse_qsl(urlparse(authorization_url).query))
    code, cookies = _login_code(f"{auth_url}?{urlencode(params)}")

    token = httpx.post(
        f"{_REALM}/protocol/openid-connect/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": _REDIRECT_URI,
            "code_verifier": verifier,
        },
        auth=(_CLIENT_ID, _CLIENT_SECRET),
        timeout=10.0,
    )
    token.raise_for_status()
    refresh_token = token.json()["refresh_token"]

    # Alive before: the same SSO cookie gets a code without asking for credentials.
    before = httpx.get(
        auth_url,
        params=params,
        headers=_cookie_header(cookies),
        follow_redirects=False,
        timeout=10.0,
    )
    assert before.status_code == 302 and "code=" in before.headers["location"]

    idp_service.end_idp_session(test_config, refresh_token=refresh_token)

    after = httpx.get(
        auth_url,
        params=params,
        headers=_cookie_header(cookies),
        follow_redirects=False,
        timeout=10.0,
    )
    assert after.status_code == 200
    assert "kc-form-login" in after.text


@pytest.mark.keycloak
def test_login_works_end_to_end_through_the_app(client: TestClient, test_config: Settings) -> None:
    """The app's own authorization URL logs in against the real IDP, PKCE included."""
    if not _keycloak_reachable():
        pytest.skip("Keycloak is not running")
    clear_oidc_cache()
    login = client.get("/api/auth/login", follow_redirects=False)
    assert login.status_code == 302
    query = parse_qs(urlparse(login.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"]

    code, _cookies = _login_code(login.headers["location"])
    callback = client.get(
        "/api/auth/callback",
        params={"code": code, "state": query["state"][0]},
        follow_redirects=False,
    )

    assert callback.status_code == 302
    assert callback.cookies.get("access_token")


@pytest.mark.keycloak
def test_pkce_flow_rejects_a_tampered_verifier(test_config: Settings) -> None:
    """The real IDP enforces S256: the matching verifier exchanges, a wrong one does not."""
    if not _keycloak_reachable():
        pytest.skip("Keycloak is not running")
    clear_oidc_cache()
    authorization_url, _state, verifier = idp_service.get_authorization_url(
        test_config, redirect_uri=_REDIRECT_URI
    )
    assert "code_challenge_method=S256" in authorization_url
    code, _cookies = _login_code(authorization_url)

    token = idp_service.exchange_code_for_token(
        test_config, code=code, redirect_uri=_REDIRECT_URI, code_verifier=verifier
    )
    assert token.access_token

    other_url, _other_state, other_verifier = idp_service.get_authorization_url(
        test_config, redirect_uri=_REDIRECT_URI
    )
    assert other_verifier != verifier
    other_code, _other_cookies = _login_code(other_url)
    with pytest.raises(idp_service.TokenExchangeError):
        idp_service.exchange_code_for_token(
            test_config, code=other_code, redirect_uri=_REDIRECT_URI, code_verifier=verifier
        )
