"""Tests RED → GREEN para service.name diferenciado por workload (tareas 1.12/1.13).

Spec: auto-instrumentation requirement service-name-diferenciado-por-workload
"""

from __future__ import annotations

from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _reset_telemetry_state(monkeypatch: pytest.MonkeyPatch):
    """Resetea _CONFIGURED antes/después de cada test."""
    import mobeats_kb.api.telemetry as tel

    tel._CONFIGURED = False
    yield
    tel._CONFIGURED = False


def _enable_otel(monkeypatch: pytest.MonkeyPatch, service_name: str = "mobeats-kb-api") -> None:
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_SERVICE_NAME", service_name)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://test-collector:4317")
    monkeypatch.setenv("APP_ENV", "test")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()


def test_resource_has_service_name_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """configure_otel() sin override → service.name viene de OTEL_SERVICE_NAME=mobeats-kb-api."""
    _enable_otel(monkeypatch, service_name="mobeats-kb-api")
    from mobeats_kb.api.telemetry import configure_otel

    captured: list = []

    def fake_set_provider(provider):
        captured.append(provider)

    with (
        patch("mobeats_kb.api.telemetry.trace") as mock_trace,
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
    ):
        mock_trace.set_tracer_provider.side_effect = fake_set_provider
        configure_otel(app=None)

    assert len(captured) == 1
    attrs = captured[0].resource.attributes
    assert attrs.get("service.name") == "mobeats-kb-api"
    assert attrs.get("service.version") is not None and attrs.get("service.version") != ""
    assert attrs.get("deployment.environment") is not None


def test_resource_has_service_name_worker_with_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """configure_otel(service_name='mobeats-kb-worker') → service.name es el override."""
    _enable_otel(monkeypatch, service_name="mobeats-kb-api")  # Settings tiene api
    from mobeats_kb.api.telemetry import configure_otel

    captured: list = []

    def fake_set_provider(provider):
        captured.append(provider)

    with (
        patch("mobeats_kb.api.telemetry.trace") as mock_trace,
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
    ):
        mock_trace.set_tracer_provider.side_effect = fake_set_provider
        configure_otel(app=None, service_name="mobeats-kb-worker")

    assert len(captured) == 1
    attrs = captured[0].resource.attributes
    assert attrs.get("service.name") == "mobeats-kb-worker"


def test_version_is_reconciled_to_canonical() -> None:
    """__version__ en mobeats_kb.__init__ es '0.10.0' (fuente única de verdad, W1)."""
    from mobeats_kb import __version__

    assert __version__ == "0.10.0", (
        f"__version__ debe ser '0.10.0', pero es '{__version__}'. Reconciliar en __init__.py (W1)."
    )
