"""Unit guard: the conversation DELETE is the ONLY destructive route
authorized with ``Action.READ`` (conversation-hard-delete, design D4).

Spec: conversation-endpoints §unica-ruta-destructiva-autorizada-con-action-read

WHY THIS EXISTS
----------------
After this change ``Action.READ`` authorizes an IRREVERSIBLE operation for the
first time. The codebase's only OTHER destructive route, ``delete_source``
(``api/routers/sources.py:1082-1103``), authorizes with ``Action.DELETE`` — the
tier held only by ``ORG_ADMIN``/``PROJECT_MANAGER``
(``application/services/rbac.py:25-31``). A THIRD destructive route that
copied the conversation delete's ``Action.READ`` pattern without also copying
its enforcement mechanism (RLS scoping every row to ``owner_user_id``) would
silently create a much wider blast radius: any role that can reach the route
could destroy ANY row, not just its own.

WHY IT IS A UNIT TEST AND NOT AN INTEGRATION TEST
--------------------------------------------------
Same reasoning as ``test_alembic_has_exactly_one_head``
(``tests/unit/test_alembic_single_head.py``): it needs no database and no
container, so it runs on every commit — which is the only moment it can stop
a second offending route from ever merging. A guard that self-skips locally
(as every ``tests/integration/**`` file does without Docker) protects nobody.

NON-VACUITY, WITHOUT A MUTATION (task 3.2)
-------------------------------------------
The guard passes against the real app on first run BY CONSTRUCTION: there is
exactly one DELETE route today, and it already authorizes with
``Action.READ``. A green run of THAT alone is not evidence the guard would
ever catch a real violation. The proof is the guard's OWN second scenario,
below: the SAME helper run against a FIXTURE app carrying a second, offending
DELETE route MUST fail — mirroring ``test_alembic_single_head.py``'s
``resolve_alembic_heads`` / ``_TWO_HEADS_FIXTURE`` pair, and
``test_conversations_endpoint.py``'s
``test_owner_scoped_conversation_handlers_all_authorize_with_action_read``,
which this file's closure-inspection technique (``_required_action``) is
copied from verbatim rather than reinvented.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute

from mobeats_kb.application.services.rbac import Action

#: The one route this guard exists to keep unique. Any OTHER destructive
#: route found authorized with ``Action.READ`` is an offender; this one is
#: not, PROVIDED it still authorizes with ``Action.READ`` (a regression away
#: from that would leave conversations permanently undeletable by anyone but
#: an admin who cannot see them under RLS — design D4).
_CONVERSATION_DELETE_ROUTE = (
    "DELETE",
    "/projects/{project_id}/conversations/{conversation_id}",
)


def _walk(dependant: Any) -> Any:
    """Yield every (sub-)dependency in a route's dependency tree.

    Same technique ``test_no_protected_endpoint_allows_optional_project_id``
    (``tests/unit/test_require_dependency.py``) and
    ``test_owner_scoped_conversation_handlers_all_authorize_with_action_read``
    (``tests/unit/test_conversations_endpoint.py``) already use — not
    reinvented here.
    """
    stack = list(dependant.dependencies)
    while stack:
        dep = stack.pop()
        yield dep
        stack.extend(dep.dependencies)


def _required_action(route: APIRoute) -> str | None:
    """Read the ``action`` a ``require(action)`` route was built with.

    ``action`` is a free variable of the closure ``require()`` returns
    (``_dep``), so its value is read straight off the closure cell instead of
    re-invoking ``require()`` and hoping the two calls would compare equal.
    Returns ``None`` for a route that is not protected by ``require()`` at
    all (there are none among DELETE routes today, but an unprotected
    DELETE route would be exactly the kind of offender this guard should
    also be able to name, not silently ignore).
    """
    for dep in _walk(route.dependant):
        call = getattr(dep, "call", None)
        qn = getattr(call, "__qualname__", "")
        if qn.startswith("require.") and "_dep" in qn:
            freevars = call.__code__.co_freevars
            closure = call.__closure__
            if closure is not None and "action" in freevars:
                return closure[freevars.index("action")].cell_contents
    return None


def _destructive_routes_with_action(app: FastAPI) -> list[tuple[str, str, str | None]]:
    """``(method, path, action)`` for every registered route whose HTTP
    method set includes ``DELETE`` — walking ``app.routes`` directly rather
    than a fixed list, because a fixed list of "the routes I already know
    about" cannot see a NEW route somebody adds on their own branch.
    """
    return [
        ("DELETE", route.path, _required_action(route))
        for route in app.routes
        if isinstance(route, APIRoute) and "DELETE" in route.methods
    ]


def find_destructive_action_read_guard_offenders(
    app: FastAPI,
) -> list[tuple[str, str, str | None]]:
    """Every destructive (DELETE) route that breaks the "one Action.READ
    exception" rule: either a route OTHER than the conversation delete that
    does not authorize with ``Action.DELETE``, or the conversation delete
    itself no longer authorizing with ``Action.READ``.
    """
    offenders: list[tuple[str, str, str | None]] = []
    for method, path, action in _destructive_routes_with_action(app):
        if (method, path) == _CONVERSATION_DELETE_ROUTE:
            if action != Action.READ:
                offenders.append((method, path, action))
        elif action != Action.DELETE:
            offenders.append((method, path, action))
    return offenders


def assert_conversation_delete_is_the_only_destructive_route_using_action_read(
    app: FastAPI,
) -> None:
    """Raise ``AssertionError`` — ENUMERATING the offending routes, not just
    their count — unless the destructive-route/``Action.READ`` invariant
    holds for every DELETE-capable route registered on ``app``.
    """
    offenders = find_destructive_action_read_guard_offenders(app)
    if offenders:
        listed = ", ".join(
            f"{method} {path} (action={action!r})" for method, path, action in offenders
        )
        raise AssertionError(
            f"expected the conversation delete "
            f"({_CONVERSATION_DELETE_ROUTE[0]} {_CONVERSATION_DELETE_ROUTE[1]}) to be the "
            f"ONLY destructive route authorized with Action.READ, and every OTHER "
            f"destructive route to authorize with Action.DELETE. Offending routes "
            f"(method, path, action found): {listed}"
        )


# ---------------------------------------------------------------------------
# Requirement: unica-ruta-destructiva-autorizada-con-action-read
# ---------------------------------------------------------------------------


def test_conversation_delete_is_the_only_destructive_route_authorized_with_action_read() -> None:
    """spec §Scenario: exactamente una ruta destructiva autoriza con Action.READ.

    Asserts the invariant AND, so this is not a trivially-true check over an
    app with a single DELETE route, confirms there genuinely is more than one
    destructive route to contrast with — today: the conversation delete
    (``Action.READ``) and ``delete_source`` (``Action.DELETE``).
    """
    from mobeats_kb.api.main import app

    routes = _destructive_routes_with_action(app)
    assert len(routes) >= 2, (
        f"setup: expected at least two destructive routes to make this guard "
        f"non-trivial (a single-route app could not distinguish 'the rule held' "
        f"from 'there was nothing to check'); found {routes!r}"
    )

    assert_conversation_delete_is_the_only_destructive_route_using_action_read(app)

    action_read_routes = [(m, p) for m, p, a in routes if a == Action.READ]
    assert action_read_routes == [_CONVERSATION_DELETE_ROUTE], (
        f"expected exactly one Action.READ-authorized destructive route "
        f"({_CONVERSATION_DELETE_ROUTE!r}); found {action_read_routes!r}"
    )


def test_destructive_route_guard_reports_the_offending_routes() -> None:
    """spec §Scenario: una segunda ruta destructiva con Action.READ hace fallar el guardrail.

    Non-vacuity, WITHOUT a mutation of production code (task 3.2): the SAME
    helper the test above calls, run against a FIXTURE app that carries a
    second destructive route wrongly authorized with ``Action.READ``, MUST
    fail — and its message MUST enumerate the offending method and path, not
    merely their count.
    """
    from mobeats_kb.api.dependencies.rbac import require

    fixture_app = FastAPI()

    @fixture_app.delete("/fixture/{project_id}/offenders/{offender_id}")
    async def _offending_route(
        project_id: str,
        offender_id: str,
        claims: Any = Depends(require(Action.READ)),
    ) -> dict[str, str]:
        return {"ok": "true"}  # never actually invoked — only the route is inspected

    offenders_before_assert = _destructive_routes_with_action(fixture_app)
    assert offenders_before_assert == [
        ("DELETE", "/fixture/{project_id}/offenders/{offender_id}", Action.READ)
    ], (
        f"setup: the fixture app must carry exactly the one deliberately-offending "
        f"route; found {offenders_before_assert!r}"
    )

    try:
        assert_conversation_delete_is_the_only_destructive_route_using_action_read(fixture_app)
    except AssertionError as exc:
        message = str(exc)
    else:
        raise AssertionError(
            "the guard MUST fail against a fixture app carrying a second destructive "
            "route authorized with Action.READ — it passed instead, which means the "
            "guard is vacuous and would not catch a real violation"
        )

    assert "DELETE /fixture/{project_id}/offenders/{offender_id}" in message, (
        f"the failure message MUST enumerate the offending method and path, not just "
        f"their count: {message!r}"
    )
