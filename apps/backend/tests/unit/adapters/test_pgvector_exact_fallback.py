"""Unit tests: ``PgVectorRetrievalAdapter`` exact-scan fallback and its span attribute.

Spec: semantic-retrieval §semantic-search-retorna-el-top-k-real-dentro-del-scope
      (change busqueda-semantica-fallback-exacto)

WHY. The HNSW index yields ~ef_search candidates and the collection filter runs
AFTER it, so a narrow scope can get 0 or a partial set of rows. The adapter then
re-runs an EXACT query. These tests pin WHEN that second query runs and that the
current span says so (``rag.semantic_exact_fallback``), with a scripted
connection: no database, so the behaviour is isolated from the planner. The real
planner behaviour is covered by the integration test of the same change.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
    _SQL_SEMANTIC_SEARCH,
    _SQL_SEMANTIC_SEARCH_EXACT,
    PgVectorRetrievalAdapter,
)

_ATTR = "rag.semantic_exact_fallback"
_COL = str(uuid.uuid4())


def _reset_tracer_provider() -> None:
    trace._TRACER_PROVIDER = None
    trace._TRACER_PROVIDER_SET_ONCE._done = False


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


def _row(n: int) -> tuple[Any, ...]:
    return (uuid.uuid4(), f"t{n}", "u", n, uuid.uuid4(), 0.9 - n / 100, uuid.UUID(_COL))


class _Result:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


class _ScriptedConn:
    """Returns one scripted row set per ``execute`` call and records the statements."""

    def __init__(self, *row_sets: list[tuple[Any, ...]]) -> None:
        self._row_sets = list(row_sets)
        self.statements: list[Any] = []
        self.params: list[dict[str, Any]] = []

    async def execute(self, statement: Any, params: dict[str, Any]) -> _Result:
        self.statements.append(statement)
        self.params.append(params)
        return _Result(self._row_sets.pop(0))


async def _search(
    conn: _ScriptedConn, scope: tuple[str, ...], top_k: int, exporter: InMemorySpanExporter
) -> Any:
    adapter = PgVectorRetrievalAdapter(conn)  # type: ignore[arg-type]
    tracer = trace.get_tracer("test")
    with tracer.start_as_current_span("rag.semantic_search"):
        results = await adapter.semantic_search([0.1, 0.2], scope, top_k=top_k)
    span = next(s for s in exporter.get_finished_spans() if s.name == "rag.semantic_search")
    return results, span


@pytest.mark.asyncio
async def test_partial_hnsw_result_reruns_exact_query_and_returns_its_rows(
    span_exporter: InMemorySpanExporter,
) -> None:
    exact_rows = [_row(i) for i in range(5)]
    conn = _ScriptedConn([_row(99)], exact_rows)

    results, span = await _search(conn, (_COL,), 5, span_exporter)

    assert len(conn.statements) == 2, "a short HNSW result MUST trigger exactly one exact query"
    assert conn.statements[0] is _SQL_SEMANTIC_SEARCH, "the index query MUST run first"
    assert conn.statements[1] is _SQL_SEMANTIC_SEARCH_EXACT, "the rerun MUST be the exact query"
    assert conn.params[1] == conn.params[0], (
        "the exact query MUST bind the same vector, scope and k"
    )
    assert [r.text for r in results] == [f"t{i}" for i in range(5)], (
        "the exact result set supersedes the partial HNSW one"
    )
    assert span.attributes[_ATTR] is True


@pytest.mark.asyncio
async def test_full_hnsw_result_does_not_rerun(span_exporter: InMemorySpanExporter) -> None:
    conn = _ScriptedConn([_row(i) for i in range(5)])

    results, span = await _search(conn, (_COL,), 5, span_exporter)

    assert len(conn.statements) == 1, "a full top_k from HNSW MUST NOT run a second query"
    assert len(results) == 5
    assert span.attributes[_ATTR] is False


@pytest.mark.asyncio
async def test_empty_scope_returns_empty_without_exact_fallback(
    span_exporter: InMemorySpanExporter,
) -> None:
    conn = _ScriptedConn([], [_row(1)])

    results, span = await _search(conn, (), 5, span_exporter)

    assert results == []
    assert len(conn.statements) == 1, "an empty scope MUST NOT trigger the exact query"
    assert span.attributes[_ATTR] is False
