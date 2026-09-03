"""User entity — an authenticated actor in the system."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.ids import OrgId, UserId


@dataclass(frozen=True)
class User:
    """A user belongs to an organization.

    Authorization lives in ``role_grants``, not on this entity.
    """

    id: UserId
    org_id: OrgId
    email: str
    display_name: str
    created_at: datetime

    def __post_init__(self) -> None:
        if "@" not in self.email:
            raise ValueError("User email is invalid")
