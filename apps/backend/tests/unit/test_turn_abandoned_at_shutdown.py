"""A turn the shutdown drain cancels is LOST -- and that loss is visible (RESILIENCE-002).

The producer tasks of both transports live in ``InFlightTurns``; the only thing
that cancels one is the lifespan drain, once the grace is spent. Such a turn
never reaches T2, so the only traces of it are a WARNING log and its
``rag.pipeline`` span, which MUST end (not leak) with the outcome ``shutdown``
on the stream transport. ``rag.stream.*`` stays stream-only (custom-spans-llm-rag):
the JSON turn ends its span with the error and the log, and no stream attribute.

The log is read from records at WARNING of the module's own logger, never
through a level-agnostic capture alone: a ``.warning`` mutated to ``.debug``
would leave production silent.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from mobeats_kb.ports.query_tuning_port import QueryTuning

_LOGGER = "mobeats_kb.api.query_turn"


@pytest.fixture
def spans() -> Iterator[Any]:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from tests.unit.observability.conftest import _reset_tracer_provider

    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    try:
        yield exporter
    finally:
        exporter.clear()
        _reset_tracer_provider()


def _hanging_turn(transport: str) -> Any:
    from mobeats_kb.api.query_turn import QueryTurn

    turn = QueryTurn(
        authorized=SimpleNamespace(claims=SimpleNamespace(org_id="org-1")),  # type: ignore[arg-type]
        rbac=None,  # type: ignore[arg-type]
        sm=None,  # type: ignore[arg-type]
        llm=None,  # type: ignore[arg-type]
        fast_llm=None,  # type: ignore[arg-type]
        embedding=None,  # type: ignore[arg-type]
        search=None,  # type: ignore[arg-type]
        tuning=QueryTuning(),
        transport=transport,  # type: ignore[arg-type]
    )

    async def _run(plan: Any, emit: Any = None) -> Any:
        await asyncio.Event().wait()  # generation that outlives the drain grace

    turn.run = _run  # type: ignore[method-assign]
    return turn


def _pipeline_span(exporter: Any) -> Any:
    finished = [s for s in exporter.get_finished_spans() if s.name == "rag.pipeline"]
    assert len(finished) == 1, "the abandoned turn's rag.pipeline MUST end, exactly once"
    return finished[0]


def _shutdown_warnings(caplog: pytest.LogCaptureFixture, transport: str) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == _LOGGER
        and r.levelno == logging.WARNING
        and "shutdown" in r.getMessage()
        and transport in r.getMessage()
    ]


@pytest.mark.asyncio
async def test_a_stream_turn_cancelled_by_the_drain_ends_its_span_with_outcome_shutdown(
    spans: Any, caplog: pytest.LogCaptureFixture
) -> None:
    from opentelemetry.trace import StatusCode

    from mobeats_kb.api.in_flight import InFlightTurns, TurnChannel
    from mobeats_kb.api.query_turn import produce_stream

    in_flight = InFlightTurns()
    in_flight.spawn(
        produce_stream(_hanging_turn("stream"), None, TurnChannel(), instance="/query/stream")  # type: ignore[arg-type]
    )
    await asyncio.sleep(0)

    with caplog.at_level(logging.DEBUG):
        await in_flight.drain(0.05)

    span = _pipeline_span(spans)
    assert span.attributes.get("rag.stream.outcome") == "shutdown"
    assert span.status.status_code == StatusCode.ERROR
    assert _shutdown_warnings(caplog, "stream"), "an abandoned turn MUST be logged"


@pytest.mark.asyncio
async def test_a_json_turn_cancelled_by_the_drain_is_logged_and_ends_its_span(
    spans: Any, caplog: pytest.LogCaptureFixture
) -> None:
    from opentelemetry.trace import StatusCode

    from mobeats_kb.api.in_flight import InFlightTurns
    from mobeats_kb.api.routers.query import _run_to_response

    in_flight = InFlightTurns()
    in_flight.spawn(_run_to_response(_hanging_turn("json"), None))  # type: ignore[arg-type]
    await asyncio.sleep(0)

    with caplog.at_level(logging.DEBUG):
        await in_flight.drain(0.05)

    span = _pipeline_span(spans)
    assert _shutdown_warnings(caplog, "json"), "an abandoned turn MUST be logged"
    assert span.status.status_code == StatusCode.ERROR
    assert not any(key.startswith("rag.stream.") for key in span.attributes or {})
