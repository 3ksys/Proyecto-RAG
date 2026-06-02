"""ProjectRole entity — maps a user to a role within a specific project."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.enums import Role
from mobeats_kb.domain.value_objects.ids import OrgId, ProjectId, UserId


@dataclass(frozen=True)
class ProjectRole:
    """Associates a User with a Role in a specific Project.

    org_id is included for multi-tenant isolation (design §2.4).
    """

    user_id: UserId
    project_id: ProjectId
    org_id: OrgId
    role: Role
    granted_at: datetime
