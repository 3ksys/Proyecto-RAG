"""Tests RED→GREEN para exclusividad de ruteo condicional (B7 F2, tareas 2.14-2.15).

Una request /query (intent=query) debe producir rag.generator y NO rag.validator.
Una request /validate (intent=validate) debe producir rag.validator y NO rag.generator.

Se testea el pipeline completo via build_graph con mocks de todos los ports.
Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from tests.support.llm_stream import scripted_stream

_CHUNK = RetrievedChunk(
    chunk_id="c1",
    text="texto de prueba",
    source_url="https://example.com",
    chunk_index=0,
    score=0.9,
)

_EMBEDDING = Embedding(values=tuple([0.1] * 8))


def _make_query_ports() -> tuple[MagicMock, MagicMock, MagicMock, MagicMock]:
    """Retorna (llm, embedding, search, retrieval) para el path query (intent=query)."""
    from mobeats_kb.ports.llm_port import LLMResult

    llm = MagicMock()
    llm.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    llm.generate = AsyncMock(return_value="respuesta generada")
    # The generator node consumes stream_with_usage (streaming-e-hilo-de-conversacion).
    llm.stream_with_usage = scripted_stream(LLMResult(text="respuesta generada"))

    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=_EMBEDDING)
    embedding._model = "bge-m3"

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(return_value=[_CHUNK])

    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=[])

    return llm, embedding, search, retrieval


def _make_validate_ports() -> tuple[MagicMock, MagicMock, MagicMock, MagicMock]:
    """Retorna (llm, embedding, search, retrieval) para el path validate (intent=validate)."""

    def _tool_side_effect(*args: Any, **kwargs: Any) -> dict[str, Any]:
        tools = kwargs.get("tools", [])
        tool_name = tools[0]["name"] if tools else ""
        if tool_name == "analyze_query":
            return {"intent": "validate", "filters": {}}
        if tool_name == "validate":
            return {"is_valid": True, "issues": [], "suggestions": []}
        return {}

    llm = MagicMock()
    llm.generate_tool = AsyncMock(side_effect=_tool_side_effect)
    llm.generate = AsyncMock(return_value="no debería llamarse")

    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=_EMBEDDING)
    embedding._model = "bge-m3"

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(return_value=[_CHUNK])

    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=[])

    return llm, embedding, search, retrieval


# ---------------------------------------------------------------------------
# test_query_intent_produces_generator_span_not_validator
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_intent_produces_generator_span_not_validator(
    span_exporter: Any,
) -> None:
    """intent=query → rag.generator presente, rag.validator AUSENTE."""
    from mobeats_kb.rag.graph import build_graph

    llm, embedding, search, retrieval = _make_query_ports()
    graph = build_graph(llm=llm, embedding=embedding, search=search, retrieval=retrieval)

    await graph.ainvoke(
        {
            "question": "¿Qué es SSO?",
            "collection_ids": ("proj-1",),
            "org_id": "org-1",
            "top_k": 5,
        }
    )

    spans = span_exporter.get_finished_spans()
    span_names = [s.name for s in spans]

    # generator debe estar presente
    generator_spans = [s for s in spans if s.name == "rag.generator"]
    assert len(generator_spans) >= 1, (
        f"Esperaba al menos 1 span rag.generator, got spans: {span_names}"
    )

    # validator debe estar ausente
    validator_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(validator_spans) == 0, (
        f"rag.validator NO debería estar presente para intent=query, got spans: {span_names}"
    )


# ---------------------------------------------------------------------------
# test_validate_intent_produces_validator_span_not_generator
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_validate_intent_produces_validator_span_not_generator(
    span_exporter: Any,
) -> None:
    """intent=validate → rag.validator presente, rag.generator AUSENTE."""
    from mobeats_kb.rag.graph import build_graph

    llm, embedding, search, retrieval = _make_validate_ports()
    graph = build_graph(llm=llm, embedding=embedding, search=search, retrieval=retrieval)

    await graph.ainvoke(
        {
            "question": "valida este caso de prueba",
            "test_case": {"title": "TC-1", "steps": []},
            "collection_ids": ("proj-1",),
            "org_id": "org-1",
            "top_k": 5,
        }
    )

    spans = span_exporter.get_finished_spans()
    span_names = [s.name for s in spans]

    # validator debe estar presente
    validator_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(validator_spans) >= 1, (
        f"Esperaba al menos 1 span rag.validator, got spans: {span_names}"
    )

    # generator debe estar ausente
    generator_spans = [s for s in spans if s.name == "rag.generator"]
    assert len(generator_spans) == 0, (
        f"rag.generator NO debería estar presente para intent=validate, got spans: {span_names}"
    )
