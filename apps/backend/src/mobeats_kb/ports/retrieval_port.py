"""RetrievalPort — abstract interface for semantic vector search.

Port lives in mobeats_kb.ports so the application layer (rag/ nodes, use cases)
can depend on it WITHOUT importing anything from infrastructure. The concrete
implementation (PgVectorRetrievalAdapter) lives in infrastructure/persistence/postgres/
and is injected by the composition root (api/routers/query.py).

Design §3 (B5.3 semantic-retrieval):
  - RetrievedChunk: frozen dataclass with cosine similarity score ∈ [0,1]
  - RetrievalPort: ABC with async semantic_search(query_vector, project_id, top_k)
  - Decision D-retrieval: ChunkRepositoryPort stays pure-write (ISP)
  - RLS: caller (router or test fixture) MUST call set_tenant_guc BEFORE semantic_search;
    the adapter MUST NOT call it internally.

Hexagonal rule: this module MUST NOT import sqlalchemy, asyncpg, or any
infrastructure module. import-linter verifies this.
"""

from __future__ import annotations

import abc
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievedChunk:
    """A chunk retrieved by semantic search, with its cosine similarity score.

    Design §3:
        chunk_id:    str   — the chunk UUID (primary key in the chunks table)
        text:        str   — the chunk text content
        source_url:  str   — URL of the source document (D-citas: no JOIN to sources)
        chunk_index: int   — position of the chunk within the source document
        score:       float — cosine similarity ∈ [0,1] = 1 - cosine_distance
        source_id:   str   — UUID of the source document (tabular-aggregation-guard D2).
                     Additive, defaulted to "" so every existing construction stays
                     valid. Used ONLY by the aggregate guard to resolve the source's
                     content_type via SourceFormatReaderPort — never otherwise consumed.

    Frozen so instances are hashable and can be used in sets/dicts.
    """

    chunk_id: str
    text: str
    source_url: str
    chunk_index: int
    score: float
    source_id: str = ""


class RetrievalPort(abc.ABC):
    """Abstract interface for semantic vector retrieval over the chunks table.

    Implementations receive an already-open database connection with the tenant
    GUC already set (the caller — router or test fixture — MUST call set_tenant_guc
    before invoking semantic_search). The port MUST NOT set the GUC internally.

    Design §3: the RLS policy tenant_isolation_chunks filters rows by org_id via
    the GUC app.current_org_id. Without the GUC, Postgres returns 0 rows (fail-closed).
    """

    @abc.abstractmethod
    async def semantic_search(
        self,
        query_vector: Sequence[float],
        project_id: str,
        top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Search for the top-k chunks most similar to query_vector.

        Args:
            query_vector: The embedding of the query (1024 floats for bge-m3).
            project_id:   UUID string of the project to search within.
                          Applied as an explicit WHERE filter (RLS only isolates by org).
            top_k:        Maximum number of chunks to return. Defaults to 10.
                          The actual count may be less if fewer chunks match.

        Returns:
            List of RetrievedChunk ordered by cosine similarity DESC
            (highest score = most similar chunk first).
            score = 1 - cosine_distance ∈ [0,1].

        Notes:
            - Chunks with embedding IS NULL are excluded (pre-B4 chunks).
            - Chunks with deleted_at IS NOT NULL are excluded (soft-deleted).
            - The caller MUST have set the tenant GUC (app.current_org_id) before
              calling this method. Without the GUC, returns [] (fail-closed by RLS).
        """
        ...
