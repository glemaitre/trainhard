from __future__ import annotations

import os
import shutil
from pathlib import Path

from trainhard_hub.common import config as config_module
from trainhard_hub.common.config import Settings, reset_settings_cache

REAL_HUB_DIR = Path(config_module.__file__).resolve().parents[3]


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
