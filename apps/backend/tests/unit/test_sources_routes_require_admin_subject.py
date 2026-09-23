"""Unit guard: toda ruta de fuentes y de bitacora exige el sujeto Admin.

Spec: ``api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin``,
scenario "ninguna ruta de las dos superficies queda sin el control de sujeto
Admin". Design D2.

QUE MIRA
--------
Recorre ``app.routes`` —no una lista fija, que no ve la ruta que alguien agregue
en su rama— y, para cada ruta bajo ``/collections/{collection_id}/sources`` o
``/collections/{collection_id}/drive-sync-events``, el arbol COMPLETO de
dependencias (misma tecnica que ``test_destructive_route_authorization.py``).
Cada una MUST usar ``require_admin_subject()`` y ninguna ``require()``.

ANTI-VACUIDAD
-------------
Un filtro de ruta que no matchea nada pasa siempre. Por eso el guard exige
encontrar las seis rutas del requirement, y un app de fixture con una ruta mal
gateada prueba que el detector de infractores de verdad reporta.

Unit y no integracion: no necesita base, asi que corre en cada commit.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute

_SURFACE_PREFIXES = (
    "/collections/{collection_id}/sources",
    "/collections/{collection_id}/drive-sync-events",
)

#: Las seis rutas de la tabla del requirement. El guard MUST encontrarlas todas.
_EXPECTED = {
    ("GET", "/collections/{collection_id}/sources"),
    ("POST", "/collections/{collection_id}/sources"),
    ("POST", "/collections/{collection_id}/sources/upload"),
    ("GET", "/collections/{collection_id}/sources/formats"),
    ("DELETE", "/collections/{collection_id}/sources/{source_id}"),
    ("GET", "/collections/{collection_id}/drive-sync-events"),
}


def _walk(dependant: Any) -> Any:
    stack = list(dependant.dependencies)
    while stack:
        dep = stack.pop()
        yield dep
        stack.extend(dep.dependencies)


def _authorization_factories(route: APIRoute) -> set[str]:
    """Los nombres de las factories de autorizacion que protegen la ruta (``require``,
    ``require_org``, ``require_scope``, ``require_admin_subject``), leidos del
    ``__qualname__`` del ``_dep`` que cada una devuelve."""
    found: set[str] = set()
    for dep in _walk(route.dependant):
        qn = getattr(getattr(dep, "call", None), "__qualname__", "")
        if isinstance(qn, str) and qn.endswith("._dep"):
            found.add(qn.split(".", 1)[0])
    return found


def surface_routes(app: FastAPI) -> list[tuple[str, str, set[str]]]:
    return [
        (method, route.path, _authorization_factories(route))
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith(_SURFACE_PREFIXES)
        for method in sorted(route.methods - {"HEAD", "OPTIONS"})
    ]


def find_offenders(app: FastAPI) -> list[tuple[str, str, set[str]]]:
    return [
        (method, path, factories)
        for method, path, factories in surface_routes(app)
        if "require_admin_subject" not in factories or "require" in factories
    ]


def test_every_sources_and_drive_sync_route_requires_the_admin_subject() -> None:
    from mobeats_kb.api.main import app

    routes = surface_routes(app)
    found = {(method, path) for method, path, _f in routes}
    assert len(routes) >= 6, f"anti-vacuity: expected at least the six routes, found {routes!r}"
    assert _EXPECTED <= found, f"routes of the requirement not found: {sorted(_EXPECTED - found)}"

    offenders = find_offenders(app)
    assert offenders == [], (
        "every sources / drive-sync-events route MUST authorize with require_admin_subject() "
        f"and none with require(): {offenders!r}"
    )


def test_the_guard_reports_a_surface_route_gated_by_require() -> None:
    """Control de no-vacuidad: una ruta de la superficie con ``require()`` es infractora,
    y una con ``require_admin_subject()`` no lo es."""
    from mobeats_kb.api.dependencies.rbac import require, require_admin_subject

    fixture = FastAPI()

    @fixture.get("/collections/{collection_id}/sources/leak")
    async def _leak(collection_id: str, claims: Any = Depends(require())) -> None:
        del collection_id, claims

    @fixture.get("/collections/{collection_id}/sources/ok")
    async def _ok(collection_id: str, claims: Any = Depends(require_admin_subject())) -> None:
        del collection_id, claims

    offenders = {(method, path) for method, path, _f in find_offenders(fixture)}
    assert offenders == {("GET", "/collections/{collection_id}/sources/leak")}


def test_the_guard_reports_a_surface_route_that_carries_require_next_to_the_admin_subject() -> None:
    """La segunda mitad de la regla: "ninguna con ``require()``". Una ruta que suma
    ``require()`` al lado de ``require_admin_subject()`` tambien es infractora, aunque
    el sujeto Admin este presente. Sin este caso, quitar la clausula ``"require" in
    factories`` de ``find_offenders`` deja el guard verde (mutante del cluster 4)."""
    from mobeats_kb.api.dependencies.rbac import require, require_admin_subject

    fixture = FastAPI()

    @fixture.get("/collections/{collection_id}/drive-sync-events/both")
    async def _both(
        collection_id: str,
        admin: Any = Depends(require_admin_subject()),
        member: Any = Depends(require()),
    ) -> None:
        del collection_id, admin, member

    offenders = {(method, path) for method, path, _f in find_offenders(fixture)}
    assert offenders == {("GET", "/collections/{collection_id}/drive-sync-events/both")}
