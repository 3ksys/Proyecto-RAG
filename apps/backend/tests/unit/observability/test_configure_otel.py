"""Tests RED → GREEN para configure_otel en api/telemetry.py (tareas 1.4/1.5).

RED: todos fallan porque telemetry.py no existe.
GREEN: tras crear telemetry.py con configure_otel.

Spec: otel-bootstrap requirements configure-otel-short-circuit-cuando-disabled,
      configure-otel-construye-provider-y-resource-cuando-enabled,
      configure-otel-es-idempotente
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


def _enable_otel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configura el entorno para que otel_enabled=True."""
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://test-collector:4317")
    monkeypatch.setenv("APP_ENV", "test")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()


def _disable_otel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configura el entorno para que otel_enabled=False."""
    monkeypatch.setenv("OTEL_ENABLED", "false")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()


def _reset_configured() -> None:
    """Resetea el flag _CONFIGURED del módulo telemetry para aislamiento entre tests."""
    import mobeats_kb.api.telemetry as tel

    tel._CONFIGURED = False


@pytest.fixture(autouse=True)
def _reset_telemetry_state():
    """Limpia el estado global de telemetry antes/después de cada test."""
    import mobeats_kb.api.telemetry as tel

    tel._CONFIGURED = False
    yield
    tel._CONFIGURED = False


# ---------------------------------------------------------------------------
# Short-circuit — disabled
# ---------------------------------------------------------------------------


def test_configure_otel_does_not_register_provider_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTEL_ENABLED=false → set_tracer_provider NO se llama (test canónico RED)."""
    _disable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    with patch("opentelemetry.trace.set_tracer_provider") as mock_stp:
        configure_otel(app=MagicMock())
        mock_stp.assert_not_called()


def test_configure_otel_skips_fastapi_instrumentor_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTEL_ENABLED=false → FastAPIInstrumentor.instrument_app NO se llama."""
    _disable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    with patch(
        "opentelemetry.instrumentation.fastapi.FastAPIInstrumentor.instrument_app"
    ) as mock_fi:
        configure_otel(app=MagicMock())
        mock_fi.assert_not_called()


def test_configure_otel_skips_all_instrumentors_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTEL_ENABLED=false → ningún instrumentor llama .instrument()."""
    _disable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor") as mock_sql,
        patch("opentelemetry.instrumentation.redis.RedisInstrumentor") as mock_redis,
        patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor") as mock_httpx,
    ):
        configure_otel()
        mock_sql.return_value.instrument.assert_not_called()
        mock_redis.return_value.instrument.assert_not_called()
        mock_httpx.return_value.instrument.assert_not_called()


# ---------------------------------------------------------------------------
# Provider + Resource cuando enabled
# ---------------------------------------------------------------------------


def test_configure_otel_registers_provider_with_correct_resource(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTEL_ENABLED=true → set_tracer_provider llamado con Resource correcto."""
    _enable_otel(monkeypatch)
    monkeypatch.setenv("OTEL_SERVICE_NAME", "mobeats-kb-api")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()
    from mobeats_kb.api.telemetry import configure_otel

    captured_providers: list = []

    def fake_set_tracer_provider(provider):
        captured_providers.append(provider)

    with (
        patch("mobeats_kb.api.telemetry.trace") as mock_trace,
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
    ):
        mock_trace.set_tracer_provider.side_effect = fake_set_tracer_provider
        configure_otel()

    mock_trace.set_tracer_provider.assert_called_once()
    provider = captured_providers[0]
    resource_attrs = provider.resource.attributes
    assert resource_attrs.get("service.name") == "mobeats-kb-api"
    assert resource_attrs.get("deployment.environment") == "test"


def test_configure_otel_uses_service_name_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """service_name override → Resource.service.name usa el override, no Settings."""
    _enable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    captured_providers: list = []

    def fake_set_tracer_provider(provider):
        captured_providers.append(provider)

    with (
        patch("mobeats_kb.api.telemetry.trace") as mock_trace,
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
    ):
        mock_trace.set_tracer_provider.side_effect = fake_set_tracer_provider
        configure_otel(app=None, service_name="mobeats-kb-worker")

    provider = captured_providers[0]
    assert provider.resource.attributes.get("service.name") == "mobeats-kb-worker"


def test_configure_otel_creates_exporter_with_correct_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTLPSpanExporter instanciado con endpoint de Settings."""
    _enable_otel(monkeypatch)  # sets OTEL_EXPORTER_OTLP_ENDPOINT=http://test-collector:4317
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace"),
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter") as mock_exporter,
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
    ):
        configure_otel()

    mock_exporter.assert_called_once()
    assert mock_exporter.call_args.kwargs["endpoint"] == "http://test-collector:4317"


def test_configure_otel_creates_exporter_with_explicit_bounded_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El exporter recibe ``timeout=10`` explícito: el env NO gobierna el deadline.

    Spec: otel-bootstrap §configure-otel-construye-provider-y-resource-cuando-enabled
    (punto 5). Con ``OTEL_EXPORTER_OTLP_TIMEOUT=999`` en el entorno, un exporter
    construido sin ``timeout`` tomaría 999 s de deadline por export.
    """
    _enable_otel(monkeypatch)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TIMEOUT", "999")
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace"),
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter") as mock_exporter,
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
    ):
        configure_otel()

    mock_exporter.assert_called_once()
    assert mock_exporter.call_args.kwargs.get("timeout") == 10


def test_configure_otel_installs_fastapi_instrumentor_with_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTEL_ENABLED=true + app → FastAPIInstrumentor.instrument_app(app) llamado."""
    _enable_otel(monkeypatch)
    app = MagicMock()
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace"),
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor") as mock_fi,
    ):
        configure_otel(app=app)

    mock_fi.instrument_app.assert_called_once_with(app)


def test_configure_otel_skips_fastapi_instrumentor_when_app_is_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTEL_ENABLED=true + app=None → FastAPIInstrumentor.instrument_app NO llamado."""
    _enable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace"),
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor") as mock_fi,
    ):
        configure_otel(app=None, service_name="mobeats-kb-worker")

    mock_fi.instrument_app.assert_not_called()


# ---------------------------------------------------------------------------
# Idempotencia
# ---------------------------------------------------------------------------


def test_configure_otel_is_idempotent_registers_provider_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """configure_otel llamado dos veces → set_tracer_provider solo UNA vez."""
    _enable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace") as mock_trace,
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor"),
    ):
        configure_otel(app=MagicMock())
        configure_otel(app=MagicMock())

    assert mock_trace.set_tracer_provider.call_count == 1


def test_configure_otel_idempotency_with_module_flag_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_CONFIGURED=False → primera llamada registra; segunda es no-op."""
    _enable_otel(monkeypatch)
    import mobeats_kb.api.telemetry as tel

    tel._CONFIGURED = False
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace") as mock_trace,
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry._install_auto_instrumentation"),
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor"),
    ):
        configure_otel()
        assert tel._CONFIGURED is True
        configure_otel()

    assert mock_trace.set_tracer_provider.call_count == 1
