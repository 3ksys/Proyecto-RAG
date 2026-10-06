"""Un endpoint OTLP inalcanzable no degrada la API (query-latency-baseline, unidad A).

Spec: otel-bootstrap §export-otlp-inalcanzable-no-degrada-la-api y el pin de
§configure-otel-construye-provider-y-resource-cuando-enabled (http:// => gRPC sin TLS).

Estos tests usan el pipeline de export REAL que construye ``configure_otel``
(``TracerProvider`` + ``BatchSpanProcessor`` + ``OTLPSpanExporter``), no el
``span_exporter`` en memoria del conftest: lo que se pone a prueba es justamente
qué hace el exporter real cuando no hay nadie del otro lado.

Dos destinos inalcanzables, porque fallan distinto:
  * un puerto local CERRADO: la conexión se rechaza al instante (UNAVAILABLE) y
    el exporter reintenta con backoff hasta su deadline;
  * una IP BLACKHOLE (``10.255.255.1``, no ruteable): los paquetes se descartan
    en silencio y cada intento cuelga hasta el deadline del exporter.

HALLAZGO ESPERADO, declarado de antemano: estos tests nacen verdes. El SDK no
conecta al construir el exporter (canal gRPC perezoso), exporta desde el hilo del
``BatchSpanProcessor`` y acota cada export por su deadline. Eso refuta la
hipótesis de ``values-local.yaml`` ("el exporter reintenta/bloquea y el api se
degrada hasta CrashLoop"). Su rojo se obtiene por mutación (tarea 2.4), no acá.
"""

from __future__ import annotations

import socket
import statistics
import time
from collections.abc import Iterator
from typing import Any
from unittest.mock import patch

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from tests.unit.observability.conftest import _reset_tracer_provider
from tests.unit.test_query_router_conversation import (
    _call_handler,
    _make_body,
    _RecordingRepo,
    _uc_result,
)

_BLACKHOLE_ENDPOINT = "http://10.255.255.1:4317"
_SPANS_TO_EMIT = 500
_EMISSION_BUDGET_S = 1.0
# Deadline del exporter (10 s, ``api/telemetry.py``) + 2 s de margen (spec).
_SHUTDOWN_BUDGET_S = 12.0
_QUERY_REPETITIONS = 10
_QUERY_LATENCY_MARGIN_S = 0.1


def _closed_local_endpoint() -> str:
    """Un puerto local en el que nadie escucha: se reserva y se libera."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def _configure_real_pipeline(monkeypatch: pytest.MonkeyPatch, endpoint: str) -> TracerProvider:
    """Corre ``configure_otel`` real hacia ``endpoint`` y devuelve el provider que registró.

    El provider se captura espiando ``trace.set_tracer_provider`` (el wrapper
    llama al original, así que el provider queda instalado globalmente). La
    auto-instrumentación se saltea: instrumentaría los engines reales de Postgres
    y no tiene nada que ver con el export.
    """
    import mobeats_kb.api.telemetry as tel
    from mobeats_kb.api.settings import get_settings

    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", endpoint)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_INSECURE", raising=False)
    # Entorno hostil a propósito: el deadline del export lo fija ``api/telemetry.py``
    # (10 s explícitos), no el env. Sin ese valor explícito, este env haría que el
    # apagado esperara el join de 30 s del ``BatchSpanProcessor``.
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TIMEOUT", "999")
    get_settings.cache_clear()
    tel._CONFIGURED = False
    _reset_tracer_provider()

    captured: list[TracerProvider] = []
    real_set = trace.set_tracer_provider

    def _spy(provider: TracerProvider) -> None:
        captured.append(provider)
        real_set(provider)

    with (
        patch("opentelemetry.trace.set_tracer_provider", side_effect=_spy),
        patch.object(tel, "_install_auto_instrumentation"),
    ):
        tel.configure_otel()

    assert len(captured) == 1, "configure_otel debía registrar exactamente un provider"
    return captured[0]


@pytest.fixture
def _isolated_telemetry(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Deja ``_CONFIGURED``, Settings y el provider global como estaban."""
    import mobeats_kb.api.telemetry as tel
    from mobeats_kb.api.settings import get_settings

    yield
    tel._CONFIGURED = False
    _reset_tracer_provider()
    get_settings.cache_clear()


def _emit_spans(count: int) -> float:
    tracer = trace.get_tracer("test.otlp_export_resilience")
    started = time.perf_counter()
    for i in range(count):
        with tracer.start_as_current_span("resilience.probe") as span:
            span.set_attribute("probe.index", i)
    return time.perf_counter() - started


