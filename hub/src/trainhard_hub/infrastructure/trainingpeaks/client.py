"""Async HTTP client for the TrainingPeaks private API.

Auth flow mirrors the trainingpeaks-mcp project: the `Production_tpAuth`
browser cookie is exchanged at `/users/v3/token` for a short-lived OAuth
Bearer token, then used for all subsequent requests.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger(__name__)

TP_API_BASE = "https://tpapi.trainingpeaks.com"
TOKEN_ENDPOINT = "/users/v3/token"
USER_ENDPOINT = "/users/v3/user"
DEFAULT_TIMEOUT = 30.0
MIN_REQUEST_INTERVAL = 0.15
TOKEN_REFRESH_BUFFER_S = 60


class TPAuthError(RuntimeError):
    """Authentication failed or cookie expired."""


class TPAPIError(RuntimeError):
    """Non-auth API failure."""


def _decode_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError as exc:
        log.debug("HTTP %s response was not JSON: %s", response.status_code, response.text[:200])
        raise TPAPIError(f"HTTP {response.status_code} response was not JSON") from exc


@dataclass
class _TokenCache:
    access_token: str | None = None
    expires_at: float = 0.0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def is_valid(self) -> bool:
        return bool(self.access_token) and time.time() < (self.expires_at - TOKEN_REFRESH_BUFFER_S)

    def clear(self) -> None:
        self.access_token = None
        self.expires_at = 0.0


class TPClient:
    """Async TrainingPeaks API client. Use as an async context manager."""

    def __init__(self, cookie: str, timeout: float = DEFAULT_TIMEOUT) -> None:
        self._cookie = cookie
        self._timeout = timeout
        self._http: httpx.AsyncClient | None = None
        self._tokens = _TokenCache()
        self._last_request = 0.0

    async def __aenter__(self) -> TPClient:
        self._http = httpx.AsyncClient(timeout=self._timeout)
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < MIN_REQUEST_INTERVAL:
            await asyncio.sleep(MIN_REQUEST_INTERVAL - elapsed)
        self._last_request = time.monotonic()

    async def _ensure_token(self) -> None:
        if self._tokens.is_valid():
            return
        async with self._tokens.lock:
            if self._tokens.is_valid():
                return
            assert self._http is not None
            await self._throttle()
            log.debug(
                "Exchanging Production_tpAuth cookie (%d chars) at %s",
                len(self._cookie),
                TOKEN_ENDPOINT,
            )
            resp = await self._http.get(
                f"{TP_API_BASE}{TOKEN_ENDPOINT}",
                headers={
                    "Cookie": f"Production_tpAuth={self._cookie}",
                    "Accept": "application/json",
                },
            )
            log.debug("Token exchange -> HTTP %s", resp.status_code)
            if resp.status_code != 200:
                log.debug("Token exchange error -> HTTP %s: %s", resp.status_code, resp.text[:200])
            if resp.status_code == 401:
                raise TPAuthError("Cookie rejected. Paste a fresh Production_tpAuth value.")
            if resp.status_code != 200:
                raise TPAPIError(f"Token exchange failed: HTTP {resp.status_code}")
            payload = _decode_json(resp)
            token = payload.get("token") or {}
            access = token.get("access_token")
            if not access:
                raise TPAPIError("Token response missing access_token field.")
            self._tokens.access_token = access
            self._tokens.expires_at = time.time() + int(token.get("expires_in", 3600))
            log.debug("Access token acquired, expires in %ss", token.get("expires_in", 3600))

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._tokens.access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
        _retry: bool = True,
    ) -> httpx.Response:
        await self._ensure_token()
        assert self._http is not None
        await self._throttle()
        resp = await self._http.request(
            method,
            f"{TP_API_BASE}{endpoint}",
            headers=self._auth_headers(),
            params=params,
        )
        log.debug("%s %s params=%s -> HTTP %s", method, endpoint, params, resp.status_code)
        if resp.status_code == 401 and _retry:
            log.debug("Token rejected on %s; refreshing and retrying once", endpoint)
            self._tokens.clear()
            return await self._request(method, endpoint, params=params, _retry=False)
        return resp

    async def get_json(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        resp = await self._request("GET", endpoint, params=params)
        if resp.status_code == 404:
            return None
        if resp.status_code != 200:
            log.debug("GET %s -> HTTP %s: %s", endpoint, resp.status_code, resp.text[:200])
            raise TPAPIError(f"GET {endpoint} -> HTTP {resp.status_code}")
        return _decode_json(resp)

    async def get_bytes(self, endpoint: str) -> tuple[bytes, str | None, str | None]:
        """Return (content, content_type, content_disposition)."""
        await self._ensure_token()
        assert self._http is not None
        await self._throttle()
        headers = {**self._auth_headers(), "Accept": "*/*"}
        resp = await self._http.request("GET", f"{TP_API_BASE}{endpoint}", headers=headers)
        if resp.status_code == 401:
            self._tokens.clear()
            await self._ensure_token()
            await self._throttle()
            headers = {**self._auth_headers(), "Accept": "*/*"}
            resp = await self._http.request("GET", f"{TP_API_BASE}{endpoint}", headers=headers)
        if resp.status_code != 200:
            log.debug("GET %s -> HTTP %s: %s", endpoint, resp.status_code, resp.text[:200])
        if resp.status_code == 404:
            raise TPAPIError(f"File not found: {endpoint}")
        if resp.status_code != 200:
            raise TPAPIError(f"GET {endpoint} -> HTTP {resp.status_code}")
        return (
            resp.content,
            resp.headers.get("Content-Type"),
            resp.headers.get("Content-Disposition"),
        )

    # ----- High-level helpers --------------------------------------------------

    async def get_user(self) -> dict[str, Any]:
        data = await self.get_json(USER_ENDPOINT)
        if not isinstance(data, dict):
            raise TPAPIError("Unexpected /users/v3/user response shape.")
        return data.get("user", data)

    async def list_athletes(self) -> list[dict[str, Any]]:
        user = await self.get_user()
        athletes = user.get("athletes") or []
        if not isinstance(athletes, list):
            return []
        return athletes

    async def get_workouts(self, athlete_id: int, start: str, end: str) -> list[dict[str, Any]]:
        endpoint = f"/fitness/v6/athletes/{athlete_id}/workouts/{start}/{end}"
        data = await self.get_json(endpoint)
        if data is None:
            return []
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "workouts" in data:
            return data["workouts"]
        return []

    async def get_workout_details(self, athlete_id: int, workout_id: int) -> dict[str, Any] | None:
        endpoint = f"/fitness/v6/athletes/{athlete_id}/workouts/{workout_id}/details"
        data = await self.get_json(endpoint)
        return data if isinstance(data, dict) else None

    async def get_athlete_settings(self, athlete_id: int) -> dict[str, Any] | None:
        """Return raw athlete settings: FTP, threshold HR, max HR, weight,
        and the full power / heart-rate / pace zone tables.
        """
        endpoint = f"/fitness/v1/athletes/{athlete_id}/settings"
        data = await self.get_json(endpoint)
        return data if isinstance(data, dict) else None

    async def download_workout_file(
        self, athlete_id: int, workout_id: int, file_id: str | int
    ) -> tuple[bytes, str | None, str | None]:
        endpoint = f"/fitness/v6/athletes/{athlete_id}/workouts/{workout_id}/rawfiledata/{file_id}"
        return await self.get_bytes(endpoint)
