"""Read-only loader of the access report: one READ ONLY transaction, always rolled back.

ISOLATION — same mechanism as the other ops tools
-------------------------------------------------
Runs as the app role (``get_sessionmaker``: ``mobeats_app``, NOBYPASSRLS), sets
``app.current_org_id`` with ``set_config(..., true)`` (LOCAL: dies with the
transaction) AND filters ``WHERE org_id = :org`` explicitly, like
``reingest_letter_spaced_pdfs``: under the owner (which bypasses RLS) the filter
is the only thing that keeps other organizations out.

NO ``app.current_user_id``. The six tables read here (``areas``, ``collections``,
``sources``, ``area_levels``, ``level_area_access``, ``users``) have policies on
the ORG axis only; the user axis exists for conversations and personal projects,
which this report does not read. Setting it to a made-up admin id would be an
identity the report does not have. ``test_report_tables_have_no_user_axis_policy``
fails if one of those policies starts reading it.

READ ONLY, AND NEVER COMMITTED
------------------------------
``SET TRANSACTION READ ONLY`` is the first statement of the transaction, so
Postgres itself rejects any write; the transaction ends in ``rollback`` on every
path. ``test_loader_transaction_rejects_writes`` proves the first half.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from mobeats_kb.infrastructure.ops.access_report.core import (
    AccessSnapshot,
    AreaRow,
    CollectionRow,
    GrantRow,
    LevelRow,
    UserRow,
)

_READ_ONLY = text("SET TRANSACTION READ ONLY")
_SET_ORG = text("SELECT set_config('app.current_org_id', :org, true)")

AREAS_SQL = text("SELECT id, name FROM areas WHERE org_id = :org")

#: ``indexed_sources`` is what retrieval can return: not deleted AND indexed.
COLLECTIONS_SQL = text(
    "SELECT c.id, c.name, c.area_id, c.sensitivity, "
    "count(s.id) FILTER (WHERE s.deleted_at IS NULL) AS active_sources, "
    "count(s.id) FILTER (WHERE s.deleted_at IS NULL AND s.status = 'completed') "
    "AS indexed_sources "
    "FROM collections c "
    "LEFT JOIN sources s ON s.collection_id = c.id AND s.org_id = c.org_id "
    "WHERE c.org_id = :org "
    "GROUP BY c.id, c.name, c.area_id, c.sensitivity"
)

LEVELS_SQL = text("SELECT id, area_id, level_number, alias FROM area_levels WHERE org_id = :org")

#: UNFILTERED by subject: the core applies ``_ACCESS_GRANTS_SQL``'s predicate per subject.
GRANTS_SQL = text(
    "SELECT subject_kind, subject_level_id, area_id, sensitivity "
    "FROM level_area_access WHERE org_id = :org"
)

#: The email column is NOT selected: the report must not be able to print it.
USERS_SQL = text("SELECT display_name, status, is_admin, level_id FROM users WHERE org_id = :org")


def _str_or_none(value: object) -> str | None:
    return None if value is None else str(value)


@asynccontextmanager
async def read_only_connection(
    sessionmaker: async_sessionmaker[AsyncSession], org_id: str
) -> AsyncIterator[AsyncConnection]:
    """A connection inside a READ ONLY transaction scoped to ``org_id``; always rolled back."""
    async with sessionmaker() as session:
        try:
            connection = await session.connection()
            await connection.execute(_READ_ONLY)
            await connection.execute(_SET_ORG, {"org": org_id})
            yield connection
        finally:
            await session.rollback()


async def load_snapshot(
    sessionmaker: async_sessionmaker[AsyncSession], org_id: str
) -> AccessSnapshot:
    params = {"org": org_id}
    async with read_only_connection(sessionmaker, org_id) as conn:
        areas = (await conn.execute(AREAS_SQL, params)).fetchall()
        collections = (await conn.execute(COLLECTIONS_SQL, params)).fetchall()
        levels = (await conn.execute(LEVELS_SQL, params)).fetchall()
        grants = (await conn.execute(GRANTS_SQL, params)).fetchall()
        users = (await conn.execute(USERS_SQL, params)).fetchall()

    return AccessSnapshot(
        org_id=org_id,
        areas=tuple(AreaRow(id=str(r.id), name=str(r.name)) for r in areas),
        collections=tuple(
            CollectionRow(
                id=str(r.id),
                name=str(r.name),
                area_id=_str_or_none(r.area_id),
                sensitivity=_str_or_none(r.sensitivity),
                active_sources=int(r.active_sources),
                indexed_sources=int(r.indexed_sources),
            )
            for r in collections
        ),
        levels=tuple(
            LevelRow(
                id=str(r.id),
                area_id=str(r.area_id),
                level_number=int(r.level_number),
                alias=_str_or_none(r.alias),
            )
            for r in levels
        ),
        grants=tuple(
            GrantRow(
                subject_kind=str(r.subject_kind),
                subject_level_id=_str_or_none(r.subject_level_id),
                area_id=str(r.area_id),
                sensitivity=str(r.sensitivity),
            )
            for r in grants
        ),
        users=tuple(
            UserRow(
                display_name=str(r.display_name),
                status=str(r.status),
                is_admin=bool(r.is_admin),
                level_id=_str_or_none(r.level_id),
            )
            for r in users
        ),
    )