@pytest.mark.parametrize(
    "endpoint_factory",
    [_closed_local_endpoint, lambda: _BLACKHOLE_ENDPOINT],
    ids=["closed-port", "blackhole-ip"],
)
@pytest.mark.usefixtures("_isolated_telemetry")
def test_span_emission_does_not_block_with_unreachable_otlp_endpoint(
    monkeypatch: pytest.MonkeyPatch, endpoint_factory: Any
) -> None:
    """Abrir y cerrar 500 spans toma < 1 s aunque el exporter no tenga a quién hablar."""
    provider = _configure_real_pipeline(monkeypatch, endpoint_factory())
    try:
        elapsed = _emit_spans(_SPANS_TO_EMIT)
        assert elapsed < _EMISSION_BUDGET_S, (
            f"{_SPANS_TO_EMIT} spans tardaron {elapsed:.3f}s: el camino del request "
            "quedó atado al export"
        )
    finally:
        provider.shutdown()


@pytest.mark.usefixtures("_isolated_telemetry")
def test_provider_shutdown_is_bounded_with_unreachable_otlp_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con spans pendientes hacia una IP blackhole, ``shutdown()`` retorna en < 12 s."""
    provider = _configure_real_pipeline(monkeypatch, _BLACKHOLE_ENDPOINT)
    _emit_spans(_SPANS_TO_EMIT)

    started = time.perf_counter()
    provider.shutdown()
    elapsed = time.perf_counter() - started

    assert elapsed < _SHUTDOWN_BUDGET_S, f"shutdown tardó {elapsed:.1f}s"


@pytest.mark.usefixtures("_isolated_telemetry")
def test_otlp_exporter_treats_http_endpoint_as_insecure_grpc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``http://`` exporta por gRPC sin TLS. Pin contra un cambio del SDK: nace verde.

    El SDK deriva ``insecure`` del esquema del endpoint. Se espía la construcción
    del exporter REAL para leer el transporte que eligió; el canal es perezoso, así
    que construirlo no abre ninguna conexión a signoz-dev.
    """
    import mobeats_kb.api.telemetry as tel

    real_exporter_cls = tel.OTLPSpanExporter
    built: list[Any] = []

    def _build(**kwargs: Any) -> Any:
        exporter = real_exporter_cls(**kwargs)
        built.append(exporter)
        return exporter

    with patch.object(tel, "OTLPSpanExporter", side_effect=_build):
        provider = _configure_real_pipeline(monkeypatch, "http://signoz-dev.mobeats.io:4317")
    try:
        assert len(built) == 1
        assert built[0]._insecure is True
    finally:
        provider.shutdown()


class _SpanEmittingUseCase:
    """Use case falso que emite un árbol de spans como el pipeline RAG real.

    Sin spans, el test de ``/query`` no ejercitaría el export: el handler en sí no
    abre ninguno fuera de la auto-instrumentación de FastAPI.
    """

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        tracer = trace.get_tracer("test.otlp_export_resilience")
        with tracer.start_as_current_span("rag.pipeline"):
            for name in ("rag.query_analyzer", "rag.embedder", "rag.retriever", "rag.generator"):
                with tracer.start_as_current_span(name):
                    pass
        return _uc_result()


async def _post_query_n_times(n: int) -> tuple[list[dict[str, Any]], list[float]]:
    bodies: list[dict[str, Any]] = []
    latencies: list[float] = []
    for _ in range(n):
        calls: list[str] = []
        started = time.perf_counter()
        response = await _call_handler(
            calls=calls,
            body=_make_body(),
            uc=_SpanEmittingUseCase(),
            repo=_RecordingRepo(calls),
        )
        latencies.append(time.perf_counter() - started)
        bodies.append(response.model_dump())
    return bodies, latencies


@pytest.mark.usefixtures("_isolated_telemetry")
async def test_post_query_answers_normally_with_unreachable_otlp_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mismo body que con OTel apagado, y la mediana no sube más de 100 ms."""
    _reset_tracer_provider()
    off_bodies, off_latencies = await _post_query_n_times(_QUERY_REPETITIONS)

    provider = _configure_real_pipeline(monkeypatch, _closed_local_endpoint())
    try:
        on_bodies, on_latencies = await _post_query_n_times(_QUERY_REPETITIONS)
    finally:
        provider.shutdown()

    assert on_bodies == off_bodies
    assert all(body["status"] == "ok" for body in on_bodies)
    off_median = statistics.median(off_latencies)
    on_median = statistics.median(on_latencies)
    assert on_median <= off_median + _QUERY_LATENCY_MARGIN_S, (
        f"mediana con export inalcanzable {on_median:.3f}s contra {off_median:.3f}s apagado"
    )
