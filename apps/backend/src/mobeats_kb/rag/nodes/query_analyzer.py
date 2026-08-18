"""query_analyzer — RAG node that classifies user intent and extracts filters.

Factory: make_query_analyzer(llm: LLMPort) -> async node callable.

Hexagonal rule: depends ONLY on injected LLMPort (port layer). MUST NOT import
mobeats_kb.infrastructure or any vendor SDK.

Fail-closed: LLMUnavailableError and LLMResponseError are NOT caught here —
they propagate to the caller (LangGraph error handler or the router).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.rag.state import RAGState

_TRACER_NAME = __name__

_ANALYZE_QUERY_TOOL: dict[str, Any] = {
    "name": "analyze_query",
    "description": "Classify the user request intent and extract filters.",
    "input_schema": {
        "type": "object",
        "properties": {
            "intent": {
                "type": "string",
                "enum": ["query", "validate", "aggregate"],
            },
            "filters": {
                "type": "object",
            },
        },
        "required": ["intent"],
    },
}

_SYSTEM_PROMPT = (
    "Classify the user question into one of the intents: 'query' (information lookup), "
    "'validate' (checking correctness), or 'aggregate'. Extract any structured filters "
    "present in the question.\n\n"
    "'aggregate' means the answer requires computing over MORE RECORDS than the question "
    "identifies — a total, sum, count, average, max, or min over a row set, including a "
    "filtered set (e.g. 'total debits in March'). It is NOT aggregate when the question "
    "identifies its record(s) explicitly — e.g. 'the debit on row 3' or 'the balance on "
    "2026-03-14' — even if it contains a word like 'total' or 'sum'.\n\n"
    "TIEBREAK (mandatory): if it is genuinely unclear whether the question is aggregate or "
    "a specific-record lookup, classify it as 'query', never 'aggregate'. Under-refusal is "
    "the safer failure mode — a wrongly-refused specific lookup is worse than a wrongly-"
    "answered aggregate."
)


def make_query_analyzer(llm: LLMPort) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async RAG node that classifies intent and extracts filters.

    Args:
        llm: An injected LLMPort implementation.

    Returns:
        An async callable suitable for use as a LangGraph node.
        The node returns a partial state dict with keys: intent, filters.
    """

    async def query_analyzer(state: RAGState) -> dict[str, Any]:
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.query_analyzer") as span:
            span.set_attribute("rag.node", "query_analyzer")
            result = await llm.generate_tool(
                system=_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": state["question"]}],
                tools=[_ANALYZE_QUERY_TOOL],
                tool_choice={"type": "tool", "name": "analyze_query"},
            )
            span.set_attribute("rag.intent", result["intent"])
            return {
                "intent": result["intent"],
                "filters": result.get("filters", {}),
            }

    return query_analyzer
