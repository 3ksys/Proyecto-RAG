"""SourceRepositoryPort — abstract interface for persisting Source rows.

Port lives in mobeats_kb.ports so the API layer can depend on it WITHOUT
importing infrastructure. The SQLAlchemy implementation lives in
infrastructure/persistence/postgres/ and is injected by the caller (the
POST /sources endpoint), mirroring how the worker injects SQLAChunkRepository.

Deuda #1 / B3 refactor: extracted the raw ``INSERT INTO sources`` out of the
API router (api/routers/sources.py) so the HTTP adapter no longer knows the
sources table schema. This restores the hexagonal boundary: the driving adapter
(HTTP) speaks the domain (Source entity) + a port, never SQL.
"""

from __future__ import annotations

import abc
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mobeats_kb.domain.entities.source import Source


class SourceRepositoryPort(abc.ABC):
    """Abstract persistence interface for creating Source rows.

    Implementations MUST run inside an already-open transaction with the tenant
    GUC already set (``set_tenant_guc`` called before this method). The caller
    owns the transaction lifecycle and the GUC — the SAME contract as
    ``ChunkRepositoryPort``. The repo never opens its own transaction.
    """

    @abc.abstractmethod
    async def insert(self, source: Source) -> None:
        """Insert a new Source row with status='queued'.

        ``created_at`` is DB-generated (column default ``now()``); the entity's
        ``created_at`` is NOT persisted here. The INSERT is subject to RLS — the
        caller MUST have set the tenant GUC for the same ``org_id`` as the
        source, or the policy WITH CHECK rejects the row.

        Args:
            source: The Source domain entity to persist. ``config`` is opaque
                    (``dict[str, object]``) and stored as ``jsonb``.

        Raises:
            Any database error (FK violation, RLS WITH CHECK) propagates to the
            caller, which owns error handling and the transaction.
        """
