"""ChunkRepositoryPort — abstract interface for persisting chunks and updating source status.

Port lives in mobeats_kb.ports so the application layer can depend on it
WITHOUT importing anything from infrastructure. The SQLAlchemy implementation
lives in infrastructure/persistence/postgres/ and is injected by the worker.

Design §7.1 / Fase 10 (B3.7).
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
    async def persist_chunks(self, chunks: list[Chunk]) -> None:
        """Bulk-insert a list of Chunk entities into the chunks table.

        Args:
            chunks: Chunk objects to insert. May be empty — implementation MUST
                    handle that gracefully (no-op, no error).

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
