"""ClientCatalogRepositoryPort — the extractor's view of the client catalog.

Spec: client-catalog-extraction §la-entrada-del-extractor-es-acotada,
§consolidacion-de-alias-determinista-primero. Design: D8, D10.

Two operations, both scoped to ONE org (the adapter arms the tenant GUC):

- ``list_candidates``: the clients whose alias appears, as a whole-token
  sequence, in the extractor's normalized input. Bounded to ``limit`` clients
  (50) whatever the size of the catalog, so the prompt never grows with it.
- ``resolve_aliases``: make every requested alias exist and report the client
  that owns it. Safe under concurrency: two writers proposing the same new
  alias converge on ONE client (``ON CONFLICT DO NOTHING`` + re-read).

The source-fenced write (``FOR SHARE``, link replacement, extraction state) is
the next unit of the change and extends this port; it is not here yet.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The cap D8 puts on candidates sent to the LLM.
MAX_CANDIDATES = 50


@dataclass(frozen=True, slots=True)
class ClientCandidate:
    """A catalog client offered to the LLM as a possible match."""

    client_id: str
    canonical_name: str
    aliases_normalized: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AliasRequest:
    """Ensure ``alias`` exists.

    ``client_id=None`` means "no client yet": create one named ``canonical_name``.
    With a ``client_id`` the alias is attached to that existing client.
    """

    alias: str
    alias_normalized: str
    client_id: str | None
    canonical_name: str


class ClientCatalogRepositoryPort(abc.ABC):
    @abc.abstractmethod
    async def list_candidates(
        self, org_id: str, normalized_input: str, *, limit: int = MAX_CANDIDATES
    ) -> tuple[ClientCandidate, ...]:
        """Clients with an alias present in ``normalized_input``, at most ``limit``."""

    @abc.abstractmethod
    async def find_alias_owners(
        self, org_id: str, aliases_normalized: Sequence[str]
    ) -> dict[str, str]:
        """Map each given normalized alias that already exists to its client id."""

    @abc.abstractmethod
    async def resolve_aliases(
        self, org_id: str, requests: Sequence[AliasRequest]
    ) -> dict[str, str]:
        """Ensure each alias exists; return ``alias_normalized -> owning client id``.

        If another writer got the alias first, the existing owner wins, even over
        the ``client_id`` the request asked for.
        """
