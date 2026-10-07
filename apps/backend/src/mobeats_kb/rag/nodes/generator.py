"""generator — RAG node that produces a grounded answer from retrieved chunks.

Factory: make_generator(llm: LLMPort) -> async node callable.

Hexagonal rule: depends ONLY on injected LLMPort and the RetrievedChunk dataclass
from ports.retrieval_port. MUST NOT import mobeats_kb.infrastructure or any vendor SDK.

Fail-closed: LLMUnavailableError and LLMResponseError are NOT caught here —
they propagate to the caller (LangGraph error handler or the router).

Grounding contract (PRD §5.3): the system prompt forces the LLM to answer
ONLY from the provided chunks and cite sources. If no context is available,
the LLM must explicitly declare so — it MUST NOT invent information.

Citation marker: the prompt names the EXACT marker the chat renders as a chip,
``[source: <source_url>]`` (``CITATION_MARKER``), and every context chunk is
labelled with that same marker so the model copies the form it sees. A
parenthesized marker reaches the reader as raw text.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.state import RAGState

_TRACER_NAME = __name__

# The marker the frontend parser (lib/citations.ts) turns into a citation chip.
CITATION_MARKER = "[source: {source_url}]"

_GROUNDING_SYSTEM_PROMPT = (
    "Responde SOLO con informacion de los fragmentos provistos. "
    "Cita cada afirmacion inmediatamente despues de ella con el marcador exacto "
    "[source: <source_url>], usando el source_url literal que aparece en el rotulo "
    "del fragmento; no uses otro formato de cita. "
    "Si los fragmentos no contienen la respuesta, di explicitamente que no hay "
    "informacion suficiente en la base de conocimiento. "
    "NUNCA inventes."
)


def turn_provenance(
    chunks: list[RetrievedChunk], authorized: tuple[str, ...] | list[str]
) -> tuple[str, ...]:
    """The collections a turn's citations come from: sorted, unique (design D5).

    Every chunk handed to the model is cited in ``sources``, so the provenance is
    the set of their ``collection_id``. No citations -> ``()``, which the read
    side shows to every reader (a turn that cites nothing exposes nothing).

    A cited chunk with an EMPTY ``collection_id`` (a legacy lexical document
    indexed before the field) makes the turn record the WHOLE ``authorized``
    set: the chunk necessarily came from there, so it is a safe superset. The
    known collections alone would NOT be safe -- they would show the turn to a
    reader who can see those but not the folder the unknown chunk came from.
    """
    if not chunks:
        return ()
    if any(not chunk.collection_id for chunk in chunks):
        return tuple(sorted(set(authorized)))
    return tuple(sorted({chunk.collection_id for chunk in chunks}))


def make_generator(llm: LLMPort) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async RAG node that generates a grounded answer.

    Args:
        llm: An injected LLMPort implementation.

    Returns:
        An async callable suitable for use as a LangGraph node.
        The node returns a partial state dict with keys: answer, sources.
        Each citation in ``sources`` is ``{source_url, chunk_index, text}``, where
        ``text`` is the exact chunk text handed to the model (no trimming).
        Confidence is NOT set here — it is already set by the reranker node.
    """

    async def generator(state: RAGState) -> dict[str, Any]:
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.generator") as span:
            span.set_attribute("rag.node", "generator")

            chunks: list[RetrievedChunk] = state.get("reranked_chunks", [])

            # Build a numbered, attributed context block for the LLM.
            context_parts = [
                f"[{i}] {CITATION_MARKER.format(source_url=c.source_url)}\n{c.text}"
                for i, c in enumerate(chunks, start=1)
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

            # `text` is the SAME `c.text` placed in the prompt above, untouched: the
            # reader sees exactly what the model saw. No internal id (chunk_id,
            # source_id, collection_id) goes here -- `sources` ships to the client.
            sources = [
                {"source_url": c.source_url, "chunk_index": c.chunk_index, "text": c.text}
                for c in chunks
            ]

            # SEPARATE from `sources` on purpose (D5): `sources` reaches the client
            # verbatim, and a collection id there would ship what D7 keeps server-side.
            partial: dict[str, Any] = {
                "answer": answer,
                "sources": sources,
                "source_collection_ids": turn_provenance(chunks, state.get("collection_ids", ())),
            }
            if result.input_tokens is not None:
                partial["usage"] = {
                    "model": result.model,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                }
            return partial

    return generator
