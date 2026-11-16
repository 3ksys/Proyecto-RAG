"""Fixtures compartidos para tests de observabilidad (B7 F1).

Provee el fixture ``span_exporter`` que instala un TracerProvider de test
con SimpleSpanProcessor (síncrono) + InMemorySpanExporter, de modo que
los asserts son inmediatos sin esperar flush del BatchSpanProcessor real.

Nota de aislamiento: OTel no permite set_tracer_provider más de una vez
por proceso (emite warning y descarta). El fixture resetea el proveedor
global interno (_TRACER_PROVIDER) antes de cada test para garantizar
aislamiento completo entre tests.
"""

from __future__ import annotations

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


def _reset_tracer_provider() -> None:
    """Resetea el provider global de OTel para permitir instalar uno nuevo.

    OTel protege set_tracer_provider con el objeto ``_TRACER_PROVIDER_SET_ONCE``
    (opentelemetry.util._once.Once); reseteamos su flag ``_done`` para garantizar
    aislamiento completo entre tests sin warnings de override.

    NO se resetea ``_PROXY_TRACER_PROVIDER`` (el proxy por defecto que OTel usa
    cuando ningún provider fue instalado) — sin él, ``trace.get_tracer()`` falla
    con AttributeError en tests que no usan el fixture.
    """
    from opentelemetry import trace as _trace

    _trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    # La protección está en el objeto Once — resetear _done permite re-instalar
    _trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]


@pytest.fixture(autouse=True)
def _detach_otel_log_pipeline():
    """Remove the OTLP log handler a test's ``configure_otel`` left on the ROOT logger.

    The handler outlives the test (the root logger is process-wide); without this
    teardown it would keep exporting every later test's records to whatever
    endpoint that test configured.
    """
    yield
    from mobeats_kb.api.telemetry import _reset_otel_logs_for_tests

    _reset_otel_logs_for_tests()


@pytest.fixture
def span_exporter():
    """InMemorySpanExporter con TracerProvider de test (SimpleSpanProcessor síncrono).

    Instala el provider globalmente para que los tracers obtenidos con
    ``trace.get_tracer(...)`` en el código de producción emitan spans al
    exporter de test.  Limpia el exporter y resetea el provider al final
    del test para evitar contaminación de estado global.
    """
    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
    _reset_tracer_provider()
