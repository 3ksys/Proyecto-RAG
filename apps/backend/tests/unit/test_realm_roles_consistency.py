"""Consistency test: Keycloak realm roles ↔ domain ``Role`` enum (Fase 8, B2.1).

This is the ONE pytest of the otherwise-declarative Keycloak phase. It loads the
versioned realm JSON (``charts/mobeats-kb/realm/mobeats-realm.json``) and asserts
that the realm-level roles match EXACTLY the values of the domain ``Role`` enum
(excluding ``Role.NONE``, which is an application-level sentinel, not a Keycloak
realm role) — no extras, no missing.

Why this matters: if the realm declared a role that does not exist in ``Role`` (or
vice versa), the RBAC permission matrix (``application/services/rbac.py``) would
either ignore real roles or crash mapping an unknown one. Keeping the two in lockstep
is a hard contract (spec ``keycloak-realm`` §cinco-roles-presentes
§Scenario los nombres de rol coinciden con enums.py).

Traces to: spec ``keycloak-realm`` §cinco-roles-presentes; design §1.3.
"""

from __future__ import annotations

import json
from pathlib import Path

from mobeats_kb.domain.value_objects.enums import Role

# Test file lives at apps/backend/tests/unit/test_realm_roles_consistency.py.
# Repo root is 4 parents up: unit → tests → backend → apps → <repo-root>.
_REPO_ROOT = Path(__file__).resolve().parents[4]
_REALM_JSON = _REPO_ROOT / "charts" / "mobeats-kb" / "realm" / "mobeats-realm.json"


def _load_realm_realm_roles() -> set[str]:
    """Return the set of realm-level role names from the realm JSON."""
    data = json.loads(_REALM_JSON.read_text(encoding="utf-8"))
    return {role["name"] for role in data["roles"]["realm"]}


def test_realm_json_exists() -> None:
    """The versioned realm JSON must be present in the chart."""
    assert _REALM_JSON.is_file(), f"realm JSON not found at {_REALM_JSON}"


def test_realm_roles_match_domain_role_enum_exactly() -> None:
    """Realm roles (lowercase) == [r.value for r in Role if r != Role.NONE], no drift."""
    realm_roles = _load_realm_realm_roles()
    expected = {r.value for r in Role if r is not Role.NONE}

    assert realm_roles == expected, (
        f"Realm roles drift from domain Role enum.\n"
        f"  Missing in realm: {expected - realm_roles}\n"
        f"  Extra in realm:   {realm_roles - expected}"
    )


def test_realm_does_not_declare_none_as_realm_role() -> None:
    """``none`` is an app-level sentinel and MUST NOT be a Keycloak realm role."""
    realm_roles = _load_realm_realm_roles()
    assert Role.NONE.value not in realm_roles
