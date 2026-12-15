"""Unit tests for the RAGState contract (rag-graph §ragstate-typeddict-define-el-contrato-del-grafo).

The spec says RAGState holds EXACTLY the listed fields and MUST NOT carry
others. That only means something if a test compares the full key set: langgraph
silently drops any key a node returns that the TypedDict does not declare, so a
field missing here is a bug that no node test sees, and an extra one is a second
spelling of some state nobody reads.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import get_type_hints

from mobeats_kb.rag.state import RAGState

# The exact field list of the spec block, in its order.
_SPEC_FIELDS = (
    "question",
    "retrieval_question",
    "lexical_query",
    "client_mention",
    "history",
    "collection_ids",
    "org_id",
    "top_k",
    "intent",
    "filters",
    "query_embedding",
    "semantic_hits",
    "lexical_hits",
    "reranked_chunks",
    "answer",
    "sources",
    "source_collection_ids",
    "confidence",
    "usage",
    "test_case",
    "is_valid",
    "issues",
    "suggestions",
    "guard_decision",
    "source_formats",
    "guard_degraded",
)


def test_ragstate_has_all_required_fields() -> None:
    """RAGState declares exactly the spec's fields, all optional, and is a dict."""
    assert set(RAGState.__annotations__) == set(_SPEC_FIELDS)
    assert len(_SPEC_FIELDS) == len(set(_SPEC_FIELDS)), "the spec list repeats a field"
    assert RAGState.__total__ is False
    assert RAGState.__required_keys__ == frozenset()
    assert issubclass(RAGState, dict)


def test_ragstate_history_is_a_list_of_question_answer_turns() -> None:
    """``history`` holds ``{"question", "answer", "source_collection_ids",
    "cited_sources"}`` turns.

    The provenance rides along because the generator adds it to the follow-up's
    own (RISK-001: a prior answer in the prompt can be restated), and no prompt
    builder emits it (``test_no_prompt_builder_carries_the_history_provenance``).
    ``cited_sources`` reaches only the analyzer's block
    (``test_history_block_carries_cited_sources_but_history_messages_never_do``).
    Those are the ONLY extra keys, and all four are required.
    """
    from mobeats_kb.rag.state import HistoryTurn

    hints = get_type_hints(RAGState)

    assert hints["history"] == list[HistoryTurn]
    assert hints["retrieval_question"] is str
    keys = {"question", "answer", "source_collection_ids", "cited_sources"}
    assert set(HistoryTurn.__annotations__) == keys
    assert HistoryTurn.__required_keys__ == frozenset(keys)


def test_ragstate_lexical_query_is_an_optional_str() -> None:
    """``lexical_query`` (bm25-terminos-de-busqueda) is a plain ``str`` key that only
    the query_analyzer writes; absent means "BM25 searches the retrieval text"."""
    hints = get_type_hints(RAGState)

    assert hints["lexical_query"] is str
    assert "lexical_query" not in RAGState.__required_keys__


def test_ragstate_query_embedding_is_a_read_only_float_sequence() -> None:
    """``query_embedding`` is ``Sequence[float]``, not ``tuple[float, ...]``.

    The embedder hands over ``Embedding.values`` as is: a read-only float32
    ``memoryview``, with no copy. A ``tuple`` annotation would either lie about
    that value or force a 1024-float copy per request on the hot path.
    """
    hints = get_type_hints(RAGState)

    assert hints["query_embedding"] == Sequence[float]


def test_ragstate_accepts_partial_update() -> None:
    """A node's partial return merges into the state: originals survive, no error."""
    s: RAGState = {"question": "q", "collection_ids": ("c1",), "org_id": "o", "top_k": 10}

    s.update({"intent": "query", "filters": {}})

    assert s == {
        "question": "q",
        "collection_ids": ("c1",),
        "org_id": "o",
        "top_k": 10,
        "intent": "query",
        "filters": {},
    }
