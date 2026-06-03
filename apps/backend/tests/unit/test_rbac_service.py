"""Unit tests for RbacService.authorize — pure logic, no I/O (Fase 1, B2.5).

Strict TDD: these tests are written BEFORE the implementation. With ``authorize``
still ``pass`` they MUST fail (RED), then pass once the body is implemented (GREEN).

Coverage target: the full ``role × action × membership`` matrix
(5 roles × 4 actions = 20 combinations) + membership edge cases, 100% branch
coverage of ``authorize``.

Traces to spec ``rbac-authorization``:
- §verificacion-de-membresia-al-proyecto (3 scenarios)
- §matriz-de-permisos-rol-accion (6 scenarios)
- §cobertura-de-matriz-completa
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.rbac import Action, RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.enums import Role
from mobeats_kb.domain.value_objects.ids import ProjectId
from mobeats_kb.ports.auth_port import Claims

ALL_ACTIONS = [Action.READ, Action.WRITE, Action.DELETE, Action.ADMIN]

# Expected matrix (mirrors _PERMISSIONS / spec §matriz-de-permisos-rol-accion).
# True = allowed (no exception), False = denied (ForbiddenError).
PERMISSION_MATRIX: dict[str, dict[str, bool]] = {
    Role.ORG_ADMIN.value: {
        Action.READ: True,
        Action.WRITE: True,
        Action.DELETE: True,
        Action.ADMIN: True,
    },
    Role.PROJECT_MANAGER.value: {
        Action.READ: True,
        Action.WRITE: True,
        Action.DELETE: True,
        Action.ADMIN: False,
    },
    Role.ANALYST.value: {
        Action.READ: True,
        Action.WRITE: True,
        Action.DELETE: False,
        Action.ADMIN: False,
    },
    Role.QA.value: {
        Action.READ: True,
        Action.WRITE: True,
        Action.DELETE: False,
        Action.ADMIN: False,
    },
    Role.VIEWER.value: {
        Action.READ: True,
        Action.WRITE: False,
        Action.DELETE: False,
        Action.ADMIN: False,
    },
    Role.NONE.value: {
        Action.READ: False,
        Action.WRITE: False,
        Action.DELETE: False,
        Action.ADMIN: False,
    },
}

PROJECT = "proj-A"


def _claims(role: str | None, project_ids: tuple[str, ...] = (PROJECT,)) -> Claims:
    """Build Claims with a given role on ``proj-A`` (or no role entry if None)."""
    roles = {} if role is None else {PROJECT: role}
    return Claims(
        sub="user-1",
        org_id="org-1",
        project_ids=project_ids,
        roles=roles,
        jti="jti-1",
        exp=9999999999,
    )


@pytest.fixture
def rbac() -> RbacService:
    return RbacService()


# --------------------------------------------------------------------------- #
# §cobertura-de-matriz-completa — full matrix, 20 combinations parametrized
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("role", "action", "allowed"),
    [
        (role, action, PERMISSION_MATRIX[role][action])
        for role in PERMISSION_MATRIX
        for action in ALL_ACTIONS
    ],
)
def test_permission_matrix(
    rbac: RbacService, role: str, action: str, allowed: bool
) -> None:
    """Every (role, action) pair matches the expected matrix outcome."""
    claims = _claims(role)
    if allowed:
        assert rbac.authorize(claims, action, ProjectId(PROJECT)) is None
    else:
        with pytest.raises(ForbiddenError):
            rbac.authorize(claims, action, ProjectId(PROJECT))


# --------------------------------------------------------------------------- #
# §verificacion-de-membresia-al-proyecto
# --------------------------------------------------------------------------- #
def test_non_member_raises_forbidden(rbac: RbacService) -> None:
    """User not a member of the requested project → ForbiddenError, regardless of role."""
    claims = Claims(
        sub="user-1",
        org_id="org-1",
        project_ids=("proj-A",),
        roles={"proj-A": Role.ORG_ADMIN.value},
        jti="jti-1",
        exp=9999999999,
    )
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, Action.READ, ProjectId("proj-B"))


def test_member_with_sufficient_role_no_exception(rbac: RbacService) -> None:
    """Member with an adequate role → no exception (returns None)."""
    claims = _claims(Role.ANALYST.value)
    assert rbac.authorize(claims, Action.READ, ProjectId(PROJECT)) is None


def test_member_without_role_entry_raises_forbidden(rbac: RbacService) -> None:
    """Project in project_ids but no entry in roles → Role.NONE → 403."""
    claims = _claims(role=None)  # roles == {}
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, Action.READ, ProjectId(PROJECT))


# --------------------------------------------------------------------------- #
# §matriz-de-permisos-rol-accion — per-role scenarios
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_org_admin_all_actions_allowed(rbac: RbacService, action: str) -> None:
    """org_admin may perform every action."""
    claims = _claims(Role.ORG_ADMIN.value)
    assert rbac.authorize(claims, action, ProjectId(PROJECT)) is None


def test_viewer_read_allowed(rbac: RbacService) -> None:
    """viewer may READ."""
    claims = _claims(Role.VIEWER.value)
    assert rbac.authorize(claims, Action.READ, ProjectId(PROJECT)) is None


@pytest.mark.parametrize("action", [Action.WRITE, Action.DELETE, Action.ADMIN])
def test_viewer_write_delete_admin_forbidden(rbac: RbacService, action: str) -> None:
    """viewer may NOT WRITE/DELETE/ADMIN."""
    claims = _claims(Role.VIEWER.value)
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, action, ProjectId(PROJECT))


def test_project_manager_admin_forbidden(rbac: RbacService) -> None:
    """project_manager may NOT ADMIN."""
    claims = _claims(Role.PROJECT_MANAGER.value)
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, Action.ADMIN, ProjectId(PROJECT))


@pytest.mark.parametrize(
    ("action", "allowed"),
    [
        (Action.READ, True),
        (Action.WRITE, True),
        (Action.DELETE, False),
        (Action.ADMIN, False),
    ],
)
def test_analyst_permissions(rbac: RbacService, action: str, allowed: bool) -> None:
    """analyst may READ/WRITE but NOT DELETE/ADMIN."""
    claims = _claims(Role.ANALYST.value)
    if allowed:
        assert rbac.authorize(claims, action, ProjectId(PROJECT)) is None
    else:
        with pytest.raises(ForbiddenError):
            rbac.authorize(claims, action, ProjectId(PROJECT))


@pytest.mark.parametrize(
    ("action", "allowed"),
    [
        (Action.READ, True),
        (Action.WRITE, True),
        (Action.DELETE, False),
        (Action.ADMIN, False),
    ],
)
def test_qa_permissions(rbac: RbacService, action: str, allowed: bool) -> None:
    """qa may READ/WRITE but NOT DELETE/ADMIN."""
    claims = _claims(Role.QA.value)
    if allowed:
        assert rbac.authorize(claims, action, ProjectId(PROJECT)) is None
    else:
        with pytest.raises(ForbiddenError):
            rbac.authorize(claims, action, ProjectId(PROJECT))


@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_role_none_all_actions_forbidden(rbac: RbacService, action: str) -> None:
    """role 'none' has no access for any action."""
    claims = _claims(Role.NONE.value)
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, action, ProjectId(PROJECT))


# --------------------------------------------------------------------------- #
# Defensive: invalid/unknown role string → Role.NONE → 403 (deny-by-default)
# --------------------------------------------------------------------------- #
def test_invalid_role_string_treated_as_none(rbac: RbacService) -> None:
    """An unknown role value in claims maps to Role.NONE (deny-by-default)."""
    claims = _claims("super_admin_not_a_real_role")
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, Action.READ, ProjectId(PROJECT))


# --------------------------------------------------------------------------- #
# §forbidden-error: ForbiddenError must not leak role/action names (defense)
# --------------------------------------------------------------------------- #
def test_forbidden_error_does_not_leak_role_or_action(rbac: RbacService) -> None:
    """The raised ForbiddenError message must not expose the role or action names."""
    claims = _claims(Role.VIEWER.value)
    with pytest.raises(ForbiddenError) as exc_info:
        rbac.authorize(claims, Action.DELETE, ProjectId(PROJECT))
    message = str(exc_info.value).lower()
    assert "viewer" not in message
    assert "delete" not in message


def test_non_member_message_does_not_leak(rbac: RbacService) -> None:
    """The membership-branch ForbiddenError is generic — must not leak the project id.

    Pins the spec decision (spec §verificacion-de-membresia, corrected scenario): the
    message MUST be generic and MUST NOT reveal whether the cause is missing membership
    vs. insufficient role. Covers the membership branch's no-leak, which the role-branch
    test above does NOT exercise.
    """
    claims = Claims(
        sub="user-1",
        org_id="org-1",
        project_ids=("proj-A",),
        roles={"proj-A": Role.ORG_ADMIN.value},
        jti="jti-1",
        exp=9999999999,
    )
    with pytest.raises(ForbiddenError) as exc_info:
        rbac.authorize(claims, Action.READ, ProjectId("proj-B"))
    message = str(exc_info.value).lower()
    assert "proj-b" not in message
    assert "org_admin" not in message


# --------------------------------------------------------------------------- #
# Cross-project isolation — the most critical security axis of a project-scoped
# RBAC. A role granted in one project MUST NOT apply to another. These guard
# against a refactor that decouples the role lookup from the requested project
# (e.g. first(roles.values())), which would silently escalate privileges.
# --------------------------------------------------------------------------- #
def test_role_scoped_to_requested_project(rbac: RbacService) -> None:
    """A role entry for proj-B must NOT grant access to proj-A.

    The user is a member of proj-A but the roles map only carries an entry for
    proj-B (org_admin). authorize on proj-A must resolve Role.NONE → 403; the
    proj-B role MUST NOT bleed into proj-A.
    """
    claims = Claims(
        sub="user-1",
        org_id="org-1",
        project_ids=("proj-A",),
        roles={"proj-B": Role.ORG_ADMIN.value},
        jti="jti-1",
        exp=9999999999,
    )
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, Action.READ, ProjectId("proj-A"))


def test_role_isolation_multi_project(rbac: RbacService) -> None:
    """Distinct roles per project are evaluated against the REQUESTED project only.

    Member of proj-A (viewer) and proj-B (org_admin):
    - DELETE on proj-A → 403 (viewer cannot DELETE — uses A's role, NOT B's).
    - DELETE on proj-B → allowed (org_admin can DELETE).
    """
    claims = Claims(
        sub="user-1",
        org_id="org-1",
        project_ids=("proj-A", "proj-B"),
        roles={"proj-A": Role.VIEWER.value, "proj-B": Role.ORG_ADMIN.value},
        jti="jti-1",
        exp=9999999999,
    )
    # proj-A: viewer → DELETE denied (must NOT pick up org_admin from proj-B).
    with pytest.raises(ForbiddenError):
        rbac.authorize(claims, Action.DELETE, ProjectId("proj-A"))
    # proj-B: org_admin → DELETE allowed.
    assert rbac.authorize(claims, Action.DELETE, ProjectId("proj-B")) is None
