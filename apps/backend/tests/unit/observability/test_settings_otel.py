"""Tests RED → GREEN para los 4 campos OTel de Settings (tarea 1.1/1.2).

RED: todos fallan porque los campos no existen aún en Settings.
GREEN: tras agregar los campos en settings.py.

Spec: otel-bootstrap requirement settings-otel-campos-nuevos
"""

from __future__ import annotations

import pytest

from mobeats_kb.api.settings import get_settings


def test_settings_loads_otel_enabled_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """OTEL_ENABLED=true → settings.otel_enabled es True."""
    monkeypatch.setenv("OTEL_ENABLED", "true")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.otel_enabled is True


def test_settings_otel_endpoint_alias_from_standard_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """OTEL_EXPORTER_OTLP_ENDPOINT (alias) → settings.otel_otlp_endpoint."""
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://custom-collector:4317")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.otel_otlp_endpoint == "http://custom-collector:4317"


def test_settings_service_name_alias_from_otel_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """OTEL_SERVICE_NAME (alias) → settings.otel_service_name."""
    monkeypatch.setenv("OTEL_SERVICE_NAME", "mobeats-kb-worker")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.otel_service_name == "mobeats-kb-worker"


def test_settings_environment_alias_from_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """APP_ENV (alias) → settings.environment."""
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.environment == "production"


def test_settings_otel_defaults_are_fail_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin env vars OTel → defaults fail-safe (otel_enabled=False, endpoint al collector)."""
    for var in ("OTEL_ENABLED", "OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_SERVICE_NAME", "APP_ENV"):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.otel_enabled is False
    assert settings.otel_otlp_endpoint == "http://mobeats-kb-otel-collector:4317"
    assert settings.otel_service_name == "mobeats-kb-api"
    assert settings.environment == "local"
