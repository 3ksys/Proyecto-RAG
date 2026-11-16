"""Tests RED → GREEN para el span manual del job arq en _make_job_wrapper
(tareas 1.10/1.11).

Spec: auto-instrumentation requirement span-manual-arq-job-envuelve-cada-job
"""

from __future__ import annotations

import asyncio

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode


@pytest.fixture
def span_exporter():
    """TracerProvider de test con InMemorySpanExporter (SimpleSpanProcessor síncrono).

    Fuerza el reemplazo del provider global usando los internos de OTel para
    permitir múltiples tests con distintos exporters en el mismo proceso.
    """
    import opentelemetry.trace as _trace_module

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    # Guardar estado anterior
    old_provider = _trace_module._TRACER_PROVIDER  # type: ignore[attr-defined]
    old_proxy = _trace_module._PROXY_TRACER_PROVIDER  # type: ignore[attr-defined]
    old_set_once = _trace_module._TRACER_PROVIDER_SET_ONCE  # type: ignore[attr-defined]

    # Resetear el Once para permitir set_tracer_provider
    from opentelemetry.util._once import Once

    _trace_module._TRACER_PROVIDER_SET_ONCE = Once()  # type: ignore[attr-defined]
    _trace_module._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    _trace_module._PROXY_TRACER_PROVIDER = _trace_module.ProxyTracerProvider()  # type: ignore[attr-defined]

    trace.set_tracer_provider(provider)
    yield exporter

    # Restaurar
    _trace_module._TRACER_PROVIDER = old_provider  # type: ignore[attr-defined]
    _trace_module._PROXY_TRACER_PROVIDER = old_proxy  # type: ignore[attr-defined]
    _trace_module._TRACER_PROVIDER_SET_ONCE = old_set_once  # type: ignore[attr-defined]
    exporter.clear()


def _make_wrapper(fn, max_tries=4):
    """Importa _make_job_wrapper desde worker_settings."""
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import _make_job_wrapper

    return _make_job_wrapper(fn, max_tries)


# ---------------------------------------------------------------------------
# Test 1: el wrapper crea un span arq.job.<nombre>
# ---------------------------------------------------------------------------


def test_make_job_wrapper_creates_arq_job_span(span_exporter: InMemorySpanExporter) -> None:
    """El wrapper ejecuta el job y emite un span arq.job.<nombre>."""

    async def my_job(ctx, **kwargs):
        return "ok"

    wrapped = _make_wrapper(my_job)
    asyncio.run(wrapped({"job_id": "test-id", "job_try": 1}))

    spans = span_exporter.get_finished_spans()
    assert len(spans) >= 1
    span_names = [s.name for s in spans]
    assert "arq.job.my_job" in span_names, f"Esperado 'arq.job.my_job', encontrado: {span_names}"


# ---------------------------------------------------------------------------
# Test 2: atributos arq.job_id y arq.job_try
# ---------------------------------------------------------------------------


def test_arq_span_attributes_job_id_and_try(span_exporter: InMemorySpanExporter) -> None:
    """El span tiene arq.job_id y arq.job_try como atributos."""

    async def my_job(ctx, **kwargs):
        return "ok"

    wrapped = _make_wrapper(my_job)
    asyncio.run(wrapped({"job_id": "test-job-123", "job_try": 2}))

    spans = span_exporter.get_finished_spans()
    job_spans = [s for s in spans if s.name == "arq.job.my_job"]
    assert len(job_spans) == 1
    attrs = job_spans[0].attributes
    assert attrs is not None
    assert attrs.get("arq.job_id") == "test-job-123"
    assert attrs.get("arq.job_try") == 2


# ---------------------------------------------------------------------------
# Test 3: excepción → record_exception + re-raise
# ---------------------------------------------------------------------------


