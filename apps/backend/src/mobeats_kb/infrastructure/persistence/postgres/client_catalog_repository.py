"""SQLAlchemy implementation of ``ClientCatalogRepositoryPort``.

INFRA-ONLY. Imports sqlalchemy; MUST NOT be imported from domain/, application/
or ports/.

Spec: client-catalog-extraction §la-entrada-del-extractor-es-acotada,
§consolidacion-de-alias-determinista-primero. Design: D8, D10.

Every method opens its own transaction and arms the tenant with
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
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.ports.client_catalog_port import (
    MAX_CANDIDATES,
    ClientCandidate,
    ClientCatalogRepositoryPort,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

    from mobeats_kb.ports.client_catalog_port import AliasRequest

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


class PostgresClientCatalogRepository(ClientCatalogRepositoryPort):
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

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
            rows = (
                await conn.execute(
                    _FIND_OWNERS, {"org": org_id, "aliases": list(aliases_normalized)}
                )
            ).fetchall()
        return {str(row[0]): str(row[1]) for row in rows}

    async def resolve_aliases(
        self, org_id: str, requests: Sequence[AliasRequest]
    ) -> dict[str, str]:
        if not requests:
            return {}
        ordered = sorted(requests, key=lambda r: r.alias_normalized)
        resolved: dict[str, str] = {}
        async with self._engine.begin() as conn:
            await conn.execute(_SET_ORG, {"org": org_id})
            for request in ordered:
                if request.alias_normalized in resolved:
                    continue
                resolved[request.alias_normalized] = await self._resolve_one(conn, org_id, request)
        return resolved

    @staticmethod
    async def _reread(conn: AsyncConnection, org_id: str, alias_normalized: str) -> str | None:
        owner = (
            await conn.execute(_REREAD_OWNER, {"org": org_id, "alias": alias_normalized})
        ).scalar_one_or_none()
        return None if owner is None else str(owner)

    async def _resolve_one(self, conn: AsyncConnection, org_id: str, request: AliasRequest) -> str:
        # Fast path: the alias is already committed, nothing to create.
        existing = await self._reread(conn, org_id, request.alias_normalized)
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
        owner = await self._reread(conn, org_id, request.alias_normalized)
        if owner is None:  # pragma: no cover - the unique key says it must exist
            raise RuntimeError("alias conflict without an owner row")
        return owner
