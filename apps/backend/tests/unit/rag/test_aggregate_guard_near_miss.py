"""Over-refusal near-miss suite — tabular-aggregation-guard (mandatory guard rail).

Spec: aggregate-query-guard §refusal-requires-the-tabular-source-conjunction —
these four scenarios are the guard rail against the change's largest risk
(over-refusal). None is optional coverage:

  (a) single-cell lookup over a tabular source -> still answered (generator)
  (b) filtered lookup over a tabular source     -> still answered (generator)
  (c) an aggregate-SOUNDING word on a single-record question -> classified
      "query" (never routed to the guard at all)
  (d) a non-tabular aggregate question -> NOT refused (recorded exposure,
      routes to generator — deliberately deferred, not fixed, by this change)

Built on build_graph with a faked analyzer (AsyncMock(spec=LLMPort), per the
existing test_query_analyzer_node.py:32-39 pattern) and a faked reranker via
real retrieval/search fakes feeding real reranker logic — no LLM judgment, no
DB, no testcontainers.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.ports.llm_port import LLMPort, LLMResult
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.graph import build_graph
from tests.support.llm_stream import scripted_stream

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _tabular_chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="c1",
        text="Sheet1 | Registro: 12 | Saldo: 4500.00",
        source_url="s3://bucket/cta-cte.xlsx",
        chunk_index=0,
        score=0.95,
        source_id="src-xlsx-1",
    )


def _non_tabular_chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="c1",
        text="Q3 planning meeting notes — attendance and agenda items.",
        source_url="s3://bucket/q3-meetings.txt",
        chunk_index=0,
        score=0.9,
        source_id="src-txt-1",
    )


def _build(
    *,
    intent: str,
    chunk: RetrievedChunk,
    content_types: dict[str, str],
    answer_text: str = "answer",
) -> tuple[object, AsyncMock]:
    llm = AsyncMock(spec=LLMPort)
    llm.generate_tool = AsyncMock(return_value={"intent": intent, "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text=answer_text))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[chunk])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    class _Reader:
        async def get_content_types(self, source_ids):
            return content_types

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=_Reader(),
    )
    return graph, llm


# ---------------------------------------------------------------------------
# (a) single-cell lookup over a tabular source — still answered
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_single_cell_lookup_over_tabular_source_still_reaches_generator() -> None:
    """ "¿Cuál es el Saldo del movimiento con Registro 12?" — intent=query -> generator."""
    graph, llm = _build(
        intent="query",
        chunk=_tabular_chunk(),
        content_types={"src-xlsx-1": _XLSX_MIME},
        answer_text="El Saldo del Registro 12 es 4500.00",
    )
    result = await graph.ainvoke(
        {
            "question": "¿Cuál es el Saldo del movimiento con Registro 12?",
            "collection_ids": ("p",),
            "org_id": "o",
            "top_k": 5,
        }
    )

    assert result["answer"] == "El Saldo del Registro 12 es 4500.00"
    assert result["sources"] != []
    # Post-apply-review W6: llm.generate.assert_not_called() was VACUOUS — no node in
    # this graph ever calls .generate() (the generator node calls stream_with_usage()),
    # so that assertion passed unconditionally regardless of whether routing was correct.
    # Assert the REAL, meaningful fact instead: the generator actually ran.
    llm.stream_with_usage.assert_called_once()


# ---------------------------------------------------------------------------
# (b) filtered lookup over a tabular source — still answered
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_filtered_lookup_over_tabular_source_still_reaches_generator() -> None:
    """ "¿Qué movimientos hay en la fecha 2026-03-01?" — intent=query -> generator."""
    graph, llm = _build(
        intent="query",
        chunk=_tabular_chunk(),
        content_types={"src-xlsx-1": _XLSX_MIME},
        answer_text="Movimientos del 2026-03-01: ...",
    )
    result = await graph.ainvoke(
        {
            "question": "¿Qué movimientos hay en la fecha 2026-03-01?",
            "collection_ids": ("p",),
            "org_id": "o",
            "top_k": 5,
        }
    )

    assert result["answer"] == "Movimientos del 2026-03-01: ..."
    assert result["confidence"] is not None


# ---------------------------------------------------------------------------
# (c) aggregate-sounding word on a single-record question — classified "query",
#     never routed to the guard at all
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_aggregate_sounding_word_on_single_record_question_is_not_guarded() -> None:
    """ "¿Cuál es el total en la fila con Registro 45?" contains "total" but the
    analyzer classifies it "query" — the guard node must never even run."""
    reader_called = {"value": False}

    class _SpyReader:
        async def get_content_types(self, source_ids):
            reader_called["value"] = True
            return {"src-xlsx-1": _XLSX_MIME}

    llm = AsyncMock(spec=LLMPort)
    llm.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="El total en la fila es 45"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    retrieval.semantic_search = AsyncMock(return_value=[_tabular_chunk()])
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    graph = build_graph(
        llm=llm,
        embedding=embedding,
        search=search,
        retrieval=retrieval,
        source_format_reader=_SpyReader(),
    )
    result = await graph.ainvoke(
        {
            "question": "¿Cuál es el total en la fila con Registro 45?",
            "collection_ids": ("p",),
            "org_id": "o",
            "top_k": 5,
        }
    )

    assert result["answer"] == "El total en la fila es 45"
    assert reader_called["value"] is False, (
        "The format-reader port must NEVER be called for intent='query', "
        "even when the question contains an aggregate-sounding word."
    )


# ---------------------------------------------------------------------------
# (d) non-tabular aggregate question — NOT refused, recorded exposure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_non_tabular_aggregate_question_is_not_refused() -> None:
    """ "how many meetings in Q3" over a transcript source — intent=aggregate but
    NON-tabular -> routes to generator, unguarded (deliberately deferred exposure,
    per design's Open Questions and spec's dedicated scenario — not a defect this
    change fixes)."""
    graph, llm = _build(
        intent="aggregate",
        chunk=_non_tabular_chunk(),
        content_types={"src-txt-1": "text/plain"},
        answer_text="There were 6 meetings in Q3 based on the retrieved notes.",
    )
    result = await graph.ainvoke(
        {"question": "how many meetings in Q3", "collection_ids": ("p",), "org_id": "o", "top_k": 5}
    )

    assert result["answer"] == "There were 6 meetings in Q3 based on the retrieved notes."
    assert result["sources"] != []
    assert result["confidence"] is not None
