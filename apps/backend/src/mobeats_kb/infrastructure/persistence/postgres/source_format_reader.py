"""PostgresSourceFormatReader — concrete implementation of SourceFormatReaderPort.

This module is INFRA-ONLY. It imports sqlalchemy. It MUST NOT be imported
from domain/, application/, ports/, or rag/.

Design D2: reads the exact key that selected the parser at ingest
(``sources.config->>'content_type'``), scoped by RLS (the caller MUST call
set_tenant_guc on the connection BEFORE building this adapter — same
composition-root pattern as PgVectorRetrievalAdapter).

SQL:
    SELECT id::text, config->>'content_type' FROM sources WHERE id = ANY(:ids)

Ids absent from the result (RLS-filtered, or NULL content_type) are left out
of the returned dict — the caller treats a missing id as "unknown".
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.source_format_reader_port import SourceFormatReaderPort

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection


_SQL_GET_CONTENT_TYPES = sa.text(
    "SELECT id::text, config->>'content_type' FROM sources WHERE id = ANY(:ids)"
)


class PostgresSourceFormatReader(SourceFormatReaderPort):
    """Reads ``sources.config->>'content_type'`` for a bounded set of ids.

    Args:
        conn: An already-open AsyncConnection with the tenant GUC set.
              The caller owns the connection and transaction lifecycle.
              This adapter MUST NOT open, commit, or roll back the connection.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def get_content_types(self, source_ids: Sequence[str]) -> dict[str, str]:
        """Return source_id -> content_type for the given ids.

        Ids that are RLS-filtered, do not exist, or whose ``content_type`` is
        NULL are simply absent from the returned dict.
        """
        if not source_ids:
            return {}
        rows = (
            await self._conn.execute(_SQL_GET_CONTENT_TYPES, {"ids": list(source_ids)})
        ).fetchall()
        return {row[0]: row[1] for row in rows if row[1] is not None}
