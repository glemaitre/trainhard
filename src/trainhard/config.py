"""Runtime configuration, loaded from environment / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """All runtime settings. `tp_auth_cookie` may be empty for DB-only commands."""

    tp_auth_cookie: str
    db_url: str
    data_dir: Path

    @classmethod
    def load(cls, *, require_cookie: bool = False) -> "Settings":
        cookie = os.environ.get("TP_AUTH_COOKIE", "").strip()
        if require_cookie and not cookie:
            raise RuntimeError(
                "TP_AUTH_COOKIE is not set. Copy .env.example to .env and paste "
                "the Production_tpAuth value from your browser."
            )
        db_url = os.environ.get(
            "TRAINHARD_DB_URL",
            "postgresql+psycopg://postgres@localhost:5433/trainhard",
        )
        data_dir = Path(os.environ.get("TRAINHARD_DATA_DIR", "./data")).resolve()
        return cls(tp_auth_cookie=cookie, db_url=db_url, data_dir=data_dir)
