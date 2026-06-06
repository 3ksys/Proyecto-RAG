"""SQLAlchemy implementation of SourceRepositoryPort (deuda #1 / B3 refactor).

This module is INFRA-ONLY. It imports sqlalchemy. It MUST NOT be imported from
domain/, application/, or ports/.

Mirrors ``SQLAChunkRepository``: the caller (the POST /sources endpoint) owns
the transaction and sets the tenant GUC; this repo only executes SQL on the
connection it receives. It never commits/rolls back and never sets the GUC.

The raw ``INSERT INTO sources`` previously lived inline in api/routers/sources.py
(B3.11/B3.12); moving it here keeps the HTTP adapter free of SQL and the table
schema, restoring the hexagonal boundary.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.source_repository_port import SourceRepositoryPort

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

    from mobeats_kb.domain.entities.source import Source


class SQLASourceRepository(SourceRepositoryPort):
    """Persist Source rows using a SQLAlchemy async connection.

    Args:
        conn: An open AsyncConnection (the request transaction). The caller owns
              the transaction lifecycle and has already set the tenant GUC — this
              repo never commits/rolls back and never sets the GUC.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def insert(self, source: Source) -> None:
        """INSERT a new source row with status='queued'.

        ``created_at`` is left to the column default (``now()``). The GUC must be
        set by the caller for the same org_id, or RLS WITH CHECK rejects the row.
        ``config`` is the opaque domain dict, serialized to jsonb.
        """
        await self._conn.execute(
            sa.text(
                "INSERT INTO sources "
                "(id, org_id, project_id, name, source_type, config, status) "
                "VALUES (:id, :org_id, :project_id, :name, :source_type, "
                "CAST(:config AS jsonb), :status)"
            ),
            {
                "id": str(source.id.value),
                "org_id": str(source.org_id.value),
                "project_id": str(source.project_id.value),
                "name": source.name,
                "source_type": str(source.source_type),
                "config": json.dumps(source.config),
                "status": "queued",
            },
        )
