"""Unit tests for the two search nodes of the retrieval.

``make_semantic_retriever`` (``retriever.py``) and ``make_lexical_retriever``
(``lexical_retriever.py``). bm25-terminos-de-busqueda split the old single
retriever in two so the lexical leg can wait for the query_analyzer's
``lexical_query`` while the semantic leg keeps overlapping the analyzer on a first
turn. The ordering itself is a graph property (``test_build_graph.py``).

Coverage:
  - Semantic node: uses the vector the embedder node left in
    ``state["query_embedding"]`` (it NEVER embeds) and passes
    (vector, collection SET, top_k).
  - Lexical node: filters EXACTLY {org_id, collection_id}; its query text is
    ``lexical_query`` when present, else ``retrieval_text(state)``; the filters are
    identical either way (the terms change WHAT is searched, never WHERE).
  - Both nodes, fed the same state, receive the SAME scope.
  - Partial state updates: each node returns only its own hits.
  - B8: the lexical node degrades to ``[]`` instead of failing the query.
  - Structural lint: neither module imports mobeats_kb.infrastructure.
"""

from __future__ import annotations

import pathlib
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD
from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever
from mobeats_kb.rag.nodes.retriever import make_semantic_retriever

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


async def _run_both(
    embedding: MagicMock, retrieval: MagicMock, search: MagicMock, state: dict[str, Any]
) -> dict[str, Any]:
    """Run the two search nodes over the SAME state, as the graph does."""
    semantic = await make_semantic_retriever(embedding, retrieval)(state)  # type: ignore[arg-type]
    lexical = await make_lexical_retriever(search)(state)  # type: ignore[arg-type]
    return {**semantic, **lexical}


# ---------------------------------------------------------------------------
# Semantic node
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_semantic_retriever_reads_the_vector_from_the_state_and_never_embeds() -> None:
    """The vector comes from the embedder node (``query_embedding``); re-embedding here
    would put the call back in series and pay for it twice."""
    embedding, retrieval, search = _make_ports()
    state: dict[str, Any] = {
        "question": "What is AI?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 5,
        "query_embedding": _STATE_VECTOR,
    }

    result = await make_semantic_retriever(embedding, retrieval)(state)  # type: ignore[arg-type]

    embedding.embed.assert_not_called()
    search.lexical_search.assert_not_called()
    retrieval.semantic_search.assert_called_once()
    assert retrieval.semantic_search.call_args[0][0] == _STATE_VECTOR
    assert result == {"semantic_hits": [_CHUNK_A]}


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

    await _run_both(embedding, retrieval, search, state)

    sem_call_args = retrieval.semantic_search.call_args
    assert sem_call_args is not None
    positional = sem_call_args[0]
    keyword = sem_call_args[1]

    # The vector is `Embedding.values`, which is a READ-ONLY memoryview of float32
    # — not a tuple of float64. So the comparison goes through `list()` and
    # `approx`: 0.1 as float32 reads back as 0.10000000149011612. pgvector's
    # `vector` type IS float4, so this is the width the database compares against.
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
    assert lex_call_args.args[0] == "mobeats-kb-chunks"
    assert lex_call_args.kwargs["size"] == 7
    filters = lex_call_args.kwargs["filters"]
    assert set(filters.keys()) == {"org_id", COLLECTION_FILTER_FIELD}, (
        f"filters must have exactly {{org_id, {COLLECTION_FILTER_FIELD}}}, "
        f"got {set(filters.keys())}"
    )
    assert filters["org_id"] == "org-xyz"
    assert list(filters[COLLECTION_FILTER_FIELD]) == ["proj-abc"]


