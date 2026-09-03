"""Unit guard: the conversation DELETE is the ONLY destructive route authorized
WITHOUT demanding a capability (conversation-hard-delete, design D4).

Spec: conversation-endpoints §unica-ruta-destructiva-autorizada-con-action-read

PR2b REEXPRESO EL INVARIANTE, NO LO DEBILITO
----------------------------------------------
Este archivo decia "la unica ruta destructiva autorizada con ``Action.READ``".
``Action`` se retiro con la matriz ``rol x accion`` (ADR-040 dec. 3), asi que la
frase no tiene traduccion literal — pero la PROPIEDAD si, y es la misma:

| Antes | Ahora |
|---|---|
| la conversacion se borra con ``Action.READ``, el tier mas bajo | se borra con ``require()`` y NINGUN permiso nombrado |
| toda otra ruta destructiva exige ``Action.DELETE``, el tier mas alto | toda otra ruta destructiva exige una capacidad: un ``permission_key`` o el sujeto Admin |

"El tier mas bajo de una escalera" y "la ausencia de un eje de capacidad" no son
lo mismo conceptualmente —esa distincion es el punto entero del modelo nuevo—
pero son el mismo BORDE: en los dos casos la ruta se autoriza sin exigir nada
mas que ver la coleccion, y en los dos casos lo unico que protege la fila es RLS
sobre ``owner_user_id``.

WHY THIS EXISTS
----------------
La conversacion es la primera —y sigue siendo la unica— operacion IRREVERSIBLE
autorizada sin capacidad. La otra ruta destructiva del codigo, ``delete_source``
(``api/routers/sources.py``), exige el sujeto Admin (``require_admin_subject()``,
el hueco declarado del modelo nuevo). Una TERCERA ruta destructiva que copiara el
patron de la conversacion sin copiar tambien su mecanismo de contencion —RLS
scopeando cada fila a ``owner_user_id``— crearia en silencio un radio de daño
mucho mayor: cualquiera que llegue a la ruta podria destruir CUALQUIER fila, no
solo la propia.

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
exactly one DELETE route today that demands no capability, and it is the
conversation's. A green run of THAT alone is not evidence the guard would ever
catch a real violation. The proof is the guard's OWN second scenario, below: the
SAME helper run against a FIXTURE app carrying a second, offending DELETE route
MUST fail — mirroring ``test_alembic_single_head.py``'s
``resolve_alembic_heads`` / ``_TWO_HEADS_FIXTURE`` pair, and
``test_conversations_endpoint.py``'s owner-scoped handler guard, which this
file's closure-inspection technique (``_authorization_demand``) is copied from
verbatim rather than reinvented.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute

#: Lo que ``_authorization_demand`` devuelve para una ruta que se autoriza SIN
#: exigir ninguna capacidad: ``require()`` sin ``permission``. Es un sentinel y
#: no ``None`` a proposito: ``None`` significa "esta ruta no tiene NINGUNA
#: decision de autorizacion", que es un ofensor distinto y peor, y colapsarlos
#: haria que una ruta destructiva sin guarda se leyera como la excepcion
#: legitima.
NO_CAPABILITY = "<none>"

#: Lo que devuelve para ``require_admin_subject()``: exige el sujeto Admin y
#: ningun ``permission_key``, porque ninguno de los 11 del requerimiento cubre
#: el borrado de una fuente ajena (hueco declarado — ver
#: ``RbacService.authorize_admin_subject``).
ADMIN_SUBJECT = "<admin-subject>"

#: The one route this guard exists to keep unique. Any OTHER destructive route
#: found authorized without a capability is an offender; this one is not,
#: PROVIDED it still authorizes without one (a regression away from that would
#: leave conversations permanently undeletable by anyone but an admin who cannot
#: see them under RLS — design D4).
_CONVERSATION_DELETE_ROUTE = (
    "DELETE",
    "/projects/{project_id}/conversations/{conversation_id}",
)


def _walk(dependant: Any) -> Any:
    """Yield every (sub-)dependency in a route's dependency tree.

    Same technique ``test_no_protected_endpoint_allows_optional_project_id``
    (``tests/unit/test_require_dependency.py``) already uses — not reinvented
    here.
    """
    stack = list(dependant.dependencies)
    while stack:
        dep = stack.pop()
        yield dep
        stack.extend(dep.dependencies)


def _authorization_demand(route: APIRoute) -> str | None:
    """Que EXIGE una ruta, leido del closure de la factory que la protege.

    Devuelve:

    - el ``permission_key`` si la protege ``require("X")`` o ``require_org("X")``;
    - ``NO_CAPABILITY`` si la protege ``require()`` sin permiso;
    - ``ADMIN_SUBJECT`` si la protege ``require_admin_subject()``;
    - ``None`` si NO la protege ninguna de las tres.

    El valor se lee del CELL del closure (``permission`` es una free variable de
    ``_dep``) en vez de re-invocar la factory y esperar que dos llamadas
    comparen iguales. PR2b: la free variable se llama ``permission``, no
    ``action``; leer la vieja habria devuelto ``None`` para TODAS las rutas, y
    ``None`` ya significa otra cosa — el guard habria quedado verde marcando a
    todo el mundo como "sin guarda" sin que nada lo dijera. Por eso el sentinel
    de "sin capacidad" es explicito y no ``None``.
    """
    for dep in _walk(route.dependant):
        call = getattr(dep, "call", None)
        qn = getattr(call, "__qualname__", "")
        if not (isinstance(qn, str) and "_dep" in qn):
            continue
        if qn.startswith("require_admin_subject."):
            return ADMIN_SUBJECT
        if qn.startswith(("require.", "require_org.")):
            freevars = call.__code__.co_freevars
            closure = call.__closure__
            if closure is not None and "permission" in freevars:
                value = closure[freevars.index("permission")].cell_contents
                return NO_CAPABILITY if value is None else str(value)
    return None


def _destructive_routes_with_demand(app: FastAPI) -> list[tuple[str, str, str | None]]:
    """``(method, path, demand)`` for every registered route whose HTTP
    method set includes ``DELETE`` — walking ``app.routes`` directly rather
    than a fixed list, because a fixed list of "the routes I already know
    about" cannot see a NEW route somebody adds on their own branch.
    """
    return [
        ("DELETE", route.path, _authorization_demand(route))
        for route in app.routes
        if isinstance(route, APIRoute) and "DELETE" in route.methods
    ]


def find_destructive_no_capability_guard_offenders(
    app: FastAPI,
) -> list[tuple[str, str, str | None]]:
    """Every destructive (DELETE) route that breaks the "one no-capability
    exception" rule: either a route OTHER than the conversation delete that
    demands no capability (or no authorization at all), or the conversation
    delete itself starting to demand one.
    """
    offenders: list[tuple[str, str, str | None]] = []
    for method, path, demand in _destructive_routes_with_demand(app):
        if (method, path) == _CONVERSATION_DELETE_ROUTE:
            if demand != NO_CAPABILITY:
                offenders.append((method, path, demand))
        elif demand in (NO_CAPABILITY, None):
            offenders.append((method, path, demand))
    return offenders


def assert_conversation_delete_is_the_only_destructive_route_without_capability(
    app: FastAPI,
) -> None:
    """Raise ``AssertionError`` — ENUMERATING the offending routes, not just
    their count — unless the destructive-route invariant holds for every
    DELETE-capable route registered on ``app``.
    """
    offenders = find_destructive_no_capability_guard_offenders(app)
    if offenders:
        listed = ", ".join(
            f"{method} {path} (demand={demand!r})" for method, path, demand in offenders
        )
        raise AssertionError(
            f"expected the conversation delete "
            f"({_CONVERSATION_DELETE_ROUTE[0]} {_CONVERSATION_DELETE_ROUTE[1]}) to be the "
            f"ONLY destructive route authorized WITHOUT demanding a capability, and every "
            f"OTHER destructive route to demand one (a permission_key or the Admin "
            f"subject). Offending routes (method, path, demand found): {listed}"
        )


# ---------------------------------------------------------------------------
# Requirement: unica-ruta-destructiva-autorizada-con-action-read
# ---------------------------------------------------------------------------


def test_conversation_delete_is_the_only_destructive_route_without_a_capability() -> None:
    """spec §Scenario: exactamente una ruta destructiva autoriza sin capacidad.

    Asserts the invariant AND, so this is not a trivially-true check over an
    app with a single DELETE route, confirms there genuinely is more than one
    destructive route to contrast with — today: the conversation delete
    (sin capacidad) y ``delete_source`` (sujeto Admin).
    """
    from mobeats_kb.api.main import app

    routes = _destructive_routes_with_demand(app)
    assert len(routes) >= 2, (
        f"setup: expected at least two destructive routes to make this guard "
        f"non-trivial (a single-route app could not distinguish 'the rule held' "
        f"from 'there was nothing to check'); found {routes!r}"
    )

    assert_conversation_delete_is_the_only_destructive_route_without_capability(app)

    no_capability_routes = [(m, p) for m, p, d in routes if d == NO_CAPABILITY]
    assert no_capability_routes == [_CONVERSATION_DELETE_ROUTE], (
        f"expected exactly one destructive route authorized without a capability "
        f"({_CONVERSATION_DELETE_ROUTE!r}); found {no_capability_routes!r}"
    )

    # Y la contraparte: la OTRA ruta destructiva tiene que exigir algo. Sin esta
    # asercion, el guard seguiria pasando si `delete_source` perdiera su guarda
    # y quedara con `None` — que la funcion de ofensores SI detecta, pero solo
    # si alguien mira. Aca queda dicho cual es el estado esperado.
    other_demands = {d for m, p, d in routes if (m, p) != _CONVERSATION_DELETE_ROUTE}
    assert None not in other_demands, (
        f"every destructive route other than the conversation delete MUST carry an "
        f"authorization decision; found demands {other_demands!r}"
    )


def test_destructive_route_guard_reports_the_offending_routes() -> None:
    """spec §Scenario: una segunda ruta destructiva sin capacidad hace fallar el guardrail.

    Non-vacuity, WITHOUT a mutation of production code (task 3.2): the SAME
    helper the test above calls, run against a FIXTURE app that carries a
    second destructive route wrongly authorized without a capability, MUST
    fail — and its message MUST enumerate the offending method and path, not
    merely their count.
    """
    from mobeats_kb.api.dependencies.rbac import require

    fixture_app = FastAPI()

    @fixture_app.delete("/fixture/{project_id}/offenders/{offender_id}")
    async def _offending_route(
        project_id: str,
        offender_id: str,
        claims: Any = Depends(require()),
    ) -> dict[str, str]:
        return {"ok": "true"}  # never actually invoked — only the route is inspected

    offenders_before_assert = _destructive_routes_with_demand(fixture_app)
    assert offenders_before_assert == [
        ("DELETE", "/fixture/{project_id}/offenders/{offender_id}", NO_CAPABILITY)
    ], (
        f"setup: the fixture app must carry exactly the one deliberately-offending "
        f"route; found {offenders_before_assert!r}"
    )

    try:
        assert_conversation_delete_is_the_only_destructive_route_without_capability(fixture_app)
    except AssertionError as exc:
        message = str(exc)
    else:
        raise AssertionError(
            "the guard MUST fail against a fixture app carrying a second destructive "
            "route authorized without a capability — it passed instead, which means the "
            "guard is vacuous and would not catch a real violation"
        )

    assert "DELETE /fixture/{project_id}/offenders/{offender_id}" in message, (
        f"the failure message MUST enumerate the offending method and path, not just "
        f"their count: {message!r}"
    )


def test_a_destructive_route_demanding_a_capability_is_not_an_offender() -> None:
    """La contraparte del test de arriba: exigir una capacidad NO es ofensa.

    Sin este caso, la funcion de ofensores podria estar marcando TODA ruta
    destructiva —incluida ``delete_source``— y el test de la app real seguiria
    pasando solo si el orden de las rutas hiciera coincidir la excepcion. Es el
    control positivo del guard.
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

    demands = {(p, d) for _m, p, d in _destructive_routes_with_demand(fixture_app)}
    assert demands == {
        ("/fixture/{project_id}/admin-guarded/{thing_id}", ADMIN_SUBJECT),
        ("/fixture/{project_id}/permission-guarded/{thing_id}", "gestionar_fuentes_propias"),
    }, f"the closure reader must name each demand exactly; got {demands!r}"

    assert find_destructive_no_capability_guard_offenders(fixture_app) == [], (
        "a destructive route that demands a capability MUST NOT be reported as an "
        "offender — otherwise the guard cries wolf and gets disabled"
    )
