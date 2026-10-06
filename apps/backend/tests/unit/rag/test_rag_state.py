"""Unit tests for the RAGState contract (rag-graph §ragstate-typeddict-define-el-contrato-del-grafo).

The spec says RAGState holds EXACTLY the listed fields and MUST NOT carry
others. That only means something if a test compares the full key set: langgraph
silently drops any key a node returns that the TypedDict does not declare, so a
field missing here is a bug that no node test sees, and an extra one is a second
spelling of some state nobody reads.
"""

from __future__ import annotations

from mobeats_kb.rag.state import RAGState

# The exact field list of the spec block, in its order.
_SPEC_FIELDS = (
    "question",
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
