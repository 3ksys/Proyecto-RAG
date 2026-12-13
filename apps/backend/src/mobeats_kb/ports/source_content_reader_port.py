"""SourceContentReaderPort — read the row that authorizes a download, by id alone.

``GET /sources/{source_id}/download`` identifies a source ONLY by its id
(inventario-documentos-por-cliente, D16): the collection is deduced from the
row, never taken from the request. This port is that read.

NO ``org_id`` and NO ``collection_id`` parameter, on purpose. Tenant isolation
is the RLS GUC the caller set on the connection (``set_tenant_guc``), so a row
of another org is simply absent, and the collection is whatever the row says.
Both properties are what keep the response to "no such source" and "not yours"
identical.

The read does NOT filter ``deleted_at``: the authorization decision
(``RbacService.can_read_source_content``) is the single place that decides
liveness, so a soft-deleted row is returned here and refused THERE. Two places
deciding the same thing is how one of them stops deciding it.

Hexagonal rule: no sqlalchemy/asyncpg/infrastructure import here.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class SourceContentRef:
    """What the download needs from a ``sources`` row, and nothing else.

    Attributes:
        id: canonical source id (the row's own, never the raw path parameter).
        collection_id: the collection that owns the row; the authorization axis.
        storage_key: persisted raw-object key, or ``None`` for a legacy row.
        legacy_filename: ``config->>'filename'`` (RAW, never sanitized): input of
            the legacy key derivation, shared with ``delete_source``.
        content_type: ``config->>'content_type'``, or ``None``.
        deleted_at: soft-delete mark; ``None`` means live.
    """

    id: str
    collection_id: str
    storage_key: str | None
    legacy_filename: str | None
    content_type: str | None
    deleted_at: datetime | None


class SourceContentReaderPort(abc.ABC):
    """Read one source row by id, under the caller's tenant GUC."""

    @abc.abstractmethod
    async def find_by_id(self, source_id: str) -> SourceContentRef | None:
        """Return the row for ``source_id`` (live OR soft-deleted), or ``None``.

        ``None`` covers a nonexistent id and a row hidden by RLS (another org)
        alike. The caller MUST have set the tenant GUC on the connection first.
        """
        ...
