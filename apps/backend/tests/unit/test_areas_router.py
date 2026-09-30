"""Unit tests: ``GET /areas`` — el catalogo ASIGNABLE de Areas (PR3b, unidad 1).

Spec: api-endpoints
  §get-areas-catalogo-asignable-con-niveles-y-subareas

STRICT TDD: escrito PRIMERO (RED) — ``api/schemas/areas.py``,
``api/routers/areas.py`` y su linea de ``include_router`` no existian.

POR QUE ESTE ENDPOINT NO SE PUEDE REEMPLAZAR DERIVANDO EL CATALOGO DE
``GET /users``
----------------------------------------------------------------------
Es la trampa de arranque que este archivo existe para cerrar. Las opciones de
FILTRO de la pantalla de gestion se pueden derivar de las filas ya cargadas
—solo se puede filtrar lo que se cargo—, pero las opciones ASIGNABLES no: la
PRIMERA persona de un Area no seria creable nunca (ningun usuario cargado la
nombra) y un Area recien creada seria invisible. Las dos derivaciones se ven
iguales y solo una es valida.

Molde de este archivo: ``tests/unit/test_users_router.py`` — un sessionmaker
mockeado devuelve filas fijas, asi que la frontera de autorizacion y el
contrato de respuesta se verifican SIN Docker y SIN testcontainers.

LO QUE ESTE ARCHIVO NO PUEDE AFIRMAR, y por eso hay un modulo de integracion
----------------------------------------------------------------------------
El spy devuelve las filas que el test le pone, asi que la propiedad "las dos
relaciones 1-a-N se agrupan sin producto cartesiano" es del SQL y no del
handler: contra un doble seria verde con una sola consulta con dos JOIN, que
en Postgres devolveria 3x2 filas duplicadas. Eso vive en
``tests/integration/test_areas_catalog.py``.
"""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.main import app
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity

_BEARER = {"Authorization": "Bearer some.valid.token"}
_ORG_ID = str(uuid.uuid4())
_ADMIN_ID = str(uuid.uuid4())

_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
_PROBLEM_CT = "application/problem+json"

#: El permiso que gatea este endpoint. NO es el de gestion de usuarios: quien
#: asigna sujeto necesita ver las Areas, asi que el piso es esta clave (ver el
#: requirement y el docstring del router para el detalle de la eleccion).
_ASSIGN_SUBJECT = "asignar_area_subarea_nivel"
_MANAGE_USERS = "crear_editar_desactivar_usuarios"

_AREA_TECH = str(uuid.uuid4())
_AREA_MKT = str(uuid.uuid4())
_LEVEL_1 = str(uuid.uuid4())
_LEVEL_2 = str(uuid.uuid4())
_LEVEL_3 = str(uuid.uuid4())
_SUBAREA_A = str(uuid.uuid4())
_SUBAREA_B = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Fake connection + sessionmaker — same shape as test_users_router.py
# ---------------------------------------------------------------------------


class _FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any:
        return self._rows[0] if self._rows else None


class _Row:
    def __init__(self, **fields: Any) -> None:
        self.__dict__.update(fields)


class _SpyConnection:
    """Registra cada statement; las filas fijas las consumen SOLO los statements
    de negocio (``set_config`` no consume nada de la cola).
    """

    def __init__(self, results: list[list[Any]]) -> None:
        self._results = list(results)
        self.executions: list[tuple[str, Any]] = []

    async def execute(self, statement: Any, parameters: Any = None) -> _FakeResult:
        sql = str(statement)
        self.executions.append((sql, parameters))
        if "set_config" in sql.lower():
            return _FakeResult([])
        rows = self._results.pop(0) if self._results else []
        return _FakeResult(rows)

    @property
    def statements(self) -> list[str]:
        return [sql for sql, _params in self.executions]


def _make_sessionmaker(spy: _SpyConnection) -> Any:
    session = AsyncMock()
    session.connection = AsyncMock(return_value=spy)

    begin_ctx = AsyncMock()
    begin_ctx.__aenter__ = AsyncMock(return_value=None)
    begin_ctx.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock(return_value=begin_ctx)

    session_ctx = AsyncMock()
    session_ctx.__aenter__ = AsyncMock(return_value=session)
    session_ctx.__aexit__ = AsyncMock(return_value=False)
    return MagicMock(return_value=session_ctx)


