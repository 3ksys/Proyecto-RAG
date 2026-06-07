"""Tests for application/use_cases/query_knowledge.py — QueryKnowledgeUseCase.

TDD cycle (F5):
  RED  — these tests fail because the stub doesn't match the new contract.
  GREEN — replace the stub with a real implementation that uses build_graph.

Patch target: mobeats_kb.application.use_cases.query_knowledge.build_graph
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Constructor
# ---------------------------------------------------------------------------


def test_query_knowledge_use_case_accepts_retrieval_port():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    llm = MagicMock()
    embedding = MagicMock()
    search = MagicMock()
    retrieval = MagicMock()

    uc = QueryKnowledgeUseCase(embedding=embedding, search=search, llm=llm, retrieval=retrieval)

    assert uc._embedding is embedding
    assert uc._search is search
    assert uc._llm is llm
    assert uc._retrieval is retrieval


# ---------------------------------------------------------------------------
# execute — happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_knowledge_use_case_returns_answer_sources_and_confidence():
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    fake_result = {
        "answer": "resp",
        "sources": [{"source_url": "s3://b/d.pdf", "chunk_index": 2}],
        "confidence": 0.82,
    }

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            question="what is X?",
            project_id="proj-1",
            org_id="org-1",
            top_k=10,
        )

    assert result["answer"] == "resp"
    assert result["sources"] == [{"source_url": "s3://b/d.pdf", "chunk_index": 2}]
    assert result["confidence"] == 0.82


@pytest.mark.asyncio
async def test_query_knowledge_use_case_propagates_none_confidence():
    """Confidence=None from the graph MUST be returned as None (NOT 0.0)."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    fake_result = {"answer": "no answer", "sources": [], "confidence": None}

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            question="something",
            project_id="proj-1",
            org_id="org-1",
        )

    assert result["confidence"] is None


@pytest.mark.asyncio
async def test_execute_builds_rag_state_with_correct_fields():
    """The state dict passed to ainvoke MUST have question/project_id/org_id/top_k."""
    from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase

    captured_state: dict = {}

    async def _fake_ainvoke(state):
        captured_state.update(state)
        return {"answer": "x", "sources": [], "confidence": 0.5}

    fake_graph = MagicMock()
    fake_graph.ainvoke = _fake_ainvoke

    with patch(
        "mobeats_kb.application.use_cases.query_knowledge.build_graph",
        return_value=fake_graph,
    ):
        uc = QueryKnowledgeUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        await uc.execute(
            question="my question",
            project_id="p-123",
            org_id="o-456",
            top_k=7,
        )

    assert captured_state["question"] == "my question"
    assert captured_state["project_id"] == "p-123"
    assert captured_state["org_id"] == "o-456"
    assert captured_state["top_k"] == 7
