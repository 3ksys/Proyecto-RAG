"""Tests RED→GREEN para los spans inline de nodos RAG (B7 F2, tareas 2.4-2.9).

Cubre los 5 nodos: query_analyzer, retriever, reranker, generator, validator.
Cada nodo tiene:
  - Test de span con atributos esperados (requiere span_exporter fixture).
  - Test de no-op sin TracerProvider (sin fixture, solo valida que no lanza).

Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.ports.retrieval_port import RetrievedChunk

# ---------------------------------------------------------------------------
# Helpers compartidos
# ---------------------------------------------------------------------------

_CHUNK = RetrievedChunk(
    chunk_id="chunk-1",
    text="texto de prueba",
    source_url="https://example.com/doc",
    chunk_index=0,
    score=0.85,
)

_EMBEDDING = Embedding(values=tuple([0.1] * 8))


def _make_llm_mock(intent: str = "query") -> MagicMock:
    from mobeats_kb.ports.llm_port import LLMResult

    llm = MagicMock()
    llm.generate_tool = AsyncMock(return_value={"intent": intent, "filters": {}})
    llm.generate = AsyncMock(return_value="respuesta generada")
    # generate_with_usage is called by the generator node (B8-usage feature).
    llm.generate_with_usage = AsyncMock(return_value=LLMResult(text="respuesta generada"))
    return llm


def _make_retriever_ports(
    semantic_result: list[RetrievedChunk] | None = None,
    lexical_result: list[dict[str, Any]] | None = None,
) -> tuple[MagicMock, MagicMock, MagicMock]:
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=_EMBEDDING)
    embedding._model = "bge-m3"

    retrieval = MagicMock()
    retrieval.semantic_search = AsyncMock(return_value=semantic_result or [_CHUNK])

    search = MagicMock()
    search.lexical_search = AsyncMock(return_value=lexical_result or [])

    return embedding, retrieval, search


# ---------------------------------------------------------------------------
# query_analyzer
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_analyzer_emits_rag_query_analyzer_span_with_intent(
    span_exporter: Any,
) -> None:
    """query_analyzer emite span rag.query_analyzer con rag.node y rag.intent."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm_mock(intent="query")
    node = make_query_analyzer(llm)

    state: dict[str, Any] = {
        "question": "¿Cuál es la política de reembolso?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    qa_spans = [s for s in spans if s.name == "rag.query_analyzer"]
    assert len(qa_spans) == 1, f"Esperaba 1 span rag.query_analyzer, got {[s.name for s in spans]}"

    span = qa_spans[0]
    assert span.attributes["rag.node"] == "query_analyzer"
    assert span.attributes["rag.intent"] == "query"


@pytest.mark.asyncio
async def test_query_analyzer_works_without_tracer_provider() -> None:
    """query_analyzer sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    llm = _make_llm_mock(intent="query")
    node = make_query_analyzer(llm)

    state: dict[str, Any] = {
        "question": "¿Cuál es la política de reembolso?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
    }
    result = await node(state)  # type: ignore[arg-type]
    assert result["intent"] == "query"


# ---------------------------------------------------------------------------
# retriever
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_emits_rag_retriever_span_with_hit_counts(
    span_exporter: Any,
) -> None:
    """retriever emite span rag.retriever con hit counts y embed_model."""
    from mobeats_kb.rag.nodes.retriever import make_retriever

    sem_hits = [_CHUNK] * 5
    lex_hits = [
        {
            "id": f"lex-{i}",
            "text": f"text {i}",
            "source_url": "",
            "chunk_index": i,
            "org_id": "o",
            "collection_ids": ("p",),
        }
        for i in range(3)
    ]
    embedding, retrieval, search = _make_retriever_ports(
        semantic_result=sem_hits,
        lexical_result=lex_hits,
    )
    node = make_retriever(embedding, retrieval, search)

    state: dict[str, Any] = {
        "question": "¿Cómo configuro el SSO?",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 10,
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    ret_spans = [s for s in spans if s.name == "rag.retriever"]
    assert len(ret_spans) == 1, f"Esperaba 1 span rag.retriever, got {[s.name for s in spans]}"

    span = ret_spans[0]
    assert span.attributes["rag.node"] == "retriever"
    assert span.attributes["rag.semantic_hits_count"] == 5
    assert span.attributes["rag.lexical_hits_count"] == 3
    assert span.attributes["rag.embed_model"] != ""


@pytest.mark.asyncio
async def test_retriever_works_without_tracer_provider() -> None:
    """retriever sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.retriever import make_retriever

    embedding, retrieval, search = _make_retriever_ports()
    node = make_retriever(embedding, retrieval, search)

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("p",),
        "org_id": "o",
        "top_k": 5,
    }
    result = await node(state)  # type: ignore[arg-type]
    assert "semantic_hits" in result
    assert "lexical_hits" in result


