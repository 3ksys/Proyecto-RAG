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
  * un BLACKHOLE LOCAL: un servidor TCP del propio test que acepta la conexión y
    nunca responde, así que cada export cuelga hasta el deadline del exporter.

Por qué un blackhole local y no una IP no ruteable (``10.255.255.1``): esa IP
cuelga solo si la red la descarta en silencio. Un runner que la RECHAZA rápido
(ruta inexistente, firewall con reject) hace fallar el export al instante, y el
test de apagado pasaba sin que el deadline acotara nada — verde por la razón
equivocada (hallazgo RELIABILITY-003 del review). El servidor local cuelga igual
en cualquier máquina, y el test verifica que el exporter llegó a conectarse.

HALLAZGO ESPERADO, declarado de antemano: estos tests nacen verdes. El SDK no
conecta al construir el exporter (canal gRPC perezoso), exporta desde el hilo del
``BatchSpanProcessor`` y acota cada export por su deadline. Eso refuta la
hipótesis de ``values-local.yaml`` ("el exporter reintenta/bloquea y el api se
degrada hasta CrashLoop"). Su rojo se obtiene por mutación (tarea 2.4), no acá.
"""

from __future__ import annotations

import logging
import socket
import statistics
import threading
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any
from unittest.mock import patch

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from mobeats_kb.application.use_cases.query_knowledge import Completed
from tests.unit.observability.conftest import _reset_tracer_provider
from tests.unit.test_query_router_conversation import (
    _call_handler,
    _make_body,
    _RecordingRepo,
    _uc_result,
)

# Menos que ``max_export_batch_size`` (512): al apagar queda UN lote pendiente, y
# el apagado lo acota un solo deadline del exporter (spec otel-bootstrap).
_SPANS_TO_EMIT = 500
_EMISSION_BUDGET_S = 1.0
# Deadline del exporter (10 s, ``api/telemetry.py``) + 2 s de margen (spec).
_SHUTDOWN_BUDGET_S = 12.0
# Two pipelines (traces + logs), one pending batch each: 2 x (10 s + 2 s) (spec
# otel-bootstrap §export-de-logs-inalcanzable-no-degrada-api-ni-worker).
_BOTH_PROVIDERS_SHUTDOWN_BUDGET_S = 24.0
_LOGS_TO_EMIT = 500
_QUERY_REPETITIONS = 10
_QUERY_LATENCY_MARGIN_S = 0.1


def _closed_local_endpoint() -> str:
    """Un puerto local en el que nadie escucha: se reserva y se libera."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


class _SilentTcpServer:
    """Blackhole local y determinista: acepta conexiones TCP y nunca responde.

    El handshake HTTP/2 del cliente gRPC queda sin respuesta, así que el canal no
    llega a READY y cada export espera hasta su deadline. Las conexiones aceptadas
    se retienen abiertas (cerrarlas sería un rechazo, no un silencio).
    """

    def __init__(self) -> None:
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(16)
        self._listener.settimeout(0.1)
        self._accepted: list[socket.socket] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._accept_forever, daemon=True)
        self._thread.start()

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self._listener.getsockname()[1]}"

    @property
    def connections_accepted(self) -> int:
        return len(self._accepted)

    def _accept_forever(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            self._accepted.append(conn)

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)
        for conn in self._accepted:
            conn.close()
        self._listener.close()


@pytest.fixture
def silent_otlp_server() -> Iterator[_SilentTcpServer]:
    server = _SilentTcpServer()
    try:
        yield server
    finally:
        server.close()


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
    # The log pipeline is part of what is under test: without its handler on the
    # root logger, every log assertion below would pass vacuously.
    assert tel._LOG_HANDLER is not None
    assert tel._LOG_HANDLER in logging.getLogger().handlers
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


@pytest.mark.parametrize("unreachable", ["closed-port", "silent-server"])
@pytest.mark.usefixtures("_isolated_telemetry")
def test_span_emission_does_not_block_with_unreachable_otlp_endpoint(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest, unreachable: str
) -> None:
    """Abrir y cerrar 500 spans toma < 1 s aunque el exporter no tenga a quién hablar."""
    if unreachable == "closed-port":
        endpoint = _closed_local_endpoint()
    else:
        endpoint = request.getfixturevalue("silent_otlp_server").endpoint
    provider = _configure_real_pipeline(monkeypatch, endpoint)
    try:
        elapsed = _emit_spans(_SPANS_TO_EMIT)
        assert elapsed < _EMISSION_BUDGET_S, (
            f"{_SPANS_TO_EMIT} spans tardaron {elapsed:.3f}s: el camino del request "
            "quedó atado al export"
        )
    finally:
        provider.shutdown()


def _emit_logs(count: int) -> float:
    logger = logging.getLogger("mobeats_kb.test.otlp_export_resilience")
    started = time.perf_counter()
    for i in range(count):
        logger.warning("resilience probe %d", i)
    return time.perf_counter() - started


# Hard bound on the WHOLE emission, enforced by a join and not by measuring after the
# fact. A blocking pipeline (synchronous processor) ties every ``logger.warning`` to
# the exporter's 10 s deadline: 500 logs would take ~83 min before ``elapsed`` could
# be compared, so the test hung instead of failing (mutant observed in Fase 3,
# timeout rc=124). With the join, that mutant fails by assertion within seconds.
_EMISSION_JOIN_BOUND_S = 5.0


