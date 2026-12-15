"""Per-turn provenance through the RAG pipeline (consulta-multi-area-coleccion D5).

Spec: `conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`
Tasks: 3.2

WHAT IS PINNED HERE, AND WHY EACH LINK HAS ITS OWN TEST
-------------------------------------------------------
The provenance of a turn is the set of collections its cited chunks came from,
and it travels through FOUR hands before it reaches the INSERT: the semantic
SELECT and the lexical ``_source`` (each chunk carries its ``collection_id``),
the generator (the only producer of ``sources``, and therefore the only one
that knows what was cited), the graph state (langgraph silently DROPS a key the
``RAGState`` TypedDict does not declare), and the use case. A link that drops
the value does not fail: the turn lands with a NULL provenance and reads hidden
for every reader, or -- worse, if someone "fixes" that with a default -- with
``'{}'`` and reads VISIBLE to everybody regardless of what it cites.

The value is emitted SEPARATELY from ``sources``: ``sources`` is serialized
verbatim to the client, so a ``collection_id`` inside it would ship the very
identifier D7 keeps server-side.
"""

from __future__ import annotations

from typing import Any, get_type_hints
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.ports.llm_port import LLMPort, LLMResult
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from tests.support.llm_stream import scripted_stream

_COLLECTION_P = "11111111-0000-0000-0000-000000000001"
_COLLECTION_C = "11111111-0000-0000-0000-000000000003"
_COLLECTION_M = "22222222-0000-0000-0000-000000000003"


def _chunk(chunk_id: str, collection_id: str, source_url: str = "kb://doc") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        text=f"text of {chunk_id}",
        source_url=source_url,
        chunk_index=0,
        score=0.9,
        collection_id=collection_id,
    )


def _llm() -> AsyncMock:
    llm = AsyncMock(spec=LLMPort)
    llm.stream_with_usage = scripted_stream(LLMResult(text="an answer"))
    llm.generate_tool.return_value = {"intent": "query", "filters": {}}
    return llm


# ---------------------------------------------------------------------------
# The producers: every retrieved chunk carries its collection
# ---------------------------------------------------------------------------


def test_retrieved_chunk_carries_its_collection_id_defaulting_to_empty() -> None:
    """``collection_id`` is additive and defaulted, like ``source_id`` before it."""
    chunk = RetrievedChunk(chunk_id="c", text="t", source_url="u", chunk_index=0, score=0.1)
    assert chunk.collection_id == ""
    assert _chunk("c", _COLLECTION_P).collection_id == _COLLECTION_P


def test_the_semantic_select_projects_the_collection_of_each_chunk() -> None:
    """The SELECT list names ``collection_id`` -- the WHERE clause alone does not count."""
    from mobeats_kb.infrastructure.persistence.postgres import retrieval_adapter

    sql = str(retrieval_adapter._SQL_SEMANTIC_SEARCH)
    select_list = sql.split(" FROM ", 1)[0]
    assert "collection_id" in select_list, select_list


@pytest.mark.asyncio
async def test_the_semantic_adapter_maps_the_collection_onto_the_chunk() -> None:
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    row = ("chunk-1", "text", "kb://doc", 2, "source-1", 0.75, _COLLECTION_C)
    result = MagicMock()
    result.fetchall = MagicMock(return_value=[row])
    conn = MagicMock()
    conn.execute = AsyncMock(return_value=result)

    chunks = await PgVectorRetrievalAdapter(conn).semantic_search([0.0, 1.0], (_COLLECTION_C,), 5)

    assert len(chunks) == 1
    assert chunks[0].collection_id == _COLLECTION_C
    assert chunks[0].source_id == "source-1"
    assert chunks[0].score == 0.75


