"""embedder — RAG node that computes the question's embedding (query-latency-baseline).

Factory: make_embedder(embedding: EmbeddingPort) -> async node callable.

WHY THIS IS ITS OWN NODE. The retriever used to embed the question itself, so the
embedding call ran AFTER the query_analyzer's LLM call, in series, although the
retriever reads nothing the analyzer produces. It is now the first step of the
composite ``retrieval`` node (rag/nodes/retrieval.py), which runs concurrently with
the analyzer from START (rag-graph §query-analyzer-y-embedder-corren-concurrentes).

Fail-closed: embedding errors are NOT caught here — the same degradation as when
the embedding failed inside the retriever.

Hexagonal rule: depends ONLY on the injected EmbeddingPort. MUST NOT import
mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.rag.state import RAGState, retrieval_text

_TRACER_NAME = __name__


def make_embedder(embedding: Any) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async RAG node that embeds ``retrieval_text(state)`` exactly once.

    Args:
        embedding: An EmbeddingPort implementation — called as ``await embedding.embed(text)``.

    Returns:
        An async callable suitable for use as a LangGraph node. Its partial update
        carries ONLY ``query_embedding``.
    """

    async def embedder(state: RAGState) -> dict[str, Any]:
        # Node span, not adapter span: provider-independent (Bedrock/Cohere or
        # Ollama), and boto3 is not auto-instrumented. Its duration IS the latency
        # of the question's embedding. No question, no vector in the attributes.
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.embedder") as span:
            span.set_attribute("rag.node", "embedder")
            embedding_result = await embedding.embed(retrieval_text(state))
        # ``Embedding.values`` as-is: a read-only float32 memoryview, the width
        # pgvector compares against. No copy into a tuple.
        return {"query_embedding": embedding_result.values}

    return embedder
