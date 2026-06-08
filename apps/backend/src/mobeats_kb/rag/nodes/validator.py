"""validator — RAG node that validates a test case against retrieved knowledge.

Factory: make_validator(llm, embedding, retrieval, search) -> async node callable.

Design §6 (B5 F5):
  - Receives the 4 ports in its factory (design §6) to match the composition root
    signature, but the initial implementation uses ONLY reranked_chunks from state
    (does NOT re-run retrieval).
  - Uses generate_tool with tool_choice={"type": "tool", "name": "validate"} to
    produce a structured validation result.

Hexagonal rule: depends ONLY on injected ports (LLMPort surface). MUST NOT import
mobeats_kb.infrastructure or any vendor SDK (anthropic, etc.).

Fail-closed: LLMUnavailableError and LLMResponseError are NOT caught here —
they propagate to the caller.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.state import RAGState

_TRACER_NAME = __name__

_VALIDATION_SYSTEM_PROMPT = (
    "You are a test-case quality reviewer. Given a test case and reference knowledge chunks, "
    "determine if the test case is valid, complete, and correct according to the knowledge base. "
    "Identify specific issues and provide actionable suggestions for improvement. "
    "Only use information from the provided chunks — do NOT invent facts."
)

_VALIDATE_TOOL: dict[str, Any] = {
    "name": "validate",
    "description": "Assess whether the test case is valid against the reference knowledge.",
    "input_schema": {
        "type": "object",
        "properties": {
            "is_valid": {
                "type": "boolean",
                "description": "True if the test case is valid and complete.",
            },
            "issues": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of identified issues with the test case.",
            },
            "suggestions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of improvement suggestions for the test case.",
            },
        },
        "required": ["is_valid", "issues"],
    },
}


def make_validator(
    llm: Any,
    embedding: Any,
    retrieval: Any,
    search: Any,
) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Factory that returns the validator node.

    The node uses ONLY the LLM port and the already-reranked chunks from state.
    The embedding/retrieval/search ports are accepted to match the composition root
    signature (design §6) but are not used in this initial implementation.

    Args:
        llm:       An LLMPort implementation with generate_tool().
        embedding: An EmbeddingPort implementation (reserved for future re-retrieval).
        retrieval: A RetrievalPort implementation (reserved for future re-retrieval).
        search:    A SearchPort implementation (reserved for future re-retrieval).

    Returns:
        An async callable suitable for use as a LangGraph node.
        Returns a partial state dict with keys: is_valid, issues, suggestions.
    """

    async def validator(state: RAGState) -> dict[str, Any]:
        """Validate the test case using the LLM and reranked chunks as context.

        Partial update — returns {"is_valid": bool, "issues": list[str], "suggestions": list|None}.
        """
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.validator") as span:
            span.set_attribute("rag.node", "validator")

            test_case: dict[str, Any] = state["test_case"]
            chunks: list[RetrievedChunk] = state.get("reranked_chunks", [])

            # Build numbered reference context from chunks.
            context_parts = [
                f"[{i}] (source: {c.source_url})\n{c.text}" for i, c in enumerate(chunks, start=1)
            ]

            test_case_text = json.dumps(test_case, ensure_ascii=False, indent=2)

            if context_parts:
                user_content = (
                    f"Test case to validate:\n{test_case_text}\n\n"
                    f"Reference knowledge:\n" + "\n\n".join(context_parts)
                )
            else:
                user_content = (
                    f"Test case to validate:\n{test_case_text}\n\n"
                    "(No reference knowledge chunks available.)"
                )

            result = await llm.generate_tool(
                system=_VALIDATION_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_content}],
                tools=[_VALIDATE_TOOL],
                tool_choice={"type": "tool", "name": "validate"},
            )

            # Defensive .get() on every field: the LLM tool result is untrusted. Although
            # is_valid/issues are `required` in _VALIDATE_TOOL's schema, a model drift, a
            # tool-routing fallback, or a future model swap could omit them — a hard subscript
            # would surface as a raw KeyError -> 500 (leaking a stack trace). The spec
            # (test-case-validation §validate-use-case-mapea-resultado-del-grafo) mandates
            # "MUST NOT lanzar KeyError crudo". Degrade gracefully: is_valid=None means
            # "could not determine", which the schema (bool | None) already allows.
            is_valid = result.get("is_valid")
            issues: list[str] = result.get("issues", [])

            # W9: setear atributos DENTRO del with ANTES de retornar.
            # is_valid solo se setea si no es None (OTel no acepta None).
            if is_valid is not None:
                span.set_attribute("rag.is_valid", is_valid)
            span.set_attribute("rag.issues_count", len(issues))

            return {
                "is_valid": is_valid,
                "issues": issues,
                "suggestions": result.get("suggestions"),
            }

    return validator
