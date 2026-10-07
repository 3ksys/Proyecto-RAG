"""Unit tests: ``rag.lexical_search`` carries the server-side ``took`` of OpenSearch.

Spec: custom-spans-llm-rag §lexical-search-expone-el-took-del-servidor
      (paralelo-retrieval-y-conteo-fuentes)

WHY. ``rag.lexical_search`` measured 2.29 s in signoz-dev against 11 ms for
pgvector. The span duration mixes the server's BM25 time with connection, TLS
and SigV4 (aiohttp sends ``Connection: close``). ``took`` is the server's own
number, so the difference between the two is the client-side cost.

The attribute is set by the adapter on the CURRENT span (the retriever opens
``rag.lexical_search`` around the call), only after the call succeeded: a
degraded lexical branch MUST NOT carry it, and a missing ``took`` MUST NOT be
reported as ``0``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    COLLECTION_FILTER_FIELD,
    OpenSearchSearchAdapter,
)
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.nodes.retriever import make_retriever

_TOOK_ATTR = "opensearch.took_ms"
_INDEX = "mobeats-kb-chunks"

_PRE_RENAME_MAPPING: dict[str, Any] = {
    _INDEX: {"mappings": {"properties": {"text": {"type": "text"}, "project_id": {}}}}
}


def _hit(chunk_id: str) -> dict[str, Any]:
    return {"_id": chunk_id, "_source": {"text": "algo", "org_id": "org-1"}}


def _reset_tracer_provider() -> None:
    # Same reset as tests/unit/observability/conftest.py: OTel installs a
    # provider only once per process unless the Once guard is cleared.
    trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]


@pytest.fixture
def span_exporter() -> Iterator[InMemorySpanExporter]:
    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
    _reset_tracer_provider()


def _adapter(
    *,
    response: dict[str, Any] | None = None,
    search_error: Exception | None = None,
    mapping: dict[str, Any] | None = None,
) -> OpenSearchSearchAdapter:
    client = MagicMock()
    if search_error is not None:
        client.search = AsyncMock(side_effect=search_error)
    else:
        client.search = AsyncMock(return_value=response)
    client.indices = MagicMock()
    client.indices.get_mapping = AsyncMock(return_value=mapping or {})
    adapter = OpenSearchSearchAdapter.__new__(OpenSearchSearchAdapter)
    adapter._client = client  # noqa: SLF001 - deliberate: no network in a unit test
    adapter._ensured_indices = set()  # noqa: SLF001
    adapter._read_path_verified_indices = set()  # noqa: SLF001
    return adapter


async def _run_retriever(search: OpenSearchSearchAdapter) -> dict[str, Any]:
    embedding = MagicMock()
    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(
        return_value=[
            RetrievedChunk(chunk_id="c1", text="t", source_url="s3://b/d", chunk_index=0, score=0.9)
        ]
    )
    node = make_retriever(embedding=embedding, retrieval=retrieval, search=search)
    return await node(
        {  # type: ignore[typeddict-item]
            "question": "q",
            "query_embedding": (0.1,) * 8,
            "collection_ids": ("col-1",),
            "org_id": "org-1",
            "top_k": 5,
        }
    )


def _lexical_span(exporter: InMemorySpanExporter) -> Any:
    spans = [s for s in exporter.get_finished_spans() if s.name == "rag.lexical_search"]
    assert len(spans) == 1, [s.name for s in exporter.get_finished_spans()]
    return spans[0]


@pytest.mark.asyncio
async def test_lexical_search_span_carries_opensearch_took_ms(
    span_exporter: InMemorySpanExporter,
) -> None:
    adapter = _adapter(response={"took": 1873, "hits": {"hits": [_hit("a"), _hit("b")]}})

    result = await _run_retriever(adapter)

    assert len(result["lexical_hits"]) == 2
    span = _lexical_span(span_exporter)
    assert span.attributes[_TOOK_ATTR] == 1873
    assert span.attributes["rag.hits_count"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("cause", ["client-error", "stale-index"])
async def test_lexical_search_span_has_no_took_when_lexical_degrades(
    span_exporter: InMemorySpanExporter, cause: str
) -> None:
    """The stale-index response DOES carry a ``took``: the attribute must still be
    absent, because the call ends in ``StaleSearchIndexError`` after reading it."""
    if cause == "client-error":
        adapter = _adapter(search_error=ConnectionError("opensearch unreachable"))
    else:
        adapter = _adapter(response={"took": 7, "hits": {"hits": []}}, mapping=_PRE_RENAME_MAPPING)

    result = await _run_retriever(adapter)

    assert result["lexical_hits"] == []
    retriever_span = next(
        s for s in span_exporter.get_finished_spans() if s.name == "rag.retriever"
    )
    assert retriever_span.attributes["rag.lexical_degraded"] is True
    assert _TOOK_ATTR not in _lexical_span(span_exporter).attributes


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        {"hits": {"hits": [{"_id": "a", "_source": {"text": "x"}}]}},
        {"took": "12", "hits": {"hits": [{"_id": "a", "_source": {"text": "x"}}]}},
    ],
    ids=["no-took", "non-int-took"],
)
async def test_lexical_search_without_took_sets_no_attribute(
    span_exporter: InMemorySpanExporter, response: dict[str, Any]
) -> None:
    adapter = _adapter(response=response)

    with trace.get_tracer(__name__).start_as_current_span("outer") as outer:
        hits = await adapter.lexical_search(
            _INDEX, "q", filters={"org_id": "org-1", COLLECTION_FILTER_FIELD: ["col-1"]}
        )

    assert hits == [{"text": "x", "id": "a"}]
    assert outer.is_recording() is False  # ended, and exported below
    exported = next(s for s in span_exporter.get_finished_spans() if s.name == "outer")
    assert _TOOK_ATTR not in exported.attributes
