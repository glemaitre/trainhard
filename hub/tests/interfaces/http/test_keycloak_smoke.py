from __future__ import annotations

import httpx
import pytest

_REALM = "http://localhost:9090/realms/trainhard"


@pytest.mark.keycloak
def test_keycloak_oidc_discovery_is_reachable() -> None:
    try:
        resp = httpx.get(f"{_REALM}/.well-known/openid-configuration", timeout=2.0)
    except httpx.HTTPError:
        pytest.skip("Keycloak is not running")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["issuer"] == _REALM
    for endpoint in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        assert payload[endpoint].startswith(_REALM)


@pytest.mark.keycloak
def test_keycloak_jwks_is_reachable() -> None:
    try:
        resp = httpx.get(f"{_REALM}/protocol/openid-connect/certs", timeout=2.0)
    except httpx.HTTPError:
        pytest.skip("Keycloak is not running")
    assert resp.status_code == 200
    assert any(key.get("alg") == "RS256" for key in resp.json()["keys"])
