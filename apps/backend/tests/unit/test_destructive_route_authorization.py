"""Unit guard: every DELETE route bounds its destruction radius, and DECLARES how.

Spec: conversation-endpoints
§radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva

WHAT THIS FILE GUARDS, AND WHY THE PROPERTY WAS REFRAMED
---------------------------------------------------------
This guard used to assert *which authorization enum each destructive route
used*: "exactly one MUST authorize with ``Action.READ``, every other one with
``Action.DELETE``". ``Action`` was retired by PR2b (``grep "class Action"``
over ``src/`` returns zero), so that sentence had no literal translation left,
and the count "exactly one" stopped being true the moment ``personal-projects``
registered two more DELETE routes.

The property that survives is not the mechanism but the RADIUS. Every route
whose HTTP method set includes ``DELETE`` MUST bound the set of rows it can
reach by at least one of three mechanisms, and MUST declare which one:

* **Capability** -- the authorization dependency demands a named
  ``permission_key`` or the Admin subject;
* **Ownership under RLS** -- a ``FORCE ROW LEVEL SECURITY`` policy bounds every
  row the route can reach to the caller's ``owner_user_id``, so the maximum
  radius is *what is already yours*; or
* **Self-row** -- a CLOSED exception, not a general third way: the route
  mutates ONLY the caller's own row, selected by the authenticated
  ``claims.sub`` and never by an identifier from the path, query or body. It
  carries no authorization factory, so it is admitted only for the routes of
  ``SELF_ROW_ALLOWLIST`` (today exactly ``DELETE /auth/session``), only without
  path parameters, only depending on ``get_current_claims``, and only naming
  the integration test that proves other users' rows stay untouched. It exists
  because ``rls-ownership`` would be a FALSE declaration for the logout: the
  ``users`` policy isolates by ``org_id`` only, so RLS does not separate the
  caller from a colleague of the same organization -- the ``WHERE`` does.

A destructive route with NONE of the three is the offender this guard exists to
stop: whoever reaches the route could destroy ANY row, not only their own.

DESTROYING IS NOT UN-GROUPING
------------------------------
``DELETE`` describes the HTTP semantics of the resource, not of the data. A
route that only removes a MEMBERSHIP -- leaving the row intact and reachable by
its owner -- is declared non-destructive here and MUST NOT be made to demand a
deletion capability just because it answers ``DELETE``. Concretely,
``DELETE /personal-projects/{id}/conversations/{id}`` runs
``UPDATE conversations SET project_id = NULL`` and destroys nothing.

WHY IT IS A UNIT TEST AND NOT AN INTEGRATION TEST
--------------------------------------------------
Same reasoning as ``test_alembic_has_exactly_one_head``
(``tests/unit/test_alembic_single_head.py``): it needs no database and no
container, so it runs on every commit -- which is the only moment it can stop
an offending route from ever merging. A guard that self-skips locally (as every
``tests/integration/**`` file does without Docker) protects nobody.

WHAT THIS GUARD CAN AND CANNOT SEE
-----------------------------------
It reads the ROUTE side: which factory protects each DELETE route and what that
factory demands, read out of the closure. It cannot see an RLS policy, which
lives in a migration. The ownership half of the ``rls-ownership`` declaration is
proven elsewhere and on purpose:
``tests/integration/test_conversation_persistence_rls.py`` for conversations and
``tests/integration/test_personal_projects_migration.py`` for personal projects,
plus ``test_detaching_a_conversation_from_a_project_destroys_nothing`` and
``test_deleting_a_personal_project_leaves_its_conversations_intact``
(``tests/integration/test_personal_projects_endpoints.py``) for the
"destroys nothing" column of the inventory below.

NON-VACUITY
------------
The guard passes against the real app BY CONSTRUCTION, so a green run against it
alone is not evidence the guard would catch anything. Every branch of it is
therefore pinned by a FIXTURE app carrying a deliberately wrong route:
``test_a_destructive_route_with_no_authorization_decision_is_an_offender``
(no decision at all), ``test_an_undeclared_destructive_route_fails_the_guard``
(correct authorization, missing from the inventory) and
``test_a_destructive_route_demanding_a_capability_is_not_an_offender`` (the
positive control that keeps the offender function from simply flagging
everyone). Same shape as ``test_alembic_single_head.py``'s
``resolve_alembic_heads`` / ``_TWO_HEADS_FIXTURE`` pair.

The self-row exception is pinned the same way, one self-test per rule, each
breaking exactly ONE of them (allowlist, path parameter, claims dependency,
verifying test) plus the positive control
``test_a_declared_self_row_route_is_not_an_offender`` and
``test_no_authorization_decision_stays_an_offense_for_every_non_self_row_route``,
which keeps the exemption for ``None`` from leaking to other mechanisms. The
self-row cross-user property itself is proven by the integration test the
inventory row names; this guard checks only, and TEXTUALLY, that it exists.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, NamedTuple

from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute

#: What ``_authorization_demand`` returns for a route authorized WITHOUT
#: demanding any capability: a factory called with no ``permission``. It is a
#: sentinel and deliberately NOT ``None``: ``None`` means "this route carries NO
#: authorization decision at all", which is a different and worse offender, and
#: collapsing the two would make an unguarded destructive route read as the
#: legitimate exception.
NO_CAPABILITY = "<none>"

#: What it returns for ``require_admin_subject()``: the Admin subject and no
#: ``permission_key``, because none of the 11 keys of the requirement covers
#: deleting somebody else's source (declared hole -- see
#: ``RbacService.authorize_admin_subject``).
ADMIN_SUBJECT = "<admin-subject>"

#: The three containment mechanisms the requirement admits. The third one is a
#: CLOSED exception, admitted only for the routes of ``SELF_ROW_ALLOWLIST``.
CAPABILITY = "capability"
RLS_OWNERSHIP = "rls-ownership"
SELF_ROW = "self-row"


class Containment(NamedTuple):
    """One row of the normative inventory of DELETE routes."""

    mechanism: str
    destroys_rows: bool
    why: str
    #: ``(file relative to apps/backend, test function name)`` of the
    #: integration test proving that rows of OTHER users stay untouched.
    #: MANDATORY for ``SELF_ROW``: it is the only proof of the radius that the
    #: route side cannot show. Unused by the other two mechanisms.
    verified_by: tuple[str, str] | None = None


#: NORMATIVE INVENTORY. It is CLOSED: a registered DELETE route missing from
#: here fails the guard even when its authorization is impeccable. That is the
#: failure mode the reframing would otherwise have lost when the old "exactly
#: one" count went away -- somebody adds the fifth route, happens to pick right,
#: and nobody decided anything. A new route MUST be added here in the same
#: change that creates it.
DESTRUCTIVE_ROUTE_INVENTORY: dict[tuple[str, str], Containment] = {
    ("DELETE", "/collections/{collection_id}/sources/{source_id}"): Containment(
        mechanism=CAPABILITY,
        destroys_rows=True,
        why=(
            "soft-deletes the source and its chunks, purges OpenSearch and the raw object. "
            "Demands the Admin subject -- the declared hole of "
            "api-endpoints/delete-source-action-delete-tier"
        ),
    ),
    ("DELETE", "/conversations/{conversation_id}"): Containment(
        mechanism=RLS_OWNERSHIP,
        destroys_rows=True,
        why=(
            "hard, irreversible delete of the row and all its turns. No capability BY DESIGN: "
            "demanding one would leave the owner with a permanently undeletable conversation "
            "(design D4). No collection in the path BY DESIGN (A3): demanding one left the "
            "owner whose authorized set is empty with a permanently undeletable conversation "
            "through the OTHER axis. Bounded by tenant_owner_isolation_conversations "
            "(org_id + owner_user_id)"
        ),
    ),
    ("DELETE", "/personal-projects/{project_id}"): Containment(
        mechanism=RLS_OWNERSHIP,
        destroys_rows=True,
        why=(
            "destroys the GROUPING only, never content: conversations return to the general "
            "history through ON DELETE SET NULL (project_id), a database guarantee and not a "
            "handler one. Bounded by the personal_projects policy (org_id + owner_user_id, FORCE)"
        ),
    ),
    ("DELETE", "/personal-projects/{project_id}/conversations/{conversation_id}"): Containment(
        mechanism=RLS_OWNERSHIP,
        destroys_rows=False,
        why=(
            "un-groups: UPDATE conversations SET project_id = NULL. Destroys nothing, so it MUST "
            "NOT demand a deletion capability. Bounded by RLS over both tables"
        ),
    ),
    ("DELETE", "/areas/{area_id}"): Containment(
        mechanism=CAPABILITY,
        destroys_rows=True,
        why=(
            "destroys one Area with its 3 fixed folders, its 3 Levels and its subareas WITHOUT "
            "users, but ONLY when nothing uses it: the handler is fail-closed and answers 409 "
            "with a closed code if a user is assigned to a Level of the Area, if a subarea of "
            "the Area has users, if a folder has a Drive link, if its folders hold documents "
            "(active or soft-deleted), if they have sync state or history, or if a conversation "
            "of ANY owner names it -- and any foreign key it did not foresee reads as en_uso, "
            "never a 500. It NEVER cascades into content or into users. It DOES drag along "
            "access configuration: every level_area_access row whose subject is one of its "
            "Levels or whose target is the Area -- including the grants that Levels of OTHER "
            "Areas held over it -- and the platform grants of its Levels. Nobody holds those "
            "Levels at that point, so no user loses resolved access to another Area; what "
            "another Area loses is its configured access to the deleted one. The radius is one "
            "unused Area plus the access configuration that names it. "
            "Demands the named permission crear_editar_eliminar_areas"
        ),
    ),
    ("DELETE", "/subareas/{subarea_id}"): Containment(
        mechanism=CAPABILITY,
        destroys_rows=True,
        why=(
            "destroys one subarea row and nothing else. The handler sets users.subarea_id to NULL "
            "with an explicit UPDATE before the DELETE, in the same transaction (the foreign key "
            "declares no ON DELETE), and access is NOT indexed by subarea, so no subject's resolved "
            "access changes -- verified by the R1 risk lens over this diff, which read the SQL "
            "set and confirmed the handler touches neither level_area_access nor users.level_id. "
            "Demands the named permission crear_editar_subareas"
        ),
    ),
    ("DELETE", "/users/{user_id}"): Containment(
        mechanism=CAPABILITY,
        destroys_rows=True,
        why=(
            "hard delete of ONE users row, and ONLY while it is pending (it never logged in, so "
            "it owns no content): the handler locks the row (SELECT ... FOR UPDATE) and deletes "
            "WHERE status = 'pending', so an active or inactive user answers 409 and is never "
            "deleted (they are deactivated through PUT /users/{user_id}/deactivation, which is "
            "not a DELETE). A foreign key that references the row answers 409 user_referenced and "
            "NEVER cascades. The caller cannot delete themselves (422). The radius is one pending "
            "invitation. Demands the named permission crear_editar_desactivar_usuarios"
        ),
    ),
    ("DELETE", "/auth/session"): Containment(
        mechanism=SELF_ROW,
        destroys_rows=False,
        why=(
            "the logout: raises tokens_valid_from of ONE row, the caller's, selected by "
            "WHERE id = claims.sub -- never by an identifier from the path, query or body (the "
            "route has none). Deletes no row; the radius is the caller's own sessions. NOT "
            "rls-ownership: the users policy isolates by org_id only, so RLS does NOT separate "
            "the caller from a colleague of the same organization -- the WHERE does, and the "
            "integration test named here pins it"
        ),
        verified_by=(
            "tests/integration/test_auth_session_revocation.py",
            "test_delete_auth_session_touches_only_the_callers_row",
        ),
    ),
}

#: The CLOSED list of routes allowed to declare ``SELF_ROW``. It is a second
#: lock on purpose: declaring ``SELF_ROW`` in the inventory is not enough, the
#: route must ALSO be named here -- so widening the exception is a visible,
#: reviewable decision in this list and never a side effect of one inventory
#: row. ``SELF_ROW`` admits a route with NO authorization decision, which is
#: exactly the offender every other route is held to; the list keeps that
#: admission from spreading.
SELF_ROW_ALLOWLIST: frozenset[tuple[str, str]] = frozenset({("DELETE", "/auth/session")})

#: ``apps/backend``, the root ``Containment.verified_by`` paths are relative to.
_BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _walk(dependant: Any) -> Any:
    """Yield every (sub-)dependency in a route's dependency tree.

    Same technique ``test_no_protected_endpoint_allows_optional_project_id``
    (``tests/unit/test_require_dependency.py``) already uses -- not reinvented
    here.
    """
    stack = list(dependant.dependencies)
    while stack:
        dep = stack.pop()
        yield dep
        stack.extend(dep.dependencies)


def _authorization_demand(route: APIRoute) -> str | None:
    """What a route DEMANDS, read from the closure of the factory protecting it.

    Returns:

    - the ``permission_key`` when ``require("X")``, ``require_org("X")`` or
      ``require_scope("X")`` protects it;
    - ``NO_CAPABILITY`` when one of those factories protects it with no
      permission;
    - ``ADMIN_SUBJECT`` when ``require_admin_subject()`` or
      ``require_admin_subject_many()`` protects it -- both demand the Admin
      subject; the second over every id of a list;
    - ``None`` when NONE of the five authorization factories protects it.

    The value is read out of the closure CELL (``permission`` is a free variable
    of ``_dep``) instead of re-invoking the factory and hoping two calls compare
    equal. PR2b: the free variable is called ``permission``, not ``action``;
    reading the old one returned ``None`` for EVERY route, and ``None`` already
    means something else -- the guard would have stayed green while flagging
    everybody as unguarded. That is why the "no capability" sentinel is explicit
    and not ``None``.
    """
    for dep in _walk(route.dependant):
        call = getattr(dep, "call", None)
        qn = getattr(call, "__qualname__", "")
        if not (isinstance(qn, str) and "_dep" in qn):
            continue
        # Two prefixes, never a substring: "require_admin_subject_many." does
        # not start with "require_admin_subject.", so each needs its own.
        if qn.startswith(("require_admin_subject.", "require_admin_subject_many.")):
            return ADMIN_SUBJECT
        if qn.startswith(("require.", "require_org.", "require_scope.")):
            freevars = call.__code__.co_freevars
            closure = call.__closure__
            if closure is not None and "permission" in freevars:
                value = closure[freevars.index("permission")].cell_contents
                return NO_CAPABILITY if value is None else str(value)
    return None


def destructive_routes_with_demand(app: FastAPI) -> list[tuple[str, str, str | None]]:
    """``(method, path, demand)`` for every registered route whose HTTP method
    set includes ``DELETE`` -- walking ``app.routes`` directly rather than a
    fixed list, because a fixed list of "the routes I already know about"
    cannot see a NEW route somebody adds on their own branch.
    """
    return [
        ("DELETE", route.path, _authorization_demand(route))
        for route in app.routes
        if isinstance(route, APIRoute) and "DELETE" in route.methods
    ]


def _depends_on_current_claims(route: APIRoute) -> bool:
    """Does ``get_current_claims`` appear anywhere in the route's dependency tree?

    Walked with ``_walk``, the same way the demand is read, and compared by
    IDENTITY with the real dependency: a lookalike name is not the
    authenticated claims.
    """
    from mobeats_kb.api.middleware.auth import get_current_claims

    return any(getattr(dep, "call", None) is get_current_claims for dep in _walk(route.dependant))


def _verifying_test_problems(verified_by: tuple[str, str] | None, backend_root: Path) -> list[str]:
    """Rule 4 of ``SELF_ROW``. TEXTUAL on purpose: it checks that the file
    exists under ``tests/integration/`` and contains ``def <name>(`` (or
    ``async def``). It neither imports nor runs the test -- whether that test is
    green is the integration suite's job.
    """
    if verified_by is None:
        return [
            "names no integration test proving that rows of other users stay untouched "
            "(Containment.verified_by is None)"
        ]
    relative, name = verified_by
    if not relative.startswith("tests/integration/"):
        return [
            f"names {relative}::{name}, which is not an integration test: only a test against "
            f"a real database can prove that rows of other users stay untouched"
        ]
    file = backend_root / relative
    if not file.is_file():
        return [f"names the integration test file {relative}, which does not exist"]
    pattern = rf"^\s*(?:async\s+)?def\s+{re.escape(name)}\("
    if re.search(pattern, file.read_text(encoding="utf-8"), re.MULTILINE) is None:
        return [f"names the integration test {name}, which is not defined in {relative}"]
    return []


def self_row_violations(
    method: str,
    path: str,
    *,
    declared: Containment,
    depends_on_current_claims: bool,
    allowlist: frozenset[tuple[str, str]] = SELF_ROW_ALLOWLIST,
    backend_root: Path = _BACKEND_ROOT,
) -> list[str]:
    """Every reason a route declaring ``SELF_ROW`` does not deserve it.

    PURE in the inputs that matter -- the route side arrives already read as
    ``path`` and ``depends_on_current_claims`` -- so the self-tests can feed it
    one broken rule at a time. The only I/O is rule 4's text read. Returns
    ``[]`` for a row that declares any other mechanism.
    """
    if declared.mechanism != SELF_ROW:
        return []
    problems: list[str] = []
    if (method, path) not in allowlist:
        problems.append(
            "declares self-row but is not in the closed SELF_ROW_ALLOWLIST: the exception is "
            "admitted only for the routes named there"
        )
    if "{" in path:
        problems.append(
            "declares self-row but has a path parameter: a self-row route selects the row by "
            "claims.sub, never by an identifier the caller sends"
        )
    if not depends_on_current_claims:
        problems.append(
            "declares self-row but does not depend on get_current_claims: without the "
            "authenticated claims there is no claims.sub to select the caller's row by"
        )
    problems.extend(_verifying_test_problems(declared.verified_by, backend_root))
    return problems


def find_self_row_violations(
    app: FastAPI,
    inventory: dict[tuple[str, str], Containment] = DESTRUCTIVE_ROUTE_INVENTORY,
) -> list[tuple[str, str, str]]:
    """``(method, path, problem)`` for every registered DELETE route whose
    inventory row declares ``SELF_ROW`` without meeting all four rules."""
    violations: list[tuple[str, str, str]] = []
    for route in app.routes:
        if not (isinstance(route, APIRoute) and "DELETE" in route.methods):
            continue
        declared = inventory.get(("DELETE", route.path))
        if declared is None:
            continue
        for problem in self_row_violations(
            "DELETE",
            route.path,
            declared=declared,
            depends_on_current_claims=_depends_on_current_claims(route),
        ):
            violations.append(("DELETE", route.path, problem))
    return violations


def _demand_matches(mechanism: str, demand: str | None) -> bool:
    """Does the demand actually read off the route match the DECLARED mechanism?

    ``capability`` means a named ``permission_key`` or the Admin subject.
    ``rls-ownership`` means the route authorizes but demands NO capability --
    which is also how the D4 regression stays guarded: the day the conversation
    delete starts demanding one, this returns ``False``.
    ``self-row`` means the route carries NO authorization factory at all
    (``None``): the day it gains one, it is no longer the exception and MUST be
    re-declared. Any other string is not a mechanism of the requirement and
    never matches -- the vocabulary is closed too.
    """
    if mechanism == CAPABILITY:
        return demand not in (None, NO_CAPABILITY)
    if mechanism == RLS_OWNERSHIP:
        return demand == NO_CAPABILITY
    if mechanism == SELF_ROW:
        return demand is None
    return False


def find_destructive_route_offenders(
    app: FastAPI,
    inventory: dict[tuple[str, str], Containment] = DESTRUCTIVE_ROUTE_INVENTORY,
) -> list[tuple[str, str, str | None]]:
    """Every destructive route whose AUTHORIZATION is an offense: it carries no
    authorization decision at all (``None``) without declaring ``SELF_ROW``, or
    it contradicts the containment mechanism its inventory row declares.

    ``SELF_ROW`` lifts the ``None`` offense and NOTHING else: whether the route
    deserves the mechanism is ``find_self_row_violations``' job, so a route that
    merely declares it is still red there.

    A route absent from the inventory is NOT reported here -- that is a separate
    offense with its own function, so that "nobody declared this route" and
    "this route is unguarded" can never be confused for one another.
    """
    offenders: list[tuple[str, str, str | None]] = []
    for method, path, demand in destructive_routes_with_demand(app):
        declared = inventory.get((method, path))
        is_self_row = declared is not None and declared.mechanism == SELF_ROW
        if demand is None and not is_self_row:
            offenders.append((method, path, demand))
            continue
        if declared is not None and not _demand_matches(declared.mechanism, demand):
            offenders.append((method, path, demand))
    return offenders


def find_undeclared_destructive_routes(
    app: FastAPI,
) -> list[tuple[str, str, str | None]]:
    """Every registered DELETE route missing from the normative inventory."""
    return [
        (method, path, demand)
        for method, path, demand in destructive_routes_with_demand(app)
        if (method, path) not in DESTRUCTIVE_ROUTE_INVENTORY
    ]


def _listed(routes: list[tuple[str, str, str | None]]) -> str:
    return ", ".join(f"{method} {path} (demand={demand!r})" for method, path, demand in routes)


def assert_every_destructive_route_declares_its_containment(app: FastAPI) -> None:
    """Raise ``AssertionError`` -- ENUMERATING method, path and the demand read
    for every offending route, never a bare count -- unless every DELETE route
    registered on ``app`` bounds its destruction radius and declares how.
    """
    offenders = find_destructive_route_offenders(app)
    undeclared = find_undeclared_destructive_routes(app)
    self_row = find_self_row_violations(app)
    if not offenders and not undeclared and not self_row:
        return
    problems: list[str] = []
    if self_row:
        problems.append(
            "routes declaring self-row -- the CLOSED exception for a route that touches only "
            "the caller's own row -- without meeting its rules: "
            + ", ".join(f"{method} {path} ({problem})" for method, path, problem in self_row)
        )
    if offenders:
        problems.append(
            "routes whose authorization does not bound their destruction radius as declared "
            "(a route with demand=None carries NO authorization decision at all, so whoever "
            "reaches it could destroy ANY row, not only their own): " + _listed(offenders)
        )
    if undeclared:
        problems.append(
            "routes MISSING from the normative inventory of conversation-endpoints "
            "§radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva. A DELETE route "
            "must be added to DESTRUCTIVE_ROUTE_INVENTORY in the same change that creates it, "
            "even when its authorization is correct -- otherwise nobody ever decided what bounds "
            "its radius: " + _listed(undeclared)
        )
    raise AssertionError(
        "every route whose HTTP method includes DELETE MUST bound its destruction radius by a "
        "capability (a named permission_key or the Admin subject), by ownership under FORCE "
        "RLS, or -- only for the routes of SELF_ROW_ALLOWLIST -- by touching nothing but the "
        "caller's own row, and MUST declare which. Violations found -- " + "; ".join(problems)
    )


# ---------------------------------------------------------------------------
# Requirement: radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva
# ---------------------------------------------------------------------------


def test_every_destructive_route_declares_its_containment() -> None:
    """spec Scenario: toda ruta destructiva de la app declara que acota su radio.

    Re-pointed from
    ``test_conversation_delete_is_the_only_destructive_route_without_a_capability``:
    same guard, reframed property.
    """
    from mobeats_kb.api.main import app

    routes = destructive_routes_with_demand(app)
    assert len(routes) >= 4, (
        f"setup: expected at least four destructive routes, so this guard cannot be trivially "
        f"true over an app with a single DELETE route; found {routes!r}"
    )

    assert_every_destructive_route_declares_its_containment(app)

    # The inventory is closed in BOTH directions: no undeclared route (asserted
    # above) and no stale row for a route that no longer exists, which would
    # quietly stop guarding anything while still looking like a decision.
    assert {(method, path) for method, path, _d in routes} == set(DESTRUCTIVE_ROUTE_INVENTORY), (
        f"the normative inventory and the app's registered DELETE routes MUST be the same set; "
        f"registered={sorted((m, p) for m, p, _ in routes)!r} "
        f"declared={sorted(DESTRUCTIVE_ROUTE_INVENTORY)!r}"
    )

    # Same closure for the exception: every allowlisted route is declared
    # self-row in the inventory, so the allowlist cannot keep a stale entry
    # that would silently pre-approve a future route with that path.
    declared_self_row = {
        key for key, row in DESTRUCTIVE_ROUTE_INVENTORY.items() if row.mechanism == SELF_ROW
    }
    assert declared_self_row == set(SELF_ROW_ALLOWLIST), (
        f"SELF_ROW_ALLOWLIST and the inventory rows declaring self-row MUST be the same set; "
        f"allowlist={sorted(SELF_ROW_ALLOWLIST)!r} declared={sorted(declared_self_row)!r}"
    )

    unguarded = {(m, p) for m, p, demand in routes if demand is None}
    assert unguarded <= declared_self_row, (
        f"no destructive route may report 'no authorization decision' unless it is the closed "
        f"self-row exception; found {sorted(unguarded - declared_self_row)!r}"
    )


def test_the_guard_recognizes_all_five_authorization_factories() -> None:
    """spec Scenario: el clasificador reconoce las cinco factories, incluidas require_scope y require_admin_subject_many.

    This scenario exists because the defect it pins was live and silent in the
    WORSE direction: the stale classifier reported the ``require_scope`` routes
    as carrying "no authorization decision at all", which is what the guard
    treats as the gravest offense.

    bitacora-seleccion-multiple added the FIFTH factory,
    ``require_admin_subject_many()``. Its only route today is a ``GET``, so no
    registered ``DELETE`` needs it; the fixture pins it anyway, because the
    same stale-classifier defect would otherwise come back the day somebody
    protects a ``DELETE`` with it. Its qualname does NOT start with
    ``"require_admin_subject."`` -- it needs its own prefix, the same one
    ``_is_protected`` uses in ``tests/unit/test_require_dependency.py``.
    """
    from mobeats_kb.api.dependencies.rbac import (
        require,
        require_admin_subject,
        require_admin_subject_many,
        require_org,
        require_scope,
    )

    fixture_app = FastAPI()

    @fixture_app.delete("/fixture/require/{thing_id}")
    async def _by_require(
        thing_id: str,
        claims: Any = Depends(require("gestionar_fuentes_propias")),
    ) -> dict[str, str]:
        return {"ok": "true"}  # never invoked -- only the route is inspected

    @fixture_app.delete("/fixture/require-org/{thing_id}")
    async def _by_require_org(
        thing_id: str,
        claims: Any = Depends(require_org("crear_editar_desactivar_usuarios")),
    ) -> dict[str, str]:
        return {"ok": "true"}

    @fixture_app.delete("/fixture/require-admin-subject/{thing_id}")
    async def _by_require_admin_subject(
        thing_id: str,
        claims: Any = Depends(require_admin_subject()),
    ) -> dict[str, str]:
        return {"ok": "true"}

    @fixture_app.delete("/fixture/require-scope/{thing_id}")
    async def _by_require_scope(
        thing_id: str,
        authorized: Any = Depends(require_scope("crear_proyectos")),
    ) -> dict[str, str]:
        return {"ok": "true"}

    @fixture_app.delete("/fixture/require-admin-subject-many")
    async def _by_require_admin_subject_many(
        authorized: Any = Depends(require_admin_subject_many()),
    ) -> dict[str, str]:
        return {"ok": "true"}

    demands = {path: demand for _m, path, demand in destructive_routes_with_demand(fixture_app)}
    assert demands == {
        "/fixture/require/{thing_id}": "gestionar_fuentes_propias",
        "/fixture/require-org/{thing_id}": "crear_editar_desactivar_usuarios",
        "/fixture/require-admin-subject/{thing_id}": ADMIN_SUBJECT,
        "/fixture/require-scope/{thing_id}": "crear_proyectos",
        "/fixture/require-admin-subject-many": ADMIN_SUBJECT,
    }, (
        f"the classifier must name the demand of all FIVE authorization factories exactly -- "
        f"require_scope() authorizes too, and resolves the AccessProfile against the database "
        f"before doing so; got {demands!r}"
    )
    assert None not in set(demands.values()), (
        f"none of the five factories may read as 'no authorization decision'; got {demands!r}"
    )


def test_a_destructive_route_with_no_authorization_decision_is_an_offender() -> None:
    """spec Scenario: control positivo -- una ruta destructiva sin ninguna decision.

    Without this, fixing the classifier WRONG -- so that nothing ever returns
    ``None`` -- would leave the guard green by ceasing to detect EVERYBODY. That
    is exactly the failure mode PR2b already documented when it read the wrong
    free variable.
    """
    fixture_app = FastAPI()

    @fixture_app.delete("/fixture/unguarded/{thing_id}")
    async def _unguarded(thing_id: str) -> dict[str, str]:
        return {"ok": "true"}

    assert find_destructive_route_offenders(fixture_app) == [
        ("DELETE", "/fixture/unguarded/{thing_id}", None)
    ], (
        "a destructive route with NO authorization dependency MUST read as None -- 'no "
        "authorization decision at all' -- and be reported as an offender; if it reads as "
        "anything else, the classifier stopped detecting unguarded routes"
    )

    try:
        assert_every_destructive_route_declares_its_containment(fixture_app)
    except AssertionError as exc:
        message = str(exc)
    else:
        raise AssertionError(
            "the guard MUST fail against a fixture app carrying a destructive route with no "
            "authorization decision -- it passed instead, which means the guard is vacuous"
        )

    assert "DELETE /fixture/unguarded/{thing_id} (demand=None)" in message, (
        f"the failure message MUST enumerate the offending method, path and the demand read, "
        f"not just their count: {message!r}"
    )


def test_an_undeclared_destructive_route_fails_the_guard() -> None:
    """spec Scenario: una ruta destructiva no declarada hace fallar el guard.

    The route below is authorized CORRECTLY. It still fails, because the
    inventory is closed: the failure mode this closes is somebody adding the
    fifth DELETE route, choosing right by accident, and nobody deciding
    anything.
    """
    from mobeats_kb.api.dependencies.rbac import require_scope

    fixture_app = FastAPI()

    @fixture_app.delete("/fixture/undeclared/{thing_id}")
    async def _undeclared(
        thing_id: str,
        authorized: Any = Depends(require_scope()),
    ) -> dict[str, str]:
        return {"ok": "true"}

    assert find_destructive_route_offenders(fixture_app) == [], (
        "the route is authorized correctly -- it must NOT be reported as an authorization "
        "offender, or this test would pass for the wrong reason"
    )
    assert find_undeclared_destructive_routes(fixture_app) == [
        ("DELETE", "/fixture/undeclared/{thing_id}", NO_CAPABILITY)
    ]

    try:
        assert_every_destructive_route_declares_its_containment(fixture_app)
    except AssertionError as exc:
        message = str(exc)
    else:
        raise AssertionError(
            "a registered DELETE route absent from the normative inventory MUST fail the guard "
            "even when its authorization is correct -- it passed instead"
        )

    assert "DELETE /fixture/undeclared/{thing_id}" in message, (
        f"the failure message MUST name the undeclared route: {message!r}"
    )
    assert "inventory" in message.lower(), (
        f"the message MUST say the route is missing from the inventory, so the reader does not "
        f"go looking for an authorization bug that is not there: {message!r}"
    )


def test_a_destructive_route_demanding_a_capability_is_not_an_offender() -> None:
    """spec Scenario: exigir una capacidad no es ofensa.

    Positive control that is KEPT: without it the offender function could be
    flagging EVERY destructive route and the test against the real app would
    still pass by coincidence of ordering.
    """
    from mobeats_kb.api.dependencies.rbac import require, require_admin_subject

    fixture_app = FastAPI()

    @fixture_app.delete("/fixture/{project_id}/admin-guarded/{thing_id}")
    async def _admin_guarded(
        project_id: str,
        thing_id: str,
        claims: Any = Depends(require_admin_subject()),
    ) -> dict[str, str]:
        return {"ok": "true"}

    @fixture_app.delete("/fixture/{project_id}/permission-guarded/{thing_id}")
    async def _permission_guarded(
        project_id: str,
        thing_id: str,
        claims: Any = Depends(require("gestionar_fuentes_propias")),
    ) -> dict[str, str]:
        return {"ok": "true"}

    demands = {(p, d) for _m, p, d in destructive_routes_with_demand(fixture_app)}
    assert demands == {
        ("/fixture/{project_id}/admin-guarded/{thing_id}", ADMIN_SUBJECT),
        ("/fixture/{project_id}/permission-guarded/{thing_id}", "gestionar_fuentes_propias"),
    }, f"the closure reader must name each demand exactly; got {demands!r}"

    assert find_destructive_route_offenders(fixture_app) == [], (
        "a destructive route that demands a capability MUST NOT be reported as an "
        "offender -- otherwise the guard cries wolf and gets disabled"
    )


# ---------------------------------------------------------------------------
# SELF_ROW: the closed third mechanism. One self-test per rule, plus the
# positive control, each feeding the pure helper (or a fixture app) a
# deliberately wrong case and asserting it is red for THAT reason alone.
# ---------------------------------------------------------------------------

#: The verifying test of the real ``/auth/session`` row, reused by the
#: synthetic cases so that each of them breaks exactly ONE rule.
_REAL_CROSS_USER_TEST = (
    "tests/integration/test_auth_session_revocation.py",
    "test_delete_auth_session_touches_only_the_callers_row",
)


def _self_row(verified_by: tuple[str, str] | None = _REAL_CROSS_USER_TEST) -> Containment:
    return Containment(
        mechanism=SELF_ROW, destroys_rows=False, why="fixture", verified_by=verified_by
    )


def test_a_self_row_route_outside_the_closed_allowlist_fails_the_guard() -> None:
    """spec Scenario: una ruta que declara self-row fuera de la lista cerrada hace fallar el guard.

    Rule 1. Every OTHER condition holds -- no path parameter, the claims
    dependency, a real verifying test -- so the only thing wrong is that nobody
    added the route to ``SELF_ROW_ALLOWLIST``. Declaring the mechanism in the
    inventory MUST NOT be enough to obtain it.
    """
    problems = self_row_violations(
        "DELETE", "/fixture/self", declared=_self_row(), depends_on_current_claims=True
    )

    assert len(problems) == 1 and "SELF_ROW_ALLOWLIST" in problems[0], (
        f"a route declaring self-row outside the closed allowlist MUST be red for that reason "
        f"alone; got {problems!r}"
    )


def test_a_self_row_route_with_a_path_parameter_fails_the_guard() -> None:
    """spec Scenario: una ruta self-row con parámetro de path hace fallar el guard.

    Rule 2. The route IS allowlisted (a synthetic allowlist that names it), so
    the only offense is the ``{user_id}``: a path identifier is precisely how a
    route stops selecting the caller's row by ``claims.sub`` and starts
    selecting whatever row the caller names.
    """
    path = "/auth/session/{user_id}"
    problems = self_row_violations(
        "DELETE",
        path,
        declared=_self_row(),
        depends_on_current_claims=True,
        allowlist=frozenset({("DELETE", path)}),
    )

    assert len(problems) == 1 and "path parameter" in problems[0], (
        f"a self-row route with a path parameter MUST be red for that reason alone; "
        f"got {problems!r}"
    )


def test_a_self_row_route_without_the_authenticated_claims_dependency_fails_the_guard() -> None:
    """spec Scenario: una ruta self-row sin la dependencia de claims autenticados hace fallar el guard.

    Rule 3, read off the REAL dependant tree of a fixture route -- not passed in
    as a boolean -- because the tree inspection is the part that can be wrong.
    The same path with ``get_current_claims`` is the control: without it, a
    detector that always answered "missing" would pass this test too.
    """
    from mobeats_kb.api.middleware.auth import get_current_claims

    inventory = {("DELETE", "/auth/session"): _self_row()}

    without_claims = FastAPI()

    @without_claims.delete("/auth/session")
    async def _no_claims() -> dict[str, str]:
        return {"ok": "true"}  # never invoked -- only the route is inspected

    with_claims = FastAPI()

    @with_claims.delete("/auth/session")
    async def _with_claims(claims: Any = Depends(get_current_claims)) -> dict[str, str]:
        return {"ok": "true"}

    violations = find_self_row_violations(without_claims, inventory)
    assert len(violations) == 1, f"expected exactly one violation; got {violations!r}"
    method, path, problem = violations[0]
    assert (method, path) == ("DELETE", "/auth/session")
    assert "get_current_claims" in problem, (
        f"a self-row route that does not depend on the authenticated claims MUST be red for "
        f"that reason: without them there is no claims.sub to select the row by; got {problem!r}"
    )

    assert find_self_row_violations(with_claims, inventory) == [], (
        "control: the same route WITH get_current_claims MUST be clean, or the detector is "
        "flagging every route regardless of its dependencies"
    )


def test_a_self_row_route_without_a_real_cross_user_test_fails_the_guard() -> None:
    """spec Scenario: una ruta self-row sin un test de integración real de filas ajenas hace fallar el guard.

    Rule 4, in its four shapes: no test named at all, a test name that does not
    exist in the named file, a file that does not exist, and a file outside
    ``tests/integration/`` -- a unit test cannot prove anything about rows.
    The check is TEXTUAL: it looks for ``def <name>(`` in the file, it neither
    imports nor runs it. That the named test is green is the integration
    suite's job, not this guard's.
    """
    allowlisted = frozenset({("DELETE", "/fixture/self")})
    cases = {
        "names no test": None,
        "name absent from the file": (
            "tests/integration/test_auth_session_revocation.py",
            "test_this_name_does_not_exist_anywhere",
        ),
        "file absent": (
            "tests/integration/test_this_file_does_not_exist.py",
            "test_delete_auth_session_touches_only_the_callers_row",
        ),
        "not an integration test": (
            "tests/unit/test_destructive_route_authorization.py",
            "test_every_destructive_route_declares_its_containment",
        ),
    }
    for label, verified_by in cases.items():
        problems = self_row_violations(
            "DELETE",
            "/fixture/self",
            declared=_self_row(verified_by),
            depends_on_current_claims=True,
            allowlist=allowlisted,
        )
        assert len(problems) == 1 and "integration test" in problems[0], (
            f"[{label}] a self-row row whose cross-user integration test is not real MUST be "
            f"red for that reason alone; got {problems!r}"
        )


def test_a_declared_self_row_route_is_not_an_offender() -> None:
    """spec Scenario: la ruta self-row declarada y en la lista cerrada no es ofensa.

    Positive control: without it the four tests above would also pass against
    a guard that rejects EVERY self-row route, which would leave the real
    ``DELETE /auth/session`` permanently red. Also pins that its ``None``
    demand is admitted because the row declares ``SELF_ROW``.
    """
    from mobeats_kb.api.middleware.auth import get_current_claims

    assert (
        self_row_violations(
            "DELETE", "/auth/session", declared=_self_row(), depends_on_current_claims=True
        )
        == []
    ), "the real allowlisted shape MUST produce no self-row violation"

    fixture_app = FastAPI()

    @fixture_app.delete("/auth/session")
    async def _logout(claims: Any = Depends(get_current_claims)) -> dict[str, str]:
        return {"ok": "true"}

    inventory = {("DELETE", "/auth/session"): _self_row()}
    assert find_self_row_violations(fixture_app, inventory) == []
    assert find_destructive_route_offenders(fixture_app, inventory) == [], (
        "a self-row route reads demand=None BY DESIGN; declared and allowlisted, it MUST NOT be "
        "reported as an authorization offender"
    )


def test_no_authorization_decision_stays_an_offense_for_every_non_self_row_route() -> None:
    """spec Scenario: ninguna decisión de autorización sigue siendo ofensa fuera de self-row.

    The self-row exemption for ``None`` MUST NOT leak: the SAME unguarded route,
    declared ``rls-ownership`` instead, is an offender -- ``rls-ownership``
    means "authorizes, demanding no capability", never "does not authorize".
    """
    from mobeats_kb.api.middleware.auth import get_current_claims

    fixture_app = FastAPI()

    @fixture_app.delete("/auth/session")
    async def _logout(claims: Any = Depends(get_current_claims)) -> dict[str, str]:
        return {"ok": "true"}

    inventory = {
        ("DELETE", "/auth/session"): Containment(
            mechanism=RLS_OWNERSHIP, destroys_rows=False, why="fixture"
        )
    }
    assert find_destructive_route_offenders(fixture_app, inventory) == [
        ("DELETE", "/auth/session", None)
    ], "demand=None declared as anything but self-row MUST stay an authorization offender"
