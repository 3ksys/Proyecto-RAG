"""SQLAlchemy implementation of ChunkRepositoryPort (Fase 10 / B3.7).

This module is INFRA-ONLY. It imports sqlalchemy. It MUST NOT be imported
from domain/, application/, or ports/.

The session is injected by the worker — this repo does NOT open its own
transaction. The caller (ingest_source worker) wraps everything in
``async with session.begin()``, sets the tenant GUC, then calls these methods.

Hexagonal rule: sqlalchemy ONLY in infrastructure. The use case depends on
the port (ChunkRepositoryPort), never on this class directly.

Re-ingestion methods added in Fase 11 / B3.10 (ADR-021/G2):
  - soft_delete_active_chunks: UPDATE deleted_at=now() WHERE deleted_at IS NULL
  - bump_source_version: UPDATE sources SET version=version+1, status='processing'
  - get_source_version: SELECT version FROM sources WHERE id=:source_id
  - has_active_chunks: SELECT EXISTS(... WHERE deleted_at IS NULL)

NEVER DELETE FROM chunks — only soft-delete via deleted_at.

THE COLUMN IS ``collection_id``; THE PYTHON NAME IS STILL ``project_id``
------------------------------------------------------------------------
PR3 of ``areas-niveles-proyectos-mvp1`` (decision N1) renamed the content axis
of ``chunks`` from ``project_id`` to ``collection_id`` — the FK had pointed at
``collections`` since PR1, so the old name asserted a table that no longer
exists. Every statement below names ``collection_id``, because that is what the
database now calls it.

The PYTHON side keeps the name ``project_id`` (``Chunk.project_id``, the
domain entity attribute — its VALUE OBJECT TYPE is ``CollectionId`` since
ADR-040 rename-restante task 3.9, but the FIELD NAME itself was not part of
that task's enumerated scope, unlike ``Conversation.project_id`` which was).
**Decision 5 — whether the ROUTE segment renamed — is RESOLVED**: PR3a
renamed ``/projects/{project_id}/sources`` to
``/collections/{collection_id}/sources`` (``api/routers/sources.py``). That
leaves this module with one spelling (``project_id``) for the entity
attribute against one different spelling (``collection_id``) for the route
segment and the database column — the SAME two-spellings-in-one-module state
this paragraph used to warn against, except now it is the route that moved and
the entity attribute that stayed, not the reverse. Renaming
``Chunk.project_id`` itself is future work, out of this PR's enumerated scope.
The translation happens only in the bind dictionaries:
``{"collection_id": str(chunk.project_id.value)}``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.chunk_repository_port import ChunkRepositoryPort

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

    from mobeats_kb.domain.entities.chunk import Chunk

# D8 fence SQL (web-source-upload-and-delete). Two static statements — never
# f-string-built — so a lock-free read (Fence A) and a `FOR UPDATE` read
# (Fence B) are each a single fixed, reviewable query.
_IS_SOURCE_DELETED_SQL = sa.text("SELECT deleted_at FROM sources WHERE id = :source_id")
_IS_SOURCE_DELETED_FOR_UPDATE_SQL = sa.text(
    "SELECT deleted_at FROM sources WHERE id = :source_id FOR UPDATE"
)


class SQLAChunkRepository(ChunkRepositoryPort):
    """Persist chunks and update source status using a SQLAlchemy async connection.

    Args:
        conn: An open AsyncConnection (or AsyncSession used as connection).
              The caller owns the transaction — this repo never commits/rolls back.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def persist_chunks(self, chunks: list[Chunk], version: int = 1) -> None:
        """Bulk-insert Chunk entities into the chunks table.

        Empty list is a no-op (no query issued).

        Args:
            chunks: Chunk entities to insert.
            version: Version number for the inserted chunks. Defaults to 1
                     (initial ingestion). Re-ingestion passes the bumped version.
        """
        if not chunks:
            return

        rows = [
            {
                "id": str(chunk.id.value),
                "org_id": str(chunk.org_id.value),
                "collection_id": str(chunk.project_id.value),
                "source_id": str(chunk.source_id.value),
                "text": chunk.text,
                "source_type": str(chunk.source_type),
                "source_url": chunk.source_url,
                "chunk_index": chunk.chunk_index,
                "language": chunk.language,
                "version": version,
                # D4 (design §5): embedding written in the INSERT, never a separate UPDATE.
                # Format: pgvector literal string "[v1,v2,...,v1024]" + CAST(:embedding AS vector).
                # None → SQL NULL (CAST(NULL AS vector) = NULL).
                # repr(float(v)) preserves full float precision. NOTE: it MAY emit
                # scientific notation (e.g. 1e-05) for small components — that is FINE:
                # pgvector's vector input parser accepts sci-notation. Do NOT assume the
                # literal is sci-notation-free (a normalized BGE-m3 vector has several).
                "embedding": (
                    "[" + ",".join(repr(float(v)) for v in chunk.embedding.values) + "]"
                    if chunk.embedding is not None
                    else None
                ),
            }
            for chunk in chunks
        ]

        await self._conn.execute(
            sa.text(
                "INSERT INTO chunks "
                "(id, org_id, collection_id, source_id, text, source_type, "
                "source_url, chunk_index, language, version, embedding) "
                "VALUES (:id, :org_id, :collection_id, :source_id, :text, "
                ":source_type, :source_url, :chunk_index, :language, :version, "
                "CAST(:embedding AS vector))"
            ),
            rows,
        )

    async def update_source_status(
        self,
        source_id: str,
        status: str,
        error_message: str | None = None,
    ) -> None:
        """UPDATE sources SET status=:status WHERE id=:source_id.

        When status='failed' and error_message is given, also sets
        config = config || jsonb_build_object('error', :error_message).

        EVERY TRANSITION AWAY FROM `failed` DROPS THE DIAGNOSTIC (D22), and not
        only the one to `completed`. A source that recovers keeps the badge of
        the run that failed otherwise: the UI reads `config->'error'`, not the
        status, so `completed` and `error` coexist perfectly happily. It is a
        preexisting defect that this cycle makes far more visible — the Drive
        sync enqueues many at a time, so more sources fall into the janitor's
        window and more healthy ones end up wearing a stale "failed". A user who
        sees "failed" on something that worked re-uploads by hand and
        manufactures exactly the duplicate `source-duplicate-detection` exists to
        prevent.

        Stopping at `completed` would leave an in-flight re-ingestion
        (`processing`) still showing the previous run's error, which is the
        LONGEST window of the three and the one a user is most likely to look at.

        A `failed` transition with no new message keeps the error it has: a
        failure with no cause is worse than an old cause.
        """
        if status == "failed":
            if error_message is not None:
                await self._conn.execute(
                    sa.text(
                        "UPDATE sources SET status = :status, "
                        "config = config || jsonb_build_object('error', CAST(:error_msg AS text)) "
                        "WHERE id = :source_id"
                    ),
                    {"status": status, "error_msg": error_message, "source_id": source_id},
                )
            else:
                await self._conn.execute(
                    sa.text("UPDATE sources SET status = :status WHERE id = :source_id"),
                    {"status": status, "source_id": source_id},
                )
        else:
            await self._conn.execute(
                sa.text(
                    "UPDATE sources SET status = :status, config = config - 'error' "
                    "WHERE id = :source_id"
                ),
                {"status": status, "source_id": source_id},
            )

    async def soft_delete_active_chunks(self, source_id: str) -> int:
        """Soft-delete all active chunks for a source.

        Sets deleted_at = now() WHERE source_id = :sid AND deleted_at IS NULL.
        NEVER issues a DELETE statement — only an UPDATE (design §8.1 / ADR-021).

        Returns:
            Number of rows updated.
        """
        result = await self._conn.execute(
            sa.text(
                "UPDATE chunks SET deleted_at = now() "
                "WHERE source_id = :source_id AND deleted_at IS NULL"
            ),
            {"source_id": source_id},
        )
        return result.rowcount

    async def bump_source_version(self, source_id: str) -> None:
        """Increment sources.version by 1 and set status='processing'.

        Design §8.1 re-ingestion step 3: atomic version bump inside the
        same transaction that soft-deletes old chunks and inserts new ones.

        THE SECOND ROUTE OF D22, and the one that gets forgotten: this writes
        `status='processing'` on its own, without going through
        `update_source_status`. Fixing only the other route would leave the whole
        defect sitting on the re-ingestion path — which is precisely the path the
        Drive sync exercises, over and over.
        """
        await self._conn.execute(
            sa.text(
                "UPDATE sources SET version = version + 1, status = 'processing', "
                "config = config - 'error' "
                "WHERE id = :source_id"
            ),
            {"source_id": source_id},
        )

    async def get_source_version(self, source_id: str) -> int:
        """Return the current version of a source row.

        Used after bump_source_version to know which version to assign to
        the newly inserted chunks.

        Returns:
            Current version integer (>= 1).
        """
        row = (
            await self._conn.execute(
                sa.text("SELECT version FROM sources WHERE id = :source_id"),
                {"source_id": source_id},
            )
        ).fetchone()
        return int(row[0]) if row else 1

    async def has_active_chunks(self, source_id: str) -> bool:
        """Return True if the source has at least one active (deleted_at IS NULL) chunk.

        Queries the partial index ix_chunks_source_active for efficiency.
        Used by IngestDocumentUseCase to detect re-ingestion vs initial ingestion.
        """
        row = (
            await self._conn.execute(
                sa.text(
                    "SELECT EXISTS("
                    "SELECT 1 FROM chunks "
                    "WHERE source_id = :source_id AND deleted_at IS NULL"
                    ")"
                ),
                {"source_id": source_id},
            )
        ).fetchone()
        return bool(row[0]) if row else False

    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        """Fence A/B read (design.md D8): see the port docstring for semantics.

        A source row that has vanished entirely (should not happen inside an
        ingest transaction that already inserted it) is treated as "not
        deleted" — ``deleted_at`` genuinely NULL is the only "not deleted"
        signal; a missing row is a different failure mode this fence does not
        own.
        """
        sql = _IS_SOURCE_DELETED_FOR_UPDATE_SQL if lock else _IS_SOURCE_DELETED_SQL
        row = (await self._conn.execute(sql, {"source_id": source_id})).fetchone()
        return row is not None and row[0] is not None
