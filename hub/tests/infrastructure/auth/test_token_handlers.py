from __future__ import annotations

from trainhard_hub.infrastructure.auth.token_handlers import looks_like_api_key


def test_looks_like_api_key_rejects_jwt() -> None:
    assert looks_like_api_key("aaa.bbb.ccc") is False


def test_looks_like_api_key_accepts_b64_user_secret() -> None:
    assert looks_like_api_key("dXNlcg==:secretvalue") is True