# ---------------------------------------------------------------------------
# retriever — "the index cannot answer" vs "BM25 found nothing"
#
# Both outcomes leave ``rag.lexical_hits_count == 0``, so that attribute alone
# CANNOT tell an operator whether the hybrid half is broken or simply quiet.
# These two tests are a pair: neither one is meaningful without the other,
# because what is under test is the DIFFERENCE between them.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retriever_names_the_cause_when_the_lexical_branch_degrades(
    span_exporter: Any,
) -> None:
    """A degraded lexical branch MUST carry a machine-readable REASON on the span.

    ``rag.lexical_degraded`` alone collapses two operationally opposite
    conditions: a transient infra failure (retry / wait) and a stale index
    mapping (recreate + re-index; retrying never helps). The reason attribute is
    what makes them different in the trace.
    """
    from mobeats_kb.ports.search_port import StaleSearchIndexError
    from mobeats_kb.rag.nodes.retriever import make_retriever

    embedding, retrieval, search = _make_retriever_ports()
    search.lexical_search = AsyncMock(
        side_effect=StaleSearchIndexError("index 'mobeats-kb-chunks' has no collection_id ...")
    )
    node = make_retriever(embedding, retrieval, search)

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 5,
    }
    result = await node(state)  # type: ignore[arg-type]

    assert result["lexical_hits"] == []
    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.retriever")
    assert span.attributes["rag.lexical_degraded"] is True
    assert span.attributes["rag.lexical_degraded_reason"] == "StaleSearchIndexError", (
        "the reason MUST identify the failure family, not just that one occurred; "
        f"got {span.attributes.get('rag.lexical_degraded_reason')!r}"
    )
    assert span.attributes["rag.lexical_hits_count"] == 0


@pytest.mark.asyncio
async def test_retriever_reports_no_degradation_when_bm25_simply_found_nothing(
    span_exporter: Any,
) -> None:
    """A genuine empty lexical result MUST NOT look degraded.

    This is the half that makes the pair informative. If the degradation
    attributes were set unconditionally — or never cleared — an operator reading
    the trace could not use them to tell the two zeroes apart, which is the whole
    point of adding them.
    """
    from mobeats_kb.rag.nodes.retriever import make_retriever

    embedding, retrieval, search = _make_retriever_ports(lexical_result=[])
    node = make_retriever(embedding, retrieval, search)

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 5,
    }
    await node(state)  # type: ignore[arg-type]

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.retriever")
    assert span.attributes["rag.lexical_hits_count"] == 0
    assert "rag.lexical_degraded" not in span.attributes, (
        "an ordinary empty BM25 result MUST NOT be reported as a degradation"
    )
    assert "rag.lexical_degraded_reason" not in span.attributes


@pytest.mark.asyncio
async def test_retriever_publishes_the_collection_scope_size(
    span_exporter: Any,
) -> None:
    """The THIRD cause of zero lexical hits — an empty scope — MUST also be readable.

    A subject with no folder enabled resolves to an empty collection set, which
    matches nothing by construction. That zero is neither a degradation nor a
    BM25 miss, and without the scope size in the trace it is indistinguishable
    from either.
    """
    from mobeats_kb.rag.nodes.retriever import make_retriever

    embedding, retrieval, search = _make_retriever_ports(lexical_result=[])
    node = make_retriever(embedding, retrieval, search)

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": (),
        "org_id": "org-1",
        "top_k": 5,
    }
    await node(state)  # type: ignore[arg-type]

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.retriever")
    assert span.attributes["rag.collection_scope_size"] == 0


