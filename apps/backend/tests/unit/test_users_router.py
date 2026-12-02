"""Unit tests: the three ``/users`` routes (design §7 S3/S3b, tasks.md 5.3/5.4).

Spec: api-endpoints
  §get-users-gestion-de-org-admin
  §get-users-directory-solo-autenticado-sin-datos-sensibles
  §post-users-crea-usuario-pending-con-rol

Precedent for this file's shape: ``tests/unit/test_conversations_endpoint.py`` —
a mocked sessionmaker returns canned rows, so the authorization boundary and the
response contract are verified with NO Docker and NO testcontainers.

STRICT TDD: written FIRST (RED) — ``api/schemas/users.py``, ``api/routers/users.py``
and the ``include_router`` line did not exist before task 5.3.

R10, THE POINT OF THIS FILE'S DIRECTORY TEST
---------------------------------------------
``test_get_users_directory_payload_omits_role_status_idp_subject`` asserts on
ABSENT KEYS in the raw JSON body, not on any value being correct. A model that
merely fails to POPULATE a field can still declare it (`"role": null`), which
would still leak the shape. Reading ``resp.json()`` and checking key ABSENCE is
what actually verifies R10.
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
_VIEWER_ID = str(uuid.uuid4())
_USER_A_ID = str(uuid.uuid4())
_USER_B_ID = str(uuid.uuid4())

_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
_PROBLEM_CT = "application/problem+json"
#: El permiso de administracion que los dos endpoints de gestion exigen.
_MANAGE_USERS = "crear_editar_desactivar_usuarios"
#: El permiso que gatea la asignacion de sujeto a una fila YA existente.
_ASSIGN_SUBJECT = "asignar_area_subarea_nivel"
#: Un sujeto Area+Nivel de prueba, para el alta de un Miembro.
_AREA_ID = str(uuid.uuid4())
_SUBAREA_ID = str(uuid.uuid4())
_LEVEL_ID = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Fake connection + sessionmaker — same shape as test_conversations_endpoint.py
# ---------------------------------------------------------------------------


class _FakeResult:
    """Canned result supporting both ``.all()`` and ``.first()`` (SQLAlchemy
    Result API — the same two methods ``api/routers/users.py`` calls).
    """

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any:
        return self._rows[0] if self._rows else None


class _Row:
    """Attribute-accessible row — ``api/routers/users.py`` reads ``row.id`` etc.,
    not tuple indexing (SQLAlchemy ``Row`` objects support both; a plain tuple
    would not support attribute access at all).
    """

    def __init__(self, **fields: Any) -> None:
        self.__dict__.update(fields)


class _SpyConnection:
    """Records every statement; canned results are consumed by BUSINESS
    statements only (``set_config`` calls consume nothing from the queue —
    same reasoning as ``test_conversations_endpoint.py``'s ``_SpyConnection``).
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
    """Wrap the spy in the ``async with sm() as session: async with session.begin():`` shape."""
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


def _claims(*, sub: str) -> Claims:
    return Claims(
        sub=sub,
        org_id=_ORG_ID,
        project_ids=(),
        roles={},
        jti="jti-users",
        exp=9_999_999_999,
    )


class _SubjectResolver:
    """``get_identity_resolver`` override that returns a fixed ``AccessProfile``.

    PR2b: era ``_OrgRoleResolver`` y fijaba un ``org_role`` (el rol del grant de
    alcance ``org``, de ``role_grants``). Los dos endpoints de gestion autorizan
    ahora contra el sujeto resuelto, asi que el doble fija ``is_admin`` y el
    conjunto de permisos de administracion.

    No es un renombre del parametro: el eje viejo era UN valor ordenado por
    usuario, el nuevo es un booleano de tipo de sujeto MAS un conjunto disperso.
    "Insuficiente" dejo de significar "un tier mas abajo" y pasa a significar
    "esa clave no esta en el conjunto", que es lo que hace falsificable al test
    negativo de abajo.
    """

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
            email="users-router@test.invalid",
            display_name="Users Router Test",
            access=AccessProfile(
                is_admin=self._is_admin,
                admin_permissions=self._admin_permissions,
            ),
        )


def _override(
    *,
    sub: str,
    is_admin: bool,
    admin_permissions: tuple[str, ...] = (_MANAGE_USERS, _ASSIGN_SUBJECT),
) -> None:
    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = _claims(sub=sub)
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: _SubjectResolver(
        user_id=sub, is_admin=is_admin, admin_permissions=admin_permissions
    )


def _cleanup() -> None:
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /users — admin management listing
# ---------------------------------------------------------------------------


def test_get_users_management_without_permission_returns_403() -> None:
    """spec api-endpoints §get-users-gestion-de-org-admin: viewer no puede listar.

    No ``get_rbac_service`` override here on purpose: the REAL
    ``RbacService.authorize_org`` is pure logic (no I/O) and is exactly what
    this test wants to exercise — un sujeto que NO es Admin es rechazado por la
    disyuncion de sujetos aunque la clave estuviera en su conjunto, que es por
    lo que la tupla de permisos va POBLADA aca.
    """
    _override(sub=_VIEWER_ID, is_admin=False, admin_permissions=(_MANAGE_USERS,))
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users", headers=_BEARER)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert set(resp.json().keys()) == _RFC7807_KEYS
    finally:
        _cleanup()


def _management_row(**overrides: Any) -> _Row:
    """Una fila de ``_LIST_USERS_SQL``, con TODAS sus columnas.

    Escrita una vez y no inline en cada test: la consulta trae doce columnas y
    ``_subject_of`` las lee por atributo DIRECTO (sin ``getattr(..., None)``, a
    proposito). Un test que se olvide una revienta con ``AttributeError``, que
    es lo correcto pero ilegible si pasa en cinco lugares.
    """
    fields: dict[str, Any] = {
        "id": _USER_A_ID,
        "email": "a@example.com",
        "display_name": "a",
        "status": "active",
        "is_admin": False,
        "level_id": None,
        "level_number": None,
        "level_alias": None,
        "subarea_id": None,
        "subarea_name": None,
        "area_id": None,
        "area_name": None,
        "invitation_last_sent_at": None,
        "invitation_recent_sends": [],
        "invitation_last_error": None,
    }
    fields.update(overrides)
    return _Row(**fields)