@pytest.mark.asyncio
async def test_retriever_passes_the_same_scope_to_both_searches() -> None:
    """LA asercion central: las DOS ramas reciben el MISMO scope.

    Spec: hybrid-search-fusion / semantic-retrieval. Desde bm25-terminos-de-busqueda
    las dos ramas son nodos distintos, y cada uno lee ``state["collection_ids"]`` UNA
    vez; los dos leen el MISMO estado, asi que el scope no puede divergir.

    Compara las dos ramas ENTRE SI con un scope de VARIOS elementos, que es donde una
    divergencia aparece. Postgres tiene RLS conteniendo la rama semantica, OpenSearch
    no tiene nada: filtrar bien la semantica y mal la lexica produce un resultado
    fusionado que filtra lo que BM25 haya matcheado.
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

    await _run_both(embedding, retrieval, search, state)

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


# ---------------------------------------------------------------------------
# Lexical node — WHAT it searches
# ---------------------------------------------------------------------------

_LEX_BASE: dict[str, Any] = {
    "question": "¿y el segundo?",
    "collection_ids": ("col-1", "col-2"),
    "org_id": "org-1",
    "top_k": 5,
}


async def _lexical_call(state: dict[str, Any]) -> Any:
    _, _, search = _make_ports()
    await make_lexical_retriever(search)(state)  # type: ignore[arg-type]
    return search.lexical_search.call_args


@pytest.mark.asyncio
async def test_lexical_search_uses_the_retrieval_question_and_same_filters() -> None:
    """hybrid-search-fusion: without ``lexical_query``, BM25 searches the follow-up's
    rewrite (else the question), and the rewrite changes WHAT is searched, never
    WHERE — the filters are byte-identical to those of the same state without it."""
    rewritten = await _lexical_call(
        {**_LEX_BASE, "retrieval_question": "segundo paso del alta de usuario"}
    )
    original = await _lexical_call(dict(_LEX_BASE))

    assert rewritten.args[1] == "segundo paso del alta de usuario"
    assert original.args[1] == "¿y el segundo?"
    assert rewritten.kwargs["filters"] == original.kwargs["filters"]


@pytest.mark.asyncio
async def test_lexical_search_uses_the_lexical_query_when_present_and_same_filters() -> None:
    """With ``lexical_query`` (the analyzer's guarded search terms), BM25 searches
    exactly that — not the rewrite, not the question — with the same filters."""
    with_terms = await _lexical_call(
        {
            **_LEX_BASE,
            "retrieval_question": "documentación del segundo paso de Ripio",
            "lexical_query": "Ripio",
        }
    )
    without_terms = await _lexical_call(
        {**_LEX_BASE, "retrieval_question": "documentación del segundo paso de Ripio"}
    )

    assert with_terms.args[1] == "Ripio"
    assert without_terms.args[1] == "documentación del segundo paso de Ripio"
    assert with_terms.kwargs["filters"] == without_terms.kwargs["filters"]
    assert with_terms.kwargs["size"] == without_terms.kwargs["size"] == 5


@pytest.mark.asyncio
async def test_lexical_search_falls_back_to_the_retrieval_text_on_an_empty_lexical_query() -> None:
    """An empty ``lexical_query`` is absent, not "search nothing": BM25 falls back."""
    call = await _lexical_call({**_LEX_BASE, "lexical_query": ""})

    assert call.args[1] == "¿y el segundo?"


# ---------------------------------------------------------------------------
# test_retriever_returns_partial_state_update
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_returns_partial_state_update() -> None:
    """Each node returns ONLY its own hits — no intent, answer, confidence, vector."""
    embedding, retrieval, search = _make_ports()

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("p",),
        "org_id": "o",
        "top_k": 3,
        "query_embedding": _EMBEDDING.values,  # pre-existing — must NOT be echoed back
        "intent": "query",
        "answer": "old answer",
        "confidence": 0.99,
        "lexical_query": "q",
    }

    semantic = await make_semantic_retriever(embedding, retrieval)(state)  # type: ignore[arg-type]
    lexical = await make_lexical_retriever(search)(state)  # type: ignore[arg-type]

    assert set(semantic) == {"semantic_hits"}, f"got {set(semantic)}"
    assert set(lexical) == {"lexical_hits"}, f"got {set(lexical)}"


# ---------------------------------------------------------------------------
# test_retriever_degrades_to_semantic_only_when_lexical_fails (B8)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_degrades_to_semantic_only_when_lexical_fails() -> None:
    """B8: si lexical_search (OpenSearch/BM25) falla, el nodo lexico devuelve
    ``lexical_hits=[]`` y la query NO se cae; la rama semantica no se entera. El fallo
    de semantic SÍ propagaría (es el camino principal) — no se cubre acá.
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

    result = await _run_both(embedding, retrieval, search, state)

    assert result["lexical_hits"] == []
    assert result["semantic_hits"] == [_CHUNK_A]


# ---------------------------------------------------------------------------
# Structural lint: no infrastructure imports
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("module", ["retriever.py", "lexical_retriever.py"])
def test_lint_imports_retriever_does_not_import_infrastructure(module: str) -> None:
    """The search nodes MUST NOT import mobeats_kb.infrastructure.

    We check only import lines (not docstrings/comments) to avoid false positives
    from comments that mention the rule itself.
    """
    path = (
        pathlib.Path(__file__).parent.parent.parent.parent
        / "src"
        / "mobeats_kb"
        / "rag"
        / "nodes"
        / module
    )
    assert path.exists(), f"{module} not found at {path}"

    source = path.read_text(encoding="utf-8")
    import_lines = [
        line for line in source.splitlines() if line.lstrip().startswith(("import ", "from "))
    ]
    for line in import_lines:
        assert "mobeats_kb.infrastructure" not in line, (
            f"{module} MUST NOT import mobeats_kb.infrastructure — "
            f"hexagonal boundary violation. Offending line: {line!r}"
        )
