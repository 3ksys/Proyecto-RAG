"""Tests RED → GREEN para `Settings.log_level` (tarea 1.6/1.7).

Spec: logging-bootstrap requirement log-level-from-env-default-info;
      otel-bootstrap (MODIFIED) requirement settings-otel-campos-nuevos.
"""

from __future__ import annotations

import pytest

from mobeats_kb.api.settings import get_settings


def test_settings_log_level_defaults_to_info(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin env var de nivel de log seteada → settings.log_level es 'INFO'."""
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.log_level == "INFO"


def test_settings_log_level_reads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOG_LEVEL=WARNING → settings.log_level es 'WARNING' — override sin redeploy."""
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.log_level == "WARNING"