def test_arq_span_records_exception_and_reraises(span_exporter: InMemorySpanExporter) -> None:
    """Si el job falla, el span registra la excepción y la re-lanza."""

    async def failing_job(ctx, **kwargs):
        raise RuntimeError("fallo de prueba")

    wrapped = _make_wrapper(failing_job, max_tries=1)
    ctx = {"job_id": "fail-id", "job_try": 1}

    with pytest.raises(RuntimeError, match="fallo de prueba"):
        asyncio.run(wrapped(ctx))

    spans = span_exporter.get_finished_spans()
    job_spans = [s for s in spans if "failing_job" in s.name]
    assert len(job_spans) >= 1
    span = job_spans[0]

    # Verificar que el span tiene status ERROR o eventos de excepción
    has_exception_event = any(event.name == "exception" for event in span.events)
    has_error_status = span.status.status_code == StatusCode.ERROR
    assert has_exception_event or has_error_status, (
        "El span debe registrar la excepción (evento 'exception' o status ERROR)"
    )


# ---------------------------------------------------------------------------
# Test 3b: un reintento diferido (arq.Retry) NO es un span de error
# (resiliencia-throttling-embeddings)
# ---------------------------------------------------------------------------


def test_arq_span_marks_a_deferred_retry_without_error_status(
    span_exporter: InMemorySpanExporter,
) -> None:
    """arq's retry signal is an exception, but a deferred retry is not a failure.

    Painting it ERROR would turn the dashboard red exactly during the throttling
    incident this change addresses. The span carries the retry as attributes instead,
    the signal is still re-raised (arq needs it to re-enqueue) and no dead-letter is
    written on a non-final try.
    """
    from unittest.mock import AsyncMock

    from arq import Retry

    async def throttled_job(ctx, **kwargs):
        raise Retry(defer=120)

    redis = AsyncMock()
    redis.lrange = AsyncMock(return_value=[])
    wrapped = _make_wrapper(throttled_job, max_tries=4)
    ctx = {"job_id": "retry-id", "job_try": 1, "redis": redis}

    with pytest.raises(Retry):
        asyncio.run(wrapped(ctx))

    job_spans = [s for s in span_exporter.get_finished_spans() if s.name == "arq.job.throttled_job"]
    assert len(job_spans) == 1
    span = job_spans[0]
    assert span.status.status_code != StatusCode.ERROR
    assert not any(event.name == "exception" for event in span.events)
    attrs = span.attributes
    assert attrs is not None
    assert attrs.get("arq.job.retry_deferred") is True
    assert attrs.get("arq.job.retry_defer_seconds") == 120
    redis.rpush.assert_not_awaited()


def test_arq_span_marks_a_cancelled_job_as_error_without_dead_letter(
    span_exporter: InMemorySpanExporter,
) -> None:
    """job_timeout cancels the job with CancelledError (a BaseException): the span keeps
    its ERROR status and exception event, the cancellation propagates, and the wrapper
    never dead-letters it (arq owns the cancellation accounting)."""
    from unittest.mock import AsyncMock

    async def cancelled_job(ctx, **kwargs):
        raise asyncio.CancelledError()

    redis = AsyncMock()
    redis.lrange = AsyncMock(return_value=[])
    wrapped = _make_wrapper(cancelled_job, max_tries=1)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(wrapped({"job_id": "cancel-id", "job_try": 1, "redis": redis}))

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "arq.job.cancelled_job")
    assert span.status.status_code == StatusCode.ERROR
    assert any(event.name == "exception" for event in span.events)
    redis.rpush.assert_not_awaited()


# ---------------------------------------------------------------------------
# Test 4: no-op sin provider (OTEL_ENABLED=false)
# ---------------------------------------------------------------------------


def test_arq_span_is_noop_without_tracer_provider() -> None:
    """Sin TracerProvider registrado, el wrapper ejecuta el job sin errores OTel."""
    # No usamos el fixture span_exporter — NO hay provider real
    # Instalar un NoopTracerProvider para simular estado sin provider
    # (trace.get_tracer() devuelve un tracer no-op cuando no hay SDK provider)
    noop_provider = trace.NoOpTracerProvider()
    trace.set_tracer_provider(noop_provider)

    async def simple_job(ctx, **kwargs):
        return "noop-ok"

    wrapped = _make_wrapper(simple_job)
    result = asyncio.run(wrapped({"job_id": "noop-id", "job_try": 0}))
    assert result == "noop-ok"
