"""SQLASourceContentReader - concrete ``SourceContentReaderPort``.

INFRA-ONLY (imports sqlalchemy). Reads the one row that authorizes a download, by id alone,
through the connection the caller already opened and tagged with the tenant GUC
(``set_tenant_guc``): RLS is what keeps another org's row out, so there is no ``org_id``
predicate here and none is needed.

Selects ONLY the columns the download uses. Never ``config`` as a whole: it can carry
credentials (an ``openproject`` source holds an ``api_key``), so the two keys that matter are
extracted in SQL and nothing else leaves the database.

Does NOT filter ``deleted_at``: the decision ``RbacService.can_read_source_content`` is the
single place that decides liveness (see the port).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.source_content_reader_port import (
    SourceContentReaderPort,
    SourceContentRef,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

_FIND_BY_ID_SQL = sa.text(
    "SELECT id::text AS id, collection_id::text AS collection_id, storage_key, "
    "config->>'filename' AS legacy_filename, config->>'content_type' AS content_type, "
    "deleted_at "
    "FROM sources WHERE id = :source_id"
)


class SQLASourceContentReader(SourceContentReaderPort):
    """Reads a ``sources`` row for a download.

    Args:
        conn: an open ``AsyncConnection`` with the tenant GUC already set. The caller owns
            the transaction; this adapter never opens, commits or rolls back.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def find_by_id(self, source_id: str) -> SourceContentRef | None:
        row = (await self._conn.execute(_FIND_BY_ID_SQL, {"source_id": source_id})).fetchone()
        if row is None:
            return None
        return SourceContentRef(
            id=row.id,
            collection_id=row.collection_id,
            storage_key=row.storage_key,
            legacy_filename=row.legacy_filename,
            content_type=row.content_type,
            deleted_at=row.deleted_at,
        )
