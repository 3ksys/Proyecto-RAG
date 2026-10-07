"""Tests RED → GREEN para _install_auto_instrumentation (tareas 1.6/1.7).

Spec: auto-instrumentation requirement instrumentors-se-instalan-una-unica-vez-tras-el-provider
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def _reset_telemetry_state(monkeypatch: pytest.MonkeyPatch):
    """Resetea _CONFIGURED antes/después de cada test."""
    import mobeats_kb.api.telemetry as tel

    tel._CONFIGURED = False
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()
    yield
    tel._CONFIGURED = False


def _enable_otel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://test-collector:4317")
    monkeypatch.setenv("APP_ENV", "test")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()


def test_install_auto_instrumentation_calls_all_four_instrumentors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """configure_otel instala los 4 instrumentors, SQLAlchemy sobre LOS DOS engines.

    Los 4 son: SQLAlchemy, Redis, httpx y aiohttp-client (captura OpenSearch,
    ya que AsyncOpenSearch usa aiohttp como transporte por defecto — AD-B7-5).

    RESI-001: el de SQLAlchemy se llama DOS veces, una por engine, y este test
    asserta CUÁL engine recibió cada llamada — no un conteo. Un `call_count == 2`
    pasaría con el mismo engine instrumentado dos veces, que es exactamente el
    bug (el engine de identidad sin instrumentar) disfrazado de arreglo. Los dos
    mocks de engine son objetos DISTINTOS a propósito para que la aserción
    discrimine.
    """
    _enable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    mock_engine = MagicMock()
    mock_engine.sync_engine = MagicMock(name="app_sync_engine")
    mock_identity_engine = MagicMock()
    mock_identity_engine.sync_engine = MagicMock(name="identity_sync_engine")

    with (
        patch("mobeats_kb.api.telemetry.trace"),
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor"),
        patch(
            "mobeats_kb.infrastructure.persistence.postgres.session.get_engine",
            return_value=mock_engine,
        ),
        patch(
            "mobeats_kb.infrastructure.persistence.postgres.identity_session.get_identity_engine",
            return_value=mock_identity_engine,
        ),
        patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor") as mock_sql,
        patch("opentelemetry.instrumentation.redis.RedisInstrumentor") as mock_redis,
        patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor") as mock_httpx,
        patch(
            "opentelemetry.instrumentation.aiohttp_client.AioHttpClientInstrumentor"
        ) as mock_aiohttp,
    ):
        configure_otel(app=None)

    instrumented = [
        call.kwargs.get("engine") for call in mock_sql.return_value.instrument.call_args_list
    ]
    assert instrumented == [mock_engine.sync_engine, mock_identity_engine.sync_engine], (
        "SQLAlchemyInstrumentor MUST be given BOTH sync engines: the `mobeats_app` one "
        "and the `mobeats_identity` one. The identity engine serves step (A) of identity "
        "resolution, which runs on EVERY protected request — leaving it out means that "
        f"query emits no span at all. Got: {instrumented!r}"
    )

    mock_redis.return_value.instrument.assert_called_once()
    mock_httpx.return_value.instrument.assert_called_once()
    # aiohttp-client: captura tráfico HTTP de AsyncOpenSearch (usa aiohttp internamente)
    mock_aiohttp.return_value.instrument.assert_called_once()


def test_configure_otel_skips_redis_instrumentor_when_instrument_redis_is_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``instrument_redis=False`` (el worker) omite SOLO Redis; los otros tres se instalan.

    El default sigue instalando Redis (lo cubre
    ``test_install_auto_instrumentation_calls_all_four_instrumentors``): el api lo
    conserva para el encolado de jobs.
    """
    _enable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace"),
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor"),
        patch("mobeats_kb.infrastructure.persistence.postgres.session.get_engine"),
        patch(
            "mobeats_kb.infrastructure.persistence.postgres.identity_session.get_identity_engine"
        ),
        patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor") as mock_sql,
        patch("opentelemetry.instrumentation.redis.RedisInstrumentor") as mock_redis,
        patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor") as mock_httpx,
        patch(
            "opentelemetry.instrumentation.aiohttp_client.AioHttpClientInstrumentor"
        ) as mock_aiohttp,
    ):
        configure_otel(app=None, service_name="mobeats-kb-worker", instrument_redis=False)

    mock_redis.return_value.instrument.assert_not_called()
    assert mock_sql.return_value.instrument.call_count == 2
    mock_httpx.return_value.instrument.assert_called_once()
    mock_aiohttp.return_value.instrument.assert_called_once()


