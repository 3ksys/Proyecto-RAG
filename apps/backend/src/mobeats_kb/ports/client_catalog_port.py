"""ClientCatalogRepositoryPort — the extractor's view of the client catalog.

Spec: client-catalog-extraction §la-entrada-del-extractor-es-acotada,
§consolidacion-de-alias-determinista-primero,
§la-escritura-respeta-la-valla-de-version-y-borrado. Design: D7, D8, D10.

Reads (each one its own short transaction, closed before the LLM is called):

- ``read_source_for_extraction``: name, version, relative path and the first live
  chunks of the current version of ONE live source (Tx R).
- ``list_candidates``: the clients whose alias appears, as a whole-token
  sequence, in the extractor's normalized input. Bounded to ``limit`` clients
  (50) whatever the size of the catalog, so the prompt never grows with it.
- ``list_sources_needing_extraction``: the backfill's selection.

The write is ONE transaction (``write_session``, Tx W), and it is the only place the
catalog is ever written for an extraction:

1. it takes ``FOR SHARE`` on the source row and checks the source is still alive and
   still at the version Tx R read. If not, the session is ``None`` and NOTHING is
   written: no link, no status, and no client or alias either;
2. otherwise alias/client creation, the link replacement and the extraction status all
   run on that same connection, so a client created for an extraction that is then
   rolled back cannot outlive it.

``find_alias_owners`` / ``resolve_aliases`` on the repository itself keep their own
transaction. They remain for callers that are not extractions; an extraction never uses
them, because they would live outside the fence.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence
    from contextlib import AbstractAsyncContextManager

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


@dataclass(frozen=True, slots=True)
class SourceExtractionInput:
    """What Tx R reads about a live source (D8).

    ``chunk_texts`` are the first live chunks of the CURRENT version, in order. The
    repository applies the chunk count; the use case applies the character cap.
    """

    source_id: str
    name: str
    version: int
    relative_path: str | None
    chunk_texts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SourceClientLink:
    """One row of ``source_clients`` to write (the source and its version are the session's)."""

    client_id: str
    mention: str
    evidence: str
    evidence_location: str | None


class ClientWriteSession(abc.ABC):
    """Tx W after the fence passed: every method runs on the SAME connection."""

    @abc.abstractmethod
    async def find_alias_owners(self, aliases_normalized: Sequence[str]) -> dict[str, str]:
        """Map each given normalized alias that already exists to its client id."""

    @abc.abstractmethod
    async def resolve_aliases(self, requests: Sequence[AliasRequest]) -> dict[str, str]:
        """Ensure each alias exists; return ``alias_normalized -> owning client id``.

        If another writer got the alias first, the existing owner wins, even over the
        ``client_id`` the request asked for.
        """

    @abc.abstractmethod
    async def replace_links(self, links: Sequence[SourceClientLink]) -> None:
        """Replace ALL the links of the session's source with ``links`` (possibly none)."""

    @abc.abstractmethod
    async def record_status(
        self, status: str, *, error_code: str | None, extractor_version: str
    ) -> None:
        """Upsert the source's ``client_extractions`` row at the session's source version."""


class ClientCatalogRepositoryPort(abc.ABC):
    @abc.abstractmethod
    async def read_source_for_extraction(
        self, org_id: str, source_id: str, *, max_chunks: int
    ) -> SourceExtractionInput | None:
        """Tx R: a live, completed source with its first ``max_chunks`` live chunks.

        ``None`` when the source does not exist, is deleted or is not ``completed``.
        """

    @abc.abstractmethod
    async def list_candidates(
        self, org_id: str, normalized_input: str, *, limit: int = MAX_CANDIDATES
    ) -> tuple[ClientCandidate, ...]:
        """Clients with an alias present in ``normalized_input``, at most ``limit``."""

    @abc.abstractmethod
    async def list_sources_needing_extraction(
        self,
        org_id: str,
        *,
        collection_id: str | None,
        limit: int | None,
        include_failed: bool,
        extractor_version: str,
    ) -> tuple[str, ...]:
        """Ids of live, completed sources with no ``done`` extraction at their current version.

        Only a row written by ``extractor_version`` counts: a row from an older extractor
        (``done`` or ``failed``) never blocks a re-extraction by the current one. ``failed``
        ones at the current extractor are skipped unless ``include_failed``. Deterministic
        order. Required on purpose: a caller cannot forget it and silently select by source
        version alone.
        """

    @abc.abstractmethod
    def write_session(
        self, org_id: str, source_id: str, *, expected_version: int
    ) -> AbstractAsyncContextManager[ClientWriteSession | None]:
        """Tx W: ``None`` (and nothing written) if the source is gone or its version moved."""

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
        the ``client_id`` the request asked for. Own transaction: NOT for extractions.
        """
