"""generator — RAG node that produces a grounded answer from retrieved chunks.

Factory: make_generator(llm: LLMPort) -> async node callable.

Hexagonal rule: depends ONLY on injected LLMPort and the RetrievedChunk dataclass
from ports.retrieval_port. MUST NOT import mobeats_kb.infrastructure or any vendor SDK.

Fail-closed: LLMUnavailableError and LLMResponseError are NOT caught here —
they propagate to the caller (LangGraph error handler or the router).

Grounding contract (PRD §5.3): the system prompt forces the LLM to answer
ONLY from the provided chunks and cite sources. If no context is available,
the LLM must explicitly declare so — it MUST NOT invent information.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.state import RAGState

_TRACER_NAME = __name__

_GROUNDING_SYSTEM_PROMPT = (
    "Responde SOLO con informacion de los fragmentos provistos. "
    "Cita la fuente (source_url) de cada afirmacion. "
    "Si los fragmentos no contienen la respuesta, di explicitamente que no hay "
    "informacion suficiente en la base de conocimiento. "
    "NUNCA inventes."
)


def make_generator(llm: LLMPort) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async RAG node that generates a grounded answer.

    Args:
        llm: An injected LLMPort implementation.

    Returns:
        An async callable suitable for use as a LangGraph node.
        The node returns a partial state dict with keys: answer, sources.
        Confidence is NOT set here — it is already set by the reranker node.
    """

    async def generator(state: RAGState) -> dict[str, Any]:
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.generator") as span:
            span.set_attribute("rag.node", "generator")

            chunks: list[RetrievedChunk] = state.get("reranked_chunks", [])

            # Build a numbered, attributed context block for the LLM.
            context_parts = [
                f"[{i}] (fuente: {c.source_url})\n{c.text}" for i, c in enumerate(chunks, start=1)
            ]
            question = state["question"]
            if context_parts:
                user_msg = question + "\n\n" + "\n\n".join(context_parts)
            else:
                user_msg = question

            # El span llm.generate de ClaudeAdapter anidará bajo este span
            # por propagación de contexto OTel (AD-B7-2).
            result = await llm.generate_with_usage(
                system=_GROUNDING_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_msg}],
            )
            answer = result.text

            sources = [{"source_url": c.source_url, "chunk_index": c.chunk_index} for c in chunks]

            partial: dict[str, Any] = {"answer": answer, "sources": sources}
            if result.input_tokens is not None:
                partial["usage"] = {
                    "model": result.model,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                }
            return partial

    return generator
