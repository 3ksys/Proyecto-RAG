"""Graph-level guarantees of the ``inventory`` intent that are not wiring details.

Spec: aggregate-query-guard §aggregate-intent-is-a-fourth-classifiable-value,
client-document-inventory §kill-switch-del-intent-de-inventario,
custom-spans-llm-rag §ruteo-condicional-generator-vs-validator-exclusivo.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.ports.client_inventory_port import (
    ClientInventoryReaderPort,
    InventoryClient,
    InventoryDocument,
    InventoryResult,
)
from mobeats_kb.ports.llm_port import LLMResult
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.graph import build_graph
from tests.support.llm_stream import scripted_stream

_STATE = {"question": "q", "collection_ids": ("c1", "c2"), "org_id": "o", "top_k": 5}


def _reset_tracer_provider() -> None:
    trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]


@pytest.fixture
def span_exporter():  # type: ignore[no-untyped-def]
    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
    _reset_tracer_provider()


class _Reader(ClientInventoryReaderPort):
    def __init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], str | None]] = []

    async def read(self, collection_ids: Any, client_mention: str | None) -> InventoryResult:
        self.calls.append((tuple(collection_ids), client_mention))
        doc = InventoryDocument(source_id="s1", name="BRD.pdf", collection_id="c1")
        return InventoryResult(
            clients=(InventoryClient(client_id="k", canonical_name="Ripio", documents=(doc,)),),
            catalog_incomplete=False,
        )


class _FormatReaderSpy:
    def __init__(self) -> None:
        self.calls = 0

    async def get_content_types(self, source_ids: Any) -> dict[str, str]:
        self.calls += 1
        return {}


def _graph(
    *, enabled: bool, reader: _Reader, format_reader: _FormatReaderSpy | None = None
) -> tuple[Any, AsyncMock]:
    async def _generate_tool(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {"intent": "inventory", "filters": {}}

    llm = AsyncMock()
    llm.generate_tool = AsyncMock(side_effect=_generate_tool)
    llm.stream_with_usage = scripted_stream(LLMResult(text="generator answer"))
    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=Embedding(values=(0.1,) * 8))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(
        return_value=[
            RetrievedChunk(chunk_id="c", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
        ]
    )
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])
    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=format_reader,
        aggregate_guard_enabled=True,
        client_inventory_reader=reader,
        inventory_enabled=enabled,
    )
    return graph, llm


@pytest.mark.asyncio
async def test_client_inventory_node_reads_exactly_the_turn_collections() -> None:
    reader = _Reader()

    graph, _ = _graph(enabled=True, reader=reader)
    await graph.ainvoke(dict(_STATE))

    assert reader.calls == [(("c1", "c2"), None)]


@pytest.mark.asyncio
async def test_inventory_intent_never_reaches_the_aggregate_guard() -> None:
    reader = _Reader()
    format_reader = _FormatReaderSpy()
    graph, _ = _graph(enabled=True, reader=reader, format_reader=format_reader)

    result = await graph.ainvoke(dict(_STATE))

    assert format_reader.calls == 0
    assert "guard_decision" not in result
    assert len(reader.calls) == 1


@pytest.mark.asyncio
async def test_inventory_kill_switch_routes_to_the_generator() -> None:
    reader = _Reader()
    format_reader = _FormatReaderSpy()
    graph, llm = _graph(enabled=False, reader=reader, format_reader=format_reader)

    result = await graph.ainvoke(dict(_STATE))

    assert result["answer"] == "generator answer"
    assert reader.calls == []
    # Off means "as today": it is not diverted through the aggregate guard either.
    assert format_reader.calls == 0
    llm.stream_with_usage.assert_called_once()


@pytest.mark.asyncio
async def test_inventory_intent_produces_client_inventory_span_only(
    span_exporter: InMemorySpanExporter,
) -> None:
    graph, _ = _graph(enabled=True, reader=_Reader())
    await graph.ainvoke(dict(_STATE))

    names = {s.name for s in span_exporter.get_finished_spans()}
    assert "rag.client_inventory" in names
    assert "rag.generator" not in names
    assert "rag.validator" not in names
    assert "rag.aggregate_guard" not in names
