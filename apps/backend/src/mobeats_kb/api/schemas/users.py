"""Pydantic schemas for the three ``/users`` routes (design §7 S3/S3b).

Spec: api-endpoints
  §get-users-gestion-de-org-admin
  §get-users-directory-solo-autenticado-sin-datos-sensibles
  §post-users-crea-usuario-pending-con-rol

TWO DISTINCT SURFACES, TWO DISTINCT PAYLOADS — DO NOT MERGE THEM
------------------------------------------------------------------
``GET /users`` (management, ``require_org(Action.ADMIN)``) and ``GET
/users/directory`` (recipient picker, authenticated only) share the same
underlying table but MUST expose different shapes. The directory model
(``UserDirectoryItem``) declares ONLY ``id``/``display_name``/``email`` —
never ``role``, ``status``, or ``idp_subject`` — so that omission is
enforced BY CONSTRUCTION (same precedent as
``api/schemas/conversations.py``'s field-by-field mapping: naming the
fields makes it impossible for a future projection change to leak one of
them through this model).

``idp_subject`` is barred from EVERY projection in this module, including
the admin management one: it is the raw OIDC subject, an external identifier,
and nothing in any API response has a use for it. (This paragraph used to
justify the rule by analogy with ``owner_sub`` "barred everywhere else" —
corrected 2026-08-25, READ-010: this very change RENAMED that column to
``owner_user_id`` (migration ``b9c0d1e2f3a4``), so the analogy pointed at a
name that no longer exists. The rule never needed the analogy: the reason is
that ``idp_subject`` is an IdP-side identifier, full stop.)

WHY ``UserManagementItem`` HAS BOTH ``role`` AND ``grants``
--------------------------------------------------------------
The requirement text says the admin listing returns "sus grants" (plural);
its own scenario asserts each item includes singular ``role``. Both are
satisfied here without contradiction: ``role`` mirrors ``require_org()``'s
own semantics — the caller's ORG-scoped grant if they hold one, else
``"none"`` (never inferred from collection-scoped grants, same reasoning as
``ResolvedIdentity.org_role``) — and ``grants`` is the full raw list for
anyone who needs more than the summary.
"""

from __future__ import annotations

from pydantic import BaseModel, field_validator

from mobeats_kb.domain.value_objects.enums import Role

#: Roles a grant may be created with — every ``Role`` member except ``NONE``,
#: which is not a grantable role (design D5 — this derives from the domain
#: enum instead of hand-copying a 5th vocabulary list; see design §7 R7).
_GRANTABLE_ROLES: tuple[str, ...] = tuple(role.value for role in Role if role != Role.NONE)


class RoleGrantOut(BaseModel):
    """One row of ``role_grants``, projected — no ``org_id``, no internal ids."""

    scope_type: str
    scope_id: str | None
    role: str


class UserManagementItem(BaseModel):
    """One row of the ``GET /users`` admin listing.

    ``role`` is the caller's ORG-scoped role (``"none"`` if they hold no
    org-scoped grant at all) — see module docstring. Deliberately NO
    ``idp_subject`` field: privacy-barred on this model even though the
    caller is an org_admin.
    """

    id: str
    email: str
    display_name: str
    status: str
    role: str
    grants: list[RoleGrantOut]


class ListUsersResponse(BaseModel):
    users: list[UserManagementItem]


class CreateUserRequest(BaseModel):
    """Body for ``POST /users`` — MUST validate ``{email, role}`` only.

    ``display_name`` is NOT part of this contract (spec api-endpoints
    §post-users-crea-usuario-pending-con-rol names only ``email``/``role``)
    even though ``users.display_name`` is ``NOT NULL`` — the handler derives
    it from the email's local part, the SAME fallback
    ``scripts/bootstrap_admin.py`` already uses for the first admin
    (``display_name = args.display_name or args.email.split("@", 1)[0]``).
    """

    email: str
    role: str

    @field_validator("email")
    @classmethod
    def _email_must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("email must not be blank")
        return v

    @field_validator("role")
    @classmethod
    def _role_must_be_grantable(cls, v: str) -> str:
        if v not in _GRANTABLE_ROLES:
            raise ValueError(f"role must be one of {_GRANTABLE_ROLES}")
        return v


class CreateUserResponse(BaseModel):
    """Response for ``POST /users`` — the freshly created ``pending`` row."""

    id: str
    email: str
    display_name: str
    status: str
    role: str


class UserDirectoryItem(BaseModel):
    """One row of ``GET /users/directory`` — the recipient picker (R10).

    ONLY these three fields, by construction. NEVER ``role``, ``status``,
    or ``idp_subject`` — see module docstring.
    """

    id: str
    display_name: str
    email: str


class ListUsersDirectoryResponse(BaseModel):
    users: list[UserDirectoryItem]
