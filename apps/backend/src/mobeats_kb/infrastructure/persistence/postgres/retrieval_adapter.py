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
      AND collection_id = ANY(CAST(:cids AS uuid[]))
      AND embedding IS NOT NULL
    ORDER BY embedding <=> CAST(:qvec AS vector)
    LIMIT :k

  - embedding <=> qvec  = cosine DISTANCE (pgvector operator)
  - score = 1 - distance = cosine SIMILARITY ∈ [0,1]
  - ORDER BY distance ASC is equivalent to ORDER BY similarity DESC
  - :qvec formatted as pgvector literal '[v1,v2,...,vN]' (same pattern as persist_chunks/B4)
  - RLS policy tenant_isolation_chunks filters by org_id via GUC app.current_org_id
  - collection_id filtered explicitly (RLS only isolates by org, not by folder)

THE SCOPE CLAUSE (areas-niveles-proyectos-mvp1 PR3, design D2)
---------------------------------------------------------------
``= ANY(CAST(:cids AS uuid[]))`` and NOT an ``IN (...)`` list: ``ANY`` takes ONE
bound parameter, so the SQL text stays fixed and reviewable whatever the size of
the scope. An ``IN`` list would have to be interpolated per request — an
injection surface and a different query plan per distinct scope size.

AND THERE IS NO ``if not collection_ids`` BRANCH, ON PURPOSE. ``= ANY('{}')`` is
FALSE for every row, so an empty scope returns 0 rows all by itself — which is
exactly what §5.3 asks for (0 chunks and a 200, never a 500). A Python branch
that skipped the clause for the empty case is precisely how a fail-closed filter
becomes fail-open, and there is no branch here to get wrong. The one condition
on the empty scope in ``semantic_search`` does not touch the clause: it only
decides whether the exact fallback query (which carries the same clause) runs.

The ids are parsed into ``uuid.UUID`` objects before binding (see
``_uuid_scope``) rather than passed through as strings. Two reasons, and the
first one is not about safety: asyncpg infers the parameter type from
``CAST($n AS uuid[])`` and REJECTS anything that is not a sized iterable, so a
hand-built ``'{a,b}'`` array literal — the shape this file uses for pgvector —
raises ``DataError`` here. Measured, not assumed. The second is that parsing
turns a malformed id into a failure AT THE BOUNDARY instead of a driver-level
500 that echoes the offending value.

Hexagonal rule: sqlalchemy ONLY in infrastructure. rag/ nodes and use cases depend
on RetrievalPort (the abstract interface), never on this class directly.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import TYPE_CHECKING

import sqlalchemy as sa
from opentelemetry import trace

from mobeats_kb.ports.retrieval_port import RetrievalPort, RetrievedChunk

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection


_SQL_SEMANTIC_SEARCH = sa.text(
    "SELECT id, text, source_url, chunk_index, source_id, "
    "1 - (embedding <=> CAST(:qvec AS vector)) AS score, "
    # Projected for the turn's server-side provenance (consulta-multi-area-coleccion
    # D5); appended LAST so the positional mapping below keeps its old indexes.
    "collection_id "
    "FROM chunks "
    "WHERE deleted_at IS NULL "
    "AND collection_id = ANY(CAST(:cids AS uuid[])) "
    "AND embedding IS NOT NULL "
    "ORDER BY embedding <=> CAST(:qvec AS vector) "
    "LIMIT :k"
)

# THE EXACT FALLBACK QUERY (busqueda-semantica-fallback-exacto)
# ------------------------------------------------------------
# Same SELECT / WHERE / LIMIT as above; only the ORDER BY differs, and that is the
# whole point. The HNSW index returns ~ef_search (40) nearest candidates and the
# ``collection_id`` filter is applied AFTER it, so a narrow scope can get 0 or a
# partial set of rows (production: 13 of 16 queries with a 2-3 collection scope had
# 0 semantic hits). ``(distance) + 0`` is an expression the planner cannot match to
# the index's ordering, so it must filter on the scope first and sort the survivors:
# exact, at ~7 us per matching row.
#
# NOT ``SET LOCAL enable_indexscan`` / ``hnsw.*``: this adapter does not own the
# connection or the transaction (see the class docstring), so a SET LOCAL would
# leak into the rest of the caller's transaction. Shaping the ORDER BY needs no
# state. That the plan really avoids the index is asserted with EXPLAIN in
# ``test_hnsw_query_uses_the_index_and_exact_query_does_not``.
_SQL_SEMANTIC_SEARCH_EXACT = sa.text(
    "SELECT id, text, source_url, chunk_index, source_id, "
    "1 - (embedding <=> CAST(:qvec AS vector)) AS score, "
    "collection_id "
    "FROM chunks "
    "WHERE deleted_at IS NULL "
    "AND collection_id = ANY(CAST(:cids AS uuid[])) "
    "AND embedding IS NOT NULL "
    "ORDER BY (embedding <=> CAST(:qvec AS vector)) + 0 "
    "LIMIT :k"
)


