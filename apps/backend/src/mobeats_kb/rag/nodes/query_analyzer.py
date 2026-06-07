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

from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.rag.state import RAGState

_ANALYZE_QUERY_TOOL: dict[str, Any] = {
    "name": "analyze_query",
    "description": "Classify the user request intent and extract filters.",
    "input_schema": {
        "type": "object",
        "properties": {
            "intent": {
                "type": "string",
                "enum": ["query", "validate"],
            },
            "filters": {
                "type": "object",
            },
        },
        "required": ["intent"],
    },
}

_SYSTEM_PROMPT = (
    "Classify the user question into one of the intents: 'query' (information lookup) "
    "or 'validate' (checking correctness). Extract any structured filters present in the question."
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
        result = await llm.generate_tool(
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": state["question"]}],
            tools=[_ANALYZE_QUERY_TOOL],
            tool_choice={"type": "tool", "name": "analyze_query"},
        )
        return {
            "intent": result["intent"],
            "filters": result.get("filters", {}),
        }

    return query_analyzer
