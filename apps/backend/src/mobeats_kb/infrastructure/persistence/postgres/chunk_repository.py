"""SQLAlchemy implementation of ChunkRepositoryPort (Fase 10 / B3.7).

This module is INFRA-ONLY. It imports sqlalchemy. It MUST NOT be imported
from domain/, application/, or ports/.

The session is injected by the worker — this repo does NOT open its own
transaction. The caller (ingest_source worker) wraps everything in
``async with session.begin()``, sets the tenant GUC, then calls these methods.

Hexagonal rule: sqlalchemy ONLY in infrastructure. The use case depends on
the port (ChunkRepositoryPort), never on this class directly.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.chunk_repository_port import ChunkRepositoryPort

if TYPE_CHECKING:
    from mobeats_kb.domain.entities.chunk import Chunk
    from sqlalchemy.ext.asyncio import AsyncConnection


class SQLAChunkRepository(ChunkRepositoryPort):
    """Persist chunks and update source status using a SQLAlchemy async connection.

    Args:
        conn: An open AsyncConnection (or AsyncSession used as connection).
              The caller owns the transaction — this repo never commits/rolls back.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def persist_chunks(self, chunks: list[Chunk]) -> None:
        """Bulk-insert Chunk entities into the chunks table.

        Empty list is a no-op (no query issued).
        """
        if not chunks:
            return

        rows = [
            {
                "id": str(chunk.id.value),
                "org_id": str(chunk.org_id.value),
                "project_id": str(chunk.project_id.value),
                "source_id": str(chunk.source_id.value),
                "text": chunk.text,
                "source_type": str(chunk.source_type),
                "source_url": chunk.source_url,
                "chunk_index": chunk.chunk_index,
                "language": chunk.language,
            }
            for chunk in chunks
        ]

        await self._conn.execute(
            sa.text(
                "INSERT INTO chunks "
                "(id, org_id, project_id, source_id, text, source_type, "
                "source_url, chunk_index, language) "
                "VALUES (:id, :org_id, :project_id, :source_id, :text, "
                ":source_type, :source_url, :chunk_index, :language)"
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
        """
        if status == "failed" and error_message is not None:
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
