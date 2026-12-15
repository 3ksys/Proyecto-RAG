"""ClientInventoryReaderPort — the read side of the client document inventory.

Spec: client-document-inventory
§el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno,
§aclaracion-de-catalogo-incompleto-acotada-al-alcance, §el-filtro-por-cliente-no-es-un-oraculo.
Design: D1, D4, D13 and "Contrato de respuesta".

The reader runs on the T1 connection of the turn, AFTER the org GUC is armed, so
RLS isolates the org; ``collection_ids`` is the resolved scope of the turn and
the ONLY thing that widens what is read. It sees LIVE sources only
(``deleted_at IS NULL``).

It returns every linked document of every matching client, not a page: the
renderer caps the listing at 10 per client and the provenance of the turn
(``source_collection_ids``) must cover the documents summarized as "y N more".
Ordering and capping are the renderer's job; the order here is only stable.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, slots=True)
class InventoryDocument:
    source_id: str
    name: str
    collection_id: str


@dataclass(frozen=True, slots=True)
class InventoryClient:
    client_id: str
    canonical_name: str
    documents: tuple[InventoryDocument, ...]


@dataclass(frozen=True, slots=True)
class InventoryResult:
    """Clients with their live in-scope documents, plus whether the catalog is incomplete.

    ``catalog_incomplete`` is computed over the sources INSIDE the requested
    scope only: a pending source elsewhere must not change the answer (it would
    be an oracle for the existence of out-of-scope documents).
    """

    clients: tuple[InventoryClient, ...]
    catalog_incomplete: bool


class ClientInventoryReaderPort(abc.ABC):
    @abc.abstractmethod
    async def read(
        self, collection_ids: Sequence[str], client_mention: str | None
    ) -> InventoryResult:
        """List the clients (all, or those matching ``client_mention``) within the scope.

        The mention is matched ONLY against aliases of clients reachable through
        live sources in ``collection_ids``.
        """
