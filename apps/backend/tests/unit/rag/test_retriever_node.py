"""Unit tests for the retriever node — make_retriever() factory.

Strict TDD RED cycle: written BEFORE retriever.py exists.

Coverage:
  - Both searches called in parallel (embed once, semantic_search once, lexical_search once).
  - Multitenant filters: semantic_search receives project_id + top_k;
    lexical_search receives filters={"org_id": ..., "project_id": ...} (no extra keys).
  - Partial state update: returned dict has ONLY semantic_hits & lexical_hits.
  - Structural lint: retriever.py source MUST NOT import mobeats_kb.infrastructure.
"""

from __future__ import annotations

import asyncio
import pathlib
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.nodes.retriever import make_retriever

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_QUERY_VECTOR: tuple[float, ...] = tuple([0.1] * 8)  # small vector for unit tests
_EMBEDDING = Embedding(values=_QUERY_VECTOR)

_CHUNK_A = RetrievedChunk(
    chunk_id="chunk-a",
    text="text a",
    source_url="https://example.com/a",
    chunk_index=0,
    score=0.9,
)

_LEX_HIT_X: dict[str, Any] = {
    "id": "chunk-x",
    "text": "text x",
    "source_url": "https://example.com/x",
    "chunk_index": 1,
    "org_id": "org-1",
    "project_id": "proj-1",
}


def _make_ports(
    *,
    semantic_result: list[RetrievedChunk] | None = None,
    lexical_result: list[dict[str, Any]] | None = None,
) -> tuple[MagicMock, MagicMock, MagicMock]:
    """Return (embedding_mock, retrieval_mock, search_mock) with pre-configured returns."""
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=_EMBEDDING)

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(return_value=semantic_result or [_CHUNK_A])

    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=lexical_result or [_LEX_HIT_X])

    return embedding, retrieval, search


# ---------------------------------------------------------------------------
# test_retriever_calls_both_searches_in_parallel
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_calls_both_searches_in_parallel() -> None:
    """Both searches run CONCURRENTLY (asyncio.gather), not sequentially.

    Proven with an asyncio.Barrier(2): each search awaits the barrier before returning.
    If the retriever launches both with asyncio.gather, both coroutines reach the
    barrier, it releases, and the node completes. If the retriever sequences the calls
    (`await sem(); await lex()`), the FIRST search blocks on the barrier forever — the
    second is never launched — so asyncio.wait_for times out and the test FAILS. This
    is the spec's canonical RED requirement (a sequential impl must not pass).
    """
    barrier = asyncio.Barrier(2)

    async def _blocking_semantic(*_a: Any, **_k: Any) -> list[RetrievedChunk]:
        await barrier.wait()
        return [_CHUNK_A]

    async def _blocking_lexical(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        await barrier.wait()
        return [_LEX_HIT_X]

    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=_EMBEDDING)
    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(side_effect=_blocking_semantic)
    search = MagicMock()
    search.lexical_search = AsyncMock(side_effect=_blocking_lexical)

    state: dict[str, Any] = {
        "question": "What is AI?",
        "project_id": "proj-1",
        "org_id": "org-1",
        "top_k": 5,
    }

    retriever = make_retriever(embedding, retrieval, search)
    # A sequential implementation deadlocks here -> TimeoutError -> test fails (RED).
    result = await asyncio.wait_for(retriever(state), timeout=2.0)  # type: ignore[arg-type]

    embedding.embed.assert_called_once_with("What is AI?")
    retrieval.semantic_search.assert_called_once()
    search.lexical_search.assert_called_once()

    assert "semantic_hits" in result
    assert "lexical_hits" in result


