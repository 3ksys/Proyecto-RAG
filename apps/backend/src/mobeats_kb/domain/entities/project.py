"""Project entity — knowledge base scoped to an org."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId


@dataclass(frozen=True)
class Project:
    """A knowledge project belongs to an organization.

    org_id and project_id are first-class citizens to enforce
    multi-tenant isolation at the domain level (design §2.4).
    """

    id: CollectionId
    org_id: OrgId
    name: str
    description: str
    created_at: datetime

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Project name cannot be blank")
