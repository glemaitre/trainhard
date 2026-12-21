from __future__ import annotations

import httpx
import pytest
from trainhard_hub.common.config import Settings
from trainhard_hub.domain.exceptions import UnauthorizedError
from trainhard_hub.infrastructure.auth import token_handlers
from trainhard_hub.infrastructure.oidc import idp_service


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict[str, object] | None = None) -> None:
        self.status_code = status_code
        self._payload = payload or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "error",
                request=httpx.Request("POST", "http://localhost:4445/admin/oauth2/introspect"),
                response=httpx.Response(self.status_code),
            )

    def json(self) -> dict[str, object]:
        return self._payload


def test_token_is_active_when_hydra_says_so(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str]) -> _FakeResponse:
            assert url.endswith("/admin/oauth2/introspect")
            assert data["token"] == "access-1"
            return _FakeResponse(200, {"active": True})

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    assert idp_service.token_is_active(test_config, "access-1") is True


def test_token_is_inactive_after_revoke(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str]) -> _FakeResponse:
            return _FakeResponse(200, {"active": False})

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    assert idp_service.token_is_active(test_config, "access-1") is False


def test_token_is_inactive_when_introspection_fails(
    test_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, data: dict[str, str]) -> _FakeResponse:
            raise httpx.HTTPError("down")

    monkeypatch.setattr(idp_service.httpx, "Client", lambda **_: _Client())
    assert idp_service.token_is_active(test_config, "access-1") is False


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
                "jwks_uri": "http://localhost:4444/.well-known/jwks.json",
                "id_token_signing_alg_values_supported": ["RS256"],
                "issuer": "http://localhost:4444",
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
        lambda *args, **kwargs: {"sub": "9e57b8e0-8339-4992-a5cb-75c3ca7a201c"},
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
                "jwks_uri": "http://localhost:4444/.well-known/jwks.json",
                "id_token_signing_alg_values_supported": ["RS256"],
                "issuer": "http://localhost:4444",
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
        lambda *args, **kwargs: {"sub": "9e57b8e0-8339-4992-a5cb-75c3ca7a201c"},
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
