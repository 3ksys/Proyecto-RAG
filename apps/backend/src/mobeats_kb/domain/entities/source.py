"""Source entity — a knowledge ingestion source within a project."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId, SourceId


@dataclass(frozen=True)
class Source:
    """A Source is a document or integration that feeds the knowledge base.

    Supported types are defined in SourceType.
    Configuration schema per type is validated in the API layer (ADR-003).
    org_id and project_id enforce multi-tenant isolation (design §2.4).
    """

    id: SourceId
    org_id: OrgId
    project_id: CollectionId
    name: str
    source_type: SourceType
    config: dict[str, object]
    created_at: datetime
    storage_key: str | None = None
    """Raw-bucket S3 object key (web-source-upload-and-delete, design §D1/I-2).

    Declared LAST with a default because the 7 fields above are all required
    with no defaults — a bare field here would break every existing
    construction site (api/routers/sources.py for all five source types, and
    tests/integration/test_source_repository.py). NULL for the 4 legacy JSON
    source types (they never wrote it); set by the upload endpoint to
    ``f"{org_id}/{source_id}/{sanitized filename}"``.
    """
