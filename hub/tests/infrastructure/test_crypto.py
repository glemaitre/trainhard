from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from trainhard_hub.infrastructure.crypto import SecretCryptoError, decrypt, encrypt


def test_encrypt_roundtrip() -> None:
    key = Fernet.generate_key().decode()
    assert decrypt(encrypt("cookie-value", key), key) == "cookie-value"


def test_decrypt_wrong_key() -> None:
    key = Fernet.generate_key().decode()
    other = Fernet.generate_key().decode()
    token = encrypt("secret", key)
    with pytest.raises(SecretCryptoError):
        decrypt(token, other)
