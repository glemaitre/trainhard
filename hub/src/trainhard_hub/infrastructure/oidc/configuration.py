"""OIDC discovery and JWKS cache (sync)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx
from pydantic import BaseModel

from trainhard_hub.common.config import Settings

log = logging.getLogger(__name__)


class OIDCConfig(BaseModel):
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    userinfo_endpoint: str
    jwks_uri: str
    introspection_endpoint: str | None = None
    revocation_endpoint: str | None = None
    end_session_endpoint: str | None = None
    scopes_supported: list[str] = []
    id_token_signing_alg_values_supported: list[str] = ["RS256"]


@dataclass
class _Cache:
    config: OIDCConfig | None = None


_cache = _Cache()


def _rewrite(url: str, public: str, internal: str) -> str:
    public = public.rstrip("/")
    internal = internal.rstrip("/")
    if url.startswith(public):
        return internal + url[len(public) :]
    return url


def fetch_oidc_config(settings: Settings | None = None, *, clear_cache: bool = False) -> OIDCConfig:
    settings = settings or Settings.load()
    if not clear_cache and _cache.config is not None:
        return _cache.config
    discovery_base = settings.idp_internal_base_url
    url = f"{discovery_base}/.well-known/openid-configuration"
    with httpx.Client(timeout=10.0) as client:
        response = client.get(url)
        response.raise_for_status()
        cfg = OIDCConfig.model_validate_json(response.text)
    public = settings.idp.base_url
    internal = settings.idp_internal_base_url
    cfg.token_endpoint = _rewrite(cfg.token_endpoint, public, internal)
    cfg.jwks_uri = _rewrite(cfg.jwks_uri, public, internal)
    cfg.userinfo_endpoint = _rewrite(cfg.userinfo_endpoint, public, internal)
    if cfg.introspection_endpoint:
        cfg.introspection_endpoint = _rewrite(cfg.introspection_endpoint, public, internal)
    if cfg.revocation_endpoint:
        cfg.revocation_endpoint = _rewrite(cfg.revocation_endpoint, public, internal)
    if cfg.end_session_endpoint:
        cfg.end_session_endpoint = _rewrite(cfg.end_session_endpoint, public, internal)
    _cache.config = cfg
    log.info("OIDC configuration fetched from %s", url)
    return cfg


def clear_oidc_cache() -> None:
    _cache.config = None