# ---------------------------------------------------------------------------
# test_retriever_passes_multitenant_filters_to_both_searches
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_passes_multitenant_filters_to_both_searches() -> None:
    """semantic_search gets (vector, project_id, top_k);
    lexical_search gets filters={"org_id": ..., "project_id": ...} with NO extra keys.
    """
    embedding, retrieval, search = _make_ports()

    state: dict[str, Any] = {
        "question": "machine learning basics",
        "project_id": "proj-abc",
        "org_id": "org-xyz",
        "top_k": 7,
    }

    retriever = make_retriever(embedding, retrieval, search)
    await retriever(state)  # type: ignore[arg-type]

    # semantic_search receives the query vector tuple (from Embedding.values), project_id, top_k
    sem_call_args = retrieval.semantic_search.call_args
    assert sem_call_args is not None
    positional = sem_call_args[0]
    keyword = sem_call_args[1]

    # The vector is `Embedding.values`, which is a READ-ONLY memoryview of float32
    # — not a tuple of float64. That changed when the value object was made compact
    # (8 KiB -> 4 KiB per 1024 dims, 266 MiB -> 34 MiB across one large ingestion).
    #
    # So the comparison goes through `list()` and `approx`: 0.1 as float32 reads
    # back as 0.10000000149011612, and asserting exact float64 equality here would
    # be asserting a precision the system never keeps. pgvector's `vector` type IS
    # float4, so the query vector now travels at exactly the width the database
    # compares against — this is closer to reality than the old assertion, not
    # looser than it.
    called_vector = positional[0] if positional else keyword.get("query_vector")
    assert list(called_vector) == pytest.approx(list(_QUERY_VECTOR), rel=1e-6)

    # project_id
    called_project = positional[1] if len(positional) > 1 else keyword.get("project_id")
    assert called_project == "proj-abc"

    # top_k
    called_top_k = positional[2] if len(positional) > 2 else keyword.get("top_k")
    assert called_top_k == 7

    # lexical_search filters must contain EXACTLY org_id and project_id (no extras)
    lex_call_args = search.lexical_search.call_args
    assert lex_call_args is not None
    lex_kwargs = lex_call_args[1]
    filters = lex_kwargs.get("filters") or (
        lex_call_args[0][3] if len(lex_call_args[0]) > 3 else None
    )
    assert filters is not None
    assert set(filters.keys()) == {"org_id", "project_id"}, (
        f"filters must have exactly {{org_id, project_id}}, got {set(filters.keys())}"
    )
    assert filters["org_id"] == "org-xyz"
    assert filters["project_id"] == "proj-abc"


# ---------------------------------------------------------------------------
# test_retriever_returns_partial_state_update
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_returns_partial_state_update() -> None:
    """Returned dict has ONLY semantic_hits & lexical_hits — no intent, answer, confidence."""
    embedding, retrieval, search = _make_ports()

    state: dict[str, Any] = {
        "question": "q",
        "project_id": "p",
        "org_id": "o",
        "top_k": 3,
        "intent": "query",  # pre-existing key — must NOT appear in returned dict
        "answer": "old answer",  # pre-existing key — must NOT appear in returned dict
        "confidence": 0.99,  # pre-existing key — must NOT appear in returned dict
    }

    retriever = make_retriever(embedding, retrieval, search)
    result = await retriever(state)  # type: ignore[arg-type]

    assert set(result.keys()) == {"semantic_hits", "lexical_hits"}, (
        f"Partial update must contain ONLY semantic_hits & lexical_hits, got {set(result.keys())}"
    )


# ---------------------------------------------------------------------------
# test_retriever_degrades_to_semantic_only_when_lexical_fails (B8)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_degrades_to_semantic_only_when_lexical_fails() -> None:
    """B8: si lexical_search (OpenSearch/BM25) falla, el nodo degrada a semantic-only.

    lexical_hits=[] y semantic_hits intactos — la query NO se cae por un fallo de OpenSearch
    (p.ej. el bug de firma SigV4 async de opensearch-py). El fallo de semantic SÍ propagaría
    (es el camino principal del retrieval) — no se cubre acá.
    """
    embedding, retrieval, search = _make_ports()
    search.lexical_search = AsyncMock(
        side_effect=RuntimeError("OpenSearch 403 signature does not match")
    )

    state: dict[str, Any] = {
        "question": "q",
        "project_id": "proj-1",
        "org_id": "org-1",
        "top_k": 5,
    }

    retriever = make_retriever(embedding, retrieval, search)
    result = await retriever(state)  # type: ignore[arg-type]

    assert result["lexical_hits"] == []
    assert result["semantic_hits"] == [_CHUNK_A]


# ---------------------------------------------------------------------------
# test_lint_imports_retriever_does_not_import_infrastructure
# ---------------------------------------------------------------------------


def test_lint_imports_retriever_does_not_import_infrastructure() -> None:
    """retriever.py MUST NOT have any import statement referencing mobeats_kb.infrastructure.

    We check only import lines (not docstrings/comments) to avoid false positives
    from comments that mention the rule itself.
    """
    retriever_path = (
        pathlib.Path(__file__).parent.parent.parent.parent
        / "src"
        / "mobeats_kb"
        / "rag"
        / "nodes"
        / "retriever.py"
    )
    assert retriever_path.exists(), f"retriever.py not found at {retriever_path}"

    source = retriever_path.read_text(encoding="utf-8")
    import_lines = [
        line for line in source.splitlines() if line.lstrip().startswith(("import ", "from "))
    ]
    for line in import_lines:
        assert "mobeats_kb.infrastructure" not in line, (
            f"retriever.py MUST NOT import mobeats_kb.infrastructure — "
            f"hexagonal boundary violation. Offending line: {line!r}"
        )