class _SubjectResolver:
    def __init__(self, *, user_id: str, is_admin: bool, admin_permissions: tuple[str, ...]) -> None:
        self._user_id = user_id
        self._is_admin = is_admin
        self._admin_permissions = admin_permissions

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=_ORG_ID,
            status="active",
            email="areas-router@test.invalid",
            display_name="Areas Router Test",
            access=AccessProfile(
                is_admin=self._is_admin,
                admin_permissions=self._admin_permissions,
            ),
        )


def _override(
    *,
    sub: str = _ADMIN_ID,
    is_admin: bool = True,
    admin_permissions: tuple[str, ...] = (_MANAGE_USERS, _ASSIGN_SUBJECT),
) -> None:
    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=sub,
        org_id=_ORG_ID,
        project_ids=(),
        roles={},
        jti="jti-areas",
        exp=9_999_999_999,
    )
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: _SubjectResolver(
        user_id=sub, is_admin=is_admin, admin_permissions=admin_permissions
    )


def _cleanup() -> None:
    app.dependency_overrides.clear()


def _install_rows(
    *,
    areas: list[Any],
    levels: list[Any],
    subareas: list[Any],
    folder_counts: list[Any] | None = None,
) -> _SpyConnection:
    from mobeats_kb.api.dependencies import get_sessionmaker

    spy = _SpyConnection([areas, levels, subareas, folder_counts or []])
    app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)
    return spy


# ---------------------------------------------------------------------------
# Autorizacion
# ---------------------------------------------------------------------------


def test_get_areas_without_the_assignment_permission_returns_403() -> None:
    """spec api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas.

    El llamante **es** Admin y **si** tiene la gestion de usuarios: el unico eje
    que falla es la clave de asignacion. Con un llamante que no fuera Admin, el
    403 llegaria por la disyuncion de sujetos y el test seria verde sin probar
    el permiso que dice probar (la misma leccion que el 403 del PATCH).
    """
    _override(is_admin=True, admin_permissions=(_MANAGE_USERS,))
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/areas", headers=_BEARER)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert set(resp.json().keys()) == _RFC7807_KEYS
    finally:
        _cleanup()


def test_get_areas_is_not_gated_by_the_user_management_permission() -> None:
    """El permiso MUST NOT ser mas restrictivo que ``asignar_area_subarea_nivel``.

    Un administrador que SOLO tiene la clave de asignacion —y NO la de gestion
    de usuarios— MUST poder leer el catalogo: es exactamente la persona que
    tiene que elegir Area y Nivel para una fila que ya existe. Este test es lo
    que fija la eleccion del permiso; sin el, gatear con
    ``crear_editar_desactivar_usuarios`` pasaria el resto de la suite.
    """
    _override(is_admin=True, admin_permissions=(_ASSIGN_SUBJECT,))
    try:
        _install_rows(areas=[], levels=[], subareas=[])
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/areas", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        assert resp.json() == {"areas": []}
    finally:
        _cleanup()


def test_get_areas_sets_the_tenant_guc_before_any_business_sql() -> None:
    """RLS: la GUC del tenant va ANTES de la primera consulta de negocio.

    Sin esta asercion, un handler que consultara las tres tablas sin fijar
    ``app.current_org_id`` devolveria cero filas —o, con la GUC de otro
    request, las de otra organizacion— y el test del payload seguiria verde
    porque el spy no aplica RLS.
    """
    _override()
    try:
        spy = _install_rows(areas=[], levels=[], subareas=[])
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/areas", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        assert spy.statements, "el handler no ejecuto ninguna consulta"
        assert "set_config" in spy.statements[0].lower(), (
            f"la primera sentencia MUST ser la GUC del tenant, fue: {spy.statements[0]!r}"
        )
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# Contrato de respuesta
# ---------------------------------------------------------------------------


