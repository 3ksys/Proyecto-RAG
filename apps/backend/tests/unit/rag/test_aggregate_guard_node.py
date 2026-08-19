"""Unit tests for the aggregate_guard RAG node — tabular-aggregation-guard (D2, D3).

Strict TDD RED cycle: tests written BEFORE the implementation.

Node contract (design D2/D3):
  - Calls SourceFormatReaderPort.get_content_types ONLY when intent == "aggregate"
    (zero cost/regression risk on every other query).
  - Decision: "decline" iff intent == "aggregate" AND at least one resolved
    content_type is in TABULAR_CONTENT_TYPES; else "proceed".
  - Unknown/missing content_type -> "proceed" (fail-open by omission).
  - Port raising ANY exception -> "proceed" AND rag.guard_degraded=True — a guard
    failure must NEVER manufacture a refusal (D3 fail-open).

No DB. SourceFormatReaderPort is faked (a plain object with an async
get_content_types coroutine) — no real adapter, no Docker.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.tabular_formats import TABULAR_CONTENT_TYPES

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _chunk(chunk_id: str, source_id: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        text=f"text {chunk_id}",
        source_url=f"https://example.com/{chunk_id}",
        chunk_index=0,
        score=0.9,
        source_id=source_id,
    )


class _FakeSourceFormatReader:
    """Fake SourceFormatReaderPort — returns a fixed dict or raises."""

    def __init__(
        self,
        content_types: dict[str, str] | None = None,
        raise_error: Exception | None = None,
    ) -> None:
        self._content_types = content_types or {}
        self._raise_error = raise_error
        self.called_with: list[str] | None = None

    async def get_content_types(self, source_ids: Any) -> dict[str, str]:
        self.called_with = list(source_ids)
        if self._raise_error is not None:
            raise self._raise_error
        return self._content_types


_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ===========================================================================
# Requirement: refusal-requires-the-tabular-source-conjunction
# ===========================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("content_type", sorted(TABULAR_CONTENT_TYPES))
async def test_guard_declines_when_aggregate_intent_and_tabular_source(content_type: str) -> None:
    """aggregate + tabular content_type -> guard_decision='decline'.

    Parametrized over EVERY member of TABULAR_CONTENT_TYPES (spec csv-parser
    scenario 12's decline half — ingest-csv-source-type post-apply-review
    addendum) rather than hardcoding a single MIME: the guard's decline path
    is a generic set-membership check, so this is the one place that
    verifies it end-to-end for CSV specifically, not just XLSX — and the
    next tabular format added is covered automatically, without anyone
    needing to remember to add a case.
    """
    from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard

    chunk = _chunk("c1", "src-1")
    reader = _FakeSourceFormatReader(content_types={"src-1": content_type})
    guard = make_aggregate_guard(reader)

    state: dict[str, Any] = {"intent": "aggregate", "reranked_chunks": [chunk]}
    result = await guard(state)  # type: ignore[arg-type]

    assert result["guard_decision"] == "decline"
    assert reader.called_with == ["src-1"]


@pytest.mark.asyncio
async def test_guard_proceeds_when_aggregate_intent_and_non_tabular_source() -> None:
    """aggregate + non-tabular content_type -> 'proceed' (recorded exposure, not fixed here)."""
    from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard

    chunk = _chunk("c1", "src-1")
    reader = _FakeSourceFormatReader(content_types={"src-1": "text/plain"})
    guard = make_aggregate_guard(reader)

    state: dict[str, Any] = {"intent": "aggregate", "reranked_chunks": [chunk]}
    result = await guard(state)  # type: ignore[arg-type]

    assert result["guard_decision"] == "proceed"


@pytest.mark.asyncio
async def test_guard_proceeds_when_content_type_unknown_or_missing() -> None:
    """A source_id absent from the port's result -> unknown -> 'proceed' (fail-open)."""
    from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard

    chunk = _chunk("c1", "src-unresolvable")
    reader = _FakeSourceFormatReader(content_types={})  # nothing resolved
    guard = make_aggregate_guard(reader)

    state: dict[str, Any] = {"intent": "aggregate", "reranked_chunks": [chunk]}
    result = await guard(state)  # type: ignore[arg-type]

    assert result["guard_decision"] == "proceed"


# ===========================================================================
# Requirement: D3 fail-open — a guard failure must NEVER manufacture a refusal
# ===========================================================================


@pytest.mark.asyncio
async def test_guard_proceeds_and_flags_degraded_when_port_raises() -> None:
    """Port raising ANY exception -> 'proceed' AND rag.guard_degraded=True.

    This is the single most important guard invariant — a lookup failure must
    never manufacture a refusal (adversarial review: over-refusal is the
    highest-severity risk this change is built to avoid).
    """
    from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard

    chunk = _chunk("c1", "src-1")
    reader = _FakeSourceFormatReader(raise_error=RuntimeError("connection lost"))
    guard = make_aggregate_guard(reader)

    state: dict[str, Any] = {"intent": "aggregate", "reranked_chunks": [chunk]}
    result = await guard(state)  # type: ignore[arg-type]

    assert result["guard_decision"] == "proceed"
    assert result["guard_degraded"] is True


@pytest.mark.asyncio
async def test_guard_not_degraded_on_the_ordinary_decline_path() -> None:
    """guard_degraded is False (not merely absent/omitted) on a normal decline."""
    from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard

    chunk = _chunk("c1", "src-1")
    reader = _FakeSourceFormatReader(content_types={"src-1": _XLSX_MIME})
    guard = make_aggregate_guard(reader)

    state: dict[str, Any] = {"intent": "aggregate", "reranked_chunks": [chunk]}
    result = await guard(state)  # type: ignore[arg-type]

    assert result["guard_degraded"] is False


# ===========================================================================
# Requirement: the port is called ONLY when intent == "aggregate" (D2, zero cost)
# ===========================================================================


@pytest.mark.asyncio
async def test_guard_does_not_call_port_when_intent_is_not_aggregate() -> None:
    """intent='query' -> the format-reader port is NEVER called (zero cost/risk)."""
    from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard

    chunk = _chunk("c1", "src-1")
    reader = _FakeSourceFormatReader(content_types={"src-1": _XLSX_MIME})
    guard = make_aggregate_guard(reader)

    state: dict[str, Any] = {"intent": "query", "reranked_chunks": [chunk]}
    result = await guard(state)  # type: ignore[arg-type]

    assert result["guard_decision"] == "proceed"
    assert reader.called_with is None, "Port must not be called for non-aggregate intent"


@pytest.mark.asyncio
async def test_guard_dedupes_source_ids_before_calling_port() -> None:
    """Multiple chunks from the SAME source only resolve one distinct id."""
    from mobeats_kb.rag.nodes.aggregate_guard import make_aggregate_guard

    chunks = [_chunk("c1", "src-1"), _chunk("c2", "src-1"), _chunk("c3", "src-2")]
    reader = _FakeSourceFormatReader(content_types={"src-1": _XLSX_MIME, "src-2": "text/plain"})
    guard = make_aggregate_guard(reader)

    state: dict[str, Any] = {"intent": "aggregate", "reranked_chunks": chunks}
    result = await guard(state)  # type: ignore[arg-type]

    assert reader.called_with is not None
    assert sorted(reader.called_with) == ["src-1", "src-2"]
    assert result["guard_decision"] == "decline"
