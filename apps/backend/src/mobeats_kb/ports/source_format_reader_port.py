"""SourceFormatReaderPort — abstract interface for reading source content types.

Design D2: tabularity is only knowable AFTER retrieval, from the SAME key that
selected the parser at ingest (``sources.config->>'content_type'``). This port
is called ONLY when ``intent == "aggregate"`` — zero cost on every other query.

Port lives in mobeats_kb.ports so rag/ nodes can depend on it WITHOUT importing
anything from infrastructure. The concrete implementation
(PostgresSourceFormatReader) lives in infrastructure/persistence/postgres/ and
is injected by the composition root (api/routers/query.py), built on the
connection AFTER set_tenant_guc.

NO org_id parameter: isolation is the RLS GUC, so a caller cannot address
another tenant's sources even by mistake (design D2/Interfaces).

Hexagonal rule: this module MUST NOT import sqlalchemy, asyncpg, or any
infrastructure module. import-linter verifies this.
"""

from __future__ import annotations

import abc
from collections.abc import Sequence


class SourceFormatReaderPort(abc.ABC):
    """Abstract interface for reading the content_type of a set of sources.

    Implementations receive an already-open database connection with the
    tenant GUC already set (the caller MUST call set_tenant_guc before
    building this adapter). The port MUST NOT set the GUC internally.
    """

    @abc.abstractmethod
    async def get_content_types(self, source_ids: Sequence[str]) -> dict[str, str]:
        """Return a mapping of source_id -> content_type for the given ids.

        Args:
            source_ids: Distinct source UUID strings to resolve.

        Returns:
            dict mapping each resolvable source_id to its content_type string.
            Ids absent from the result (RLS-filtered, or NULL content_type in
            ``config``) MUST be treated by the caller as "unknown" — which
            degrades to "proceed" (fail-open), never to a refusal.
        """
        ...
