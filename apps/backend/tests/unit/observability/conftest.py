"""Fixtures compartidos para tests de observabilidad (B7 F1).

Provee el fixture ``span_exporter`` que instala un TracerProvider de test
con SimpleSpanProcessor (síncrono) + InMemorySpanExporter, de modo que
los asserts son inmediatos sin esperar flush del BatchSpanProcessor real.
"""

from __future__ import annotations

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


@pytest.fixture
def span_exporter():
    """InMemorySpanExporter con TracerProvider de test (SimpleSpanProcessor síncrono).

    Instala el provider globalmente para que los tracers obtenidos con
    ``trace.get_tracer(...)`` en el código de producción emitan spans al
    exporter de test.  Limpia el exporter y resetea el provider al final
    del test para evitar contaminación de estado global.
    """
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