@pytest.mark.parametrize("enabled", [False, True])
def test_get_users_reports_invitations_enabled_from_the_flag(enabled: bool) -> None:
    """spec api-endpoints §Scenario: la respuesta informa si el envío está habilitado.

    The EFFECTIVE flag is the composed mailer's ``enabled``: it is what decides
    whether ``POST /users`` sends, so the UI must offer "Reenviar" exactly when
    the backend would send. The mailer is overridden like every test of B2b.
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_invitation_mailer, get_sessionmaker

        spy = _SpyConnection([[_management_row(status="pending")]])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)
        app.dependency_overrides[get_invitation_mailer] = lambda: FakeInvitationMailer(
            enabled=enabled
        )

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        assert resp.json().get("invitations_enabled", "<missing>") is enabled, resp.json()
    finally:
        _cleanup()


def test_get_users_management_returns_subject_and_status() -> None:
    """spec api-endpoints §get-users-gestion-de-org-admin.

    REESCRITO Y RENOMBRADO desde
    ``test_get_users_management_admin_returns_role_and_status``: el payload ya
    no lleva ``role`` (el enum se retiro) sino el SUJETO de cada usuario.

    Los dos usuarios del caso son los dos tipos de sujeto que existen, para que
    la asercion distinga entre ellos en vez de comprobar que "hay algo": un
    Miembro con su Area/Sub-area/Nivel, y un administrador cuyos cinco campos de
    area MUST venir en ``null``.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        user_rows = [
            _management_row(
                id=_USER_A_ID,
                email="a@example.com",
                display_name="a",
                status="active",
                is_admin=False,
                level_id=_LEVEL_ID,
                level_number=2,
                level_alias="Jefatura",
                subarea_id=_SUBAREA_ID,
                subarea_name="Plataforma",
                area_id=_AREA_ID,
                area_name="Tecnologia",
            ),
            _management_row(
                id=_USER_B_ID,
                email="b@example.com",
                display_name="b",
                status="pending",
                is_admin=True,
            ),
        ]
        spy = _SpyConnection([user_rows])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert len(body["users"]) == 2
        by_id = {item["id"]: item for item in body["users"]}

        # El enum retirado MUST NOT reaparecer en el payload. Asercion sobre
        # claves AUSENTES, no solo sobre las presentes: un modelo que declare
        # `role: null` seguiria transportando el campo.
        for item in body["users"]:
            assert "role" not in item, f"el campo `role` se retiro del contrato: {item!r}"
            assert "grants" not in item, f"el campo `grants` se retiro del contrato: {item!r}"
            assert "status" in item

        member = by_id[_USER_A_ID]
        assert member["status"] == "active"
        assert member["subject"] == {
            "is_admin": False,
            "area_id": _AREA_ID,
            "area_name": "Tecnologia",
            "subarea_id": _SUBAREA_ID,
            "subarea_name": "Plataforma",
            "level_id": _LEVEL_ID,
            "level_number": 2,
            "level_alias": "Jefatura",
        }

        administrator = by_id[_USER_B_ID]
        assert administrator["status"] == "pending"
        assert administrator["subject"]["is_admin"] is True
        # Los cinco campos de area en null, no ausentes ni con residuos: un
        # administrador no es de un area, y devolver una Sub-area residual
        # afirmaria que si.
        for field in ("area_id", "area_name", "subarea_id", "subarea_name", "level_id"):
            assert administrator["subject"][field] is None, field
    finally:
        _cleanup()


