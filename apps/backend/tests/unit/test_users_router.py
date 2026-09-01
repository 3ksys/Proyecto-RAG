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

from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.main import app
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import ResolvedIdentity

_BEARER = {"Authorization": "Bearer some.valid.token"}
_ORG_ID = str(uuid.uuid4())
_ADMIN_ID = str(uuid.uuid4())
_VIEWER_ID = str(uuid.uuid4())
_USER_A_ID = str(uuid.uuid4())
_USER_B_ID = str(uuid.uuid4())

_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
_PROBLEM_CT = "application/problem+json"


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


class _OrgRoleResolver:
    """``get_identity_resolver`` override that returns a fixed ``org_role``.

    Unlike ``make_identity_override``'s passthrough (which never sets
    ``org_role``), this is what lets these tests exercise ``require_org()``
    with an actual org-scoped grant.
    """

    def __init__(self, *, user_id: str, org_role: str | None) -> None:
        self._user_id = user_id
        self._org_role = org_role

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=_ORG_ID,
            status="active",
            project_ids=(),
            roles={},
            email="users-router@test.invalid",
            display_name="Users Router Test",
            org_role=self._org_role,
        )


def _override(*, sub: str, org_role: str | None) -> None:
    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = _claims(sub=sub)
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: _OrgRoleResolver(
        user_id=sub, org_role=org_role
    )


def _cleanup() -> None:
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# GET /users — admin management listing
# ---------------------------------------------------------------------------


def test_get_users_management_viewer_returns_403() -> None:
    """spec api-endpoints §get-users-gestion-de-org-admin: viewer no puede listar.

    No ``get_rbac_service`` override here on purpose: the REAL
    ``RbacService.authorize_org`` is pure logic (no I/O) and is exactly what
    this test wants to exercise — org_role=None maps to Role.NONE, which has
    no ADMIN permission.
    """
    _override(sub=_VIEWER_ID, org_role=None)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users", headers=_BEARER)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert set(resp.json().keys()) == _RFC7807_KEYS
    finally:
        _cleanup()


def test_get_users_management_admin_returns_role_and_status() -> None:
    """spec api-endpoints §get-users-gestion-de-org-admin: org_admin ve role y status."""
    _override(sub=_ADMIN_ID, org_role="org_admin")
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        user_rows = [
            _Row(id=_USER_A_ID, email="a@example.com", display_name="a", status="active"),
            _Row(id=_USER_B_ID, email="b@example.com", display_name="b", status="pending"),
        ]
        grant_rows = [
            _Row(
                user_id=_USER_A_ID,
                scope_type="org",
                collection_id=None,
                area_id=None,
                role="org_admin",
            ),
            _Row(
                user_id=_USER_B_ID,
                scope_type="org",
                collection_id=None,
                area_id=None,
                role="viewer",
            ),
        ]
        spy = _SpyConnection([user_rows, grant_rows])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert len(body["users"]) == 2
        for item in body["users"]:
            assert "role" in item
            assert "status" in item
        by_id = {item["id"]: item for item in body["users"]}
        assert by_id[_USER_A_ID]["role"] == "org_admin"
        assert by_id[_USER_A_ID]["status"] == "active"
        assert by_id[_USER_B_ID]["role"] == "viewer"
        assert by_id[_USER_B_ID]["status"] == "pending"
    finally:
        _cleanup()


def test_get_users_management_reports_area_scoped_grant_id_not_none() -> None:
    """An area-scoped grant (identity-authz-and-areas S4, already shipped on
    this branch ahead of this batch) MUST surface its ``area_id`` as
    ``scope_id`` — reading only ``collection_id`` would silently report
    every area grant as ``scope_id: null``, since collection_id and area_id
    are mutually exclusive per ``role_grants_scope_shape``.
    """
    _override(sub=_ADMIN_ID, org_role="org_admin")
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        area_id = str(uuid.uuid4())
        user_rows = [
            _Row(id=_USER_A_ID, email="a@example.com", display_name="a", status="active"),
        ]
        grant_rows = [
            _Row(
                user_id=_USER_A_ID,
                scope_type="area",
                collection_id=None,
                area_id=area_id,
                role="analyst",
            ),
        ]
        spy = _SpyConnection([user_rows, grant_rows])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/users", headers=_BEARER)
        assert resp.status_code == 200
        item = resp.json()["users"][0]
        assert item["grants"] == [{"scope_type": "area", "scope_id": area_id, "role": "analyst"}]
        # No org-scoped grant at all → the summary 'role' falls back to "none".
        assert item["role"] == "none"
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# POST /users — create pending user + grant
# ---------------------------------------------------------------------------


def test_post_users_creates_pending_user_with_grant() -> None:
    """spec api-endpoints §post-users-crea-usuario-pending-con-rol.

    NEVER 'active' at creation — asserted directly on the response body.
    """
    _override(sub=_ADMIN_ID, org_role="org_admin")
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        # No existing row for this email → the pre-check SELECT returns empty;
        # the two INSERTs return nothing read by the handler.
        spy = _SpyConnection([[], [], []])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users", json={"email": "new.person@example.com", "role": "viewer"}, headers=_BEARER
        )
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert body["status"] == "pending", "a freshly created user MUST NEVER be 'active'"
        assert body["email"] == "new.person@example.com"
        assert body["role"] == "viewer"

        insert_statements = [
            sql
            for sql, _ in spy.executions
            if "INSERT INTO users" in sql or "INSERT INTO role_grants" in sql
        ]
        assert len(insert_statements) == 2, "MUST insert exactly one users row and one grant row"

        # Belt-and-suspenders: the response body's "pending" and the SQL
        # literal actually sent to Postgres are two SEPARATE hardcoded
        # strings in the handler — asserting only the response would miss a
        # handler that inserts 'active' while still REPORTING 'pending'.
        users_insert_sql = next(sql for sql in insert_statements if "INSERT INTO users" in sql)
        assert "'pending'" in users_insert_sql, (
            f"the INSERT itself MUST write status='pending', got: {users_insert_sql!r}"
        )
        assert "'active'" not in users_insert_sql
    finally:
        _cleanup()


def test_post_users_duplicate_email_returns_409_not_500() -> None:
    """spec api-endpoints §post-users-crea-usuario-pending-con-rol: email existente → 409."""
    _override(sub=_ADMIN_ID, org_role="org_admin")
    try:
        from mobeats_kb.api.dependencies import get_sessionmaker

        existing_row = [_Row(id=_USER_A_ID)]
        spy = _SpyConnection([existing_row])
        app.dependency_overrides[get_sessionmaker] = lambda: _make_sessionmaker(spy)

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/users", json={"email": "dup@example.com", "role": "viewer"}, headers=_BEARER
        )
        assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", "")
        assert resp.status_code != 500
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# GET /users/directory — recipient picker, authenticated only (R10)
# ---------------------------------------------------------------------------


def test_get_users_directory_viewer_returns_200() -> None:
    """spec api-endpoints §get-users-directory-solo-autenticado-sin-datos-sensibles."""
    _override(sub=_VIEWER_ID, org_role=None)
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
    _override(sub=_VIEWER_ID, org_role=None)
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
