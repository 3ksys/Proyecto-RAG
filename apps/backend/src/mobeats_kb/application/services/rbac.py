"""RbacService — role-based access control for project resources.

Authorizes actions based on Claims (from AuthPort) and project membership.
This replaces the Node.js RBAC service of architecture v0.1.0 (ADR-001, design §2.5).
"""

from __future__ import annotations

from mobeats_kb.domain.exceptions import ForbiddenError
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

# Valid role values, used to map a claim string to a Role (unknown → Role.NONE).
_ROLE_VALUES: frozenset[str] = frozenset(role.value for role in Role)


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

        Note:
            The raised ``ForbiddenError`` carries a generic message on purpose — it
            MUST NOT leak the role or action name to the caller (the HTTP layer maps
            it to a bare ``403 {"detail": "Forbidden"}``). The exact reason goes to
            logs, never to the response body.
        """
        pid = str(project_id)
        # 1. MEMBERSHIP: the project must be among the user's claims.project_ids.
        if pid not in claims.project_ids:
            raise ForbiddenError("Forbidden")
        # 2. ROLE in THAT project (roles{} map); absent/unknown → Role.NONE (empty perms).
        role_str = claims.roles.get(pid)
        role = Role(role_str) if role_str in _ROLE_VALUES else Role.NONE
        # 3. the action must be granted by the role's permission set (deny-by-default).
        #    Direct lookup: every Role member is a key in _PERMISSIONS by construction
        #    (the matrix is exhaustive over the enum), and ``role`` is always a Role
        #    (L73 maps unknown strings to Role.NONE). No defensive default needed.
        if action not in _PERMISSIONS[role]:
            raise ForbiddenError("Forbidden")
        # authorized → no exception (returns None)

    def authorize_org(self, org_role: str | None, action: str) -> None:
        """Check if an ORG-scoped role may perform ``action`` — no project involved.

        Used by ``require_org()`` (design §7 S3) for endpoints scoped to the
        organization itself (e.g. ``GET /users``), where there is no
        ``project_id`` to check membership against — holding an org-scoped
        grant at all IS the membership fact.

        Args:
            org_role: the caller's org-scoped role (``ResolvedIdentity.org_role``),
                or ``None`` if they hold no org-scoped grant.
            action: One of ``Action.READ`` / ``WRITE`` / ``DELETE`` / ``ADMIN``.

        Raises:
            ForbiddenError: if ``org_role`` is ``None`` or unknown, or the role's
                permission set does not include ``action``. Same generic message
                as ``authorize`` — never leaks the role/action to the caller.
        """
        role = Role(org_role) if org_role in _ROLE_VALUES else Role.NONE
        if action not in _PERMISSIONS[role]:
            raise ForbiddenError("Forbidden")
        # authorized → no exception (returns None)
