"""query_analyzer: the ``inventory`` intent and the guarded ``client_mention``.

Spec: rag-graph §query-analyzer-clasifica-intent-y-extrae-filtros and
§query-analyzer-extrae-la-mencion-de-cliente-validada; custom-spans-llm-rag
§spans-del-catalogo-del-inventario-y-de-la-descarga (the mention never reaches a span).

The LLM seam is the analyzer's tool-call result, so every classification is injected.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.rag.state import HistoryTurn, RAGState


def _reset_tracer_provider() -> None:
    trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]


@pytest.fixture
def span_exporter():  # type: ignore[no-untyped-def]
    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
    _reset_tracer_provider()


def _llm(result: dict[str, Any]) -> AsyncMock:
    mock = AsyncMock(spec=LLMPort)
    mock.generate_tool.return_value = result
    return mock


def _state(question: str) -> RAGState:
    return RAGState(question=question)


def _followup_state(question: str) -> RAGState:
    turn = HistoryTurn(
        question="¿Qué clientes tienen documentación?",
        answer="Estos son los documentos de clientes.",
        source_collection_ids=(),
        cited_sources=(),
    )
    return RAGState(question=question, retrieval_question=question, history=[turn])


async def _analyze(state: RAGState, **tool_result: object) -> dict[str, Any]:
    from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

    return await make_query_analyzer(_llm(dict(tool_result)))(state)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_query_analyzer_classifies_inventory_intent() -> None:
    result = await _analyze(
        _state("¿Qué documentos de clientes tenés disponibles?"), intent="inventory", filters={}
    )

    assert result["intent"] == "inventory"
    assert "client_mention" not in result


def test_both_analyze_query_tools_declare_inventory_and_client_mention() -> None:
    from mobeats_kb.rag.nodes.query_analyzer import (
        _ANALYZE_QUERY_TOOL,
        _FOLLOWUP_SYSTEM_PROMPT,
        _SYSTEM_PROMPT,
        _followup_tool,
    )

    for tool in (_ANALYZE_QUERY_TOOL, _followup_tool()):
        schema = tool["input_schema"]
        assert schema["properties"]["intent"]["enum"] == [
            "query",
            "validate",
            "aggregate",
            "inventory",
        ]
        assert schema["properties"]["client_mention"] == {"type": "string", "maxLength": 100}
        assert schema["required"] == ["intent"]

    for prompt in (_SYSTEM_PROMPT, _FOLLOWUP_SYSTEM_PROMPT):
        assert "'inventory'" in prompt
        # The definition: WHICH documents exist, not what they say.
        assert "WHICH documents exist" in prompt
        # Topic existence and content requests stay 'query'.
        assert "conciliación bancaria" in prompt
        assert "Resumime la documentación de Ripio" in prompt
        # The mandatory tiebreak.
        assert "between 'inventory' and 'query'" in prompt
        assert "'client_mention'" in prompt


@pytest.mark.asyncio
async def test_client_mention_drops_words_absent_from_the_question() -> None:
    result = await _analyze(
        _state("¿Qué documentación tenemos del proyecto Ripio?"),
        intent="inventory",
        client_mention="Ripio Wallet",
    )

    assert result["client_mention"] == "Ripio"


@pytest.mark.asyncio
async def test_client_mention_matches_ignoring_case_and_accents_and_keeps_llm_spelling() -> None:
    result = await _analyze(
        _state("Listame los documentos de LOPEZ HERMANOS"),
        intent="inventory",
        client_mention="López Hermanos López",
    )

    assert result["client_mention"] == "López Hermanos"


@pytest.mark.asyncio
async def test_follow_up_client_mention_is_checked_against_the_rewrite() -> None:
    result = await _analyze(
        _followup_state("¿y de ese cliente?"),
        intent="inventory",
        standalone_question="documentos de López Hermanos",
        client_mention="López Hermanos",
    )

    assert result["client_mention"] == "López Hermanos"
    assert result["retrieval_question"] == "documentos de López Hermanos"


@pytest.mark.asyncio
async def test_follow_up_client_mention_absent_from_the_rewrite_is_dropped() -> None:
    """A word only in the typed question is not in the retrieved text: dropped."""
    result = await _analyze(
        _followup_state("¿y de Zeta?"),
        intent="inventory",
        standalone_question="documentos de López Hermanos",
        client_mention="Zeta",
    )

    assert "client_mention" not in result


@pytest.mark.asyncio
@pytest.mark.parametrize("intent", ["query", "validate", "aggregate"])
async def test_client_mention_is_ignored_unless_intent_is_inventory(intent: str) -> None:
    result = await _analyze(
        _state("¿Cómo se configuró el límite de crédito para Ripio?"),
        intent=intent,
        client_mention="Ripio",
    )

    assert "client_mention" not in result


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mention",
    ["", "   ", 7, None, ["Ripio"], "Zeta Industrial"],
    ids=["empty", "blank", "int", "none", "list", "no-surviving-word"],
)
async def test_invalid_client_mention_is_not_written(mention: object) -> None:
    result = await _analyze(
        _state("¿Qué documentación tenemos del proyecto Ripio?"),
        intent="inventory",
        client_mention=mention,
    )

    assert "client_mention" not in result


@pytest.mark.asyncio
async def test_invalid_client_mention_is_not_written_over_the_length_limit() -> None:
    at_limit = "Ripio" + " " * 95
    over_limit = "Ripio" + " " * 96
    assert len(at_limit) == 100
    assert len(over_limit) == 101
    question = "¿Qué documentación tenemos del proyecto Ripio?"

    accepted = await _analyze(_state(question), intent="inventory", client_mention=at_limit)
    rejected = await _analyze(_state(question), intent="inventory", client_mention=over_limit)

    assert accepted["client_mention"] == "Ripio"
    assert "client_mention" not in rejected


@pytest.mark.asyncio
async def test_query_analyzer_span_never_carries_the_client_mention(
    span_exporter: InMemorySpanExporter,
) -> None:
    result = await _analyze(
        _state("¿Qué documentación tenemos del proyecto Ripio?"),
        intent="inventory",
        client_mention="Ripio",
        search_terms="Ripio",
    )
    assert result["client_mention"] == "Ripio"

    spans = [s for s in span_exporter.get_finished_spans() if s.name == "rag.query_analyzer"]
    assert spans
    for span in spans:
        for key, value in (span.attributes or {}).items():
            assert "ripio" not in str(value).casefold(), key