def _uuid_scope(collection_ids: Sequence[str]) -> list[uuid.UUID]:
    """Parse the resolved scope into the ``uuid[]`` array the driver binds.

    NOT a string literal, and that is a measured constraint rather than a
    preference: asyncpg reads the expected type off ``CAST($n AS uuid[])`` and
    raises ``DataError: a sized iterable container expected (got type 'str')``
    for a ``'{a,b}'`` literal. The pgvector literal two lines below looks like
    the same pattern and is not — ``vector`` is a text-input type, ``uuid[]`` is
    not.

    Every id goes through ``uuid.UUID`` so a malformed value fails HERE, at the
    boundary, instead of surfacing as a driver error that echoes it back.

    The empty scope produces ``[]``, and ``= ANY(ARRAY[]::uuid[])`` is FALSE for
    every row. That is the whole implementation of "empty set means zero rows":
    no branch, nothing to forget.
    """
    return [uuid.UUID(str(cid)) for cid in collection_ids]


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
        collection_ids: Sequence[str],
        top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Execute cosine similarity search and return top-k chunks ordered by score DESC.

        Args:
            query_vector:   The query embedding (1024-dim for bge-m3).
                            Formatted as pgvector literal '[v1,...,vN]' before
                            passing to the driver (same pattern as persist_chunks
                            in B4).
            collection_ids: The caller's RESOLVED set of collections (explicit
                            ``WHERE ... = ANY``). An empty set returns ``[]`` —
                            see the module docstring for why there is no branch.
            top_k:          Maximum number of results to return.

        If the index scan returns fewer than ``top_k`` rows and the scope is not
        empty, the exact query re-runs and its rows replace the partial ones.

        Returns:
            list[RetrievedChunk] ordered by cosine similarity DESC.
            Empty list if no matching chunks, if the scope is empty, or if the
            GUC is not set (fail-closed by RLS).
        """
        # Format query_vector as pgvector literal: '[v1,v2,...,vN]'
        # Same serialization pattern as chunk_repository.py persist_chunks (B4).
        # repr(float(v)) preserves full precision and pgvector accepts sci-notation.
        qvec_literal = "[" + ",".join(repr(float(v)) for v in query_vector) + "]"

        params = {
            "qvec": qvec_literal,
            "cids": _uuid_scope(collection_ids),
            "k": top_k,
        }
        rows = (await self._conn.execute(_SQL_SEMANTIC_SEARCH, params)).fetchall()

        # The index scan may have dropped candidates AFTER the collection filter (see
        # _SQL_SEMANTIC_SEARCH_EXACT). Fewer than top_k rows therefore does not mean
        # the scope has no more matches. An empty scope cannot match anything, so it
        # skips the second query; the scope clause itself still ran above.
        exact_fallback = len(rows) < top_k and bool(params["cids"])
        if exact_fallback:
            rows = (await self._conn.execute(_SQL_SEMANTIC_SEARCH_EXACT, params)).fetchall()
        # On the CURRENT span (the retriever's ``rag.semantic_search``), so the port
        # keeps its signature. A boolean: no ids, no question text.
        trace.get_current_span().set_attribute("rag.semantic_exact_fallback", exact_fallback)

        return [
            RetrievedChunk(
                chunk_id=str(row[0]),
                text=row[1],
                source_url=row[2] or "",
                chunk_index=int(row[3]),
                source_id=str(row[4]) if row[4] is not None else "",
                score=float(row[5]),
                collection_id=str(row[6]) if row[6] is not None else "",
            )
            for row in rows
        ]
