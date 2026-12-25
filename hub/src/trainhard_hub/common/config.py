"""Runtime configuration: layered TOML plus TRAINHARD__ environment overrides."""

from __future__ import annotations

import hashlib
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)
from pydantic_settings.sources import PydanticBaseSettingsSource

_HUB_DIR = Path(__file__).resolve().parents[3]
_FERNET_KEY_HINT = (
    'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
)


class DevelopmentDefaultsError(RuntimeError):
    """A strict environment is using settings intended only for local development."""


class FrozenBaseModel(BaseModel):
    model_config = ConfigDict(frozen=True)


def _is_default(model: FrozenBaseModel, field_name: str) -> bool:
    return getattr(model, field_name) == type(model).model_fields[field_name].default


def _uses_development_url(value: str) -> bool:
    return urlsplit(value).hostname in {"localhost", "127.0.0.1"}


def _default_database_name() -> str:
    if os.getenv("TRAINHARD__ENV", "local") != "local":
        return "trainhard"
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                str(_HUB_DIR),
                "rev-parse",
                "--show-toplevel",
                "--git-dir",
                "--git-common-dir",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        top_level, git_dir, common_dir = result.stdout.splitlines()
        git_path = Path(git_dir)
        common_path = Path(common_dir)
        if not git_path.is_absolute():
            git_path = _HUB_DIR / git_path
        if not common_path.is_absolute():
            common_path = _HUB_DIR / common_path
    except (OSError, subprocess.CalledProcessError, ValueError):
        return "trainhard"

    # The main checkout keeps its existing database; only linked worktrees diverge.
    if git_path.resolve() == common_path.resolve():
        return "trainhard"
    digest = hashlib.sha256(str(Path(top_level).resolve()).encode()).hexdigest()[:16]
    return f"trainhard_{digest}"


class DatabaseConfig(FrozenBaseModel):
    user: str = "postgres"
    password: SecretStr = SecretStr("")
    host: str = "localhost"
    port: int = 5435
    name: str = Field(default_factory=_default_database_name)


class StorageConfiguration(FrozenBaseModel):
    """Where workout-file bytes live. `db` is the default; `s3` is any S3-compatible service."""

    backend: Literal["db", "s3"] = "db"
    endpoint_url: str = ""
    region: str = "us-east-1"
    bucket: str = ""
    access_key: SecretStr = SecretStr("")
    secret_key: SecretStr = SecretStr("")


class IdentityProviderConfiguration(FrozenBaseModel):
    """Keycloak OIDC endpoints.

    ``base_url`` is the public issuer the browser sees (and the JWT ``iss`` claim).
    ``internal_base_url`` is used from inside Docker to fetch discovery, JWKS, and tokens.
    """

    base_url: str = "http://localhost:9090/realms/trainhard"
    internal_base_url: str = ""
    client_id: SecretStr = SecretStr("trainhard-local")
    client_secret: SecretStr = SecretStr("trainhard-local-secret")
    scope: str = "openid profile email"
    cache_exp: int = 3600


class CookiePolicy(FrozenBaseModel):
    httponly: bool = True
    secure: bool = False
    samesite: Literal["none", "lax", "strict"] = "lax"


class CorsConfiguration(FrozenBaseModel):
    allow_origins: tuple[str, ...] = ()
    allow_credentials: bool = True
    allow_methods: tuple[str, ...] = ("GET", "POST", "PATCH", "DELETE", "OPTIONS")
    allow_headers: tuple[str, ...] = ("*",)


class EncryptionConfiguration(FrozenBaseModel):
    key: SecretStr = SecretStr("")


class PolarConfiguration(FrozenBaseModel):
    """AccessLink application credentials. One pair per trainhard deployment."""

    client_id: SecretStr = SecretStr("")
    client_secret: SecretStr = SecretStr("")
    redirect_uri: str = ""


