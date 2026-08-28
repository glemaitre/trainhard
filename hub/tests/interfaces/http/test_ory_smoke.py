from __future__ import annotations

import httpx
import pytest


@pytest.mark.ory
def test_hydra_oidc_discovery_is_reachable() -> None:
    try:
        resp = httpx.get("http://localhost:4444/.well-known/openid-configuration", timeout=2.0)
    except httpx.HTTPError:
        pytest.skip("Ory Hydra is not running")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["issuer"] == "http://localhost:4444"
