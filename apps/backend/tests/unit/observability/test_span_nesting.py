"""Test de anidamiento de spans (B7 F2, FIX 2 — AD-B7-2 regression guard).

Verifica que la jerarquía padre/hijo de spans OTel sea correcta a través
de toda la cadena rag.pipeline → nodos RAG → llm.generate.

Estructura esperada para el camino query:
  rag.pipeline
    rag.query_analyzer
      llm.generate          (generate_tool — ClaudeAdapter)
    rag.retriever
    rag.reranker
    rag.generator
      llm.generate          (stream_with_usage — ClaudeAdapter, span NOT current)

Condiciones de determinismo:
  - Se usa el fixture span_exporter (TracerProvider + SimpleSpanProcessor síncrono)
    del conftest de observabilidad; los spans se finalizan antes del assert.
  - Los ports se inyectan como dobles de test (AsyncMock + ClaudeAdapter parcheado).
  - ClaudeAdapter emite los spans llm.generate reales (no mocks) para que la
    propagación de contexto OTel pueda ser verificada.

Nota: los nodos del grafo corren en workers de asyncio, pero el SimpleSpanProcessor
es síncrono y thread-safe.  LangGraph >= 1.0 ejecuta nodos asincrónicamente en el
mismo loop → la propagación de contexto es correcta dentro del mismo event loop.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from tests.support.anthropic_stream import FakeRawStream, fake_messages_stream, text_events

# ---------------------------------------------------------------------------
# Helpers de fakes/dobles
# ---------------------------------------------------------------------------

_CHUNK = RetrievedChunk(
    chunk_id="nesting-chunk-1",
    text="texto de prueba para nesting",
    source_url="https://example.com/nesting",
    chunk_index=0,
    score=0.9,
)

_EMBEDDING = Embedding(values=tuple([0.1] * 8))


def _make_embedding_mock() -> MagicMock:
    m = MagicMock()
    m.embed = AsyncMock(return_value=_EMBEDDING)
    m._model = "bge-m3"
    return m


def _make_retrieval_mock() -> MagicMock:
    m = MagicMock()
    m.semantic_search = AsyncMock(return_value=[_CHUNK])
    return m


def _make_search_mock() -> MagicMock:
    m = MagicMock()
    m.lexical_search = AsyncMock(return_value=[])
    return m


def _make_claude_response(text: str = "respuesta de prueba") -> MagicMock:
    """Mock de respuesta messages.create para ClaudeAdapter.generate()."""
    resp = MagicMock()
    usage = MagicMock()
    usage.input_tokens = 100
    usage.output_tokens = 20
    usage.cache_read_input_tokens = None
    resp.usage = usage
    block = MagicMock()
    block.type = "text"
    block.text = text
    resp.content = [block]
    return resp


def _make_claude_tool_response(intent: str = "query") -> MagicMock:
    """Mock de respuesta messages.create para ClaudeAdapter.generate_tool()."""
    resp = MagicMock()
    usage = MagicMock()
    usage.input_tokens = 150
    usage.output_tokens = 10
    usage.cache_read_input_tokens = None
    resp.usage = usage
    block = MagicMock()
    block.type = "tool_use"
    block.input = {"intent": intent, "filters": {}}
    resp.content = [block]
    return resp


# ---------------------------------------------------------------------------
# Helper: extrae el span por nombre o falla con contexto claro
# ---------------------------------------------------------------------------


def _find_span(spans: list[Any], name: str) -> Any:
    found = [s for s in spans if s.name == name]
    assert len(found) >= 1, f"Esperaba al menos 1 span '{name}', got {[s.name for s in spans]}"
    return found[0]


# ---------------------------------------------------------------------------
# Test principal: jerarquía de spans con rag.pipeline como raíz
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_rag_pipeline_span_nesting_all_spans_share_trace_id(
    span_exporter: Any,
) -> None:
    """Todos los spans del pipeline comparten el mismo trace_id (sin fragmentación).

    Se corre el grafo completo (build_graph + ainvoke) dentro del span rag.pipeline
    del router query.py.  El fixture span_exporter instala el TracerProvider global,
    por lo que los spans de los nodos y de ClaudeAdapter caen en el mismo exporter.
    """
    from opentelemetry import trace

    from mobeats_kb.infrastructure.adapters.llm.claude_adapter import ClaudeAdapter
    from mobeats_kb.rag.graph import build_graph

    adapter = ClaudeAdapter(api_key="test-key", model="claude-sonnet-4-6")
    embedding = _make_embedding_mock()
    retrieval = _make_retrieval_mock()
    search = _make_search_mock()

    tool_resp = _make_claude_tool_response(intent="query")
    # The query_analyzer calls messages.create (generate_tool); the generator streams
    # (messages.stream, through the SDK's real stream classes over a fake transport).
    raw = FakeRawStream(text_events("respuesta ", "generada", input_tokens=10, output_tokens=2))

    with (
        patch.object(adapter._client.messages, "create", AsyncMock(return_value=tool_resp)),
        patch.object(adapter._client.messages, "stream", fake_messages_stream(raw)),
    ):
        graph = build_graph(
            llm=adapter,
            embedding=embedding,
            search=search,
            retrieval=retrieval,
        )

        # Envolver la ejecución en un span rag.pipeline manual (replica el router)
        tracer = trace.get_tracer("mobeats_kb.rag.pipeline")
        with tracer.start_as_current_span("rag.pipeline") as pipeline_span:
            pipeline_span.set_attribute("project.id", "proj-nesting")
            pipeline_span.set_attribute("org.id", "org-nesting")
            await graph.ainvoke(
                {
                    "question": "¿Qué es el anidamiento de spans?",
                    "collection_ids": ("proj-nesting",),
                    "org_id": "org-nesting",
                    "top_k": 5,
                }
            )

    spans = span_exporter.get_finished_spans()

    # --- (a) Todos comparten el mismo trace_id ---
    trace_ids = {s.context.trace_id for s in spans}
    assert len(trace_ids) == 1, (
        f"Fragmentación de traza detectada: se encontraron {len(trace_ids)} trace_ids distintos "
        f"en lugar de 1.  Spans: {[(s.name, hex(s.context.trace_id)) for s in spans]}"
    )

    # Recoger spans por nombre
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1, f"Esperaba 1 span rag.pipeline, got {[s.name for s in spans]}"
    pipeline = pipeline_spans[0]

    # --- (b) Nodos RAG tienen parent == rag.pipeline ---
    # rag.embedder is a SIBLING of rag.query_analyzer under rag.pipeline even though
    # the two run concurrently (query-latency-baseline). rag.lexical_search is the
    # lexical node's own span since bm25-terminos-de-busqueda, so it is a sibling too.
    for node_name in (
        "rag.query_analyzer",
        "rag.embedder",
        "rag.retriever",
        "rag.lexical_search",
        "rag.reranker",
        "rag.generator",
    ):
        node_span = _find_span(spans, node_name)
        assert node_span.parent is not None, (
            f"El span '{node_name}' no tiene parent_span_id — "
            "se esperaba que estuviera anidado bajo rag.pipeline."
        )
        assert node_span.parent.span_id == pipeline.context.span_id, (
            f"El span '{node_name}' tiene parent.span_id="
            f"{hex(node_span.parent.span_id)!r} pero se esperaba "
            f"el span_id de rag.pipeline={hex(pipeline.context.span_id)!r}"
        )

    # rag.embedder mide el embedding de la pregunta: lo identifica rag.node y no
    # lleva ni la pregunta ni el vector en ningún atributo.
    embedder_span = _find_span(spans, "rag.embedder")
    assert embedder_span.attributes is not None
    assert embedder_span.attributes["rag.node"] == "embedder"
    assert "anidamiento" not in repr(dict(embedder_span.attributes))

    # --- (c) llm.generate tiene parent == rag.generator ---
    # El generator consume adapter.stream_with_usage(), que abre su span llm.generate
    # con start_span (no current): igual toma rag.generator como padre.
    # Puede haber más de un llm.generate (query_analyzer también llama generate_tool
    # que emite llm.generate).  Buscamos el que tiene parent == rag.generator.
    generator_span = _find_span(spans, "rag.generator")
    llm_spans = [s for s in spans if s.name == "llm.generate"]
    assert llm_spans, "No se encontró ningún span llm.generate — ¿ClaudeAdapter no emite spans?"

    gen_sid = generator_span.context.span_id
    llm_under_generator = [
        s for s in llm_spans if s.parent is not None and s.parent.span_id == gen_sid
    ]
    llm_parents = [hex(s.parent.span_id) if s.parent else None for s in llm_spans]
    assert llm_under_generator, (
        f"Ningún span llm.generate tiene parent == rag.generator "
        f"(span_id={hex(gen_sid)}).  "
        f"llm.generate parents: {llm_parents}.  "
        "Esto indica que la propagación de contexto OTel está rota "
        "entre generator.py y ClaudeAdapter."
    )