class Settings(BaseSettings):
    """Application settings. Prefer ``Settings.load()`` so TOML layering is applied."""

    model_config = SettingsConfigDict(
        env_prefix="TRAINHARD__",
        env_nested_delimiter="__",
        extra="ignore",
        frozen=True,
    )

    env: str = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    ui_url: str = "http://localhost:5173"
    api_url: str = "http://localhost:8000"
    data_dir: Path = Field(default_factory=lambda: Path("./data").resolve())
    db: DatabaseConfig = Field(default_factory=DatabaseConfig)
    storage: StorageConfiguration = StorageConfiguration()
    idp: IdentityProviderConfiguration = IdentityProviderConfiguration()
    cookie: CookiePolicy = CookiePolicy()
    cors: CorsConfiguration = CorsConfiguration()
    encryption: EncryptionConfiguration = EncryptionConfiguration()
    polar: PolarConfiguration = PolarConfiguration()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type,
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        _ = dotenv_settings
        try:
            init_kwargs = getattr(init_settings, "init_kwargs", {})
        except Exception:
            init_kwargs = {}
        configured = init_kwargs.get("_config_file") or os.getenv("TRAINHARD_CONFIG_FILE")
        config_file = Path(str(configured)) if configured else _HUB_DIR / "config.toml"
        if not config_file.is_absolute():
            config_file = _HUB_DIR / config_file

        # Sources are listed from highest to lowest priority: environment overrides
        # ``config.toml``, which in turn overrides the ``config.local.toml`` defaults.
        sources: list[PydanticBaseSettingsSource] = [
            init_settings,
            env_settings,
            file_secret_settings,
        ]
        if config_file.exists() and config_file.is_file() and config_file.stat().st_size > 0:
            sources.append(TomlConfigSettingsSource(settings_cls, str(config_file)))

        is_local = os.getenv("TRAINHARD__ENV", "local") == "local"
        explicit = bool(configured)
        local_file = _HUB_DIR / "config.local.toml"
        if is_local and not explicit and local_file.exists():
            sources.append(TomlConfigSettingsSource(settings_cls, str(local_file)))

        return tuple(sources)

    @property
    def db_url(self) -> str:
        password = self.db.password.get_secret_value()
        if password:
            return (
                f"postgresql+psycopg://{self.db.user}:{password}"
                f"@{self.db.host}:{self.db.port}/{self.db.name}"
            )
        return f"postgresql+psycopg://{self.db.user}@{self.db.host}:{self.db.port}/{self.db.name}"

    @property
    def secret_key(self) -> str:
        return self.encryption.key.get_secret_value()

    @property
    def idp_internal_base_url(self) -> str:
        return (self.idp.internal_base_url or self.idp.base_url).rstrip("/")

    def require_no_development_defaults(self) -> None:
        if self.env in {"local", "test"}:
            return

        problems: list[str] = []
        if _is_default(self.idp, "client_id"):
            problems.append("TRAINHARD__IDP__CLIENT_ID is still the development default")
        if _is_default(self.idp, "client_secret"):
            problems.append("TRAINHARD__IDP__CLIENT_SECRET is still the development default")
        for variable, value in (
            ("TRAINHARD__IDP__BASE_URL", self.idp.base_url),
            ("TRAINHARD__API_URL", self.api_url),
            ("TRAINHARD__UI_URL", self.ui_url),
        ):
            if _uses_development_url(value):
                problems.append(f"{variable} points at localhost or 127.0.0.1")
        if _is_default(self.cookie, "secure"):
            problems.append("TRAINHARD__COOKIE__SECURE must be true outside local development")
        if problems:
            raise DevelopmentDefaultsError("\n".join(problems))

    def require_secret_key(self) -> str:
        key = self.secret_key
        if not key:
            raise RuntimeError(
                "TRAINHARD__ENCRYPTION__KEY is not set. Generate one with "
                f"`{_FERNET_KEY_HINT}` and add it to hub/config.toml."
            )
        return key

    @property
    def polar_configured(self) -> bool:
        return bool(
            self.polar.client_id.get_secret_value() and self.polar.client_secret.get_secret_value()
        )

    def polar_redirect_uri(self) -> str:
        if self.polar.redirect_uri:
            return self.polar.redirect_uri.rstrip("/")
        return f"{self.api_url.rstrip('/')}/oauth2/callback"

    @classmethod
    def load(cls) -> Settings:
        return get_settings()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
