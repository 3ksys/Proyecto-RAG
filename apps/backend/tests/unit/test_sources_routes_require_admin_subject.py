"""Unit guard: toda ruta de fuentes y de bitacora exige el sujeto Admin.

Spec: ``api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin``,
scenario "ninguna ruta de las dos superficies queda sin el control de sujeto
Admin". Design D2.

QUE MIRA
--------
Recorre ``app.routes`` —no una lista fija, que no ve la ruta que alguien agregue
en su rama— y, para cada ruta bajo ``/collections/{collection_id}/sources`` o
cuyo path contenga ``drive-sync-events`` en CUALQUIER parte, el arbol COMPLETO
de dependencias (misma tecnica que ``test_destructive_route_authorization.py``).
La factory esperada es POR SUPERFICIE: las de fuentes MUST usar
``require_admin_subject()``, las de la bitacora ``require_admin_subject_many()``
(bitacora-seleccion-multiple D2), y ninguna ``require()``.

Por SUBCADENA y no por prefijo para la bitacora: desde que la ruta es bare
(``GET /drive-sync-events``), un prefijo fijo dejaria afuera cualquier ruta
futura de la bitacora con otro prefijo.

ANTI-VACUIDAD
-------------
Un filtro de ruta que no matchea nada pasa siempre. Por eso el guard exige
encontrar las siete rutas del requirement, y un app de fixture con una ruta mal
gateada prueba que el detector de infractores de verdad reporta.

Unit y no integracion: no necesita base, asi que corre en cada commit.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute

_SOURCES_PREFIX = "/collections/{collection_id}/sources"
_DRIVE_SYNC_SEGMENT = "drive-sync-events"

#: Las siete rutas de la tabla del requirement. El guard MUST encontrarlas todas.
_EXPECTED = {
    ("GET", "/collections/{collection_id}/sources"),
    ("POST", "/collections/{collection_id}/sources"),
    ("POST", "/collections/{collection_id}/sources/upload"),
    ("GET", "/collections/{collection_id}/sources/formats"),
    ("DELETE", "/collections/{collection_id}/sources/{source_id}"),
    ("POST", "/collections/{collection_id}/sources/{source_id}/retry"),
    ("GET", "/drive-sync-events"),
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


def _expected_factory(path: str) -> str | None:
    """La factory que exige la superficie de ``path``, o ``None`` si no es de ninguna."""
    if _DRIVE_SYNC_SEGMENT in path:
        return "require_admin_subject_many"
    if path.startswith(_SOURCES_PREFIX):
        return "require_admin_subject"
    return None


def surface_routes(app: FastAPI) -> list[tuple[str, str, set[str]]]:
    return [
        (method, route.path, _authorization_factories(route))
        for route in app.routes
        if isinstance(route, APIRoute) and _expected_factory(route.path) is not None
        for method in sorted(route.methods - {"HEAD", "OPTIONS"})
    ]


def find_offenders(app: FastAPI) -> list[tuple[str, str, set[str]]]:
    return [
        (method, path, factories)
        for method, path, factories in surface_routes(app)
        if _expected_factory(path) not in factories or "require" in factories
    ]


def test_every_sources_and_drive_sync_route_requires_the_admin_subject() -> None:
    from mobeats_kb.api.main import app

    routes = surface_routes(app)
    found = {(method, path) for method, path, _f in routes}
    assert len(routes) >= 7, f"anti-vacuity: expected at least the seven routes, found {routes!r}"
    assert _EXPECTED <= found, f"routes of the requirement not found: {sorted(_EXPECTED - found)}"

    offenders = find_offenders(app)
    assert offenders == [], (
        "every sources route MUST authorize with require_admin_subject(), every "
        "drive-sync-events route with require_admin_subject_many(), and none with "
        f"require(): {offenders!r}"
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
    ``require()`` al lado de la factory de su superficie tambien es infractora,
    aunque el sujeto Admin este presente. Sin este caso, quitar la clausula
    ``"require" in factories`` de ``find_offenders`` deja el guard verde (mutante
    del cluster 4).

    Desde bitacora-seleccion-multiple la factory de la bitacora es
    ``require_admin_subject_many()``, y el fixture la usa a proposito: con
    ``require_admin_subject()`` la ruta seria infractora TAMBIEN por la factory
    equivocada, y este test dejaria de aislar la clausula que su nombre afirma."""
    from mobeats_kb.api.dependencies.rbac import require, require_admin_subject_many

    fixture = FastAPI()

    @fixture.get("/collections/{collection_id}/drive-sync-events/both")
    async def _both(
        collection_id: str,
        admin: Any = Depends(require_admin_subject_many()),
        member: Any = Depends(require()),
    ) -> None:
        del collection_id, admin, member

    offenders = {(method, path) for method, path, _f in find_offenders(fixture)}
    assert offenders == {("GET", "/collections/{collection_id}/drive-sync-events/both")}


def test_the_guard_reports_a_drive_sync_route_gated_by_the_single_collection_factory() -> None:
    """La factory es POR SUPERFICIE: una ruta de la bitacora con
    ``require_admin_subject()`` a secas es infractora, aunque sea el sujeto Admin.

    Dos rutas bare en el fixture, porque es la forma nueva: la que usa la factory
    de una coleccion sale reportada y la que usa ``require_admin_subject_many()``
    no. Si el guard volviera a buscar la bitacora por prefijo
    (``/collections/{collection_id}/drive-sync-events``), no veria ninguna de las
    dos y este test se pondria rojo por la mitad que espera un infractor.
    """
    from mobeats_kb.api.dependencies.rbac import (
        require_admin_subject,
        require_admin_subject_many,
    )

    fixture = FastAPI()

    @fixture.get("/drive-sync-events/single")
    async def _single(claims: Any = Depends(require_admin_subject())) -> None:
        del claims

    @fixture.get("/drive-sync-events/many")
    async def _many(authorized: Any = Depends(require_admin_subject_many())) -> None:
        del authorized

    offenders = {(method, path) for method, path, _f in find_offenders(fixture)}
    assert offenders == {("GET", "/drive-sync-events/single")}
