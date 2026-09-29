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
reach by at least one of two mechanisms, and MUST declare which one:

* **Capability** -- the authorization dependency demands a named
  ``permission_key`` or the Admin subject; or
* **Ownership under RLS** -- a ``FORCE ROW LEVEL SECURITY`` policy bounds every
  row the route can reach to the caller's ``owner_user_id``, so the maximum
  radius is *what is already yours*.

A destructive route with NEITHER is the offender this guard exists to stop:
whoever reaches the route could destroy ANY row, not only their own.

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
"""

from __future__ import annotations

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

#: The two containment mechanisms the requirement admits.
CAPABILITY = "capability"
RLS_OWNERSHIP = "rls-ownership"


class Containment(NamedTuple):
    """One row of the normative inventory of DELETE routes."""

    mechanism: str
    destroys_rows: bool
    why: str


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
}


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


def _demand_matches(mechanism: str, demand: str | None) -> bool:
    """Does the demand actually read off the route match the DECLARED mechanism?

    ``capability`` means a named ``permission_key`` or the Admin subject.
    ``rls-ownership`` means the route authorizes but demands NO capability --
    which is also how the D4 regression stays guarded: the day the conversation
    delete starts demanding one, this returns ``False``.
    """
    if mechanism == CAPABILITY:
        return demand not in (None, NO_CAPABILITY)
    return demand == NO_CAPABILITY


def find_destructive_route_offenders(
    app: FastAPI,
) -> list[tuple[str, str, str | None]]:
    """Every destructive route whose AUTHORIZATION is an offense: it carries no
    authorization decision at all (``None``), or it contradicts the containment
    mechanism its inventory row declares.

    A route absent from the inventory is NOT reported here -- that is a separate
    offense with its own function, so that "nobody declared this route" and
    "this route is unguarded" can never be confused for one another.
    """
    offenders: list[tuple[str, str, str | None]] = []
    for method, path, demand in destructive_routes_with_demand(app):
        if demand is None:
            offenders.append((method, path, demand))
            continue
        declared = DESTRUCTIVE_ROUTE_INVENTORY.get((method, path))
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
    if not offenders and not undeclared:
        return
    problems: list[str] = []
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
        "capability (a named permission_key or the Admin subject) or by ownership under FORCE "
        "RLS, and MUST declare which. Violations found -- " + "; ".join(problems)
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

    assert None not in {demand for _m, _p, demand in routes}, (
        f"no destructive route may report 'no authorization decision'; found {routes!r}"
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