# ---------------------------------------------------------------------------
# reranker
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reranker_emits_rag_reranker_span_with_rrf_and_confidence(
    span_exporter: Any,
) -> None:
    """reranker emite span rag.reranker con rrf_k=60, fused_unique_count y confidence."""
    from mobeats_kb.rag.nodes.reranker import make_reranker

    # 4 semantic + 3 lexical, 2 solapados -> 5 únicos
    sem_hits = [
        RetrievedChunk(chunk_id=f"c{i}", text="t", source_url="", chunk_index=i, score=0.9)
        for i in range(4)
    ]
    lex_hits = [
        {
            "id": f"c{i}",
            "text": "t",
            "source_url": "",
            "chunk_index": i,
            "org_id": "o",
            "collection_ids": ("p",),
        }
        for i in range(2, 5)  # ids c2, c3, c4 — c2 y c3 solapan con sem
    ]

    node = make_reranker()
    state: dict[str, Any] = {
        "semantic_hits": sem_hits,
        "lexical_hits": lex_hits,
        "top_k": 10,
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    rr_spans = [s for s in spans if s.name == "rag.reranker"]
    assert len(rr_spans) == 1, f"Esperaba 1 span rag.reranker, got {[s.name for s in spans]}"

    span = rr_spans[0]
    assert span.attributes["rag.node"] == "reranker"
    assert span.attributes["rag.rrf_k"] == 60
    fused = span.attributes["rag.fused_unique_count"]
    assert fused == 5, f"Esperaba 5 chunks únicos, got {fused}"
    conf = span.attributes["rag.confidence"]
    assert 0.0 <= conf <= 1.0


@pytest.mark.asyncio
async def test_reranker_works_without_tracer_provider() -> None:
    """reranker sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.reranker import make_reranker

    node = make_reranker()
    state: dict[str, Any] = {
        "semantic_hits": [_CHUNK],
        "lexical_hits": [],
        "top_k": 5,
    }
    result = await node(state)  # type: ignore[arg-type]
    assert "reranked_chunks" in result
    assert "confidence" in result


# ---------------------------------------------------------------------------
# generator
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generator_emits_rag_generator_span(span_exporter: Any) -> None:
    """generator emite span rag.generator con rag.node = 'generator'."""
    from mobeats_kb.rag.nodes.generator import make_generator

    llm = _make_llm_mock()
    node = make_generator(llm)

    state: dict[str, Any] = {
        "question": "¿Qué es SSO?",
        "reranked_chunks": [_CHUNK],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    gen_spans = [s for s in spans if s.name == "rag.generator"]
    assert len(gen_spans) == 1, f"Esperaba 1 span rag.generator, got {[s.name for s in spans]}"

    span = gen_spans[0]
    assert span.attributes["rag.node"] == "generator"


@pytest.mark.asyncio
async def test_generator_works_without_tracer_provider() -> None:
    """generator sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.generator import make_generator

    llm = _make_llm_mock()
    node = make_generator(llm)

    state: dict[str, Any] = {
        "question": "¿Qué es SSO?",
        "reranked_chunks": [_CHUNK],
    }
    result = await node(state)  # type: ignore[arg-type]
    assert "answer" in result
    assert "sources" in result


# ---------------------------------------------------------------------------
# validator
# ---------------------------------------------------------------------------


def _make_validator_llm(is_valid: bool | None = True, issues: list[str] | None = None) -> MagicMock:
    llm = MagicMock()
    llm.generate_tool = AsyncMock(
        return_value={
            "is_valid": is_valid,
            "issues": issues or [],
            "suggestions": [],
        }
    )
    return llm


@pytest.mark.asyncio
async def test_validator_emits_rag_validator_span_valid_no_issues(
    span_exporter: Any,
) -> None:
    """validator emite span rag.validator con is_valid=True y issues_count=0."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=True, issues=[])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-1", "steps": []},
        "reranked_chunks": [_CHUNK],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    val_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(val_spans) == 1, f"Esperaba 1 span rag.validator, got {[s.name for s in spans]}"

    span = val_spans[0]
    assert span.attributes["rag.node"] == "validator"
    assert span.attributes["rag.is_valid"] is True
    assert span.attributes["rag.issues_count"] == 0


@pytest.mark.asyncio
async def test_validator_emits_rag_validator_span_invalid_with_issues(
    span_exporter: Any,
) -> None:
    """validator emite is_valid=False e issues_count=2 cuando hay problemas."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=False, issues=["hallucination detected", "source missing"])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-2", "steps": []},
        "reranked_chunks": [_CHUNK],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    val_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(val_spans) == 1

    span = val_spans[0]
    assert span.attributes["rag.is_valid"] is False
    assert span.attributes["rag.issues_count"] == 2


@pytest.mark.asyncio
async def test_validator_skips_is_valid_when_none(span_exporter: Any) -> None:
    """validator NO setea rag.is_valid si el resultado retorna None."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=None, issues=[])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-3", "steps": []},
        "reranked_chunks": [],
    }
    await node(state)  # type: ignore[arg-type]

    spans = span_exporter.get_finished_spans()
    val_spans = [s for s in spans if s.name == "rag.validator"]
    assert len(val_spans) == 1

    span = val_spans[0]
    assert "rag.is_valid" not in span.attributes


@pytest.mark.asyncio
async def test_validator_works_without_tracer_provider() -> None:
    """validator sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.rag.nodes.validator import make_validator

    llm = _make_validator_llm(is_valid=True, issues=[])
    node = make_validator(llm=llm, embedding=MagicMock(), retrieval=MagicMock(), search=MagicMock())

    state: dict[str, Any] = {
        "test_case": {"title": "TC-1", "steps": []},
        "reranked_chunks": [_CHUNK],
    }
    result = await node(state)  # type: ignore[arg-type]
    assert "is_valid" in result
    assert "issues" in result
