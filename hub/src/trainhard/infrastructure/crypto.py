"""Fernet encryption for secrets stored in the database."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


class SecretCryptoError(RuntimeError):
    """Encryption or decryption failed."""


def _fernet(key: str) -> Fernet:
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise SecretCryptoError(
            "TRAINHARD_SECRET_KEY is not a valid Fernet key"
        ) from exc


def encrypt(plain: str, key: str) -> str:
    return _fernet(key).encrypt(plain.encode()).decode()


def decrypt(token: str, key: str) -> str:
    try:
        return _fernet(key).decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise SecretCryptoError(
            "Could not decrypt stored secret (wrong key?)"
        ) from exc
