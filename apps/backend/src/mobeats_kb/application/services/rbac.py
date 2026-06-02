"""RbacService — role-based access control for project resources.

Authorizes actions based on Claims (from AuthPort) and project membership.
This replaces the Node.js RBAC service of architecture v0.1.0 (ADR-001, design §2.5).
"""

from __future__ import annotations

from mobeats_kb.domain.value_objects.enums import Role
from mobeats_kb.domain.value_objects.ids import ProjectId
from mobeats_kb.ports.auth_port import Claims


class Action:
    """Represents a resource action for RBAC authorization."""

    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    ADMIN = "admin"


# Permission matrix: which roles allow which actions.
_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.ORG_ADMIN: frozenset([Action.READ, Action.WRITE, Action.DELETE, Action.ADMIN]),
    Role.PROJECT_MANAGER: frozenset([Action.READ, Action.WRITE, Action.DELETE]),
    Role.ANALYST: frozenset([Action.READ, Action.WRITE]),
    Role.QA: frozenset([Action.READ, Action.WRITE]),
    Role.VIEWER: frozenset([Action.READ]),
    Role.NONE: frozenset(),
}


class RbacService:
    """Authorize actions on project resources.

    Called by the auth middleware before each protected use case.
    Pure logic — no I/O, no infrastructure imports, fully unit-testable.
    """

    def authorize(
        self,
        claims: Claims,
        action: str,
        project_id: ProjectId,
    ) -> None:
        """Check if the authenticated user may perform an action on a project.

        Args:
            claims: Verified JWT claims from AuthPort.
            action: One of Action.READ / WRITE / DELETE / ADMIN.
            project_id: The project being accessed.

        Raises:
            ForbiddenError: If the user is not a member or lacks the required role.
        """
        pass  # Implementation in B2 (when auth middleware is wired)