@pytest.mark.asyncio
async def test_a_lexical_only_hit_keeps_the_collection_from_its_source_document() -> None:
    from mobeats_kb.rag.nodes.reranker import make_reranker

    lexical = {
        "id": "lex-1",
        "text": "lexical text",
        "source_url": "kb://lex",
        "chunk_index": 4,
        "source_id": "source-9",
        "collection_id": _COLLECTION_M,
    }
    out = await make_reranker()({"semantic_hits": [], "lexical_hits": [lexical], "top_k": 5})

    assert [c.collection_id for c in out["reranked_chunks"]] == [_COLLECTION_M]


@pytest.mark.asyncio
async def test_a_legacy_lexical_hit_without_collection_degrades_to_empty_not_a_crash() -> None:
    from mobeats_kb.rag.nodes.reranker import make_reranker

    lexical = {"id": "lex-2", "text": "t", "chunk_index": 0}
    out = await make_reranker()({"semantic_hits": [], "lexical_hits": [lexical], "top_k": 5})

    assert [c.collection_id for c in out["reranked_chunks"]] == [""]


# ---------------------------------------------------------------------------
# The generator: provenance next to `sources`, never inside it
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_generator_emits_the_sorted_unique_collections_of_its_citations() -> None:
    from mobeats_kb.rag.nodes.generator import make_generator

    state: Any = {
        "question": "q",
        "collection_ids": (_COLLECTION_M, _COLLECTION_C, _COLLECTION_P),
        "reranked_chunks": [
            _chunk("a", _COLLECTION_M),
            _chunk("b", _COLLECTION_C),
            _chunk("c", _COLLECTION_M),
        ],
    }
    out = await make_generator(_llm())(state)

    assert out["source_collection_ids"] == (_COLLECTION_C, _COLLECTION_M)
    for source in out["sources"]:
        assert set(source) == {"source_url", "chunk_index", "text"}, (
            "sources travels to the client verbatim: the collection MUST NOT ride inside it"
        )


@pytest.mark.asyncio
async def test_a_cited_chunk_without_collection_persists_the_whole_authorized_set() -> None:
    """One citation of unknown folder widens the provenance to the WHOLE authorized set.

    The chunk necessarily came out of that set, so it is a safe superset -- and
    the only safe value: the known collections alone would make the turn
    visible to a reader who can see them but not the folder the unknown chunk
    really came from. Exercised through the REAL graph and the use case, so a
    ``RAGState`` that forgot to declare the key (langgraph drops it) fails here.
    """
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(
        return_value=[_chunk("a", _COLLECTION_P), _chunk("b", "")]
    )
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.0, 1.0)))
    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=[])

    uc = QueryKnowledgeUseCase(
        embedding=embedding,
        search=search,
        llm=_llm(),
        retrieval=retrieval,
        aggregate_guard_enabled=False,
    )
    result = await uc.execute(
        question="q",
        collection_ids=(_COLLECTION_P, _COLLECTION_C),
        org_id="org-1",
    )

    assert len(result["sources"]) == 2
    assert result["source_collection_ids"] == tuple(sorted((_COLLECTION_P, _COLLECTION_C)))


@pytest.mark.asyncio
async def test_the_use_case_propagates_the_provenance_of_a_fully_attributed_answer() -> None:
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(return_value=[_chunk("a", _COLLECTION_C)])
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.0, 1.0)))
    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=[])

    uc = QueryKnowledgeUseCase(
        embedding=embedding,
        search=search,
        llm=_llm(),
        retrieval=retrieval,
        aggregate_guard_enabled=False,
    )
    result = await uc.execute(
        question="q", collection_ids=(_COLLECTION_P, _COLLECTION_C), org_id="org-1"
    )

    assert result["source_collection_ids"] == (_COLLECTION_C,), (
        "an answer whose chunks all carry a collection records exactly those, "
        "never the whole authorized set"
    )


