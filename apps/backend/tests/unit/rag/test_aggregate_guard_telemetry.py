"""Telemetry tests for the aggregate_guard node — tabular-aggregation-guard D5.

Spec: aggregate-query-guard §intent-and-source-format-are-recorded-as-telemetry

Asserts the four span attributes on `rag.aggregate_guard`:
  rag.source_formats          — sorted, comma-joined, closed vocabulary
  rag.tabular_source_present  — bool
  rag.guard_decision           — "decline" | "proceed"
  rag.guard_degraded           — bool, lookup-failure only

`rag.intent` already exists (query_analyzer.py:68, set on the `rag.query_analyzer`
span) and needs NO code change — asserted here too, on the FULL graph run, to pin
that it also carries "aggregate" (the one new enum value this change adds).

Local InMemorySpanExporter fixture — mirrors
tests/unit/observability/conftest.py's `span_exporter` fixture exactly (that
conftest is scoped to its own directory, not a sibling of tests/unit/rag/).
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.ports.llm_port import LLMPort, LLMResult
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.graph import build_graph
from tests.support.llm_stream import scripted_stream

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _reset_tracer_provider() -> None:
    trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]


@pytest.fixture
def span_exporter():
    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
    _reset_tracer_provider()


def _find_span(exporter: InMemorySpanExporter, name: str):
    spans = [s for s in exporter.get_finished_spans() if s.name == name]
    assert spans, f"No span named {name!r} was recorded. Recorded: " + str(
        [s.name for s in exporter.get_finished_spans()]
    )
    return spans[-1]


class _Reader:
    def __init__(self, content_types: dict[str, str]) -> None:
        self._content_types = content_types

    async def get_content_types(self, source_ids: Any) -> dict[str, str]:
        return self._content_types


def _chunk(source_id: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="c1",
        text="text",
        source_url="s3://b/d",
        chunk_index=0,
        score=0.9,
        source_id=source_id,
    )


async def _run_graph(*, intent: str, content_types: dict[str, str]) -> None:
    llm = AsyncMock(spec=LLMPort)
    llm.generate_tool = AsyncMock(return_value={"intent": intent, "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="answer"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[_chunk("src-1")])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=_Reader(content_types),
    )
    await graph.ainvoke({"question": "q", "collection_ids": ("p",), "org_id": "o", "top_k": 5})


@pytest.mark.asyncio
async def test_refused_aggregate_query_emits_guard_span_attributes(span_exporter) -> None:
    """A declined aggregate query emits all four guard-span attributes + rag.intent."""
    await _run_graph(intent="aggregate", content_types={"src-1": _XLSX_MIME})

    guard_span = _find_span(span_exporter, "rag.aggregate_guard")
    attrs = guard_span.attributes
    assert attrs["rag.source_formats"] == _XLSX_MIME
    assert attrs["rag.tabular_source_present"] is True
    assert attrs["rag.guard_decision"] == "decline"
    assert attrs["rag.guard_degraded"] is False

    analyzer_span = _find_span(span_exporter, "rag.query_analyzer")
    assert analyzer_span.attributes["rag.intent"] == "aggregate"


@pytest.mark.asyncio
async def test_ordinary_query_emits_intent_and_no_guard_decline(span_exporter) -> None:
    """An ordinary intent='query' request never runs the guard span at all — the
    port is called ONLY for intent='aggregate' (D2 zero cost), so no
    rag.aggregate_guard span is recorded; rag.intent still carries 'query'."""
    await _run_graph(intent="query", content_types={"src-1": _XLSX_MIME})

    analyzer_span = _find_span(span_exporter, "rag.query_analyzer")
    assert analyzer_span.attributes["rag.intent"] == "query"

    guard_spans = [s for s in span_exporter.get_finished_spans() if s.name == "rag.aggregate_guard"]
    assert guard_spans == [], "aggregate_guard node must not run for intent='query'"


@pytest.mark.asyncio
async def test_guard_degraded_attribute_true_only_on_lookup_failure(span_exporter) -> None:
    class _RaisingReader:
        async def get_content_types(self, source_ids: Any) -> dict[str, str]:
            raise RuntimeError("db down")

    llm = AsyncMock(spec=LLMPort)
    llm.generate_tool = AsyncMock(return_value={"intent": "aggregate", "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="answer"))
    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[_chunk("src-1")])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=_RaisingReader(),
    )
    result = await graph.ainvoke(
        {"question": "q", "collection_ids": ("p",), "org_id": "o", "top_k": 5}
    )

    guard_span = _find_span(span_exporter, "rag.aggregate_guard")
    assert guard_span.attributes["rag.guard_degraded"] is True
    assert guard_span.attributes["rag.guard_decision"] == "proceed"
    # Fail-open: the query still gets an answer, not a refusal.
    assert result["answer"] == "answer"

    # CRITICAL (post-apply 4R review): guard_degraded MUST survive into the
    # graph's FINAL state via ainvoke — langgraph silently filters any key a
    # node returns that is not declared in the RAGState schema. Before
    # `guard_degraded: bool` was added to RAGState, this key was silently
    # dropped: the span attribute was the ONLY surviving signal, and spans are
    # a no-op whenever otel_enabled=False (the Helm chart default and local;
    # dev exports traces since query-latency-baseline). This assertion is what makes that regression
    # impossible to reintroduce silently.
    assert result["guard_degraded"] is True, (
        "guard_degraded was dropped from the graph's final state — this means "
        "RAGState no longer declares it, and langgraph silently filtered the "
        "node's returned key. The span attribute is NOT a substitute: spans "
        "are a no-op with otel_enabled=False (chart default)."
    )


@pytest.mark.asyncio
async def test_guard_lookup_failure_is_logged(caplog) -> None:
    """A guard-degraded event MUST be logged — mirrors the retriever's _lexical_or_degrade
    best-effort-degradation precedent design explicitly cites as the pattern
    being reused, which does BOTH a span attribute AND a `_logger.warning`.

    Before this fix, `aggregate_guard.py` imported no logger at all: the
    `except Exception` swallowed the exception with zero operator-visible
    signal on any channel that survives with telemetry disabled (the dev
    default). This test is the CRITICAL post-apply-review fix's RED/GREEN gate.
    """
    import logging

    class _RaisingReader:
        async def get_content_types(self, source_ids: Any) -> dict[str, str]:
            raise RuntimeError("db down — logging regression test")

    llm = AsyncMock(spec=LLMPort)
    llm.generate_tool = AsyncMock(return_value={"intent": "aggregate", "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="answer"))
    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[_chunk("src-1")])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=_RaisingReader(),
    )

    with caplog.at_level(logging.WARNING, logger="mobeats_kb.rag.nodes.aggregate_guard"):
        await graph.ainvoke({"question": "q", "collection_ids": ("p",), "org_id": "o", "top_k": 5})

    warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warning_records, "aggregate_guard must log a WARNING when the port raises"
    assert any("db down — logging regression test" in r.getMessage() for r in warning_records), (
        f"Expected the original exception message in the log record. Got: "
        f"{[r.getMessage() for r in warning_records]}"
    )
