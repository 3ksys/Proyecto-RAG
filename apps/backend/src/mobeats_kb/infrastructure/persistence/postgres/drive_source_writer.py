"""SQLAlchemy implementation of ``DriveSourceWriterPort``.

INFRA-ONLY. Imports sqlalchemy; MUST NOT be imported from domain/, application/
or ports/.

THE ROLE MATTERS MORE THAN THE SQL HERE (tasks §0.8)
-----------------------------------------------------
This adapter MUST be constructed with the APPLICATION engine, never with the
``mobeats_drive_sync`` one. That role exists to read cursors cross-tenant; a
role that could both read across tenants AND write tenant content is the exact
combination the narrow policy of D20 is shaped to avoid. Wired backwards,
Postgres answers ``permission denied`` and the integration test sees it — the
failure is loud, not silent.

Every method opens ONE transaction and sets ``app.current_org_id`` with
``set_config(..., true)`` (SET LOCAL), so a pooled connection cannot carry the
previous tenant into the next iteration of the cron's loop.

WHAT IS NOT HERE, AND WHY
--------------------------
No destructive delete and no ``version`` write. The reingestion path re-queues
the SAME ``source_id`` and the already-tested worker branch does the soft-delete
plus version bump (ADR-021). Duplicating that here would be a second
implementation of the one thing the repo most needs to have exactly one of.

``soft_delete_source_chunks`` is the one exception, and it is not a second
implementation either: it CALLS ``SQLAChunkRepository.soft_delete_active_chunks``
rather than re-typing its UPDATE. The state machine needs to cut chunks without
a reingestion — a 404 in Drive or a suspension by move has no new bytes to
ingest — and the only thing this adapter adds on top is the
``source_type = 'google_drive'`` precondition every other method here carries.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa

from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    _TRIM_CHARS as _SOURCE_TRIM_CHARS,
)
from mobeats_kb.ports.drive_source_writer_port import DriveSourceWriterPort
from mobeats_kb.ports.source_repository_port import ActiveSourceRef

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

_SET_ORG = sa.text("SELECT set_config('app.current_org_id', :org, true)")

# IMPORTED, not copied, and the privacy of the name is the lesser evil here.
# design I-DUP-5 says the duplicate comparison is evaluated in exactly ONE SQL
# expression; a second copy of the trim set would be a second definition of
# "these two names collide", free to drift from the first without any test
# noticing. A first draft of this module DID copy it, and the copy was already
# corrupted before it ever ran: the set is built out of U+00A0, U+2028 and
# friends, so written out as literal characters it becomes a line of INVISIBLE
# code that no reviewer can check.
_TRIM_CHARS = _SOURCE_TRIM_CHARS

_FIND_ACTIVE_BY_NAME = sa.text(
    "SELECT id::text AS id, name, source_type, status "
    "FROM sources "
    "WHERE collection_id = CAST(:collection_id AS uuid) AND deleted_at IS NULL "
    "AND lower(btrim(name, :trim_chars)) = lower(btrim(:name, :trim_chars)) "
    "ORDER BY created_at ASC, id ASC "
    "LIMIT 1"
)

_INSERT_SOURCE = sa.text(
    "INSERT INTO sources "
    "(id, org_id, collection_id, name, source_type, config, status, storage_key) "
    "VALUES (CAST(:id AS uuid), CAST(:org_id AS uuid), CAST(:collection_id AS uuid), "
    ":name, 'google_drive', CAST(:config AS jsonb), :status, :storage_key)"
)

# `source_type = 'google_drive'` is the guard that makes "the sync never
# overwrites a manual source" structural instead of a rule to remember: a manual
# row simply does not match, the UPDATE touches zero rows, and the caller
# resolves by suffix. `deleted_at IS NULL` is the second half — a source a human
# deleted while the run was materializing bytes MUST NOT come back.
_RENAME_DRIVE_SOURCE = sa.text(
    "UPDATE sources SET name = :name "
    "WHERE id = CAST(:id AS uuid) AND collection_id = CAST(:collection_id AS uuid) "
    "AND deleted_at IS NULL AND source_type = 'google_drive' "
    "RETURNING id::text"
)

# The terminal outcome of the engine, written onto a row that ALREADY exists.
# `config || jsonb_build_object('error', ...)` is the same shape
# `SQLAChunkRepository.update_source_status` writes, so the sources list renders
# it through the path it already has and D22 clears it on the way out of
# `failed` without anybody adding a second cleanup.
_FAIL_DRIVE_SOURCE = sa.text(
    "UPDATE sources SET status = 'failed', "
    "config = config || jsonb_build_object('error', CAST(:error AS text)) "
    "WHERE id = CAST(:id AS uuid) AND deleted_at IS NULL AND source_type = 'google_drive' "
    "RETURNING id::text"
)

_REPOINT_DRIVE_SOURCE = sa.text(
    "UPDATE sources SET storage_key = :storage_key, config = CAST(:config AS jsonb), "
    "name = :name, status = 'queued' "
    "WHERE id = CAST(:id AS uuid) AND collection_id = CAST(:collection_id AS uuid) "
    "AND deleted_at IS NULL AND source_type = 'google_drive' "
    "RETURNING id::text"
)

# The precondition of the cut, evaluated in SQL and not in Python so RLS and the
# `source_type` guard are checked by the same engine that owns the rows.
# `deleted_at IS NULL`: a source a human already deleted has had its chunks cut
# by the DELETE endpoint, and re-cutting them would move `deleted_at` forward on
# rows that were archived for a different reason.
# The window in which a cut would archive NOTHING and the queued job would then
# write the chunks anyway (C-6). `NOT EXISTS` over the partial index
# `ix_chunks_source_active`, the same predicate `has_active_chunks` uses.
_INGESTION_IN_FLIGHT = sa.text(
    "SELECT 1 FROM sources s "
    "WHERE s.id = CAST(:id AS uuid) AND s.deleted_at IS NULL "
    "AND s.source_type = 'google_drive' AND s.status IN ('queued', 'processing') "
    "AND NOT EXISTS ("
    "  SELECT 1 FROM chunks c WHERE c.source_id = s.id AND c.deleted_at IS NULL"
    ")"
)

_IS_LIVE_DRIVE_SOURCE = sa.text(
    "SELECT 1 FROM sources "
    "WHERE id = CAST(:id AS uuid) AND deleted_at IS NULL AND source_type = 'google_drive'"
)


class PostgresDriveSourceWriter(DriveSourceWriterPort):
    """Tenant-scoped ``sources`` writes for the Drive sync engine.

    Args:
        engine: the APPLICATION async engine (never the sweep role — see the
            module docstring).
    """

    def __init__(self, engine: AsyncEngine, *, org_id: str) -> None:
        self._engine = engine
        self._org_id = org_id

    async def _tenant_connection(self, conn: AsyncConnection) -> None:
        await conn.execute(_SET_ORG, {"org": self._org_id})

    async def find_active_by_name(self, collection_id: str, name: str) -> ActiveSourceRef | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn)
            row = (
                await conn.execute(
                    _FIND_ACTIVE_BY_NAME,
                    {"collection_id": collection_id, "name": name, "trim_chars": _TRIM_CHARS},
                )
            ).fetchone()
        if row is None:
            return None
        return ActiveSourceRef(
            id=row.id, name=row.name, source_type=row.source_type, status=row.status
        )

    async def create_source(
        self,
        *,
        org_id: str,
        collection_id: str,
        source_id: str,
        name: str,
        storage_key: str | None,
        config: dict[str, Any],
        status: str = "queued",
    ) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn)
            await conn.execute(
                _INSERT_SOURCE,
                {
                    "id": source_id,
                    "org_id": org_id,
                    "collection_id": collection_id,
                    "name": name,
                    "config": json.dumps(config),
                    "status": status,
                    "storage_key": storage_key,
                },
            )

    async def fail_drive_source(self, *, org_id: str, source_id: str, error: str) -> bool:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn)
            row = (
                await conn.execute(_FAIL_DRIVE_SOURCE, {"id": source_id, "error": error})
            ).fetchone()
        return row is not None

    async def rename_drive_source(
        self, *, org_id: str, source_id: str, collection_id: str, name: str
    ) -> bool:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn)
            row = (
                await conn.execute(
                    _RENAME_DRIVE_SOURCE,
                    {"id": source_id, "collection_id": collection_id, "name": name},
                )
            ).fetchone()
        return row is not None

    async def is_ingestion_in_flight(self, *, org_id: str, source_id: str) -> bool:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn)
            row = (await conn.execute(_INGESTION_IN_FLIGHT, {"id": source_id})).fetchone()
        return row is not None

    async def soft_delete_source_chunks(self, *, org_id: str, source_id: str) -> int:
        """Archive the active chunks of a Drive source, inside this org's transaction.

        Delegates the UPDATE to ``SQLAChunkRepository`` on purpose: that method
        is the repo's single definition of "archive a source's chunks", it is
        already covered by the reingestion tests, and it is the one that
        guarantees no ``DELETE`` statement is ever issued (ADR-021).
        """
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn)
            is_drive_source = (
                await conn.execute(_IS_LIVE_DRIVE_SOURCE, {"id": source_id})
            ).fetchone()
            if is_drive_source is None:
                return 0
            return await SQLAChunkRepository(conn).soft_delete_active_chunks(source_id)

    async def repoint_drive_source(
        self,
        *,
        org_id: str,
        source_id: str,
        collection_id: str,
        name: str,
        storage_key: str,
        config: dict[str, Any],
    ) -> bool:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn)
            row = (
                await conn.execute(
                    _REPOINT_DRIVE_SOURCE,
                    {
                        "id": source_id,
                        "collection_id": collection_id,
                        "name": name,
                        "config": json.dumps(config),
                        "storage_key": storage_key,
                    },
                )
            ).fetchone()
        return row is not None