def test_get_users_management_shows_a_user_without_a_subject_instead_of_hiding_it() -> None:
    """Un usuario SIN sujeto asignado MUST aparecer en el listado de gestion.

    Es el estado normal de un alta self-service (PR2a cerro su fail-open: no
    recibe ningun acceso hasta que un Admin le asigna Area y Nivel), y es
    exactamente la fila sobre la que el Admin tiene que actuar. Con un INNER
    JOIN en vez de LEFT, esa fila DESAPARECE del listado: el usuario existe, no
    puede entrar a nada, y el unico que podria arreglarlo no lo ve. Ningun
    contador de filas atraparia eso — la lista simplemente seria mas corta.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[_management_row(id=_USER_A_ID, status="pending")]])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        subject = resp.json()["users"][0]["subject"]
        assert subject["is_admin"] is False
        assert subject["level_id"] is None
        assert subject["area_id"] is None
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# POST /users — create pending user + grant
# ---------------------------------------------------------------------------


def _member_body(**overrides: Any) -> dict[str, Any]:
    """Cuerpo valido de alta de un Miembro (UC-R1), para mutar campo por campo."""
    body: dict[str, Any] = {
        "first_name": "Nueva",
        "last_name": "Persona",
        "email": "new.person@example.com",
        "is_admin": False,
        "area_id": _AREA_ID,
        "subarea_id": _SUBAREA_ID,
        "level_id": _LEVEL_ID,
    }
    body.update(overrides)
    return body


def _coherence_row(**overrides: Any) -> _Row:
    """La fila de ``_SUBJECT_COHERENCE_SQL`` con Nivel y Sub-area de la MISMA area.

    Mutable campo por campo porque la consulta paso a ``LEFT JOIN subareas``: la
    MISMA fila con ``subarea_area_id``/``subarea_name`` en ``None`` es lo que
    Postgres devuelve cuando el cuerpo NO trae Sub-area **y tambien** cuando
    trae una que no existe. Los dos casos se distinguen por el cuerpo, no por la
    fila, y cada uno tiene su test.
    """
    fields: dict[str, Any] = {
        "level_area_id": _AREA_ID,
        "level_number": 2,
        "level_alias": "Jefatura",
        "subarea_area_id": _AREA_ID,
        "subarea_name": "Plataforma",
        "area_name": "Tecnologia",
    }
    fields.update(overrides)
    return _Row(**fields)


def test_post_users_creates_pending_user_with_grant() -> None:
    """spec api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin.

    REESCRITO conservando el nombre (el delta lo pide asi): el alta ya no crea
    un grant en ``role_grants`` — el sujeto son columnas de ``users``— pero la
    propiedad que el nombre promete, "crea el usuario pending con su sujeto",
    sobrevive intacta.

    NEVER 'active' at creation — asserted directly on the response body.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        # 1) la verificacion de coherencia del sujeto, 2) el pre-check de email
        # (vacio = no existe), 3) el INSERT, que no devuelve nada leido.
        spy = _SpyConnection([[_coherence_row()], [], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_member_body(), headers=_BEARER)
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert body["status"] == "pending", "a freshly created user MUST NEVER be 'active'"
        assert body["email"] == "new.person@example.com"
        assert "role" not in body, "el enum retirado MUST NOT volver en la respuesta"
        # `display_name` se DERIVA de nombre + apellido, ya no del local-part
        # del email: con los dos nombres a la vista, saludar con el usuario de
        # correo seria peor.
        assert body["display_name"] == "Nueva Persona"
        assert body["subject"] == {
            "is_admin": False,
            "area_id": _AREA_ID,
            "area_name": "Tecnologia",
            "subarea_id": _SUBAREA_ID,
            "subarea_name": "Plataforma",
            "level_id": _LEVEL_ID,
            "level_number": 2,
            "level_alias": "Jefatura",
        }

        insert_statements = [
            sql
            for sql, _ in spy.executions
            if "INSERT INTO users" in sql or "INSERT INTO role_grants" in sql
        ]
        assert len(insert_statements) == 1, (
            "MUST insert exactly ONE row: el sujeto son columnas de `users`, asi que "
            "las dos escrituras que podian divergir se volvieron una"
        )
        assert "INSERT INTO role_grants" not in insert_statements[0]

        # Belt-and-suspenders: the response body's "pending" and the SQL
        # literal actually sent to Postgres are two SEPARATE hardcoded
        # strings in the handler — asserting only the response would miss a
        # handler that inserts 'active' while still REPORTING 'pending'.
        users_insert_sql = insert_statements[0]
        assert "'pending'" in users_insert_sql, (
            f"the INSERT itself MUST write status='pending', got: {users_insert_sql!r}"
        )
        assert "'active'" not in users_insert_sql

        # Y el sujeto tiene que VIAJAR al INSERT, no solo a la respuesta.
        _sql, params = next((sql, prm) for sql, prm in spy.executions if "INSERT INTO users" in sql)
        assert params["level_id"] == _LEVEL_ID
        assert params["subarea_id"] == _SUBAREA_ID
        assert params["is_admin"] is False
    finally:
        _cleanup()


def test_post_users_admin_rejects_area_and_level() -> None:
    """spec §Scenario: crear un administrador no acepta Area ni Nivel -> 422.

    "MUST NOT aceptar" y no "ignora": un campo que el servidor recibe y descarta
    en silencio deja al cliente creyendo que configuro algo.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(is_admin=True, subarea_id=None, level_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
    finally:
        _cleanup()


def test_post_users_creates_a_member_without_any_subject() -> None:
    """El sujeto es OPCIONAL en el alta: ni Area, ni Sub-area, ni Nivel -> 201.

    DIVERGENCIA DELIBERADA de UC-R1, declarada como tal en el delta de
    ``api-endpoints``. El documento del cliente dice que sin la marca de
    administrador los tres campos son *"obligatorios"*; se cambio a proposito,
    porque el auto-aprovisionamiento tampoco obliga a asignar Area. Un usuario
    creado sin sujeto queda en el MISMO estado que uno self-service —existe, sin
    acceso, esperando asignacion— y ``PATCH /users/{id}`` es la via de
    asignacion.

    Se asevera que la verificacion de coherencia NO se ejecuta, y no solo que la
    respuesta es 201: correrla con los tres en ``None`` devolveria cero filas y
    convertiria toda alta sin sujeto en 422 — que es EXACTAMENTE el modo de
    falla que tenia la rama de Miembro antes de este cambio (``subareas`` nace
    vacia, asi que el ``JOIN`` daba 0 filas para cualquier cuerpo).
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[], []])  # pre-check de email vacio + INSERT
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(area_id=None, subarea_id=None, level_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
        assert resp.json()["subject"] == {
            "is_admin": False,
            "area_id": None,
            "area_name": None,
            "subarea_id": None,
            "subarea_name": None,
            "level_id": None,
            "level_number": None,
            "level_alias": None,
        }
        assert not [sql for sql, _ in spy.executions if "FROM area_levels" in sql], (
            "un alta SIN sujeto no tiene nada que verificar: correr la consulta "
            "de coherencia con tres NULL la volveria un 422 permanente"
        )
        _sql, params = next((sql, prm) for sql, prm in spy.executions if "INSERT INTO users" in sql)
        assert params["is_admin"] is False
        assert params["level_id"] is None
        assert params["subarea_id"] is None
    finally:
        _cleanup()


def test_post_users_rejects_an_area_without_its_level() -> None:
    """UN eje: viene el Area y falta el Nivel -> 422 nombrando el Nivel.

    Area y Nivel son un PAR: los grants estan keyeados por ``(area, nivel)`` en
    ``level_area_access``, asi que un usuario con Area y sin Nivel no tiene
    NINGUN grant posible — "area sola" no significa nada.

    El cuerpo viola UN solo eje (no lleva Sub-area, que es opcional). Con un
    cuerpo que violara dos, relajar la validacion del par lo rescataria la otra
    guarda y la mutacion moriria en el lugar equivocado.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(subarea_id=None, level_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert "missing: level_id" in resp.json()["detail"], (
            "el 422 MUST nombrar el CAMPO que falta, no solo la palabra 'level': "
            "los dos mensajes del par contienen 'area' y 'level', asi que "
            "aseverar la palabra no distingue un mensaje intercambiado. got: "
            f"{resp.json()['detail']!r}"
        )
    finally:
        _cleanup()


def test_post_users_rejects_a_level_without_its_area() -> None:
    """El eje espejo: viene el Nivel y falta el Area -> 422 nombrando el Area.

    Separado del anterior a proposito: una validacion que solo mirara
    ``level_id is None`` pasaria este caso y dejaria el eje del Area sin cubrir.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(subarea_id=None, area_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert "missing: area_id" in resp.json()["detail"], (
            "el eje espejo del anterior, aseverado sobre el CAMPO y no sobre la "
            f"palabra, por la misma razon. got: {resp.json()['detail']!r}"
        )
    finally:
        _cleanup()


def test_post_users_creates_a_member_with_the_pair_and_no_subarea() -> None:
    """La Sub-area es OPCIONAL: el par completo sin Sub-area -> 201.

    El requerimiento la declara informativa y no filtrante (§1), asi que no
    condiciona ningun acceso. La consulta de coherencia paso a ``LEFT JOIN
    subareas``: sin Sub-area la fila vuelve con esas dos columnas en ``None`` y
    el sujeto se resuelve igual.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[_coherence_row(subarea_area_id=None, subarea_name=None)], [], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_member_body(subarea_id=None), headers=_BEARER)
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
        assert resp.json()["subject"] == {
            "is_admin": False,
            "area_id": _AREA_ID,
            "area_name": "Tecnologia",
            "subarea_id": None,
            "subarea_name": None,
            "level_id": _LEVEL_ID,
            "level_number": 2,
            "level_alias": "Jefatura",
        }
        _sql, params = next((sql, prm) for sql, prm in spy.executions if "INSERT INTO users" in sql)
        assert params["subarea_id"] is None
        assert params["level_id"] == _LEVEL_ID
    finally:
        _cleanup()


def test_post_users_rejects_a_subarea_without_the_area_and_level_pair() -> None:
    """Sub-area sola, sin el par -> 422.

    "Opcional" significa que se puede OMITIR, no que se pueda mandar sola. Una
    fila con Sub-area y sin Nivel DERIVA un Area en ``GET /users``
    (``COALESCE(lv.area_id, sa.area_id)``, ``_LIST_USERS_SQL``), asi que
    quedaria mostrando el nombre de un Area para alguien que no tiene ni un
    grant: una etiqueta que promete un acceso inexistente. Y la coherencia
    cross-area no se podria verificar, porque no hay Area declarada contra la
    cual comparar.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(area_id=None, level_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert "missing: area_id, level_id" in resp.json()["detail"], (
            "el 422 MUST nombrar los DOS campos que faltan, porque la Sub-area "
            f"sola no alcanza para ninguno. got: {resp.json()['detail']!r}"
        )
    finally:
        _cleanup()


def test_post_users_rejects_a_subarea_that_does_not_exist_with_422_not_500() -> None:
    """El cuerpo declara una Sub-area y el ``LEFT JOIN`` no la encuentra -> 422.

    Este es el eje que el ``LEFT JOIN`` podria TAPAR: con ``JOIN``, un
    ``subarea_id`` inexistente daba 0 filas y caia en la rama de "alguno de los
    ids no existe"; con ``LEFT JOIN`` la fila VUELVE, con las dos columnas de
    Sub-area en ``None``. Si el handler no distinguiera "no la pedi" de "la pedi
    y no existe", aceptaria un id inventado y lo mandaria al INSERT, donde
    saldria como violacion de FK — un 500 por un cuerpo malo.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[_coherence_row(subarea_area_id=None, subarea_name=None)]])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_member_body(), headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert resp.status_code != 500
        assert not [sql for sql, _ in spy.executions if "INSERT INTO users" in sql]
    finally:
        _cleanup()


def test_post_users_rejects_a_level_and_subarea_from_different_areas() -> None:
    """El Nivel y la Sub-area MUST pertenecer a la Area declarada -> 422.

    NINGUNA constraint cubre esto: ``area_levels`` y ``subareas`` apuntan a
    ``areas`` por separado, y las FKs compuestas solo garantizan la
    organizacion. Sin esta verificacion, un alta con el Nivel 2 de Tecnologia y
    la Sub-area de Marketing se acepta y queda una fila cuyo sujeto no significa
    nada — y despues nadie sabe como interpretarla.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        foreign_area = str(uuid.uuid4())
        incoherent = _Row(
            level_area_id=_AREA_ID,
            level_number=2,
            level_alias=None,
            subarea_area_id=foreign_area,  # la Sub-area es de OTRA area
            subarea_name="Otra",
            area_name="Tecnologia",
        )
        spy = _SpyConnection([[incoherent]])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_member_body(), headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        # Y NO se escribio nada: la verificacion corre ANTES del INSERT.
        assert not [sql for sql, _ in spy.executions if "INSERT INTO users" in sql]
    finally:
        _cleanup()


def test_post_users_rejects_an_unknown_area_or_level_with_422_not_500() -> None:
    """Cero filas de coherencia = el Area o el Nivel no existen -> 422, no 500.

    RENOMBRADO: antes decia ``level_or_subarea``. Con el ``LEFT JOIN subareas``
    una Sub-area inexistente YA NO produce cero filas —produce una fila con sus
    columnas en ``None``— asi que el nombre viejo afirmaba una cobertura que la
    consulta dejo de tener. Ese eje vive ahora en
    ``test_post_users_rejects_a_subarea_that_does_not_exist_with_422_not_500``.

    422 y no 404: lo que esta mal es el CUERPO. Un 404 sobre ``POST /users``
    diria que el endpoint no existe. Y no 500: sin esta rama, el id inexistente
    llegaria al INSERT y saldria como violacion de FK.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[]])  # la consulta de coherencia no devuelve nada
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_member_body(), headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert resp.status_code != 500
        assert not [sql for sql, _ in spy.executions if "INSERT INTO users" in sql]
    finally:
        _cleanup()


def test_post_users_creates_an_administrator_without_touching_the_subject_query() -> None:
    """Un alta de administrador NO corre la verificacion de coherencia.

    No hay Area, Sub-area ni Nivel que verificar, asi que la consulta no tiene
    sentido. Se asevera que NO se ejecuto —y no solo que la respuesta es 201—
    porque una implementacion que la corriera con tres ``None`` devolveria cero
    filas y convertiria todo alta de administrador en un 422.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[], []])  # pre-check de email vacio + INSERT
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(is_admin=True, area_id=None, subarea_id=None, level_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
        assert resp.json()["subject"] == {
            "is_admin": True,
            "area_id": None,
            "area_name": None,
            "subarea_id": None,
            "subarea_name": None,
            "level_id": None,
            "level_number": None,
            "level_alias": None,
        }
        assert not [sql for sql, _ in spy.executions if "FROM area_levels" in sql], (
            "un alta de administrador NO debe consultar la coherencia del sujeto"
        )
        _sql, params = next((sql, prm) for sql, prm in spy.executions if "INSERT INTO users" in sql)
        assert params["is_admin"] is True
        assert params["level_id"] is None
    finally:
        _cleanup()


def test_post_users_duplicate_email_returns_409_not_500() -> None:
    """spec §post-users-crea-usuario-pending-con-area-y-nivel-o-admin: email existente → 409."""
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        # Coherencia OK primero, y recien despues el pre-check que encuentra la
        # fila: el orden importa, porque un cuerpo incoherente Y con email
        # duplicado tiene que responder por lo primero que se verifica.
        spy = _SpyConnection([[_coherence_row()], [_Row(id=_USER_A_ID)]])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_member_body(email="dup@example.com"), headers=_BEARER)
        assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert resp.status_code != 500
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# POST /users — the email must belong to a Workspace domain (usuarios-invitacion-y-borrado D6)
# ---------------------------------------------------------------------------


def _with_workspace_domains(raw: str) -> None:
    """Override ``get_settings`` with ``google_workspace_hd=raw`` (the comma list the
    operator writes); every consumer reads the FILTERED ``google_workspace_hds``."""
    from mobeats_kb.api.settings import get_settings

    settings = get_settings().model_copy(update={"google_workspace_hd": raw})
    app.dependency_overrides[get_settings] = lambda: settings


def test_post_users_rejects_an_email_outside_the_workspace_domains_with_sorted_domains() -> None:
    """spec api-endpoints §Scenario: un email fuera de los dominios del Workspace es 422
    con los dominios ordenados.

    The check runs BEFORE the database: the sessionmaker fails if opened, so a
    rejection that wrote (or even read) anything would be a 500 here.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        _with_workspace_domains("tekiio.com.ar, tekiio.com")
        must_not_open = MagicMock(side_effect=AssertionError("the route opened a session"))
        app.dependency_overrides[get_sessionmaker] = lambda: must_not_open

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_member_body(email="persona@gmail.com"), headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        body = resp.json()
        assert body["code"] == "email_domain_not_allowed", body
        assert body["allowed_domains"] == ["tekiio.com", "tekiio.com.ar"], body
        assert "persona@gmail.com" not in resp.text
        must_not_open.assert_not_called()
    finally:
        _cleanup()


def test_post_users_accepts_any_domain_when_the_workspace_domains_are_empty() -> None:
    """spec api-endpoints §Scenario: sin dominios configurados no hay restricción.

    ``google_workspace_hd`` of only separators filters to an EMPTY tuple — the
    Keycloak-local state — and MUST restrict nothing, exactly like the login.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        _with_workspace_domains(" , ")
        # Sin sujeto: solo el pre-check de email (vacio) y el INSERT.
        spy = _SpyConnection([[], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(
                email="persona@cualquiera.org", area_id=None, subarea_id=None, level_id=None
            ),
            headers=_BEARER,
        )
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
        assert any("INSERT INTO users" in sql for sql in spy.statements)
    finally:
        _cleanup()


def test_post_users_accepts_an_email_of_a_workspace_domain_in_any_case() -> None:
    """Control for the rejection above: the SAME override, an allowed domain written
    in another case, reaches the INSERT. Without it the 422 test would also pass
    against a handler that rejected every email."""
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        _with_workspace_domains("tekiio.com.ar,tekiio.com")
        spy = _SpyConnection([[], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users",
            json=_member_body(
                email="Persona@TEKIIO.com.AR", area_id=None, subarea_id=None, level_id=None
            ),
            headers=_BEARER,
        )
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# POST /users — the invitation status (usuarios-invitacion-y-borrado D7)
# ---------------------------------------------------------------------------


def _subjectless_body() -> dict[str, Any]:
    return _member_body(area_id=None, subarea_id=None, level_id=None)


def test_post_users_with_the_flag_off_reports_disabled_and_never_sends() -> None:
    """spec user-invitations §Scenario: con el flag apagado el alta no intenta enviar.

    The fake mailer RECORDS every call to ``send`` even when disabled: an empty
    record proves the route never called it, which is the contract of a
    disabled mailer (callers check ``enabled`` first).
    """
    from tests.support.invitation_doubles import FakeInvitationMailer

    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_invitation_mailer, get_sessionmaker

        mailer = FakeInvitationMailer(enabled=False)
        spy = _SpyConnection([[], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)
        app.dependency_overrides[get_invitation_mailer] = lambda: mailer

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_subjectless_body(), headers=_BEARER)

        assert resp.status_code == 201, resp.text
        assert resp.json().get("invitation") == {"status": "disabled"}, resp.json()
        assert mailer.sent_messages == [], "a disabled mailer MUST NOT be called"
        insert_params = next(prm for sql, prm in spy.executions if "INSERT INTO users" in sql)
        assert insert_params.get("claimed_at", "<missing>") is None, "flag off: no claim"
        assert insert_params.get("recent_sends", "<missing>") == []
    finally:
        _cleanup()


def test_post_users_response_carries_the_invitation_status() -> None:
    """spec api-endpoints §Scenario: el alta informa el estado de la invitación.

    No mailer override: the SHIPPED composition (flag off by default) answers
    ``disabled``, next to every field the response always carried.
    """
    from mobeats_kb.api.dependencies import get_invitation_mailer

    _override(sub=_ADMIN_ID, is_admin=True)
    get_invitation_mailer.cache_clear()
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_subjectless_body(), headers=_BEARER)

        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert set(body) == {"id", "email", "display_name", "status", "subject", "invitation"}
        assert body["invitation"] == {"status": "disabled"}
    finally:
        get_invitation_mailer.cache_clear()
        _cleanup()


def test_post_users_a_database_error_recording_the_failure_still_returns_201() -> None:
    """spec user-invitations §el-envio-es-best-effort-y-ocurre-despues-del-commit:
    "Un error de base al registrar el fallo MUST loguearse y MUST NOT cambiar la
    respuesta". The second session (the short one that records the failure) cannot
    even open; the user exists, so the answer is still 201 ``failed``.
    """
    from mobeats_kb.ports.invitation_mailer_port import InvitationErrorCode, SendOutcome
    from tests.support.invitation_doubles import FakeInvitationMailer

    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_invitation_mailer, get_sessionmaker

        mailer = FakeInvitationMailer(outcome=SendOutcome.failed(InvitationErrorCode.TIMEOUT))
        # 1) the email pre-check, 2) the actor's name, 3) the INSERT.
        spy = _SpyConnection([[], [_Row(display_name="Martín Admin")], []])
        sm = _make_sessionmaker(spy)
        sm.side_effect = [sm.return_value, RuntimeError("database unavailable")]
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        app.dependency_overrides[get_invitation_mailer] = lambda: mailer

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post("/users", json=_subjectless_body(), headers=_BEARER)

        assert resp.status_code == 201, resp.text
        assert resp.json().get("invitation") == {"status": "failed"}, resp.json()
        assert sm.call_count == 2, "the failure MUST have been recorded in a second session"
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# PATCH /users/{user_id} — asignar sujeto a una fila que YA existe
#
# POR QUE ESTE ENDPOINT ES LO QUE DESBLOQUEA LA PANTALLA DE USUARIOS
# -------------------------------------------------------------------
# `POST /users` solo crea filas NUEVAS. Un usuario auto-aprovisionado —el estado
# normal del alta self-service, y ahora tambien el del alta sin sujeto— existe
# sin acceso y NO tenia ninguna via de asignacion: el router declaraba tres
# rutas y ninguna escribia el sujeto de una fila existente. Sin esto, "sin
# sujeto" es un estado del que no se sale por API, con pantalla o sin ella.
# ---------------------------------------------------------------------------


def _target_user_row(**overrides: Any) -> _Row:
    """La fila de ``_SELECT_USER_SQL``: identidad + tipo de sujeto del objetivo."""
    fields: dict[str, Any] = {
        "id": _USER_A_ID,
        "email": "existing.person@example.com",
        "display_name": "Existing Person",
        "status": "active",
        "is_admin": False,
        "invitation_last_sent_at": None,
        "invitation_recent_sends": [],
        "invitation_last_error": None,
    }
    fields.update(overrides)
    return _Row(**fields)


def _assignment_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "area_id": _AREA_ID,
        "subarea_id": _SUBAREA_ID,
        "level_id": _LEVEL_ID,
    }
    body.update(overrides)
    return body


def test_patch_users_without_the_assignment_permission_returns_403() -> None:
    """El permiso que gatea la asignacion es ``asignar_area_subarea_nivel``.

    El sujeto del llamante ES Admin y SI tiene la gestion de usuarios: el unico
    eje que falla es la clave de asignacion. Con un llamante que no fuera Admin,
    el 403 llegaria por la disyuncion de sujetos y este test seria verde sin
    probar el permiso que dice probar.
    """
    _override(sub=_ADMIN_ID, is_admin=True, admin_permissions=(_MANAGE_USERS,))
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(f"/users/{_USER_A_ID}", json=_assignment_body(), headers=_BEARER)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
    finally:
        _cleanup()


def test_patch_users_assigns_the_area_and_level_pair_to_an_existing_user() -> None:
    """El caso que desbloquea a un usuario sin sujeto -> 200 con el sujeto resuelto.

    La respuesta tiene la MISMA forma que una fila de ``GET /users``
    (``UserManagementItem``): un cliente que acaba de asignar y otro que lista
    leen la misma estructura, asi que la pantalla no necesita un segundo
    request ni una segunda forma que pueda divergir.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        # 1) el SELECT del objetivo, 2) la coherencia del sujeto, 3) el UPDATE.
        spy = _SpyConnection([[_target_user_row()], [_coherence_row()], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(f"/users/{_USER_A_ID}", json=_assignment_body(), headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert body["id"] == _USER_A_ID
        assert body["email"] == "existing.person@example.com"
        assert body["status"] == "active", (
            "la asignacion de sujeto MUST NOT tocar el `status`: activar es del "
            "primer login (D6), no de esta via"
        )
        assert body["subject"] == {
            "is_admin": False,
            "area_id": _AREA_ID,
            "area_name": "Tecnologia",
            "subarea_id": _SUBAREA_ID,
            "subarea_name": "Plataforma",
            "level_id": _LEVEL_ID,
            "level_number": 2,
            "level_alias": "Jefatura",
        }

        update_sql, params = next(
            (sql, prm) for sql, prm in spy.executions if "UPDATE users" in sql
        )
        assert params["level_id"] == _LEVEL_ID
        assert params["subarea_id"] == _SUBAREA_ID
        assert params["id"] == _USER_A_ID
        assert "is_admin" not in update_sql, (
            "el tipo de sujeto MUST NOT cambiar por esta via: Admin y Miembro son "
            "mutuamente excluyentes (`NOT (is_admin AND level_id IS NOT NULL)`), y "
            f"la exclusion se sostiene por CONSTRUCCION -- got: {update_sql!r}"
        )
        assert "status" not in update_sql
    finally:
        _cleanup()


def test_patch_users_clears_the_subject_when_the_body_carries_no_ids() -> None:
    """El cuerpo vacio RETIRA el sujeto -> 200 con el sujeto vacio.

    Es la rama "o ninguno" del par, y hace falta: sin ella, una asignacion
    equivocada no se puede revertir por API. Se asevera que la verificacion de
    coherencia NO corre —no hay nada que verificar— y que el UPDATE manda los
    dos ids en ``None`` en vez de saltearse.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[_target_user_row()], []])  # SELECT + UPDATE
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(f"/users/{_USER_A_ID}", json={}, headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        assert resp.json()["subject"] == {
            "is_admin": False,
            "area_id": None,
            "area_name": None,
            "subarea_id": None,
            "subarea_name": None,
            "level_id": None,
            "level_number": None,
            "level_alias": None,
        }
        assert not [sql for sql, _ in spy.executions if "FROM area_levels" in sql]
        _sql, params = next((sql, prm) for sql, prm in spy.executions if "UPDATE users" in sql)
        assert params["level_id"] is None
        assert params["subarea_id"] is None
    finally:
        _cleanup()


def test_patch_users_unknown_user_returns_404_without_writing() -> None:
    """El objetivo no existe (o no es visible bajo RLS) -> 404 y ningun UPDATE.

    404 y no 422: aca lo que no existe es el RECURSO de la URL, no el cuerpo.
    Y "no visible bajo RLS" cae en el mismo 404 a proposito: distinguirlo seria
    un oraculo de existencia cross-tenant.

    LA ASERCION DE NO-VACUIDAD NO ES DECORATIVA. Este test PASABA con la ruta
    todavia inexistente: Starlette responde 404 cuando NINGUNA ruta matchea, asi
    que "404" es indistinguible de "el endpoint no existe" -- otra instancia de
    la clase "un test que pasa por una razon distinta a su nombre". Aseverar que
    el SELECT del objetivo SI se ejecuto es lo que ata el 404 al handler.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[]])  # el SELECT del objetivo no devuelve nada
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(f"/users/{_USER_B_ID}", json=_assignment_body(), headers=_BEARER)
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert [sql for sql, _ in spy.executions if "FROM users" in sql], (
            "el 404 MUST venir del handler y no de la ausencia de la ruta: sin "
            "esta asercion el test es verde con el endpoint sin implementar"
        )
        assert not [sql for sql, _ in spy.executions if "UPDATE users" in sql]
    finally:
        _cleanup()


@pytest.mark.parametrize(
    "bad_id",
    [
        pytest.param("not-a-uuid", id="word"),
        pytest.param("123", id="integer"),
        pytest.param("3f2504e0-4f89-11d3-9a0c-0305e82c330", id="one-char-short"),
    ],
)
def test_patch_users_malformed_user_id_returns_422_without_touching_the_database(
    bad_id: str,
) -> None:
    """Un ``user_id`` que no es UUID MUST dar 422 en el borde, sin llegar a SQL.

    RESILIENCE-002 / RELIABILITY-002 del 4R: tipado como ``str``, el valor
    llegaba a la comparacion contra una columna ``uuid`` y Postgres levantaba
    ``DataError`` -- un 500. El 404 de un UUID valido inexistente no cambia
    (``test_patch_users_unknown_user_returns_404_without_writing``).

    El sessionmaker falla al abrirse: si la validacion ocurriera en SQL, o el
    parametro siguiera siendo ``str``, esto seria un 500.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        must_not_open = MagicMock(side_effect=AssertionError("the route opened a session"))
        app.dependency_overrides[get_sessionmaker] = lambda: must_not_open

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(f"/users/{bad_id}", json=_assignment_body(), headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert "user_id" in resp.json()["detail"], (
            f"el 422 MUST nombrar el parametro del path, no el cuerpo: {resp.text}"
        )
    finally:
        _cleanup()


def test_patch_users_rejects_an_area_without_its_level() -> None:
    """La MISMA coherencia del alta, en la asignacion: par incompleto -> 422.

    UN eje (no lleva Sub-area, que es opcional). Si el alta y la asignacion no
    compartieran el predicado, la divergencia seria que la asignacion aceptara
    una fila que el alta declara imposible.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(
            f"/users/{_USER_A_ID}",
            json=_assignment_body(subarea_id=None, level_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert "missing: level_id" in resp.json()["detail"], (
            f"el 422 MUST nombrar el campo que falta, got: {resp.json()['detail']!r}"
        )
    finally:
        _cleanup()


def test_patch_users_rejects_a_level_without_its_area() -> None:
    """El eje espejo del anterior, por la misma razon que en el alta."""
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(
            f"/users/{_USER_A_ID}",
            json=_assignment_body(subarea_id=None, area_id=None),
            headers=_BEARER,
        )
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert "missing: area_id" in resp.json()["detail"], (
            f"el 422 MUST nombrar el campo que falta, got: {resp.json()['detail']!r}"
        )
    finally:
        _cleanup()


def test_patch_users_rejects_a_subarea_from_another_area() -> None:
    """La coherencia cross-area que NINGUNA constraint cubre, tambien en el PATCH.

    ``area_levels`` y ``subareas`` apuntan a ``areas`` por SEPARADO, asi que un
    Nivel de Tecnologia con una Sub-area de Marketing pasa las dos FKs
    compuestas. PR2b puso esta verificacion en el alta; la asignacion la
    necesita IGUAL, porque el estado que produce es identico.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        foreign_area = str(uuid.uuid4())
        spy = _SpyConnection(
            [
                [_target_user_row()],
                [_coherence_row(subarea_area_id=foreign_area, subarea_name="Otra")],
            ]
        )
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(f"/users/{_USER_A_ID}", json=_assignment_body(), headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert not [sql for sql, _ in spy.executions if "UPDATE users" in sql], (
            "la verificacion corre ANTES del UPDATE: no se escribe nada"
        )
    finally:
        _cleanup()


def test_patch_users_refuses_to_assign_a_subject_to_an_administrator() -> None:
    """El objetivo es un Admin -> 422 y ningun UPDATE.

    Admin y Miembro son tipos de sujeto MUTUAMENTE EXCLUYENTES, y el CHECK
    ``NOT (is_admin AND level_id IS NOT NULL)`` esta en la base: asignarle un
    Nivel a un Admin seria una violacion de constraint, o sea un 500 por algo
    que se puede ver antes. Se responde 422 con la causa, y el cambio de TIPO no
    se ofrece por esta via -- el cuerpo no tiene un campo para pedirlo.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[_target_user_row(is_admin=True)]])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(f"/users/{_USER_A_ID}", json=_assignment_body(), headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert not [sql for sql, _ in spy.executions if "UPDATE users" in sql]
    finally:
        _cleanup()


def test_patch_users_rejects_a_body_that_tries_to_change_the_subject_type() -> None:
    """Un cuerpo con ``is_admin`` -> 422, no ignorado en silencio.

    El modelo de la asignacion declara ``extra="forbid"`` justamente para esto.
    El default de Pydantic es DESCARTAR el campo desconocido, y descartarlo
    dejaria al cliente creyendo que convirtio a alguien en administrador cuando
    el servidor no hizo nada: la peor de las dos respuestas. Es la misma razon
    por la que la rama de administrador del alta rechaza Area/Nivel en vez de
    ignorarlos.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[_target_user_row()], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch(
            f"/users/{_USER_A_ID}",
            json={**_assignment_body(), "is_admin": True},
            headers=_BEARER,
        )
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert not [sql for sql, _ in spy.executions if "UPDATE users" in sql]
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# PUT /users/{user_id}/deactivation — the body is strict (usuarios-invitacion-y-borrado D5)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"deactivated": "true"}, id="string-not-bool"),
        pytest.param({"deactivated": 1}, id="int-not-bool"),
        pytest.param({}, id="missing"),
        pytest.param({"deactivated": True, "status": "active"}, id="extra-field"),
    ],
)
def test_deactivation_body_rejects_non_bool_missing_and_extra_fields(body: dict[str, Any]) -> None:
    """spec api-endpoints §put-users-deactivation-desactiva-y-reactiva, Scenario: el
    cuerpo es estricto.

    ``StrictBool``: a plain ``bool`` coerces ``"true"`` and ``1``, so a client
    sending the wrong JSON type would cut somebody's access by accident. No
    default: ``{}`` MUST NOT mean either state. ``extra="forbid"``: a ``status``
    sent along is a 422, never a field silently dropped. The sessionmaker fails
    if opened, so "no write" is checked, not assumed.

    Control first: a VALID body on the same route reaches the database, so the
    422 below cannot come from a route that does not exist.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        must_not_open = MagicMock(side_effect=AssertionError("the route opened a session"))
        app.dependency_overrides[get_sessionmaker] = lambda: must_not_open
        client = TestClient(app, raise_server_exceptions=False)

        control = client.put(
            f"/users/{_USER_A_ID}/deactivation", json={"deactivated": True}, headers=_BEARER
        )
        assert control.status_code == 500, (
            f"control: a valid body MUST reach the (failing) session, got "
            f"{control.status_code}: {control.text}"
        )
        must_not_open.reset_mock()

        resp = client.put(f"/users/{_USER_A_ID}/deactivation", json=body, headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        must_not_open.assert_not_called()
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# GET /users/directory — recipient picker, authenticated only (R10)
# ---------------------------------------------------------------------------


def test_get_users_directory_any_authenticated_user_returns_200() -> None:
    """spec api-endpoints §get-users-directory-solo-autenticado-sin-datos-sensibles."""
    _override(sub=_VIEWER_ID, is_admin=False)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        rows = [_Row(id=_USER_A_ID, display_name="a", email="a@example.com")]
        spy = _SpyConnection([rows])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users/directory", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    finally:
        _cleanup()


def test_get_users_directory_payload_omits_role_status_idp_subject() -> None:
    """R10: aserción sobre CLAVES AUSENTES, no sobre valores presentes.

    NAMED MUTATION target (5.10, out of this batch's scope but documented
    here): implementing this endpoint by reusing ``UserManagementItem``
    (or any model naming ``role``/``status``/``idp_subject``) instead of the
    narrow ``UserDirectoryItem`` would turn this test red.
    """
    _override(sub=_VIEWER_ID, is_admin=False)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        rows = [_Row(id=_USER_A_ID, display_name="a", email="a@example.com")]
        spy = _SpyConnection([rows])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users/directory", headers=_BEARER)
        assert resp.status_code == 200
        body = resp.json()
        assert body["users"], "fixture must yield at least one item to check its keys"
        for item in body["users"]:
            assert "role" not in item, f"directory item MUST NOT carry 'role': {item!r}"
            assert "status" not in item, f"directory item MUST NOT carry 'status': {item!r}"
            assert "idp_subject" not in item, (
                f"directory item MUST NOT carry 'idp_subject': {item!r}"
            )
            assert set(item.keys()) == {"id", "display_name", "email"}
    finally:
        _cleanup()


def test_delete_users_openapi_summary_does_not_promise_deactivation() -> None:
    """Review READABILITY-001: ``DELETE /users/{user_id}`` deletes ONLY a ``pending``.

    Any other status answers 409 ``user_not_pending`` and writes nothing; the
    deactivation is ``PUT /users/{user_id}/deactivation``. The published summary is
    what a client developer reads, so it MUST NOT promise that the route deactivates.
    """
    operation = app.openapi()["paths"]["/users/{user_id}"]["delete"]
    summary = operation["summary"]

    assert "deactivat" not in summary.lower(), summary
    assert "pending" in summary and "user_not_pending" in summary, summary


# ---------------------------------------------------------------------------
# PUT /users/{user_id}/display-name — the body (edit-user-display-name)
# POST /users — the derived display_name is capped at the same limit
# ---------------------------------------------------------------------------


def test_display_name_request_strips_before_validating_the_length() -> None:
    """spec api-endpoints §put-users-display-name-edita-el-nombre-de-un-usuario,
    Scenario: el valor se recorta antes de medir su longitud.

    The 200 characters surrounded by spaces is the case that tells the two orders
    apart: measured BEFORE the strip it is 204 characters and a 422; measured
    after, it is exactly the limit. Inner spaces are kept.
    """
    from pydantic import ValidationError

    from mobeats_kb.api.schemas.users import DISPLAY_NAME_MAX_LENGTH, RenameUserRequest

    assert DISPLAY_NAME_MAX_LENGTH == 200

    assert RenameUserRequest(display_name="  Ana  Pérez  ").display_name == "Ana  Pérez"

    at_the_limit = RenameUserRequest(display_name="  " + "a" * 200 + "  ").display_name
    assert at_the_limit == "a" * 200

    with pytest.raises(ValidationError):
        RenameUserRequest(display_name="a" * 201)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({}, id="missing"),
        pytest.param({"display_name": "   "}, id="blank"),
        pytest.param({"display_name": 5}, id="int-not-string"),
        pytest.param({"display_name": None}, id="null"),
        pytest.param({"display_name": "Ana", "email": "x@tekiio.com"}, id="extra-field"),
    ],
)
def test_display_name_request_rejects_missing_blank_non_string_and_extra_fields(
    body: dict[str, Any],
) -> None:
    """spec api-endpoints §put-users-display-name-edita-el-nombre-de-un-usuario,
    Scenario: el cuerpo es estricto.

    ``extra="forbid"``: an ``email`` sent along is a 422, never a field silently
    dropped while the client believes it changed it. A non-string is rejected, not
    coerced (``5`` MUST NOT become ``"5"``). The sessionmaker fails if opened, so
    "no write" is checked, not assumed.

    Control first: a VALID body on the same route reaches the database, so the 422
    below cannot come from a route that does not exist.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        must_not_open = MagicMock(side_effect=AssertionError("the route opened a session"))
        app.dependency_overrides[get_sessionmaker] = lambda: must_not_open
        client = TestClient(app, raise_server_exceptions=False)

        control = client.put(
            f"/users/{_USER_A_ID}/display-name", json={"display_name": "Ana"}, headers=_BEARER
        )
        assert control.status_code == 500, (
            f"control: a valid body MUST reach the (failing) session, got "
            f"{control.status_code}: {control.text}"
        )
        must_not_open.reset_mock()

        resp = client.put(f"/users/{_USER_A_ID}/display-name", json=body, headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert "code" not in resp.json(), "a shape rejection carries no `code`"
        must_not_open.assert_not_called()
    finally:
        _cleanup()


def test_post_users_caps_the_derived_display_name_at_200_characters() -> None:
    """spec api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin,
    Scenario: el nombre derivado del alta tiene tope de 200 caracteres.

    The DERIVED value is what is measured — ``first.strip() + " " + last.strip()``
    — not each field: 100 + 1 + 99 is exactly the limit, and the surrounding
    spaces of each field do not count. One more character is a 422 that names
    both fields, carries no ``code`` and never opens the database.
    """
    _override(sub=_ADMIN_ID, is_admin=True)
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        spy = _SpyConnection([[], []])  # pre-check de email vacio + INSERT
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)
        client = TestClient(app, raise_server_exceptions=False)

        first, last = "a" * 100, "b" * 99
        resp = client.post(
            "/users",
            json=_member_body(
                first_name=f"  {first}  ",
                last_name=f"  {last}  ",
                is_admin=True,
                area_id=None,
                subarea_id=None,
                level_id=None,
            ),
            headers=_BEARER,
        )
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
        assert resp.json()["display_name"] == f"{first} {last}"
        assert len(resp.json()["display_name"]) == 200

        must_not_open = MagicMock(side_effect=AssertionError("the route opened a session"))
        app.dependency_overrides[get_sessionmaker] = lambda: must_not_open
        too_long = client.post(
            "/users",
            json=_member_body(
                first_name=first + "a",
                last_name=last,
                email="other.person@example.com",
                is_admin=True,
                area_id=None,
                subarea_id=None,
                level_id=None,
            ),
            headers=_BEARER,
        )
        assert too_long.status_code == 422, (
            f"Expected 422, got {too_long.status_code}: {too_long.text}"
        )
        assert _PROBLEM_CT in too_long.headers.get("content-type", "")
        problem = too_long.json()
        assert "code" not in problem, "a shape rejection carries no `code`"
        assert "first_name" in problem["detail"] and "last_name" in problem["detail"], problem
        must_not_open.assert_not_called()
    finally:
        _cleanup()
