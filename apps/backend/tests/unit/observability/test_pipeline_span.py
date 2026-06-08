"""Tests RED→GREEN para el span raíz rag.pipeline (B7 F2, tareas 2.11-2.13).

Cubre:
- query_knowledge_base emite span rag.pipeline con project.id, org.id,
  rag.chunks_retrieved y rag.retrieval_latency_ms.
- rag.faithfulness_score NO se emite (RAGAS offline, R6).
- validate_test_case emite span rag.pipeline.
- query_knowledge_base sin TracerProvider no lanza (no-op).

Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mobeats_kb.ports.auth_port import Claims


def _make_claims(org_id: str = "org-xyz") -> Claims:
    return Claims(
        sub="user-1",
        org_id=org_id,
        project_ids=("proj-abc",),
        roles={"proj-abc": "viewer"},
        jti="jti-1",
        exp=9999999999,
    )


def _make_query_body(project_id: str = "proj-abc", question: str = "¿Qué es SSO?") -> MagicMock:
    body = MagicMock()
    body.project_id = project_id
    body.question = question
    body.top_k = 10
    return body


def _make_validate_body(project_id: str = "proj-abc") -> MagicMock:
    body = MagicMock()
    body.project_id = project_id
    body.test_case = {"title": "TC-1", "steps": []}
    return body


def _make_session_mock(result: dict[str, Any]) -> tuple[MagicMock, MagicMock]:
    """Retorna (sessionmaker_mock, uc_mock) para testear el router sin DB."""
    uc_mock = MagicMock()
    uc_mock.execute = AsyncMock(return_value=result)

    conn_mock = MagicMock()
    conn_mock.__aenter__ = AsyncMock(return_value=conn_mock)
    conn_mock.__aexit__ = AsyncMock(return_value=None)

    session_mock = MagicMock()
    session_mock.begin = MagicMock(return_value=conn_mock)
    session_mock.connection = AsyncMock(return_value=conn_mock)
    session_mock.__aenter__ = AsyncMock(return_value=session_mock)
    session_mock.__aexit__ = AsyncMock(return_value=None)

    sm_mock = MagicMock(return_value=session_mock)

    return sm_mock, uc_mock


# ---------------------------------------------------------------------------
# test_query_router_emits_rag_pipeline_span_with_project_and_org
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_emits_rag_pipeline_span_with_project_and_org(
    span_exporter: Any,
) -> None:
    """query_knowledge_base emite span rag.pipeline con project.id, org.id,
    rag.chunks_retrieved y rag.retrieval_latency_ms."""
    from mobeats_kb.api.routers.query import query_knowledge_base

    sources = [{"source_url": "s1"}, {"source_url": "s2"}, {"source_url": "s3"}]
    uc_result = {
        "answer": "respuesta",
        "sources": sources,
        "confidence": 0.9,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)

    body = _make_query_body(project_id="proj-abc")
    claims = _make_claims(org_id="org-xyz")

    with (
        patch(
            "mobeats_kb.api.routers.query.QueryKnowledgeUseCase",
            return_value=uc_mock,
        ),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        await query_knowledge_base(
            body=body,
            claims=claims,
            sm=sm_mock,
            llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1, f"Esperaba 1 span rag.pipeline, got {[s.name for s in spans]}"

    span = pipeline_spans[0]
    assert span.attributes["project.id"] == "proj-abc"
    assert span.attributes["org.id"] == "org-xyz"
    assert span.attributes["rag.chunks_retrieved"] == 3
    latency = span.attributes.get("rag.retrieval_latency_ms")
    assert latency is not None and latency >= 0


# ---------------------------------------------------------------------------
# test_query_router_does_not_emit_faithfulness_score
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_does_not_emit_faithfulness_score(
    span_exporter: Any,
) -> None:
    """rag.faithfulness_score NO se setea en el span (RAGAS offline, R6)."""
    from mobeats_kb.api.routers.query import query_knowledge_base

    uc_result = {
        "answer": "respuesta",
        "sources": [{"source_url": "s1"}],
        "confidence": 0.8,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)
    body = _make_query_body()
    claims = _make_claims()

    with (
        patch("mobeats_kb.api.routers.query.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        await query_knowledge_base(
            body=body,
            claims=claims,
            sm=sm_mock,
            llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1

    span = pipeline_spans[0]
    assert "rag.faithfulness_score" not in span.attributes


# ---------------------------------------------------------------------------
# test_validate_router_emits_rag_pipeline_span
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_validate_router_emits_rag_pipeline_span(span_exporter: Any) -> None:
    """validate_test_case emite span rag.pipeline con project.id y org.id."""
    from mobeats_kb.api.routers.validate import validate_test_case

    uc_result = {
        "is_valid": True,
        "issues": [],
        "suggestions": [],
        "confidence": 0.7,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)
    body = _make_validate_body(project_id="proj-abc")
    claims = _make_claims(org_id="org-xyz")

    with (
        patch("mobeats_kb.api.routers.validate.ValidateTestCaseUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.validate.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.validate.set_tenant_guc", new=AsyncMock()),
    ):
        await validate_test_case(
            body=body,
            claims=claims,
            sm=sm_mock,
            llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1, f"Esperaba 1 span rag.pipeline, got {[s.name for s in spans]}"

    span = pipeline_spans[0]
    assert span.attributes["project.id"] == "proj-abc"
    assert span.attributes["org.id"] == "org-xyz"
    # rag.chunks_retrieved NO se emite en /validate: ValidateTestCaseUseCase.execute()
    # solo retorna {is_valid, issues, suggestions, confidence} — sin conteo de chunks.
    assert "rag.chunks_retrieved" not in span.attributes


# ---------------------------------------------------------------------------
# test_query_router_works_without_tracer_provider
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_works_without_tracer_provider() -> None:
    """query_knowledge_base sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.api.routers.query import query_knowledge_base

    uc_result = {
        "answer": "respuesta",
        "sources": [{"source_url": "s1"}],
        "confidence": 0.8,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)
    body = _make_query_body()
    claims = _make_claims()

    with (
        patch("mobeats_kb.api.routers.query.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        response = await query_knowledge_base(
            body=body,
            claims=claims,
            sm=sm_mock,
            llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    assert response is not None
    assert response.answer == "respuesta"
