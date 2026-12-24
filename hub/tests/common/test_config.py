from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from trainhard_hub.common import config as config_module
from trainhard_hub.common.config import (
    DevelopmentDefaultsError,
    Settings,
    reset_settings_cache,
)

REAL_HUB_DIR = Path(config_module.__file__).resolve().parents[3]
_PRODUCTION_OVERRIDES = {
    "TRAINHARD__IDP__CLIENT_ID": "trainhard-production",
    "TRAINHARD__IDP__CLIENT_SECRET": "production-secret",
    "TRAINHARD__IDP__BASE_URL": "https://idp.example.com/realms/trainhard",
    "TRAINHARD__API_URL": "https://api.example.com",
    "TRAINHARD__UI_URL": "https://ui.example.com",
    "TRAINHARD__COOKIE__SECURE": "true",
}
_DEFAULT_MESSAGES = {
    "TRAINHARD__IDP__CLIENT_ID": ("TRAINHARD__IDP__CLIENT_ID is still the development default"),
    "TRAINHARD__IDP__CLIENT_SECRET": (
        "TRAINHARD__IDP__CLIENT_SECRET is still the development default"
    ),
    "TRAINHARD__IDP__BASE_URL": ("TRAINHARD__IDP__BASE_URL points at localhost or 127.0.0.1"),
    "TRAINHARD__API_URL": "TRAINHARD__API_URL points at localhost or 127.0.0.1",
    "TRAINHARD__UI_URL": "TRAINHARD__UI_URL points at localhost or 127.0.0.1",
    "TRAINHARD__COOKIE__SECURE": (
        "TRAINHARD__COOKIE__SECURE must be true outside local development"
    ),
}


def _load_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    env: str,
    overrides: dict[str, str],
) -> Settings:
    for key in [key for key in os.environ if key.startswith("TRAINHARD")]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("TRAINHARD_CONFIG_FILE", str(tmp_path / "missing.toml"))
    monkeypatch.setenv("TRAINHARD__ENV", env)
    for key, value in overrides.items():
        monkeypatch.setenv(key, value)
    reset_settings_cache()
    return Settings.load()


def test_sample_copy_keeps_local_values(monkeypatch, tmp_path) -> None:
    """Copying the sample over `config.local.toml` must change no effective setting."""
    for key in [key for key in os.environ if key.startswith("TRAINHARD")]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("TRAINHARD__ENV", "local")
    monkeypatch.setattr(config_module, "_HUB_DIR", tmp_path)
    shutil.copy(REAL_HUB_DIR / "config.local.toml", tmp_path / "config.local.toml")

    reset_settings_cache()
    local_only = Settings.load()

    shutil.copy(REAL_HUB_DIR / "config.sample.toml", tmp_path / "config.toml")
    reset_settings_cache()
    assert Settings.load() == local_only


def test_env_overrides_toml(monkeypatch, tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('[db]\nhost = "from-toml"\nport = 5433\n')
    monkeypatch.setenv("TRAINHARD__ENV", "test")
    monkeypatch.setenv("TRAINHARD_CONFIG_FILE", str(config_file))
    monkeypatch.setenv("TRAINHARD__DB__HOST", "from-env")
    monkeypatch.delenv("TRAINHARD__DB__PORT", raising=False)
    reset_settings_cache()
    settings = Settings.load()
    assert settings.db.host == "from-env"
    assert settings.db.port == 5433


def test_load_builds_db_url(monkeypatch) -> None:
    monkeypatch.setenv("TRAINHARD__ENV", "test")
    monkeypatch.setenv("TRAINHARD_CONFIG_FILE", "/tmp/trainhard-missing-config.toml")
    monkeypatch.setenv("TRAINHARD__DB__HOST", "db.example")
    monkeypatch.setenv("TRAINHARD__DB__PORT", "5432")
    monkeypatch.setenv("TRAINHARD__DB__USER", "u")
    monkeypatch.setenv("TRAINHARD__DB__PASSWORD", "p")
    monkeypatch.setenv("TRAINHARD__DB__NAME", "n")
    reset_settings_cache()
    settings = Settings.load()
    assert settings.db_url == "postgresql+psycopg://u:p@db.example:5432/n"


def test_require_secret_key(monkeypatch) -> None:
    monkeypatch.setenv("TRAINHARD__ENV", "test")
    monkeypatch.setenv("TRAINHARD_CONFIG_FILE", "/tmp/trainhard-missing-config.toml")
    monkeypatch.setenv("TRAINHARD__ENCRYPTION__KEY", "")
    reset_settings_cache()
    settings = Settings.load()
    try:
        settings.require_secret_key()
        raise AssertionError("expected RuntimeError")
    except RuntimeError as exc:
        assert "ENCRYPTION" in str(exc)


@pytest.mark.parametrize("variable", list(_DEFAULT_MESSAGES))
def test_production_rejects_each_development_default(
    variable: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    overrides = dict(_PRODUCTION_OVERRIDES)
    del overrides[variable]
    settings = _load_settings(monkeypatch, tmp_path, "production", overrides)

    with pytest.raises(DevelopmentDefaultsError) as caught:
        settings.require_no_development_defaults()

    assert str(caught.value) == _DEFAULT_MESSAGES[variable]


@pytest.mark.parametrize("env", ["production", "staging"])
def test_strict_env_reports_every_development_default(
    env: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = _load_settings(monkeypatch, tmp_path, env, {})

    with pytest.raises(DevelopmentDefaultsError) as caught:
        settings.require_no_development_defaults()

    message = str(caught.value)
    assert message.splitlines() == list(_DEFAULT_MESSAGES.values())
    default_secret = type(settings.idp).model_fields["client_secret"].default
    assert default_secret.get_secret_value() not in message


def test_fully_configured_production_passes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = _load_settings(monkeypatch, tmp_path, "production", _PRODUCTION_OVERRIDES)

    settings.require_no_development_defaults()


@pytest.mark.parametrize("env", ["local", "test"])
def test_development_env_allows_development_defaults(
    env: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = _load_settings(monkeypatch, tmp_path, env, {})

    settings.require_no_development_defaults()


@pytest.mark.parametrize(
    ("url", "expected_message"),
    [
        ("https://localhost.example.com/realms/trainhard", None),
        ("http://127.0.0.1:8000", _DEFAULT_MESSAGES["TRAINHARD__API_URL"]),
    ],
)
def test_url_validation_compares_the_parsed_hostname(
    url: str,
    expected_message: str | None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    overrides = {**_PRODUCTION_OVERRIDES, "TRAINHARD__API_URL": url}
    settings = _load_settings(monkeypatch, tmp_path, "production", overrides)

    if expected_message is None:
        settings.require_no_development_defaults()
    else:
        with pytest.raises(DevelopmentDefaultsError) as caught:
            settings.require_no_development_defaults()
        assert str(caught.value) == expected_message
