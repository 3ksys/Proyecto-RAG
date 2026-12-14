"""SQLAlchemy implementation of ``ClientCatalogRepositoryPort``.

INFRA-ONLY. Imports sqlalchemy; MUST NOT be imported from domain/, application/
or ports/.

Spec: client-catalog-extraction §la-entrada-del-extractor-es-acotada,
§consolidacion-de-alias-determinista-primero,
§la-escritura-respeta-la-valla-de-version-y-borrado. Design: D7, D8, D10.

Every method opens its own transaction (``write_session`` holds ONE for the whole write)
and arms the tenant with
``set_config('app.current_org_id', ..., true)`` (``SET LOCAL`` semantics), so a
pooled connection cannot inherit another tenant. The engine is the app role's:
``FORCE ROW LEVEL SECURITY`` applies, and the ``org_id`` predicates below are
belt and braces on top of it, not the isolation itself.

CONVERGENCE UNDER CONCURRENCY (D10)
-----------------------------------
``UNIQUE (org_id, alias_normalized)`` is the arbiter. A new client is created
only if the alias is not there; the alias insert is ``ON CONFLICT DO NOTHING``.
If it inserted nothing, another writer owns the alias: the client created for
this attempt is deleted and the owner is RE-READ. In READ COMMITTED a conflicting
insert waits for the other transaction to finish, so by the time ``DO NOTHING``
returns, the re-read (a new statement) sees the winner's committed row.

Requests are processed in ``alias_normalized`` order so two writers with
overlapping alias sets take their locks in the same order and cannot deadlock.

THE WRITE FENCE (D7)
--------------------
``write_session`` opens Tx W, arms the tenant and runs
``SELECT version, deleted_at FROM sources ... FOR SHARE``. ``FOR SHARE`` conflicts with the
``UPDATE`` of a soft delete and with ``bump_source_version``: an in-flight one is waited for
and its outcome is what the fence reads. A deleted source, or one whose version is not the
one Tx R read, yields ``None`` and the transaction ends with NOTHING written. Past the fence
every statement (client and alias creation, link replacement, status) runs on that SAME
connection, so none of it can outlive an aborted write.
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.client_catalog_port import (
    MAX_CANDIDATES,
    ClientCandidate,
    ClientCatalogRepositoryPort,
    ClientWriteSession,
    SourceExtractionInput,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Sequence

    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

    from mobeats_kb.ports.client_catalog_port import AliasRequest, SourceClientLink

_SET_ORG = sa.text("SELECT set_config('app.current_org_id', :org, true)")

#: The client appears if ANY alias of it is a whole-token sequence of the input.
#: ``strpos`` over space-padded strings, so ``present0`` never matches inside
#: ``present000`` and no LIKE wildcard can be smuggled through an alias.
_LIST_CANDIDATES = sa.text(
    """
    WITH matched AS (
        SELECT DISTINCT c.id, c.canonical_name
          FROM clients c
          JOIN client_aliases a ON a.client_id = c.id AND a.org_id = c.org_id
         WHERE c.org_id = CAST(:org AS uuid)
           AND a.alias_normalized <> ''
           AND strpos(' ' || :input || ' ', ' ' || a.alias_normalized || ' ') > 0
    ), top AS (
        SELECT id, canonical_name FROM matched ORDER BY canonical_name, id LIMIT :limit
    )
    SELECT t.id::text AS client_id, t.canonical_name,
           array_agg(a.alias_normalized ORDER BY a.alias_normalized) AS aliases
      FROM top t
      JOIN client_aliases a ON a.client_id = t.id AND a.org_id = CAST(:org AS uuid)
     GROUP BY t.id, t.canonical_name
     ORDER BY t.canonical_name, t.id
    """
)

_FIND_OWNERS = sa.text(
    """
    SELECT alias_normalized, client_id::text
      FROM client_aliases
     WHERE org_id = CAST(:org AS uuid) AND alias_normalized = ANY(:aliases)
    """
)

_REREAD_OWNER = sa.text(
    """
    SELECT client_id::text FROM client_aliases
     WHERE org_id = CAST(:org AS uuid) AND alias_normalized = :alias
    """
)

_INSERT_CLIENT = sa.text(
    "INSERT INTO clients (id, org_id, canonical_name) "
    "VALUES (CAST(:id AS uuid), CAST(:org AS uuid), :name)"
)

_DELETE_CLIENT = sa.text(
    "DELETE FROM clients WHERE id = CAST(:id AS uuid) AND org_id = CAST(:org AS uuid)"
)

_INSERT_ALIAS = sa.text(
    """
    INSERT INTO client_aliases (org_id, client_id, alias, alias_normalized)
    VALUES (CAST(:org AS uuid), CAST(:client AS uuid), :alias, :alias_normalized)
    ON CONFLICT (org_id, alias_normalized) DO NOTHING
    RETURNING client_id::text
    """
)

#: Tx R. Live AND completed: a source mid-reingestion has no chunks of its new version yet.
_READ_SOURCE = sa.text(
    """
    SELECT s.name, s.version,
           (SELECT d.relative_path FROM drive_file_state d
             WHERE d.source_id = s.id AND d.org_id = s.org_id
             ORDER BY d.relative_path LIMIT 1) AS relative_path
      FROM sources s
     WHERE s.id = CAST(:source AS uuid) AND s.org_id = CAST(:org AS uuid)
       AND s.deleted_at IS NULL AND s.status = 'completed'
    """
)

_READ_CHUNKS = sa.text(
    """
    SELECT text FROM chunks
     WHERE source_id = CAST(:source AS uuid) AND org_id = CAST(:org AS uuid)
       AND deleted_at IS NULL AND version = :version
     ORDER BY chunk_index
     LIMIT :limit
    """
)

#: The fence. ``FOR SHARE`` waits for an in-flight soft delete / version bump to finish.
_LOCK_SOURCE = sa.text(
    """
    SELECT version, deleted_at FROM sources
     WHERE id = CAST(:source AS uuid) AND org_id = CAST(:org AS uuid)
       FOR SHARE
    """
)

_DELETE_LINKS = sa.text(
    "DELETE FROM source_clients "
    "WHERE source_id = CAST(:source AS uuid) AND org_id = CAST(:org AS uuid)"
)

_INSERT_LINK = sa.text(
    """
    INSERT INTO source_clients
        (org_id, source_id, client_id, source_version, mention, evidence, evidence_location)
    VALUES
        (CAST(:org AS uuid), CAST(:source AS uuid), CAST(:client AS uuid), :version,
         :mention, :evidence, :location)
    """
)

#: ``attempts`` counts the tries AT THIS VERSION: a new source version starts over.
_UPSERT_STATUS = sa.text(
    """
    INSERT INTO client_extractions
        (org_id, source_id, source_version, status, attempts, last_error_code,
         extractor_version, updated_at)
    VALUES
        (CAST(:org AS uuid), CAST(:source AS uuid), :version, :status, 1, :error,
         :extractor_version, now())
    ON CONFLICT (source_id) DO UPDATE
       SET source_version    = EXCLUDED.source_version,
           status            = EXCLUDED.status,
           attempts          = CASE
                                 WHEN client_extractions.source_version = EXCLUDED.source_version
                                 THEN client_extractions.attempts + 1
                                 ELSE 1
                               END,
           last_error_code   = EXCLUDED.last_error_code,
           extractor_version = EXCLUDED.extractor_version,
           updated_at        = now()
    """
)

#: Live, completed sources whose CURRENT version has no terminal extraction BY THE CURRENT
#: EXTRACTOR. ``pending`` and ``retryable`` always qualify; ``failed`` only on request. A row
#: from an older ``extractor_version`` (done or failed) never blocks: bumping the extractor is
#: how the backfill re-extracts the whole corpus.
_SELECT_PENDING_SOURCES = sa.text(
    """
    SELECT s.id::text
      FROM sources s
     WHERE s.org_id = CAST(:org AS uuid)
       AND s.deleted_at IS NULL
       AND s.status = 'completed'
       AND (CAST(:collection AS uuid) IS NULL OR s.collection_id = CAST(:collection AS uuid))
       AND NOT EXISTS (
           SELECT 1 FROM client_extractions ce
            WHERE ce.source_id = s.id AND ce.org_id = s.org_id
              AND ce.source_version = s.version
              AND ce.extractor_version = :extractor_version
              AND (ce.status = 'done' OR (ce.status = 'failed' AND NOT :include_failed))
       )
     ORDER BY s.id
     LIMIT :limit
    """
)


async def _find_owners_on(
    conn: AsyncConnection, org_id: str, aliases_normalized: Sequence[str]
) -> dict[str, str]:
    if not aliases_normalized:
        return {}
    rows = (
        await conn.execute(_FIND_OWNERS, {"org": org_id, "aliases": list(aliases_normalized)})
    ).fetchall()
    return {str(row[0]): str(row[1]) for row in rows}


async def _reread(conn: AsyncConnection, org_id: str, alias_normalized: str) -> str | None:
    owner = (
        await conn.execute(_REREAD_OWNER, {"org": org_id, "alias": alias_normalized})
    ).scalar_one_or_none()
    return None if owner is None else str(owner)


async def _resolve_one_on(conn: AsyncConnection, org_id: str, request: AliasRequest) -> str:
    # Fast path: the alias is already committed, nothing to create.
    existing = await _reread(conn, org_id, request.alias_normalized)
    if existing is not None:
        return existing

    created_here = request.client_id is None
    client_id = str(uuid.uuid4()) if created_here else str(request.client_id)
    if created_here:
        await conn.execute(
            _INSERT_CLIENT,
            {"id": client_id, "org": org_id, "name": request.canonical_name},
        )
    inserted = (
        await conn.execute(
            _INSERT_ALIAS,
            {
                "org": org_id,
                "client": client_id,
                "alias": request.alias,
                "alias_normalized": request.alias_normalized,
            },
        )
    ).scalar_one_or_none()
    if inserted is not None:
        return client_id

    # Lost the race: someone committed the alias first. Drop the client made
    # for this attempt (it has no alias and no link) and adopt the owner.
    if created_here:
        await conn.execute(_DELETE_CLIENT, {"id": client_id, "org": org_id})
    owner = await _reread(conn, org_id, request.alias_normalized)
    if owner is None:  # pragma: no cover - the unique key says it must exist
        raise RuntimeError("alias conflict without an owner row")
    return owner


async def _resolve_aliases_on(
    conn: AsyncConnection, org_id: str, requests: Sequence[AliasRequest]
) -> dict[str, str]:
    """Resolve on ONE connection, in ``alias_normalized`` order (deadlock-free)."""
    resolved: dict[str, str] = {}
    for request in sorted(requests, key=lambda r: r.alias_normalized):
        if request.alias_normalized in resolved:
            continue
        resolved[request.alias_normalized] = await _resolve_one_on(conn, org_id, request)
    return resolved


class _PostgresWriteSession(ClientWriteSession):
    """Tx W after the fence passed: everything on the transaction's one connection."""

    def __init__(self, conn: AsyncConnection, org_id: str, source_id: str, version: int) -> None:
        self._conn = conn
        self._org = org_id
        self._source = source_id
        self._version = version

    async def find_alias_owners(self, aliases_normalized: Sequence[str]) -> dict[str, str]:
        return await _find_owners_on(self._conn, self._org, aliases_normalized)

    async def resolve_aliases(self, requests: Sequence[AliasRequest]) -> dict[str, str]:
        if not requests:
            return {}
        return await _resolve_aliases_on(self._conn, self._org, requests)

    async def replace_links(self, links: Sequence[SourceClientLink]) -> None:
        await self._conn.execute(_DELETE_LINKS, {"org": self._org, "source": self._source})
        if not links:
            return
        await self._conn.execute(
            _INSERT_LINK,
            [
                {
                    "org": self._org,
                    "source": self._source,
                    "client": link.client_id,
                    "version": self._version,
                    "mention": link.mention,
                    "evidence": link.evidence,
                    "location": link.evidence_location,
                }
                for link in links
            ],
        )

    async def record_status(
        self, status: str, *, error_code: str | None, extractor_version: str
    ) -> None:
        await self._conn.execute(
            _UPSERT_STATUS,
            {
                "org": self._org,
                "source": self._source,
                "version": self._version,
                "status": status,
                "error": error_code,
                "extractor_version": extractor_version,
            },
        )


