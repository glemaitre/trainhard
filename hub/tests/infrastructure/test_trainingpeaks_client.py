from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from trainhard_hub.infrastructure.trainingpeaks import client as client_module
from trainhard_hub.infrastructure.trainingpeaks.client import TPAPIError, TPClient


def _mock_http(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    real_client = httpx.AsyncClient

    def make_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", make_client)


def _fake_clock(monkeypatch: pytest.MonkeyPatch) -> tuple[list[float], list[float]]:
    now = [0.0]
    sleeps: list[float] = []
    real_sleep = asyncio.sleep

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        now[0] += delay
        await real_sleep(0)

    monkeypatch.setattr(
        client_module,
        "time",
        SimpleNamespace(monotonic=lambda: now[0], time=time.time),
    )
    monkeypatch.setattr(
        client_module,
        "asyncio",
        SimpleNamespace(Lock=asyncio.Lock, sleep=fake_sleep),
    )
    return now, sleeps


def _token_response() -> httpx.Response:
    return httpx.Response(200, json={"token": {"access_token": "test-token", "expires_in": 3600}})


def test_download_waits_for_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    _, sleeps = _fake_clock(monkeypatch)
    downloads = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal downloads
        if request.url.path == "/users/v3/token":
            return _token_response()
        downloads += 1
        if downloads == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, content=b"fit-bytes")

    _mock_http(monkeypatch, handle)

    async def run() -> tuple[bytes, str | None, str | None]:
        async with TPClient("fake-cookie") as client:
            return await client.download_workout_file(4242, 9_000_001, "file-1")

    content, _, _ = asyncio.run(run())

    assert content == b"fit-bytes"
    assert downloads == 2
    assert sleeps.count(2.0) == 1


def test_download_stops_after_bounded_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    _, sleeps = _fake_clock(monkeypatch)
    downloads = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal downloads
        if request.url.path == "/users/v3/token":
            return _token_response()
        downloads += 1
        return httpx.Response(503, headers={"Retry-After": "0"})

    _mock_http(monkeypatch, handle)

    async def run() -> None:
        async with TPClient("fake-cookie") as client:
            await client.download_workout_file(4242, 9_000_001, "file-1")

    with pytest.raises(TPAPIError, match="HTTP 503"):
        asyncio.run(run())

    assert downloads == 4
    assert sleeps.count(0.0) == 3


def test_download_caps_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    _, sleeps = _fake_clock(monkeypatch)
    downloads = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal downloads
        if request.url.path == "/users/v3/token":
            return _token_response()
        downloads += 1
        if downloads == 1:
            return httpx.Response(429, headers={"Retry-After": "120"})
        return httpx.Response(200, content=b"fit-bytes")

    _mock_http(monkeypatch, handle)

    async def run() -> None:
        async with TPClient("fake-cookie") as client:
            await client.download_workout_file(4242, 9_000_001, "file-1")

    asyncio.run(run())

    assert downloads == 2
    assert sleeps.count(60.0) == 1
    assert 120.0 not in sleeps