def test_get_areas_returns_each_area_with_its_levels_and_subareas() -> None:
    """spec api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas.

    Los tres selectores de la pantalla —Area, Nivel, Sub-area— salen de UN
    request. El caso tiene DOS areas y las filas hijas vienen entremezcladas a
    proposito: un agrupador que se apoyara en que las filas llegan ordenadas por
    area colgaria las de la segunda area en la primera.
    """
    _override()
    try:
        spy = _install_rows(
            areas=[
                _Row(id=_AREA_MKT, name="Marketing"),
                _Row(id=_AREA_TECH, name="Tecnologia"),
            ],
            levels=[
                _Row(id=_LEVEL_1, area_id=_AREA_TECH, level_number=1, alias=None),
                _Row(id=_LEVEL_2, area_id=_AREA_MKT, level_number=1, alias="Base"),
                _Row(id=_LEVEL_3, area_id=_AREA_TECH, level_number=2, alias="Jefatura"),
            ],
            subareas=[
                _Row(id=_SUBAREA_B, area_id=_AREA_TECH, name="Plataforma"),
                _Row(id=_SUBAREA_A, area_id=_AREA_MKT, name="Contenidos"),
            ],
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/areas", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()

        # El ORDEN de las areas es el de la consulta, no el de insercion del
        # fixture: el handler MUST NOT reordenar lo que el SELECT ya ordeno.
        assert [area["name"] for area in body["areas"]] == ["Marketing", "Tecnologia"]

        by_id = {area["id"]: area for area in body["areas"]}
        tech = by_id[_AREA_TECH]
        assert tech["levels"] == [
            {"id": _LEVEL_1, "level_number": 1, "alias": None},
            {"id": _LEVEL_3, "level_number": 2, "alias": "Jefatura"},
        ]
        assert tech["subareas"] == [{"id": _SUBAREA_B, "name": "Plataforma"}]

        mkt = by_id[_AREA_MKT]
        assert mkt["levels"] == [{"id": _LEVEL_2, "level_number": 1, "alias": "Base"}]
        assert mkt["subareas"] == [{"id": _SUBAREA_A, "name": "Contenidos"}]

        # Non-vacuity: cuatro consultas de negocio (areas, niveles, sub-areas,
        # conteo de carpetas vinculadas), una por relacion. Con UNA sola
        # consulta con dos JOIN el payload de arriba se puede reconstruir igual
        # contra un doble, y en Postgres devolveria el producto cartesiano.
        business = [sql for sql in spy.statements if "set_config" not in sql.lower()]
        assert len(business) == 4, (
            "el catalogo MUST resolverse con cuatro consultas (areas, niveles, "
            "sub-areas, conteo de carpetas) y no con un JOIN cartesiano; se "
            f"ejecutaron {len(business)}"
        )
    finally:
        _cleanup()


def test_get_areas_returns_an_area_without_subareas_as_an_empty_list() -> None:
    """Una Area sin Sub-areas MUST traer ``subareas: []``, no faltar el campo.

    Y no es un caso de borde teorico: ``subareas`` nace vacia y NO tiene ningun
    escritor todavia (cero ``INSERT INTO subareas`` en ``src/`` y en las
    migraciones), asi que **hoy este es el caso NORMAL en todo despliegue**. Si
    el campo faltara o llegara ``null``, el selector de Sub-area del alta
    reventaria justo en el unico estado que existe.
    """
    _override()
    try:
        _install_rows(
            areas=[_Row(id=_AREA_TECH, name="Tecnologia")],
            levels=[
                _Row(id=_LEVEL_1, area_id=_AREA_TECH, level_number=1, alias=None),
                _Row(id=_LEVEL_2, area_id=_AREA_TECH, level_number=2, alias=None),
                _Row(id=_LEVEL_3, area_id=_AREA_TECH, level_number=3, alias=None),
            ],
            subareas=[],
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/areas", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        area = resp.json()["areas"][0]
        assert area["subareas"] == []
        assert len(area["levels"]) == 3
    finally:
        _cleanup()


def test_get_areas_does_not_fabricate_the_three_fixed_levels() -> None:
    """Los Niveles son fijos —3 por Area— y aun asi se DEVUELVEN los que HAY.

    La tentacion es sintetizar los tres desde el numero, dado que el modelo los
    declara fijos y creados con el Area. Seria un id inventado: el selector
    mandaria un ``level_id`` que no existe y ``POST /users`` responderia 422
    ``unknown area or level``. Un Area con dos Niveles en la base devuelve DOS.
    """
    _override()
    try:
        _install_rows(
            areas=[_Row(id=_AREA_TECH, name="Tecnologia")],
            levels=[
                _Row(id=_LEVEL_1, area_id=_AREA_TECH, level_number=1, alias=None),
                _Row(id=_LEVEL_2, area_id=_AREA_TECH, level_number=3, alias=None),
            ],
            subareas=[],
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/areas", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        levels = resp.json()["areas"][0]["levels"]
        assert [level["level_number"] for level in levels] == [1, 3], (
            "MUST devolver los Niveles que existen, no tres sintetizados"
        )
    finally:
        _cleanup()


def test_get_areas_drops_orphan_children_instead_of_inventing_an_area() -> None:
    """Un Nivel o una Sub-area cuya Area NO vino MUST NOT crear un area en el payload.

    Es el modo de falla de agrupar con un ``defaultdict`` sobre las filas hijas:
    una fila hija de un ``area_id`` ausente —lo que RLS produce si las politicas
    de las tres tablas divergieran— fabricaria un Area sin nombre. Mejor un hijo
    de menos que un Area inventada con ``name: null``.
    """
    _override()
    try:
        _install_rows(
            areas=[_Row(id=_AREA_TECH, name="Tecnologia")],
            levels=[
                _Row(id=_LEVEL_1, area_id=_AREA_TECH, level_number=1, alias=None),
                _Row(id=_LEVEL_2, area_id=_AREA_MKT, level_number=1, alias=None),
            ],
            subareas=[_Row(id=_SUBAREA_A, area_id=_AREA_MKT, name="Huerfana")],
        )
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/areas", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert [area["id"] for area in body["areas"]] == [_AREA_TECH]
        assert body["areas"][0]["levels"] == [{"id": _LEVEL_1, "level_number": 1, "alias": None}]
        assert body["areas"][0]["subareas"] == []
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# DELETE /areas/{area_id}: un id mal formado es 422 en el borde
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_id",
    [
        pytest.param("not-a-uuid", id="word"),
        pytest.param("123", id="integer"),
        pytest.param("3f2504e0-4f89-11d3-9a0c-0305e82c330", id="one-char-short"),
    ],
)
def test_delete_areas_malformed_area_id_returns_422_without_touching_the_database(
    bad_id: str,
) -> None:
    """Un ``area_id`` que no es UUID MUST dar 422 en el borde, sin llegar a SQL.

    Nota de risk del 4R de areas-eliminar-y-ordenar: tipado como ``str``, el
    valor llegaba a ``WHERE id = :area_id`` contra una columna ``uuid`` y
    Postgres levantaba ``DataError`` -- un 500. Mismo arreglo que ``users.py``
    (commit ``6b37d40``). El 404 de un UUID valido inexistente no cambia
    (``test_delete_areas_unknown_id_returns_404_not_409``).

    El sessionmaker falla al abrirse: si la validacion ocurriera en SQL, o el
    parametro siguiera siendo ``str``, esto seria un 500.
    """
    from mobeats_kb.api.dependencies import get_sessionmaker

    _override(admin_permissions=("crear_editar_eliminar_areas",))
    try:
        must_not_open = MagicMock(side_effect=AssertionError("the route opened a session"))
        app.dependency_overrides[get_sessionmaker] = lambda: must_not_open

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.delete(f"/areas/{bad_id}", headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert "area_id" in resp.json()["detail"], (
            f"el 422 MUST nombrar el parametro del path: {resp.text}"
        )
        must_not_open.assert_not_called()
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# lote-chico-rutas-y-errores, U1 — every other id path param of `areas.py` and
# `roles_permissions.py` is a 422 at the edge, not a `DataError` (500) in SQL
# ---------------------------------------------------------------------------

_VALID_ID = str(uuid.uuid4())
_PLATFORM_BODY = {
    "crear_proyectos": True,
    "compartir_conversaciones": True,
    "gestionar_fuentes_propias": True,
    "marcar_no_relevante": True,
    "ver_consumo": True,
}

#: (method, path with `{bad}` where the malformed id goes, JSON body, the
#: permission that gates the route, the name the 422 MUST cite). Written out
#: literally so that a route renamed or dropped fails here instead of silently
#: leaving the parametrization.
_ID_ROUTES: list[tuple[str, str, dict[str, Any] | None, str, str]] = [
    ("PATCH", "/areas/{bad}", {"name": "x"}, "crear_editar_eliminar_areas", "area_id"),
    (
        "PATCH",
        "/areas/{bad}/levels/1",
        {"alias": "x"},
        "crear_editar_eliminar_areas",
        "area_id",
    ),
    ("POST", "/areas/{bad}/subareas", {"name": "x"}, "crear_editar_subareas", "area_id"),
    ("PATCH", "/subareas/{bad}", {"name": "x"}, "crear_editar_subareas", "subarea_id"),
    ("DELETE", "/subareas/{bad}", None, "crear_editar_subareas", "subarea_id"),
    (
        "PUT",
        "/areas/{bad}/folders/P/link",
        {"drive_link": "https://drive.google.com/drive/folders/x"},
        "vincular_carpetas_drive",
        "area_id",
    ),
    ("GET", "/areas/{bad}", None, "crear_editar_eliminar_areas", "area_id"),
    (
        "PUT",
        "/areas/{bad}/levels/1/content-access/" + _VALID_ID + "/P",
        {"granted": True},
        "configurar_roles_y_permisos",
        "area_id",
    ),
    (
        "PUT",
        "/areas/" + _VALID_ID + "/levels/1/content-access/{bad}/P",
        {"granted": True},
        "configurar_roles_y_permisos",
        "target_area_id",
    ),
    (
        "PUT",
        "/admin/content-access/{bad}/P",
        {"granted": True},
        "configurar_roles_y_permisos",
        "target_area_id",
    ),
    (
        "PUT",
        "/areas/{bad}/levels/1/platform-permissions",
        _PLATFORM_BODY,
        "configurar_roles_y_permisos",
        "area_id",
    ),
    ("GET", "/areas/{bad}/levels/1", None, "configurar_roles_y_permisos", "area_id"),
]

_BAD_IDS = [
    pytest.param("not-a-uuid", id="word"),
    pytest.param("123", id="integer"),
    pytest.param("3f2504e0-4f89-11d3-9a0c-0305e82c330", id="one-char-short"),
]


def _route_id(route: tuple[str, str, dict[str, Any] | None, str, str]) -> str:
    return f"{route[0]} {route[1]} [{route[4]}]"


@pytest.mark.parametrize("bad_id", _BAD_IDS)
@pytest.mark.parametrize("route", _ID_ROUTES, ids=_route_id)
def test_area_routes_malformed_id_returns_422_without_touching_the_database(
    route: tuple[str, str, dict[str, Any] | None, str, str], bad_id: str
) -> None:
    """spec api-endpoints §los-ids-de-ruta-de-areas-y-roles-son-uuid-en-el-borde.

    Typed as ``str``, a malformed id reached ``WHERE id = :id`` against a
    ``uuid`` column and Postgres raised ``DataError`` -- a 500. The sessionmaker
    fails if opened: a 422 produced by SQL, or any route still typed ``str``,
    would be a 500 here, not a 422.
    """
    from mobeats_kb.api.dependencies import get_drive_port, get_queue_port, get_sessionmaker

    method, path, body, permission, param = route
    _override(admin_permissions=(permission,))
    try:
        must_not_open = MagicMock(side_effect=AssertionError("the route opened a session"))
        app.dependency_overrides[get_sessionmaker] = lambda: must_not_open
        # `PUT .../link` also resolves the Drive and queue ports; they are
        # dependencies, so they resolve before path validation even though the
        # handler never runs. Neither may be used.
        drive = AsyncMock()
        queue = AsyncMock()
        app.dependency_overrides[get_drive_port] = lambda: drive
        app.dependency_overrides[get_queue_port] = lambda: queue

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.request(method, path.format(bad=bad_id), json=body, headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert param in resp.json()["detail"], f"el 422 MUST nombrar {param}: {resp.text}"
        must_not_open.assert_not_called()
        assert drive.mock_calls == [] and queue.mock_calls == []
    finally:
        _cleanup()


@pytest.mark.parametrize("route", _ID_ROUTES, ids=_route_id)
def test_area_routes_malformed_id_without_permission_returns_403(
    route: tuple[str, str, dict[str, Any] | None, str, str],
) -> None:
    """The authorization dependency runs BEFORE path validation: a caller without
    the permission learns nothing from the shape of the id (403, never 422).

    The caller IS Admin and holds an unrelated key, so the 403 comes from the
    missing permission and not from the subject disjunction.
    """
    method, path, body, _permission, _param = route
    _override(admin_permissions=("crear_editar_desactivar_usuarios",))
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.request(method, path.format(bad="not-a-uuid"), json=body, headers=_BEARER)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    finally:
        _cleanup()


def test_matrix_sensitivity_code_matches_the_matrix_map() -> None:
    """The ``Literal`` the routes validate against and the map they index are one set.

    A code added to the map but not to the ``Literal`` would be rejected with
    422; one added to the ``Literal`` only would be a ``KeyError`` (500).
    """
    from typing import get_args

    from mobeats_kb.domain.value_objects.access import (
        SENSITIVITY_BY_MATRIX_CODE,
        MatrixSensitivityCode,
    )

    assert set(get_args(MatrixSensitivityCode)) == set(SENSITIVITY_BY_MATRIX_CODE)


def test_no_area_or_roles_route_types_an_id_path_param_as_str() -> None:
    """Structural guard: every ``*_id`` path param of these two routers is ``uuid.UUID``.

    The parametrized test above only covers the routes it lists; a NEW route
    added with ``area_id: str`` would not be in that list. This one walks the
    real routing table, so it catches it.
    """
    from fastapi.routing import APIRoute

    modules = {"mobeats_kb.api.routers.areas", "mobeats_kb.api.routers.roles_permissions"}
    checked: list[str] = []
    offenders: list[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or route.endpoint.__module__ not in modules:
            continue
        for field in route.dependant.path_params:
            if not field.name.endswith("_id"):
                continue
            checked.append(f"{route.path}:{field.name}")
            if field.field_info.annotation is not uuid.UUID:
                offenders.append(f"{sorted(route.methods)} {route.path}:{field.name}")
    assert offenders == [], f"id path params still typed as non-UUID: {offenders}"
    # Guard against a vacuous pass (the walk found nothing to check).
    assert len(checked) >= 13, checked


# ---------------------------------------------------------------------------
# lote-chico-rutas-y-errores, U2/U3 — an IntegrityError at INSERT is mapped by
# SQLSTATE and constraint NAME, never wholesale
# ---------------------------------------------------------------------------


class _FakeDbError(Exception):
    """Stands in for asyncpg's error: carries ``sqlstate`` and ``constraint_name``."""

    def __init__(self, sqlstate: str, constraint_name: str | None) -> None:
        super().__init__(f"{sqlstate} on {constraint_name}")
        self.sqlstate = sqlstate
        self.constraint_name = constraint_name


class _InsertFailingConnection(_SpyConnection):
    """Serves the SELECTs from the queue, then raises on the first INSERT."""

    def __init__(self, results: list[list[Any]], error: BaseException) -> None:
        super().__init__(results)
        self._error = error

    async def execute(self, statement: Any, parameters: Any = None) -> _FakeResult:
        if str(statement).lstrip().upper().startswith("INSERT"):
            self.executions.append((str(statement), parameters))
            raise self._error
        return await super().execute(statement, parameters)


def _integrity_error(sqlstate: str, constraint: str | None) -> Any:
    from sqlalchemy.exc import IntegrityError

    return IntegrityError("INSERT ...", {}, _FakeDbError(sqlstate, constraint))


_LEVEL_ROW = _Row(id=str(uuid.uuid4()), area_id=_AREA_TECH)
_TARGET_ROW = _Row(id=_AREA_MKT, name="Marketing")

#: (label, method, path, body, the SELECT rows served before the INSERT, the
#: foreign keys whose violation means "a referenced row vanished").
_GRANT_WRITES: list[tuple[str, str, str, dict[str, Any], list[list[Any]], tuple[str, ...]]] = [
    (
        "level-content-access",
        "PUT",
        f"/areas/{_AREA_TECH}/levels/1/content-access/{_AREA_MKT}/P",
        {"granted": True},
        [[_LEVEL_ROW], [_TARGET_ROW]],
        (
            "level_area_access_area_id_org_id_fkey",
            "level_area_access_subject_level_id_org_id_fkey",
        ),
    ),
    (
        "admin-content-access",
        "PUT",
        f"/admin/content-access/{_AREA_MKT}/P",
        {"granted": True},
        [[_TARGET_ROW]],
        ("level_area_access_area_id_org_id_fkey",),
    ),
    (
        "level-platform-permissions",
        "PUT",
        f"/areas/{_AREA_TECH}/levels/1/platform-permissions",
        _PLATFORM_BODY,
        [[_LEVEL_ROW]],
        ("platform_permission_grants_subject_level_id_org_id_fkey",),
    ),
]


def _send_with_failing_insert(
    write: tuple[str, str, str, dict[str, Any], list[list[Any]], tuple[str, ...]],
    error: BaseException,
    permission: str = "configurar_roles_y_permisos",
) -> Any:
    from mobeats_kb.api.dependencies import get_sessionmaker

    _label, method, path, body, rows, _constraints = write
    _override(admin_permissions=(permission,))
    spy = _InsertFailingConnection(rows, error)
    app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)
    client = TestClient(app, raise_server_exceptions=False)
    return client.request(method, path, json=body, headers=_BEARER)


def _grant_write_ids(write: tuple[Any, ...]) -> str:
    return str(write[0])


@pytest.mark.parametrize("write", _GRANT_WRITES, ids=_grant_write_ids)
def test_put_grant_maps_a_vanished_reference_to_404(write: tuple[Any, ...]) -> None:
    """spec api-endpoints §una-escritura-de-grants-en-carrera-con-el-borrado-del-area-es-404.

    Every allowlisted foreign key of the route is exercised, so dropping one
    name from the allowlist turns its row red.
    """
    try:
        for constraint in write[5]:
            resp = _send_with_failing_insert(write, _integrity_error("23503", constraint))
            assert resp.status_code == 404, f"{constraint}: {resp.status_code} {resp.text}"
            assert _PROBLEM_CT in resp.headers.get("content-type", "")
            assert "fkey" not in resp.text, "the constraint name never reaches the client"
    finally:
        _cleanup()


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(("23505", "level_area_access_level_uq"), id="unique-violation"),
        pytest.param(("23503", "some_other_table_fkey"), id="unlisted-foreign-key"),
        pytest.param(("23503", None), id="foreign-key-without-a-name"),
        pytest.param(("23514", "level_area_access_subject_shape"), id="check-violation"),
    ],
)
@pytest.mark.parametrize("write", _GRANT_WRITES, ids=_grant_write_ids)
def test_put_content_access_reraises_a_non_foreign_key_integrity_error(
    write: tuple[Any, ...], error: tuple[str, str | None]
) -> None:
    """Only a vanished reference is a 404. Anything else stays a legitimate 500:
    a blanket ``except IntegrityError`` would dress an unforeseen defect up as
    "not found" -- the same lie ``create_subarea`` told with its 409.

    The name covers the platform-permissions write too: same helper, same rule.
    """
    try:
        resp = _send_with_failing_insert(write, _integrity_error(*error))
        assert resp.status_code == 500, f"{error}: {resp.status_code} {resp.text}"
    finally:
        _cleanup()


_CREATE_SUBAREA: tuple[str, str, str, dict[str, Any], list[list[Any]], tuple[str, ...]] = (
    "create-subarea",
    "POST",
    f"/areas/{_AREA_TECH}/subareas",
    {"name": "Nueva"},
    [[_Row(id=_AREA_TECH, name="Tecnologia")]],
    ("subareas_area_id_org_id_fkey",),
)


def test_create_subarea_duplicate_name_is_409() -> None:
    """spec api-endpoints §subareas-crud-sin-impacto-de-acceso: 23505 is the name clash."""
    try:
        resp = _send_with_failing_insert(
            _CREATE_SUBAREA,
            _integrity_error("23505", "subareas_org_id_area_id_name_key"),
            permission="crear_editar_subareas",
        )
        assert resp.status_code == 409, resp.text
    finally:
        _cleanup()


def test_create_subarea_racing_an_area_delete_is_404_not_409() -> None:
    """The Area vanished between the SELECT and the INSERT: that is not a name
    clash, and a 409 "a subarea with this name already exists" would send the
    Admin looking for a duplicate that does not exist."""
    try:
        resp = _send_with_failing_insert(
            _CREATE_SUBAREA,
            _integrity_error("23503", "subareas_area_id_org_id_fkey"),
            permission="crear_editar_subareas",
        )
        assert resp.status_code == 404, resp.text
    finally:
        _cleanup()


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(("23503", "subareas_org_id_fkey"), id="unlisted-foreign-key"),
        pytest.param(("23514", "some_check"), id="check-violation"),
    ],
)
def test_create_subarea_reraises_any_other_integrity_error(error: tuple[str, str]) -> None:
    try:
        resp = _send_with_failing_insert(
            _CREATE_SUBAREA, _integrity_error(*error), permission="crear_editar_subareas"
        )
        assert resp.status_code == 500, resp.text
    finally:
        _cleanup()
