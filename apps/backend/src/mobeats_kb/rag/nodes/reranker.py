"""Reranker node — Reciprocal Rank Fusion (RRF) over semantic + lexical hits.

Design §4 (B5.3 hybrid-search-fusion):
  - rerank(semantic_ids, lexical_ids, k=60, top_n=10) -> list[tuple[str, float]]
    Pure, deterministic. Ties are stable (insertion order: sem loop runs first).
  - make_reranker() -> Callable[[RAGState], Awaitable[dict]]
    Factory returning the async reranker node.
  - Confidence: NORM = 2/(k+1) = 2/61. confidence = min(1.0, top1_score / NORM).
    0.0 when no ranked results; 0.5 when top-1 is in one list at rank 1;
    1.0 when top-1 is in both lists at rank 1.

Confidence semantics (tabular-aggregation-guard D5): this value measures
RETRIEVAL-FUSION AGREEMENT between the semantic and lexical rankings' top-1
chunk. It is NOT a measure of context completeness, answer correctness, or any
arithmetic the LLM performs downstream on the retrieved chunks — a wrong-but-
well-ranked chunk scores exactly as high as a correct one. Consumers (API
schema, UI) MUST NOT present it as "answer confidence".

RECONCILIATION (spec wins over design prose):
  reranked_chunks are ORDERED by rrf_score (list order), but each RetrievedChunk
  KEEPS its ORIGINAL score (cosine for semantic, 0.0 for lexical-only).
  We do NOT overwrite .score with rrf_score.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.state import RAGState

_TRACER_NAME = __name__

# Normalisation constant for RRF confidence: maximum possible RRF score when k=60
# is achieved when the same chunk appears at rank 1 in BOTH lists -> 1/61 + 1/61 = 2/61.
_K = 60
_NORM = 2.0 / (_K + 1)  # == 2/61 ≈ 0.032787...


def rerank(
    semantic_ids: list[str],
    lexical_ids: list[str],
    k: int = 60,
    top_n: int = 10,
) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion over two ranked lists.

    Pure, side-effect-free, deterministic. Ties are resolved by stable insertion
    order: the semantic loop runs first, so a semantic-only chunk that ties with a
    lexical-only chunk at the same score appears first.

    Args:
        semantic_ids: Chunk IDs ordered by cosine similarity DESC (rank 1 = first).
        lexical_ids:  Chunk IDs ordered by BM25 score DESC (rank 1 = first).
        k:            RRF smoothing constant (default 60 — standard value from literature).
        top_n:        Maximum number of results to return.

    Returns:
        list of (chunk_id, rrf_score) tuples ordered by rrf_score DESC, at most top_n.
    """
    score: dict[str, float] = defaultdict(float)

    for rank, cid in enumerate(semantic_ids, start=1):
        score[cid] += 1.0 / (k + rank)

    for rank, cid in enumerate(lexical_ids, start=1):
        score[cid] += 1.0 / (k + rank)

    # sorted() is stable in Python (TimSort) — equal scores preserve insertion order,
    # which is the order chunks first appeared in `score` (semantic loop first).
    return sorted(score.items(), key=lambda x: -x[1])[:top_n]


def make_reranker() -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Factory that returns the RRF reranker node.

    The node has no injected dependencies (pure computation over state).

    Returns:
        An ``async def reranker(state: RAGState) -> dict`` node that returns
        a PARTIAL state update: {"reranked_chunks": [...], "confidence": float}.
    """

    async def reranker(state: RAGState) -> dict[str, Any]:
        """Apply RRF to semantic + lexical hits and compute confidence.

        Partial update — returns ONLY {"reranked_chunks": ..., "confidence": ...}.

        RECONCILIATION note: reranked_chunks are ordered by rrf_score (highest first),
        but each RetrievedChunk keeps its ORIGINAL score field unchanged:
          - semantic hit -> retains its cosine similarity score.
          - lexical-only hit -> score=0.0 (cosine not available).
        The rrf_score is used ONLY for ordering; it is NOT stored on the chunk.
        """
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.reranker") as span:
            span.set_attribute("rag.node", "reranker")
            span.set_attribute("rag.rrf_k", _K)

            semantic_hits: list[RetrievedChunk] = state.get("semantic_hits", [])
            lexical_hits: list[dict[str, Any]] = state.get("lexical_hits", [])
            top_k: int = state.get("top_k", 10)

            # Build lookup maps for O(1) reconstruction
            sem_map: dict[str, RetrievedChunk] = {c.chunk_id: c for c in semantic_hits}
            lex_map: dict[str, dict[str, Any]] = {h["id"]: h for h in lexical_hits}

            # Extract positional ID lists (order preserved — reflects search ranking)
            sem_ids = [c.chunk_id for c in semantic_hits]
            lex_ids = [h["id"] for h in lexical_hits]

            ranked = rerank(sem_ids, lex_ids, k=_K, top_n=top_k)

            # Confidence: 0.0 if no results; min(1.0, top1_rrf / NORM) otherwise.
            # W9 early-return: setear atributos ANTES del return para que el span
            # los emita incluso en el path sin resultados.
            if not ranked:
                span.set_attribute("rag.fused_unique_count", 0)
                span.set_attribute("rag.confidence", 0.0)
                return {"reranked_chunks": [], "confidence": 0.0}

            top1_score = ranked[0][1]
            confidence = min(1.0, top1_score / _NORM)

            # Reconstruct RetrievedChunk objects in RRF order.
            # Original .score is preserved (not overwritten with rrf_score).
            reranked_chunks: list[RetrievedChunk] = []
            for cid, _rrf_score in ranked:
                if cid in sem_map:
                    # Semantic hit: use the original chunk (cosine score preserved).
                    reranked_chunks.append(sem_map[cid])
                else:
                    # Lexical-only hit: reconstruct from the dict; score=0.0.
                    # source_url is now indexed in OpenSearch (B5 F3 fix), so the happy
                    # path carries a real citation. We still .get() it defensively: a
                    # legacy doc indexed before the source_url mapping landed would
                    # otherwise raise KeyError and 500 the whole /query request — a blank
                    # citation is degraded but acceptable; a crash is not.
                    h = lex_map[cid]
                    reranked_chunks.append(
                        RetrievedChunk(
                            chunk_id=cid,
                            text=h["text"],
                            source_url=h.get("source_url", ""),
                            chunk_index=h["chunk_index"],
                            # source_id (tabular-aggregation-guard D2): same defensive
                            # .get() pattern as source_url — a legacy doc indexed before
                            # source_id was populated degrades to "" (unknown -> proceed
                            # in the guard), never a KeyError/500.
                            source_id=h.get("source_id", ""),
                            # collection_id (consulta-multi-area-coleccion D5): indexed in
                            # `_source`; same defensive .get(). "" means "unknown", which
                            # the generator widens to the whole authorized set.
                            collection_id=h.get("collection_id", ""),
                            score=0.0,
                        )
                    )

            span.set_attribute("rag.fused_unique_count", len(reranked_chunks))
            span.set_attribute("rag.confidence", confidence)

            return {"reranked_chunks": reranked_chunks, "confidence": confidence}

    return reranker
