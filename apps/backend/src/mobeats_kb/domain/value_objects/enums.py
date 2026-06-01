"""Enumeration value objects for the domain layer.

Only stdlib imports. No external SDKs.
"""

from __future__ import annotations

import enum


class SourceType(enum.StrEnum):
    """Type of a knowledge source."""

    GOOGLE_DRIVE = "google_drive"
    OPENPROJECT = "openproject"
    TRANSCRIPT = "transcript"
    VIDEO = "video"
    MANUAL = "manual"


class Role(enum.StrEnum):
    """RBAC role within a project.

    Roles are scoped to a project, not global.
    See application/services/rbac.py for permission mapping.
    """

    ORG_ADMIN = "org_admin"
    PROJECT_MANAGER = "project_manager"
    ANALYST = "analyst"
    QA = "qa"
    VIEWER = "viewer"
    NONE = "none"
