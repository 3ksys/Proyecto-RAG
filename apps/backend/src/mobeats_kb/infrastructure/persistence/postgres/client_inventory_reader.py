"""SQLAlchemy implementation of ``ClientInventoryReaderPort``.

INFRA-ONLY. Imports sqlalchemy; MUST NOT be imported from domain/, application/,
ports/ or rag/.

Spec: client-document-inventory
  §el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno
  §aclaracion-de-catalogo-incompleto-acotada-al-alcance
  §el-filtro-por-cliente-no-es-un-oraculo
Design: D1, D4, D13.

BOUND TO THE T1 CONNECTION
--------------------------
The reader is constructed with the turn's ``AsyncConnection``, ALREADY inside the
transaction whose org GUC was armed. It never opens its own transaction and
never sets the GUC: borrowing a second connection would read with a different
(or no) tenant, and RLS would then answer for the wrong org or for none. It does
not commit; T1 owns the transaction.

WHAT WIDENS THE READ: ONLY ``collection_ids``
---------------------------------------------
Every query joins ``sources`` with ``deleted_at IS NULL`` and
``collection_id = ANY(:collection_ids)``. The "catalog incomplete" flag is
computed over the same scope.

THE MENTION FILTER USES PER-SOURCE PROVENANCE, NOT THE ALIAS TABLE
-------------------------------------------------------------------
The client-mention filter matches ONLY against ``source_clients.mention`` of the
links this query already returns, that is, links whose source is live and in
scope. It never reads ``client_aliases``: that table is org-wide and an alias in
it may exist only because a document the user cannot read mentioned it, so
matching it would make "a client with an out-of-scope alias" answer differently
from "an unknown client" (an oracle on content the user cannot see). A mention
of a name seen only outside the scope, or only in a soft-deleted source, matches
nothing and is indistinguishable from an unknown client.

Known residual: ``clients.canonical_name`` is the first mention that created the
client and may come from an out-of-scope document; it is displayed for a client
that IS reachable through an in-scope document.

ONLY LINKS OF THE CURRENT EXTRACTOR COUNT
-----------------------------------------
A link is listed only if its source's ``client_extractions`` row is ``done``, was
written by the current ``EXTRACTOR_VERSION`` and at the SAME ``source_version`` as
the link. A successful extraction replaces the links and writes that row atomically,
so the row vouches for exactly the links it wrote. Links left by an older extractor
(not re-extracted yet), or kept because the current extractor's attempt failed or is
being retried (a failure never touches the links), are not listed: they may be the
over-attributions this extractor version exists to drop (cliente-tema-principal).

``source_clients.source_version`` is NOT compared with ``sources.version``: after a
reingestion the previous version's links stay visible until the new extraction
writes (the note says the catalog is still being completed), by design D7 and
``reingestion §la-reingesta-recalcula-la-atribucion-de-clientes``.

The current version is imported from the use-case module, its single source of
truth; infrastructure may depend on application (only the reverse is forbidden).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import sqlalchemy as sa

from mobeats_kb.application.use_cases.extract_source_clients import EXTRACTOR_VERSION
from mobeats_kb.domain.value_objects.client_name import client_names_match
from mobeats_kb.ports.client_inventory_port import (
    ClientInventoryReaderPort,
    InventoryClient,
    InventoryDocument,
    InventoryResult,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncConnection

_LINKS = sa.text(
    """
    SELECT c.id::text AS client_id,
           c.canonical_name,
           s.id::text AS source_id,
           s.name AS source_name,
           s.collection_id::text AS collection_id,
           sc.mention AS mention
      FROM source_clients sc
      JOIN sources s ON s.id = sc.source_id AND s.org_id = sc.org_id
      JOIN clients c ON c.id = sc.client_id AND c.org_id = sc.org_id
      JOIN client_extractions ce ON ce.source_id = sc.source_id AND ce.org_id = sc.org_id
                                AND ce.source_version = sc.source_version
                                AND ce.status = 'done'
                                AND ce.extractor_version = :extractor_version
     WHERE s.deleted_at IS NULL
       AND s.collection_id = ANY(CAST(:collection_ids AS uuid[]))
     ORDER BY c.canonical_name, c.id, lower(s.name), s.id
    """
)

#: A completed, live source in scope with no ``done``/``failed`` extraction for
#: its CURRENT version BY THE CURRENT EXTRACTOR. ``failed`` is terminal (it will not
#: complete by waiting), so it does not keep the catalog "incomplete";
#: ``pending``/``retryable`` do, and so does any row of an older extractor, which
#: the backfill has yet to redo.
_INCOMPLETE = sa.text(
    """
    SELECT EXISTS (
        SELECT 1 FROM sources s
         WHERE s.deleted_at IS NULL
           AND s.status = 'completed'
           AND s.collection_id = ANY(CAST(:collection_ids AS uuid[]))
           AND NOT EXISTS (
               SELECT 1 FROM client_extractions ce
                WHERE ce.source_id = s.id AND ce.org_id = s.org_id
                  AND ce.source_version = s.version
                  AND ce.extractor_version = :extractor_version
                  AND ce.status IN ('done', 'failed')
           )
    )
    """
)


class PostgresClientInventoryReader(ClientInventoryReaderPort):
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def read(
        self, collection_ids: Sequence[str], client_mention: str | None
    ) -> InventoryResult:
        if not collection_ids:
            return InventoryResult(clients=(), catalog_incomplete=False)
        params = {
            "collection_ids": [uuid.UUID(str(c)) for c in collection_ids],
            "extractor_version": EXTRACTOR_VERSION,
        }
        rows = (await self._conn.execute(_LINKS, params)).fetchall()
        incomplete = bool((await self._conn.execute(_INCOMPLETE, params)).scalar_one())

        grouped: dict[str, tuple[str, list[str], list[InventoryDocument]]] = {}
        for row in rows:
            entry = grouped.setdefault(str(row.client_id), (str(row.canonical_name), [], []))
            entry[1].append(str(row.mention))
            entry[2].append(
                InventoryDocument(
                    source_id=str(row.source_id),
                    name=str(row.source_name),
                    collection_id=str(row.collection_id),
                )
            )
        clients = tuple(
            InventoryClient(client_id=client_id, canonical_name=name, documents=tuple(documents))
            for client_id, (name, mentions, documents) in grouped.items()
            if client_mention is None
            or any(client_names_match(client_mention, mention) for mention in mentions)
        )
        return InventoryResult(clients=clients, catalog_incomplete=incomplete)
