from __future__ import annotations

import pytest

from trainhard.common.config import Settings


def test_load_reads_tp_auth_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TP_AUTH_COOKIE", "  cookie-from-env  ")
    assert Settings.load(require_cookie=True).tp_auth_cookie == "cookie-from-env"


def test_load_requires_cookie_only_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TP_AUTH_COOKIE", "")
    assert Settings.load().tp_auth_cookie == ""
    with pytest.raises(RuntimeError, match="TP_AUTH_COOKIE"):
        Settings.load(require_cookie=True)
