from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from trainhard_hub.common.config import IdentityProviderConfiguration, Settings
from trainhard_hub.infrastructure.oidc import configuration

_PUBLIC = "http://localhost:9090/realms/trainhard"
_INTERNAL = "http://keycloak:8080/realms/trainhard"
_DISCOVERY = {
    "issuer": _PUBLIC,
    "authorization_endpoint": f"{_PUBLIC}/protocol/openid-connect/auth",
    "token_endpoint": f"{_PUBLIC}/protocol/openid-connect/token",
    "userinfo_endpoint": f"{_PUBLIC}/protocol/openid-connect/userinfo",
    "jwks_uri": f"{_PUBLIC}/protocol/openid-connect/certs",
    "introspection_endpoint": f"{_PUBLIC}/protocol/openid-connect/token/introspect",
    "revocation_endpoint": f"{_PUBLIC}/protocol/openid-connect/revoke",
    "end_session_endpoint": f"{_PUBLIC}/protocol/openid-connect/logout",
}


class _DiscoveryResponse:
    text = json.dumps(_DISCOVERY)

    def raise_for_status(self) -> None:
        return None


@pytest.fixture(autouse=True)
def _clear_discovery_cache() -> Iterator[None]:
    configuration.clear_oidc_cache()
    yield
    configuration.clear_oidc_cache()


def test_discovery_rewrites_backchannel_urls_to_the_internal_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []

    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def get(self, url: str) -> _DiscoveryResponse:
            seen.append(url)
            return _DiscoveryResponse()

    monkeypatch.setattr(configuration.httpx, "Client", lambda **_: _Client())
    settings = Settings(
        idp=IdentityProviderConfiguration(base_url=_PUBLIC, internal_base_url=_INTERNAL)
    )
    config = configuration.fetch_oidc_config(settings, clear_cache=True)

    assert seen == [f"{_INTERNAL}/.well-known/openid-configuration"]
    assert config.issuer == _PUBLIC
    assert config.authorization_endpoint == f"{_PUBLIC}/protocol/openid-connect/auth"
    assert config.token_endpoint == f"{_INTERNAL}/protocol/openid-connect/token"
    assert config.jwks_uri == f"{_INTERNAL}/protocol/openid-connect/certs"
    assert config.userinfo_endpoint == f"{_INTERNAL}/protocol/openid-connect/userinfo"
    assert config.introspection_endpoint == (
        f"{_INTERNAL}/protocol/openid-connect/token/introspect"
    )
    assert config.revocation_endpoint == f"{_INTERNAL}/protocol/openid-connect/revoke"
    assert config.end_session_endpoint == f"{_INTERNAL}/protocol/openid-connect/logout"
