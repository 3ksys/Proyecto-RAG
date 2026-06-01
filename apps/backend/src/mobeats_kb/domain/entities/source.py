"""Source entity — a knowledge ingestion source within a project."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import OrgId, ProjectId, SourceId


@dataclass(frozen=True)
class Source:
    """A Source is a document or integration that feeds the knowledge base.

    Supported types are defined in SourceType.
    Configuration schema per type is validated in the API layer (ADR-003).
    org_id and project_id enforce multi-tenant isolation (design §2.4).
    """

    id: SourceId
    org_id: OrgId
    project_id: ProjectId
    name: str
    source_type: SourceType
    config: dict[str, object]
    created_at: datetime
