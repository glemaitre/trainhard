"""Runtime configuration, loaded from environment / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_FERNET_KEY_HINT = (
    'python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())"'
)


@dataclass(frozen=True)
class Settings:
    """All runtime settings."""

    db_url: str
    data_dir: Path
    jwt_secret: str
    jwt_expire_min: int
    jwt_algorithm: str
    secret_key: str
    # Single-user CLI cookie. The HTTP API instead stores one encrypted cookie
    # per coach on `users.tp_cookie_encrypted`.
    tp_auth_cookie: str = ""

    @classmethod
    def load(
        cls,
        *,
        require_jwt_secret: bool = False,
        require_secret_key: bool = False,
        require_cookie: bool = False,
    ) -> "Settings":
        tp_auth_cookie = os.environ.get("TP_AUTH_COOKIE", "").strip()
        if require_cookie and not tp_auth_cookie:
            raise RuntimeError(
                "TP_AUTH_COOKIE is not set. Copy .env.example to .env and paste "
                "the Production_tpAuth value from your browser."
            )
        jwt_secret = os.environ.get("TRAINHARD_JWT_SECRET", "").strip()
        if require_jwt_secret and not jwt_secret:
            raise RuntimeError(
                "TRAINHARD_JWT_SECRET is not set. Generate one with "
                "`openssl rand -hex 32` and add it to .env."
            )
        secret_key = os.environ.get("TRAINHARD_SECRET_KEY", "").strip()
        if require_secret_key and not secret_key:
            raise RuntimeError(
                "TRAINHARD_SECRET_KEY is not set. Generate one with "
                f"`{_FERNET_KEY_HINT}` and add it to .env."
            )
        db_url = os.environ.get(
            "TRAINHARD_DB_URL",
            "postgresql+psycopg://postgres@localhost:5433/trainhard",
        )
        data_dir = Path(os.environ.get("TRAINHARD_DATA_DIR", "./data")).resolve()
        jwt_expire_min = int(os.environ.get("TRAINHARD_JWT_EXPIRE_MIN", "30"))
        jwt_algorithm = os.environ.get("TRAINHARD_JWT_ALGORITHM", "HS256")
        return cls(
            db_url=db_url,
            data_dir=data_dir,
            jwt_secret=jwt_secret,
            jwt_expire_min=jwt_expire_min,
            jwt_algorithm=jwt_algorithm,
            secret_key=secret_key,
            tp_auth_cookie=tp_auth_cookie,
        )
