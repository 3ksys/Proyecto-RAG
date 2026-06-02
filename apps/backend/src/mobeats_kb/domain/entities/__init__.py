"""Domain entities — frozen dataclasses with org_id/project_id."""

from mobeats_kb.domain.entities.chunk import Chunk
from mobeats_kb.domain.entities.organization import Organization
from mobeats_kb.domain.entities.project import Project
from mobeats_kb.domain.entities.project_role import ProjectRole
from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.entities.user import User

__all__ = [
    "Organization",
    "Project",
    "Source",
    "Chunk",
    "User",
    "ProjectRole",
]
