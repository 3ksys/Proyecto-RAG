"""SQLAlchemy implementation of ``DriveSyncRepositoryPort``.

INFRA-ONLY. Imports sqlalchemy; MUST NOT be imported from domain/, application/
or ports/.

ONE TRANSACTION PER ORG, WITH THE GUC SET LOCAL
------------------------------------------------
Every tenant-scoped method here opens its own transaction and sets
``app.current_org_id`` with ``set_config(..., true)`` — SET LOCAL semantics, so
Postgres discards it at COMMIT/ROLLBACK and a reused pooled connection cannot
inherit the previous tenant (guard R7). A session-global ``SET`` here would
reintroduce exactly the cross-tenant leak the whole RLS design exists to close.

The GUC is an invariant of this class rather than a convention its callers have
to remember, because the caller is a cron that loops over tenants: "did somebody
set the GUC before this statement?" is precisely the question that must not have
to be asked once per loop iteration.

THE ONE CROSS-TENANT READ
--------------------------
``list_cursors`` runs with NO GUC on purpose. Its visibility comes from the
Postgres policy ``drive_sync_read_cursors``, granted only to
``mobeats_drive_sync`` (D20). Constructed with the app engine, the very same
statement returns zero rows — the power is in the role, not in the SQL. That is
what keeps a bug in this module from becoming a cross-tenant read of content.

WRITES STAY SCOPED EVEN FOR THE SWEEP ROLE
-------------------------------------------
``tenant_isolation_*`` carries no ``TO`` clause, so it applies to
``mobeats_drive_sync`` as well: its ``WITH CHECK`` refuses any insert or update
that is not inside a named org. A wrong ``WHERE`` in this file cannot write
outside the org the transaction named.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import sqlalchemy as sa

from mobeats_kb.ports.drive_sync_repository_port import (
    DriveFileState,
    DriveFolderMapping,
    DriveSyncCursor,
    DriveSyncRepositoryPort,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

_SET_ORG = sa.text("SELECT set_config('app.current_org_id', :org, true)")

_CURSOR_COLUMNS = (
    "org_id::text AS org_id, drive_id, page_token, last_drained_at, "
    "last_dispatched_at, consecutive_failures"
)

# noqa S608 below: the ONLY interpolated value is `_CURSOR_COLUMNS`, a module
# constant. Every runtime value travels as a bound parameter, never as text.
_SELECT_ALL_CURSORS = sa.text(
    f"SELECT {_CURSOR_COLUMNS} FROM drive_sync_cursor ORDER BY drive_id"  # noqa: S608
)

_SELECT_CURSOR = sa.text(
    f"SELECT {_CURSOR_COLUMNS} FROM drive_sync_cursor WHERE drive_id = :drive_id"  # noqa: S608
)

# ON CONFLICT DO NOTHING is the whole point (D23): the token is taken BEFORE the
# initial listing, and a second trigger must NOT move it backwards or forwards.
_INSERT_CURSOR = sa.text(
    """
    INSERT INTO drive_sync_cursor (org_id, drive_id, page_token)
    VALUES (CAST(:org_id AS uuid), :drive_id, :page_token)
    ON CONFLICT (org_id, drive_id) DO NOTHING
    """
)

_ADVANCE_CURSOR = sa.text(
    """
    UPDATE drive_sync_cursor
       SET page_token = :page_token,
           last_drained_at = now(),
           consecutive_failures = 0
     WHERE drive_id = :drive_id
    """
)

_UPSERT_FOLDER_MAP = sa.text(
    """
    INSERT INTO drive_folder_map (org_id, folder_id, collection_id, parent_folder_id)
    VALUES (CAST(:org_id AS uuid), :folder_id, CAST(:collection_id AS uuid), :parent_folder_id)
    ON CONFLICT (org_id, folder_id) DO UPDATE
       SET collection_id    = EXCLUDED.collection_id,
           parent_folder_id = EXCLUDED.parent_folder_id,
           resolved_at      = now()
    """
)

_SELECT_FOLDER_MAP = sa.text(
    """
    SELECT org_id::text AS org_id, folder_id, collection_id::text AS collection_id,
           parent_folder_id
      FROM drive_folder_map
     WHERE folder_id = :folder_id
    """
)

_FILE_STATE_COLUMNS = (
    "org_id::text AS org_id, drive_id, file_id, collection_id::text AS collection_id, "
    "state, relative_path, source_id::text AS source_id, content_hash, export_mime, "
    "suspended_from_collection_id::text AS suspended_from_collection_id"
)

# The correspondence is by `file_id`, NEVER by name: a rename in Drive has to
# land on the existing row (spec `reingestion`), and two files can share a name.
_UPSERT_FILE_STATE = sa.text(
    """
    INSERT INTO drive_file_state
        (org_id, drive_id, file_id, collection_id, state, relative_path,
         source_id, content_hash, export_mime, suspended_from_collection_id)
    VALUES
        (CAST(:org_id AS uuid), :drive_id, :file_id, CAST(:collection_id AS uuid),
         :state, :relative_path, CAST(:source_id AS uuid), :content_hash, :export_mime,
         CAST(:suspended_from_collection_id AS uuid))
    ON CONFLICT (org_id, drive_id, file_id) DO UPDATE
       SET collection_id                = EXCLUDED.collection_id,
           state                        = EXCLUDED.state,
           relative_path                = EXCLUDED.relative_path,
           source_id                    = EXCLUDED.source_id,
           content_hash                 = EXCLUDED.content_hash,
           export_mime                  = EXCLUDED.export_mime,
           suspended_from_collection_id = EXCLUDED.suspended_from_collection_id,
           last_seen_at                 = now()
    """
)

_SELECT_FILE_STATE = sa.text(
    f"""
    SELECT {_FILE_STATE_COLUMNS} FROM drive_file_state
     WHERE drive_id = :drive_id AND file_id = :file_id
    """  # noqa: S608 - the only interpolation is the module constant _FILE_STATE_COLUMNS
)

# Bounded by the caller (D16). `last_seen_at` orders it so the oldest intention
# is dispatched first and nothing starves behind a busy folder.
_SELECT_PENDING = sa.text(
    f"""
    SELECT {_FILE_STATE_COLUMNS} FROM drive_file_state
     WHERE drive_id = :drive_id AND state = 'pending'
     ORDER BY last_seen_at
     LIMIT :limit
    """  # noqa: S608 - the only interpolation is the module constant _FILE_STATE_COLUMNS
)


def _to_cursor(row: Any) -> DriveSyncCursor:
    return DriveSyncCursor(
        org_id=row.org_id,
        drive_id=row.drive_id,
        page_token=row.page_token,
        last_drained_at=row.last_drained_at,
        last_dispatched_at=row.last_dispatched_at,
        consecutive_failures=row.consecutive_failures,
    )


def _to_file_state(row: Any) -> DriveFileState:
    return DriveFileState(
        org_id=row.org_id,
        drive_id=row.drive_id,
        file_id=row.file_id,
        collection_id=row.collection_id,
        state=row.state,
        relative_path=row.relative_path,
        source_id=row.source_id,
        content_hash=row.content_hash,
        export_mime=row.export_mime,
        suspended_from_collection_id=row.suspended_from_collection_id,
    )


class PostgresDriveSyncRepository(DriveSyncRepositoryPort):
    """Persistence of the Drive sync state, one transaction per org.

    Args:
        engine: the async engine whose ROLE decides the reach. The app role for
            tenant-scoped work; ``mobeats_drive_sync`` for the cross-tenant
            cursor sweep.
    """

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def _tenant_connection(self, conn: AsyncConnection, org_id: str) -> None:
        """Name the tenant for THIS transaction. SET LOCAL, never global."""
        await conn.execute(_SET_ORG, {"org": org_id})

    # ---- cursor ------------------------------------------------------------ #

    async def list_cursors(self) -> list[DriveSyncCursor]:
        async with self._engine.begin() as conn:
            rows = (await conn.execute(_SELECT_ALL_CURSORS)).fetchall()
        return [_to_cursor(row) for row in rows]

    async def get_cursor(self, org_id: str, drive_id: str) -> DriveSyncCursor | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (await conn.execute(_SELECT_CURSOR, {"drive_id": drive_id})).fetchone()
        return _to_cursor(row) if row is not None else None

    async def create_cursor_if_absent(self, org_id: str, drive_id: str, page_token: str) -> bool:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            result = await conn.execute(
                _INSERT_CURSOR,
                {"org_id": org_id, "drive_id": drive_id, "page_token": page_token},
            )
        return result.rowcount == 1

    async def advance_cursor(self, org_id: str, drive_id: str, page_token: str) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            await conn.execute(_ADVANCE_CURSOR, {"drive_id": drive_id, "page_token": page_token})

    # ---- folder map -------------------------------------------------------- #

    async def upsert_folder_mapping(self, mapping: DriveFolderMapping) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, mapping.org_id)
            await conn.execute(
                _UPSERT_FOLDER_MAP,
                {
                    "org_id": mapping.org_id,
                    "folder_id": mapping.folder_id,
                    "collection_id": mapping.collection_id,
                    "parent_folder_id": mapping.parent_folder_id,
                },
            )

    async def get_folder_mapping(self, org_id: str, folder_id: str) -> DriveFolderMapping | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (await conn.execute(_SELECT_FOLDER_MAP, {"folder_id": folder_id})).fetchone()
        if row is None:
            return None
        return DriveFolderMapping(
            org_id=row.org_id,
            folder_id=row.folder_id,
            collection_id=row.collection_id,
            parent_folder_id=row.parent_folder_id,
        )

    # ---- file state -------------------------------------------------------- #

    async def upsert_file_state(self, state: DriveFileState) -> None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, state.org_id)
            await conn.execute(
                _UPSERT_FILE_STATE,
                {
                    "org_id": state.org_id,
                    "drive_id": state.drive_id,
                    "file_id": state.file_id,
                    "collection_id": state.collection_id,
                    "state": state.state,
                    "relative_path": state.relative_path,
                    "source_id": state.source_id,
                    "content_hash": state.content_hash,
                    "export_mime": state.export_mime,
                    "suspended_from_collection_id": state.suspended_from_collection_id,
                },
            )

    async def get_file_state(
        self, org_id: str, drive_id: str, file_id: str
    ) -> DriveFileState | None:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            row = (
                await conn.execute(_SELECT_FILE_STATE, {"drive_id": drive_id, "file_id": file_id})
            ).fetchone()
        return _to_file_state(row) if row is not None else None

    async def list_pending_file_states(
        self, org_id: str, drive_id: str, limit: int
    ) -> list[DriveFileState]:
        async with self._engine.begin() as conn:
            await self._tenant_connection(conn, org_id)
            rows = (
                await conn.execute(_SELECT_PENDING, {"drive_id": drive_id, "limit": limit})
            ).fetchall()
        return [_to_file_state(row) for row in rows]
