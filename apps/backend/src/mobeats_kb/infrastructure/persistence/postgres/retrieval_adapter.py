"""PgVectorRetrievalAdapter — concrete implementation of RetrievalPort.

This module is INFRA-ONLY. It imports sqlalchemy. It MUST NOT be imported
from domain/, application/, ports/, or rag/.

Design §3 (B5.3 semantic-retrieval):
  The adapter receives an already-open AsyncConnection with the tenant GUC set
  by the caller (router/test fixture). It MUST NOT call set_tenant_guc internally.

SQL:
    SELECT id, text, source_url, chunk_index, source_id,
           1 - (embedding <=> CAST(:qvec AS vector)) AS score
    FROM chunks
    WHERE deleted_at IS NULL
      AND project_id = :pid
      AND embedding IS NOT NULL
    ORDER BY embedding <=> CAST(:qvec AS vector)
    LIMIT :k

  - embedding <=> qvec  = cosine DISTANCE (pgvector operator)
  - score = 1 - distance = cosine SIMILARITY ∈ [0,1]
  - ORDER BY distance ASC is equivalent to ORDER BY similarity DESC
  - :qvec formatted as pgvector literal '[v1,v2,...,vN]' (same pattern as persist_chunks/B4)
  - RLS policy tenant_isolation_chunks filters by org_id via GUC app.current_org_id
  - project_id filtered explicitly (RLS only isolates by org, not by project)

Hexagonal rule: sqlalchemy ONLY in infrastructure. rag/ nodes and use cases depend
on RetrievalPort (the abstract interface), never on this class directly.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.retrieval_port import RetrievalPort, RetrievedChunk

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection


_SQL_SEMANTIC_SEARCH = sa.text(
    "SELECT id, text, source_url, chunk_index, source_id, "
    "1 - (embedding <=> CAST(:qvec AS vector)) AS score "
    "FROM chunks "
    "WHERE deleted_at IS NULL "
    "AND project_id = :pid "
    "AND embedding IS NOT NULL "
    "ORDER BY embedding <=> CAST(:qvec AS vector) "
    "LIMIT :k"
)


class PgVectorRetrievalAdapter(RetrievalPort):
    """Semantic search adapter using pgvector cosine similarity.

    Args:
        conn: An already-open AsyncConnection with the tenant GUC set.
              The caller owns the connection and transaction lifecycle.
              This adapter MUST NOT open, commit, or roll back the connection.

    RLS note: the caller MUST call set_tenant_guc(conn, org_id) before invoking
    semantic_search. Without the GUC, Postgres returns 0 rows (fail-closed).
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def semantic_search(
        self,
        query_vector: Sequence[float],
        project_id: str,
        top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Execute cosine similarity search and return top-k chunks ordered by score DESC.

        Args:
            query_vector: The query embedding (1024-dim for bge-m3).
                          Formatted as pgvector literal '[v1,...,vN]' before passing
                          to the driver (same pattern as persist_chunks in B4).
            project_id:   UUID string of the project to filter by (explicit WHERE).
            top_k:        Maximum number of results to return.

        Returns:
            list[RetrievedChunk] ordered by cosine similarity DESC.
            Empty list if no matching chunks, or if GUC is not set (fail-closed by RLS).
        """
        # Format query_vector as pgvector literal: '[v1,v2,...,vN]'
        # Same serialization pattern as chunk_repository.py persist_chunks (B4).
        # repr(float(v)) preserves full precision and pgvector accepts sci-notation.
        qvec_literal = "[" + ",".join(repr(float(v)) for v in query_vector) + "]"

        rows = (
            await self._conn.execute(
                _SQL_SEMANTIC_SEARCH,
                {"qvec": qvec_literal, "pid": project_id, "k": top_k},
            )
        ).fetchall()

        return [
            RetrievedChunk(
                chunk_id=str(row[0]),
                text=row[1],
                source_url=row[2] or "",
                chunk_index=int(row[3]),
                source_id=str(row[4]) if row[4] is not None else "",
                score=float(row[5]),
            )
            for row in rows
        ]
