"""RetrievalPort — abstract interface for semantic vector search.

Port lives in mobeats_kb.ports so the application layer (rag/ nodes, use cases)
can depend on it WITHOUT importing anything from infrastructure. The concrete
implementation (PgVectorRetrievalAdapter) lives in infrastructure/persistence/postgres/
and is injected by the turn orchestrator (api/query_turn.py), on T1's connection.

Design §3 (B5.3 semantic-retrieval) + D2 (areas-niveles-proyectos-mvp1 PR3):
  - RetrievedChunk: frozen dataclass with cosine similarity score ∈ [0,1]
  - RetrievalPort: ABC with async semantic_search(query_vector, collection_ids, top_k)
  - Decision D-retrieval: ChunkRepositoryPort stays pure-write (ISP)
  - RLS: caller (T1 in api/query_turn.py, or a test fixture) MUST call set_tenant_guc
    BEFORE semantic_search;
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
        collection_id: str — UUID of the collection (folder) the chunk was retrieved from
                     (consulta-multi-area-coleccion D5). Additive and defaulted to "" for
                     the same reason as ``source_id``. Consumed ONLY by the generator to
                     compute the turn's server-side provenance; it MUST NOT reach
                     ``sources``, which is serialized verbatim to the client. An empty
                     value means "unknown" and widens that provenance to the whole
                     authorized set — never narrows it.

    Frozen so instances are hashable and can be used in sets/dicts.
    """

    chunk_id: str
    text: str
    source_url: str
    chunk_index: int
    score: float
    source_id: str = ""
    collection_id: str = ""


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
        collection_ids: Sequence[str],
        top_k: int = 10,
    ) -> list[RetrievedChunk]:
        """Search for the top-k chunks most similar to query_vector.

        THE SCOPE IS A SET, NOT A SCALAR (design D2)
        ---------------------------------------------
        ``collection_ids`` is the caller's RESOLVED set of collections. It went
        from ``project_id: str`` to a sequence because the sensitivity axis is a
        property of the COLLECTION, not of the chunk: the 3 fixed folders of an
        Area ARE 3 collections, so "which sensitivities may this subject read in
        this Area" is already expressed by WHICH collections are in the set. One
        clause, not two.

        THE EMPTY SET MEANS ZERO ROWS, NEVER "NO FILTER"
        -------------------------------------------------
        An empty sequence MUST return ``[]`` without raising. That is how
        §5.3 degrades: a Member whose Level has no enabled folder in any Area
        gets 0 chunks and a 200, not a 403 and not a 500. Implementations MUST
        NOT drop the clause when the set is empty — dropping it would return the
        whole organization's index, which is the fail-OPEN this port exists to
        prevent.

        Args:
            query_vector:   The embedding of the query (1024 floats for bge-m3).
            collection_ids: The resolved set of collections to search within,
                            applied as an explicit WHERE filter. RLS only
                            isolates by org, so this is the only thing standing
                            between a caller and another folder of their own org.
            top_k:          Maximum number of chunks to return. Defaults to 10.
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
