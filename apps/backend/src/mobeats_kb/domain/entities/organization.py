"""Organization entity — top-level multi-tenant boundary."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.ids import OrgId


@dataclass(frozen=True)
class Organization:
    """An organization is the root tenant boundary.

    All resources (projects, sources, chunks) belong to an org.
    """

    id: OrgId
    name: str
    slug: str
    created_at: datetime

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Organization name cannot be blank")
        if not self.slug.strip():
            raise ValueError("Organization slug cannot be blank")
