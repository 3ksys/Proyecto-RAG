"""ChunkRepositoryPort — abstract interface for persisting chunks and updating source status.

Port lives in mobeats_kb.ports so the application layer can depend on it
WITHOUT importing anything from infrastructure. The SQLAlchemy implementation
lives in infrastructure/persistence/postgres/ and is injected by the worker.

Design §7.1 / Fase 10 (B3.7).
Re-ingestion methods added in Fase 11 / B3.10 (ADR-021/G2).
"""

from __future__ import annotations

import abc
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mobeats_kb.domain.entities.chunk import Chunk


class ChunkRepositoryPort(abc.ABC):
    """Abstract persistence interface for the ingestion pipeline.

    Implementations MUST run inside an already-open transaction with the tenant
    GUC already set (set_tenant_guc called before any method here). The caller
    (the worker) owns the transaction lifecycle.
    """

    @abc.abstractmethod
    async def persist_chunks(self, chunks: list[Chunk], version: int = 1) -> None:
        """Bulk-insert a list of Chunk entities into the chunks table.

        Args:
            chunks: Chunk objects to insert. May be empty — implementation MUST
                    handle that gracefully (no-op, no error).
            version: Version number to assign to each chunk. Defaults to 1 (initial
                     ingestion). Re-ingestion passes the bumped source version.

        Raises:
            Any database error propagates to the caller (the worker handles it).
        """

    @abc.abstractmethod
    async def update_source_status(
        self,
        source_id: str,
        status: str,
        error_message: str | None = None,
    ) -> None:
        """Update the status column (and optionally config error info) of a source row.

        Args:
            source_id: UUID string of the source to update.
            status: New status value — one of 'completed', 'failed',
                    'pending_transcription', 'processing', 'queued'.
            error_message: Optional error description stored in config->>'error'
                           when status='failed'. Ignored for other statuses.
        """

    @abc.abstractmethod
    async def soft_delete_active_chunks(self, source_id: str) -> int:
        """Soft-delete all active (deleted_at IS NULL) chunks for a source.

        Sets deleted_at = now() on every chunk with source_id = :source_id
        AND deleted_at IS NULL. NEVER issues a DELETE statement.

        Design §8.1 re-ingestion step 2 (ADR-021).

        Args:
            source_id: UUID string of the source whose active chunks to archive.

        Returns:
            Number of rows updated (may be 0 if no active chunks exist).
        """

    @abc.abstractmethod
    async def bump_source_version(self, source_id: str) -> None:
        """Increment sources.version by 1 and set status='processing'.

        Design §8.1 re-ingestion step 3 (ADR-021).

        Args:
            source_id: UUID string of the source to update.
        """

    @abc.abstractmethod
    async def get_source_version(self, source_id: str) -> int:
        """Return the current version of a source row.

        Used after bump_source_version to determine which version number to
        assign to the newly inserted chunks.

        Args:
            source_id: UUID string of the source.

        Returns:
            Current version integer (>= 1).
        """

    @abc.abstractmethod
    async def has_active_chunks(self, source_id: str) -> bool:
        """Return True if the source has at least one active (deleted_at IS NULL) chunk.

        Used by IngestDocumentUseCase to decide whether this is an initial
        ingestion (False) or a re-ingestion (True).

        Args:
            source_id: UUID string of the source.
        """

    @abc.abstractmethod
    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        """Return True if ``sources.deleted_at`` is set for this source (D8 fence).

        Two call shapes (design.md D8 / fence interleaving table,
        web-source-upload-and-delete):

        - ``lock=False`` (Fence A): a LOCK-FREE read at the very top of
          ``IngestDocumentUseCase.execute()``, before any raw bytes are
          touched. Cheap, no contention with a concurrent DELETE.
        - ``lock=True`` (Fence B): ``SELECT ... FOR UPDATE`` immediately
          before the FIRST WRITE OF ANY KIND in the caller's transaction.
          READ-002 correction (AM-1): this is NOT literally "immediately
          before ``persist_chunks``" — after amendment AM-1 the call site sits
          ABOVE the re-ingestion branch (``soft_delete_active_chunks`` +
          ``bump_source_version``) as well, because those are writes too and
          must be gated by the same fence. See the inline comment at the call
          site in ``application/use_cases/ingest_document.py`` for the full
          reasoning. Acquires the row lock so a concurrent DELETE's
          ``soft_delete()`` either observes this fence's already-committed
          abort, or genuinely BLOCKS until this ingest transaction
          commits/rolls back (CF-2 bounds that wait via
          ``Settings.delete_lock_timeout_ms`` on the DELETE side, not here).

        Args:
            source_id: UUID string of the source.
            lock: When True, take the row lock for the remainder of the
                caller's transaction (Fence B). Defaults to False (Fence A).
        """
