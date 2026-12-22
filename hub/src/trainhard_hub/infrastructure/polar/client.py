"""Async HTTP client for Polar AccessLink v3."""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlencode

import httpx

log = logging.getLogger(__name__)

AUTHORIZE_URL = "https://flow.polar.com/oauth2/authorization"
TOKEN_URL = "https://polarremote.com/v2/oauth2/token"
API_BASE = "https://www.polaraccesslink.com"
DEFAULT_TIMEOUT = 30.0
MIN_REQUEST_INTERVAL = 0.1


class PolarAuthError(RuntimeError):
    """OAuth or token failure."""


class PolarAPIError(RuntimeError):
    """Non-auth AccessLink failure."""


def _decode_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        log.debug("HTTP %s response was not JSON: %s", response.status_code, response.text[:200])
        raise PolarAPIError(f"HTTP {response.status_code} response was not JSON") from exc


@dataclass(frozen=True)
class PolarToken:
    access_token: str
    expires_in: int
    polar_user_id: int


def authorization_url(*, client_id: str, redirect_uri: str, state: str) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "accesslink.read_all",
            "state": state,
        }
    )
    return f"{AUTHORIZE_URL}?{query}"


def _basic_auth(client_id: str, client_secret: str) -> str:
    raw = f"{client_id}:{client_secret}".encode()
    return "Basic " + base64.b64encode(raw).decode()


class PolarClient:
    """AccessLink client. Use as an async context manager."""

    def __init__(
        self,
        access_token: str | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self._access_token = access_token
        self._timeout = timeout
        self._http: httpx.AsyncClient | None = None
        self._last_request = 0.0

    async def __aenter__(self) -> PolarClient:
        self._http = httpx.AsyncClient(timeout=self._timeout)
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            raise RuntimeError("PolarClient must be used as an async context manager")
        return self._http

    async def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < MIN_REQUEST_INTERVAL:
            await asyncio.sleep(MIN_REQUEST_INTERVAL - elapsed)
        self._last_request = time.monotonic()

    async def exchange_authorization_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        code: str,
        redirect_uri: str,
    ) -> PolarToken:
        await self._throttle()
        response = await self._client().post(
            TOKEN_URL,
            headers={
                "Authorization": _basic_auth(client_id, client_secret),
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
        )
        if response.status_code >= 400:
            log.debug(
                "Polar token exchange -> HTTP %s: %s",
                response.status_code,
                response.text[:200],
            )
            raise PolarAuthError(f"Polar token exchange failed: {response.status_code}")
        payload = _decode_json(response)
        user_id = payload.get("x_user_id")
        token = payload.get("access_token")
        if not token or user_id is None:
            raise PolarAuthError("Polar token response missing access_token or x_user_id")
        return PolarToken(
            access_token=str(token),
            expires_in=int(payload.get("expires_in") or 0),
            polar_user_id=int(user_id),
        )

    async def register_user(self, member_id: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if member_id:
            body["member-id"] = member_id
        try:
            return await self._request_json("POST", "/v3/users", json=body)
        except PolarAPIError as exc:
            if "409" in str(exc):
                return {}
            raise

    async def deregister_user(self, polar_user_id: int) -> None:
        await self._request("DELETE", f"/v3/users/{polar_user_id}", json_body=False)

    async def list_sleep(self) -> list[dict[str, Any]]:
        payload = await self._request_json("GET", "/v3/users/sleep")
        nights = payload.get("nights") if isinstance(payload, dict) else payload
        return list(nights or [])

    async def list_nightly_recharge(self) -> list[dict[str, Any]]:
        payload = await self._request_json("GET", "/v3/users/nightly-recharge")
        recharges = payload.get("recharges") if isinstance(payload, dict) else payload
        return list(recharges or [])

    async def list_activities(self, start: date, end: date) -> list[dict[str, Any]]:
        payload = await self._request_json(
            "GET",
            "/v3/users/activities",
            params={"from": start.isoformat(), "to": end.isoformat()},
        )
        if isinstance(payload, list):
            return payload
        for key in ("activities", "activity-log"):
            items = payload.get(key) if isinstance(payload, dict) else None
            if items is not None:
                return list(items)
        return []

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> Any:
        response = await self._request(method, path, json_body=True, json=json, params=params)
        if response.status_code == 204 or not response.content:
            return {}
        return _decode_json(response)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: bool,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        if not self._access_token:
            raise PolarAuthError("Polar access token is missing")
        await self._throttle()
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Accept": "application/json",
        }
        url = path if path.startswith("http") else f"{API_BASE}{path}"
        response = await self._client().request(
            method, url, headers=headers, json=json, params=params
        )
        if response.status_code >= 400:
            log.debug("Polar request -> HTTP %s: %s", response.status_code, response.text[:200])
        if response.status_code in {401, 403}:
            raise PolarAuthError(f"Polar request unauthorized: {response.status_code}")
        if response.status_code == 409:
            raise PolarAPIError("Polar request conflict: 409")
        if response.status_code >= 400:
            raise PolarAPIError(f"Polar request failed: {response.status_code}")
        _ = json_body
        return response