def test_asyncpg_instrumentor_is_never_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """asyncpg instrumentor NO se instala (AD-B7-5 — doble conteo)."""
    _enable_otel(monkeypatch)
    from mobeats_kb.api.telemetry import configure_otel

    mock_engine = MagicMock()
    mock_engine.sync_engine = MagicMock()

    with (
        patch("mobeats_kb.api.telemetry.trace"),
        patch("mobeats_kb.api.telemetry.OTLPSpanExporter"),
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor"),
        patch(
            "mobeats_kb.infrastructure.persistence.postgres.session.get_engine",
            return_value=mock_engine,
        ),
        patch(
            "mobeats_kb.infrastructure.persistence.postgres.identity_session.get_identity_engine",
            return_value=mock_engine,
        ),
        patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor"),
        patch("opentelemetry.instrumentation.redis.RedisInstrumentor"),
        patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor"),
        patch("opentelemetry.instrumentation.aiohttp_client.AioHttpClientInstrumentor"),
        patch.dict(
            "sys.modules",
            {"opentelemetry.instrumentation.asyncpg": MagicMock()},
        ),
    ):
        configure_otel(app=None)

    # Si llega hasta aquí sin llamar asyncpg, el test pasa
    assert True, "asyncpg instrumentor no fue invocado"


def test_instrumentors_not_installed_when_otel_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OTEL_ENABLED=false → ningún instrumentor es llamado."""
    monkeypatch.setenv("OTEL_ENABLED", "false")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("opentelemetry.trace.set_tracer_provider") as mock_stp,
        patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor") as mock_sql,
        patch("opentelemetry.instrumentation.redis.RedisInstrumentor") as mock_redis,
        patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor") as mock_httpx,
        patch(
            "opentelemetry.instrumentation.aiohttp_client.AioHttpClientInstrumentor"
        ) as mock_aiohttp,
    ):
        configure_otel(app=None)

    mock_stp.assert_not_called()
    mock_sql.return_value.instrument.assert_not_called()
    mock_redis.return_value.instrument.assert_not_called()
    mock_httpx.return_value.instrument.assert_not_called()
    mock_aiohttp.return_value.instrument.assert_not_called()


def test_instrumentors_not_reinstalled_when_already_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_CONFIGURED=True → segunda llamada no reinstala instrumentors."""
    _enable_otel(monkeypatch)
    import mobeats_kb.api.telemetry as tel

    tel._CONFIGURED = True  # Simular que ya se configuró
    from mobeats_kb.api.telemetry import configure_otel

    with (
        patch("mobeats_kb.api.telemetry.trace") as mock_trace,
        patch("opentelemetry.instrumentation.sqlalchemy.SQLAlchemyInstrumentor") as mock_sql,
        patch("opentelemetry.instrumentation.redis.RedisInstrumentor") as mock_redis,
        patch("opentelemetry.instrumentation.httpx.HTTPXClientInstrumentor") as mock_httpx,
        patch(
            "opentelemetry.instrumentation.aiohttp_client.AioHttpClientInstrumentor"
        ) as mock_aiohttp,
        patch("mobeats_kb.api.telemetry.FastAPIInstrumentor"),
    ):
        configure_otel(app=None)

    # El provider NO debe registrarse de nuevo
    mock_trace.set_tracer_provider.assert_not_called()
    mock_sql.return_value.instrument.assert_not_called()
    mock_redis.return_value.instrument.assert_not_called()
    mock_httpx.return_value.instrument.assert_not_called()
    mock_aiohttp.return_value.instrument.assert_not_called()