def _emit_logs_bounded(count: int, bound_s: float) -> tuple[float | None, BaseException | None]:
    """Emit ``count`` logs in a daemon thread; ``(None, None)`` if not done in ``bound_s``."""
    elapsed: list[float] = []
    raised: list[BaseException] = []

    def _run() -> None:
        try:
            elapsed.append(_emit_logs(count))
        except BaseException as exc:  # noqa: BLE001 - reported by the test
            raised.append(exc)

    worker = threading.Thread(target=_run, daemon=True)
    worker.start()
    worker.join(timeout=bound_s)
    return (elapsed[0] if elapsed else None), (raised[0] if raised else None)


@pytest.mark.parametrize("unreachable", ["closed-port", "silent-server"])
@pytest.mark.usefixtures("_isolated_telemetry")
def test_log_emission_does_not_block_with_unreachable_otlp_endpoint(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest, unreachable: str
) -> None:
    """500 ``WARNING`` logs take < 1 s and none raises, with nobody on the other side."""
    if unreachable == "closed-port":
        endpoint = _closed_local_endpoint()
    else:
        endpoint = request.getfixturevalue("silent_otlp_server").endpoint
    provider = _configure_real_pipeline(monkeypatch, endpoint)
    try:
        elapsed, raised = _emit_logs_bounded(_LOGS_TO_EMIT, _EMISSION_JOIN_BOUND_S)
        assert raised is None, f"logger.warning lanzó con el endpoint inalcanzable: {raised!r}"
        assert elapsed is not None, (
            f"{_LOGS_TO_EMIT} logs no terminaron en {_EMISSION_JOIN_BOUND_S}s: "
            "logger.warning quedó atado al export"
        )
        assert elapsed < _EMISSION_BUDGET_S, (
            f"{_LOGS_TO_EMIT} logs tardaron {elapsed:.3f}s: logger.warning quedó atado al export"
        )
    finally:
        provider.shutdown()


@pytest.mark.usefixtures("_isolated_telemetry")
def test_log_and_trace_provider_shutdown_is_bounded_with_unreachable_endpoint(
    monkeypatch: pytest.MonkeyPatch, silent_otlp_server: _SilentTcpServer
) -> None:
    """One pending batch of spans and one of logs to a silent server: both shut down < 24 s."""
    import mobeats_kb.api.telemetry as tel

    tracer_provider = _configure_real_pipeline(monkeypatch, silent_otlp_server.endpoint)
    logger_provider = tel._LOGGER_PROVIDER
    assert logger_provider is not None
    _emit_spans(_SPANS_TO_EMIT)
    _emit_logs(_LOGS_TO_EMIT)

    started = time.perf_counter()
    tracer_provider.shutdown()
    logger_provider.shutdown()
    elapsed = time.perf_counter() - started

    assert silent_otlp_server.connections_accepted >= 1, (
        "el exporter nunca llegó al servidor: el export no colgó y el test no midió el deadline"
    )
    assert elapsed < _BOTH_PROVIDERS_SHUTDOWN_BUDGET_S, f"shutdown tardó {elapsed:.1f}s"


@pytest.mark.usefixtures("_isolated_telemetry")
def test_provider_shutdown_is_bounded_with_unreachable_otlp_endpoint(
    monkeypatch: pytest.MonkeyPatch, silent_otlp_server: _SilentTcpServer
) -> None:
    """Con un lote pendiente hacia un servidor que nunca responde, ``shutdown()`` < 12 s.

    Lo acota el deadline explícito del exporter (10 s): sin él, el env hostil de
    ``_configure_real_pipeline`` (999 s) dejaría el apagado colgado hasta el join
    de 30 s del procesador.
    """
    provider = _configure_real_pipeline(monkeypatch, silent_otlp_server.endpoint)
    _emit_spans(_SPANS_TO_EMIT)

    started = time.perf_counter()
    provider.shutdown()
    elapsed = time.perf_counter() - started

    assert silent_otlp_server.connections_accepted >= 1, (
        "el exporter nunca llegó al servidor: el export no colgó y el test no midió el deadline"
    )
    assert elapsed < _SHUTDOWN_BUDGET_S, f"shutdown tardó {elapsed:.1f}s"


def test_sdk_caps_the_processor_shutdown_join_at_30_s() -> None:
    """Pin del peor caso que declara la spec: el SDK fija en 30 s el join del procesador.

    Con varios lotes pendientes el apagado encadena un deadline de 10 s por lote, y
    lo único que lo corta es ese join. ``BatchSpanProcessor.shutdown()`` no expone el
    valor, así que no se puede acotar sin tocar un atributo privado; si una
    actualización del SDK lo cambia, la spec queda mintiendo y este test lo dice.
    """
    import inspect

    from opentelemetry.sdk._shared_internal import BatchProcessor
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    join = inspect.signature(BatchProcessor.shutdown).parameters["timeout_millis"]
    assert join.default == 30_000
    assert list(inspect.signature(BatchSpanProcessor.shutdown).parameters) == ["self"]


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

    async def stream(self, **kwargs: Any) -> AsyncIterator[Completed]:
        # The turn orchestrator consumes `stream()` for /query too (T0/T1/T2, D4).
        tracer = trace.get_tracer("test.otlp_export_resilience")
        with tracer.start_as_current_span("rag.pipeline"):
            # Exercises the log export path on every request too.
            logging.getLogger("mobeats_kb.test.otlp_export_resilience").warning("query probe")
            for name in ("rag.query_analyzer", "rag.embedder", "rag.retriever", "rag.generator"):
                with tracer.start_as_current_span(name):
                    pass
        yield Completed(_uc_result())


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
