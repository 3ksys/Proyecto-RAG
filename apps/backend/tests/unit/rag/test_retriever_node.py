"""Unit tests for the retriever node — make_retriever() factory.

Strict TDD RED cycle: written BEFORE retriever.py exists.

Coverage:
  - Both searches called in parallel (semantic_search once, lexical_search once) with
    the vector the embedder node left in ``state["query_embedding"]`` — the retriever
    itself NEVER embeds (query-latency-baseline).
  - Multitenant scope: semantic_search receives the collection SET + top_k;
    lexical_search receives filters={"org_id": ..., "collection_id": [...]}
    (no extra keys) — and it MUST be the SAME set on both branches.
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
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD
from mobeats_kb.rag.nodes.retriever import make_retriever

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_QUERY_VECTOR: tuple[float, ...] = tuple([0.1] * 8)  # small vector for unit tests
_EMBEDDING = Embedding(values=_QUERY_VECTOR)
# What the embedder node leaves in the state. Distinct from what ``embed`` would
# return, so a retriever that re-embedded instead of reading the state is visible.
_STATE_VECTOR: tuple[float, ...] = tuple([0.2] * 8)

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
    "collection_id": "proj-1",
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
        "retrieval_question": "What is AI?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 5,
        "query_embedding": _STATE_VECTOR,
    }

    retriever = make_retriever(embedding, retrieval, search)
    # A sequential implementation deadlocks here -> TimeoutError -> test fails (RED).
    result = await asyncio.wait_for(retriever(state), timeout=2.0)  # type: ignore[arg-type]

    # The vector comes from the state (the embedder node); the retriever never embeds.
    embedding.embed.assert_not_called()
    retrieval.semantic_search.assert_called_once()
    assert retrieval.semantic_search.call_args[0][0] == _STATE_VECTOR
    search.lexical_search.assert_called_once()

    assert "semantic_hits" in result
    assert "lexical_hits" in result


# ---------------------------------------------------------------------------
# test_retriever_passes_multitenant_filters_to_both_searches
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_passes_multitenant_filters_to_both_searches() -> None:
    """semantic_search gets (vector, collection_ids, top_k);
    lexical_search gets filters={"org_id": ..., "collection_id": [...]} with NO extras.
    """
    embedding, retrieval, search = _make_ports()

    state: dict[str, Any] = {
        "question": "machine learning basics",
        "collection_ids": ("proj-abc",),
        "org_id": "org-xyz",
        "top_k": 7,
        "query_embedding": _EMBEDDING.values,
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

    # the collection SET, not a scalar
    called_scope = positional[1] if len(positional) > 1 else keyword.get("collection_ids")
    assert tuple(called_scope) == ("proj-abc",)
    assert not isinstance(called_scope, str), (
        "el scope llego como str. Un str es iterable, asi que `ANY(:cids)` "
        "recibiria sus caracteres y el retrieval devolveria 0 chunks en silencio."
    )

    # top_k
    called_top_k = positional[2] if len(positional) > 2 else keyword.get("top_k")
    assert called_top_k == 7

    # lexical_search filters must contain EXACTLY org_id + the collection field
    lex_call_args = search.lexical_search.call_args
    assert lex_call_args is not None
    lex_kwargs = lex_call_args[1]
    filters = lex_kwargs.get("filters") or (
        lex_call_args[0][3] if len(lex_call_args[0]) > 3 else None
    )
    assert filters is not None
    assert set(filters.keys()) == {"org_id", COLLECTION_FILTER_FIELD}, (
        f"filters must have exactly {{org_id, {COLLECTION_FILTER_FIELD}}}, "
        f"got {set(filters.keys())}"
    )
    assert filters["org_id"] == "org-xyz"
    assert list(filters[COLLECTION_FILTER_FIELD]) == ["proj-abc"]


@pytest.mark.asyncio
async def test_retriever_passes_the_same_scope_to_both_searches() -> None:
    """LA asercion central de esta unidad: las DOS ramas reciben el MISMO scope.

    Spec: hybrid-search-fusion / semantic-retrieval (PR3 unidad 3.3).
    Design D2: *"la misma funcion alimenta los dos consumidores"*.

    POR QUE ESTO ES SU PROPIO TEST Y NO UNA ASERCION MAS DEL DE ARRIBA
    -------------------------------------------------------------------
    El de arriba verifica cada rama contra un valor ESPERADO escrito en el test.
    Los dos podrian pasar con el codigo leyendo el scope de dos lugares
    distintos, porque en un test de un solo elemento los dos lugares coinciden.
    Este compara las dos ramas ENTRE SI con un scope de VARIOS elementos, que es
    donde una divergencia aparece.

    Y la divergencia importa aca mas que en cualquier otro lado: Postgres tiene
    RLS conteniendo la rama semantica, OpenSearch no tiene nada. Filtrar bien la
    semantica y mal la lexica produce un resultado fusionado que filtra lo que
    BM25 haya matcheado, con la mitad semantica perfectamente correcta al lado
    para que parezca cubierto.
    """
    embedding, retrieval, search = _make_ports()
    scope = ("col-1", "col-2", "col-3")

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": scope,
        "org_id": "org-1",
        "top_k": 5,
        "query_embedding": _EMBEDDING.values,
    }

    retriever = make_retriever(embedding, retrieval, search)
    await retriever(state)  # type: ignore[arg-type]

    sem_args = retrieval.semantic_search.call_args
    semantic_scope = sem_args[0][1] if len(sem_args[0]) > 1 else sem_args[1].get("collection_ids")
    lex_filters = search.lexical_search.call_args[1]["filters"]
    lexical_scope = lex_filters[COLLECTION_FILTER_FIELD]

    assert tuple(semantic_scope) == scope, f"la rama semantica got {semantic_scope!r}"
    assert tuple(lexical_scope) == scope, f"la rama lexica got {lexical_scope!r}"
    assert tuple(semantic_scope) == tuple(lexical_scope), (
        "las dos ramas recibieron scopes DISTINTOS. OpenSearch no tiene RLS, asi "
        "que la rama lexica es la que fuga y la semantica correcta al lado hace "
        f"que parezca cubierto. semantica={semantic_scope!r} lexica={lexical_scope!r}"
    )


@pytest.mark.asyncio
async def test_lexical_search_uses_the_retrieval_question_and_same_filters() -> None:
    """hybrid-search-fusion (MODIFIED): BM25 searches the follow-up's rewrite, and the
    rewrite changes WHAT is searched, never WHERE — the filters are byte-identical to
    those of the same state without a rewrite."""
    scope = ("col-1", "col-2")
    base: dict[str, Any] = {
        "question": "¿y el segundo?",
        "collection_ids": scope,
        "org_id": "org-1",
        "top_k": 5,
        "query_embedding": _EMBEDDING.values,
    }

    _, retrieval_a, search_a = _make_ports()
    await make_retriever(MagicMock(), retrieval_a, search_a)(  # type: ignore[arg-type]
        {**base, "retrieval_question": "segundo paso del alta de usuario"}
    )
    _, retrieval_b, search_b = _make_ports()
    await make_retriever(MagicMock(), retrieval_b, search_b)(base)  # type: ignore[arg-type]

    rewritten = search_a.lexical_search.call_args
    original = search_b.lexical_search.call_args
    assert rewritten.args[1] == "segundo paso del alta de usuario"
    assert original.args[1] == "¿y el segundo?"
    assert rewritten.kwargs["filters"] == original.kwargs["filters"]
    assert retrieval_a.semantic_search.call_args == retrieval_b.semantic_search.call_args


# ---------------------------------------------------------------------------
# test_retriever_returns_partial_state_update
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_returns_partial_state_update() -> None:
    """Returned dict has ONLY semantic_hits & lexical_hits — no intent, answer, confidence."""
    embedding, retrieval, search = _make_ports()

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("p",),
        "org_id": "o",
        "top_k": 3,
        "query_embedding": _EMBEDDING.values,  # pre-existing — must NOT be echoed back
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
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 5,
        "query_embedding": _EMBEDDING.values,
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