@pytest.mark.asyncio
async def test_an_answer_without_citations_records_an_empty_provenance() -> None:
    from mobeats_kb.rag.nodes.generator import make_generator

    state: Any = {"question": "q", "collection_ids": (_COLLECTION_P,), "reranked_chunks": []}
    out = await make_generator(_llm())(state)

    assert out["sources"] == []
    assert out["source_collection_ids"] == ()


@pytest.mark.asyncio
async def test_the_aggregate_decline_records_an_empty_provenance() -> None:
    from mobeats_kb.rag.nodes.aggregate_decline import make_aggregate_decline

    out = await make_aggregate_decline()({"question": "q"})

    assert out["sources"] == []
    assert out["source_collection_ids"] == ()


def test_the_rag_state_declares_the_provenance_key() -> None:
    """langgraph DROPS an undeclared key: the value would vanish between nodes."""
    from mobeats_kb.rag.state import RAGState

    assert "source_collection_ids" in get_type_hints(RAGState)


# ---------------------------------------------------------------------------
# A follow-up inherits the provenance of the history in its prompt (RISK-001)
# ---------------------------------------------------------------------------
#
# The prior answers travel in the generator's prompt, so the model can restate
# them. A follow-up that recorded only its OWN citations could carry collection
# X content under {Y} -- or under '{}', visible to everybody -- and survive both
# the revocation of X (D8) and a share copy to a reader without X.


def _history_turn(*provenance: str) -> dict[str, Any]:
    return {
        "question": "previous question",
        "answer": "previous answer",
        "source_collection_ids": tuple(provenance),
        "cited_sources": (),
    }


def _use_case(chunks: list[RetrievedChunk]) -> Any:
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(return_value=chunks)
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.0, 1.0)))
    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=[])
    return QueryKnowledgeUseCase(
        embedding=embedding,
        search=search,
        llm=_llm(),
        retrieval=retrieval,
        aggregate_guard_enabled=False,
    )


@pytest.mark.asyncio
async def test_a_follow_up_stores_its_citations_and_the_provenance_of_its_history() -> None:
    """Chunks from C, a history turn from P -> the turn is stored with {P, C}.

    Through the REAL graph and the value the orchestrator writes in T2, so a link
    that drops the history's provenance anywhere on the way fails here.
    """
    from mobeats_kb.api.query_turn import _turn_provenance

    result = await _use_case([_chunk("a", _COLLECTION_C)]).execute(
        question="q",
        collection_ids=(_COLLECTION_C,),
        org_id="org-1",
        history=[_history_turn(_COLLECTION_P)],  # type: ignore[list-item]
    )

    assert len(result["sources"]) == 1
    assert _turn_provenance(result) == tuple(sorted((_COLLECTION_P, _COLLECTION_C)))


@pytest.mark.asyncio
async def test_a_follow_up_without_citations_stores_the_provenance_of_its_history() -> None:
    """Zero chunks, a history turn from P -> {P}, never '{}' (visible to every reader)."""
    from mobeats_kb.api.query_turn import _turn_provenance

    result = await _use_case([]).execute(
        question="q",
        collection_ids=(_COLLECTION_C,),
        org_id="org-1",
        history=[_history_turn(_COLLECTION_P), _history_turn()],  # type: ignore[list-item]
    )

    assert result["sources"] == []
    assert _turn_provenance(result) == (_COLLECTION_P,)


@pytest.mark.asyncio
async def test_a_first_question_stores_only_the_provenance_of_its_citations() -> None:
    """No history: the provenance is exactly the cited collections, '{}' without citations."""
    from mobeats_kb.api.query_turn import _turn_provenance

    cited = await _use_case([_chunk("a", _COLLECTION_M)]).execute(
        question="q", collection_ids=(_COLLECTION_M, _COLLECTION_C), org_id="org-1"
    )
    uncited = await _use_case([]).execute(
        question="q", collection_ids=(_COLLECTION_M,), org_id="org-1"
    )

    assert _turn_provenance(cited) == (_COLLECTION_M,)
    assert _turn_provenance(uncited) == ()