class PostgresClientCatalogRepository(ClientCatalogRepositoryPort):
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def read_source_for_extraction(
        self, org_id: str, source_id: str, *, max_chunks: int
    ) -> SourceExtractionInput | None:
        async with self._engine.begin() as conn:
            await conn.execute(_SET_ORG, {"org": org_id})
            params = {"org": org_id, "source": source_id}
            source = (await conn.execute(_READ_SOURCE, params)).first()
            if source is None:
                return None
            chunks = (
                await conn.execute(
                    _READ_CHUNKS, {**params, "version": source.version, "limit": max_chunks}
                )
            ).fetchall()
        return SourceExtractionInput(
            source_id=source_id,
            name=str(source.name),
            version=int(source.version),
            relative_path=None if source.relative_path is None else str(source.relative_path),
            chunk_texts=tuple(str(row[0]) for row in chunks),
        )

    async def list_sources_needing_extraction(
        self,
        org_id: str,
        *,
        collection_id: str | None,
        limit: int | None,
        include_failed: bool,
        extractor_version: str,
    ) -> tuple[str, ...]:
        async with self._engine.begin() as conn:
            await conn.execute(_SET_ORG, {"org": org_id})
            rows = (
                await conn.execute(
                    _SELECT_PENDING_SOURCES,
                    {
                        "org": org_id,
                        "collection": collection_id,
                        "include_failed": include_failed,
                        "extractor_version": extractor_version,
                        "limit": limit,
                    },
                )
            ).fetchall()
        return tuple(str(row[0]) for row in rows)

    @asynccontextmanager
    async def write_session(
        self, org_id: str, source_id: str, *, expected_version: int
    ) -> AsyncIterator[ClientWriteSession | None]:
        async with self._engine.begin() as conn:
            await conn.execute(_SET_ORG, {"org": org_id})
            row = (await conn.execute(_LOCK_SOURCE, {"org": org_id, "source": source_id})).first()
            if row is None or row.deleted_at is not None or row.version != expected_version:
                yield None  # fence closed: the transaction commits NOTHING
                return
            yield _PostgresWriteSession(conn, org_id, source_id, expected_version)

    async def list_candidates(
        self, org_id: str, normalized_input: str, *, limit: int = MAX_CANDIDATES
    ) -> tuple[ClientCandidate, ...]:
        async with self._engine.begin() as conn:
            await conn.execute(_SET_ORG, {"org": org_id})
            rows = (
                await conn.execute(
                    _LIST_CANDIDATES,
                    {"org": org_id, "input": normalized_input, "limit": limit},
                )
            ).fetchall()
        return tuple(
            ClientCandidate(
                client_id=str(row.client_id),
                canonical_name=str(row.canonical_name),
                aliases_normalized=tuple(row.aliases),
            )
            for row in rows
        )

    async def find_alias_owners(
        self, org_id: str, aliases_normalized: Sequence[str]
    ) -> dict[str, str]:
        if not aliases_normalized:
            return {}
        async with self._engine.begin() as conn:
            await conn.execute(_SET_ORG, {"org": org_id})
            return await _find_owners_on(conn, org_id, aliases_normalized)

    async def resolve_aliases(
        self, org_id: str, requests: Sequence[AliasRequest]
    ) -> dict[str, str]:
        if not requests:
            return {}
        async with self._engine.begin() as conn:
            await conn.execute(_SET_ORG, {"org": org_id})
            return await _resolve_aliases_on(conn, org_id, requests)
