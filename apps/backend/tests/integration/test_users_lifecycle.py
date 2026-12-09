"""Integration: the user lifecycle routes against REAL Postgres, as ``mobeats_app``.

Spec: api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin (the
domain rule), §delete-users-elimina-solo-un-usuario-pending,
§put-users-deactivation-desactiva-y-reactiva and
§las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids (change
``usuarios-invitacion-y-borrado``, design D2, D5, D6).

WHY THIS FILE NEEDS A REAL DATABASE
-----------------------------------
- the ``DELETE`` is conditioned on ``status='pending'`` UNDER a row lock, and a
  first login that wins the race is only a race against a second session;
- the deactivation takes the active-Admin set and then the target, in the SAME
  order as ``PUT /users/{user_id}/admin``; "no deadlock" is an engine fact;
- RLS is what makes another organization's row a 404 (the code has no
  ``WHERE org_id``);
- ``users_active_requires_idp_subject`` is what forces a never-logged-in user
  back to ``pending`` on reactivation.

ROLES: seeding and inspection use the container's owner (a superuser that
bypasses RLS). Every request and every concurrency test runs as ``mobeats_app``.

ISOLATION: each test seeds its OWN organization, so the last-Admin guard never
counts another test's Admins.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.settings import get_settings
from mobeats_kb.domain.value_objects.access import ADMIN_PERMISSION_KEYS
from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import (
    AccessProfile,
    IdentityResolutionError,
    ResolvedIdentity,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_IDENTITY_USER = "mobeats_identity"
_IDENTITY_PASSWORD = "mobeats_identity_dev"  # noqa: S105 - throwaway test container credential
#: Far in the future: a resolution expected to succeed must not trip any floor.
_FRESH_IAT = 4_000_000_000

_BEARER = {"Authorization": "Bearer some.valid.token"}
#: Seeded users start with an OLD floor, so a moved floor is visible. The column
#: defaults to ``now()``, which would make "the floor did not move" ambiguous.
_OLD_FLOOR_SQL = "now() - interval '1 day'"

_FULL_ADMIN = AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS)


# ---------------------------------------------------------------------------
# Container
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def lifecycle_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_url(lifecycle_pg_container: PostgresEndpoint) -> str:
    return lifecycle_pg_container.owner_url()


@pytest.fixture(scope="module")
def app_url(lifecycle_pg_container: PostgresEndpoint) -> str:
    return lifecycle_pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def identity_url(lifecycle_pg_container: PostgresEndpoint) -> str:
    return lifecycle_pg_container.async_url(_IDENTITY_USER, _IDENTITY_PASSWORD)


@pytest.fixture
async def identity_adapter(
    app_url: str, identity_url: str
) -> AsyncIterator[PostgresIdentityAdapter]:
    identity_engine = create_async_engine(identity_url, poolclass=sa.pool.NullPool)
    app_engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    yield PostgresIdentityAdapter(
        identity_sessionmaker=async_sessionmaker(identity_engine, expire_on_commit=False),
        app_sessionmaker=async_sessionmaker(app_engine, expire_on_commit=False),
    )
    await identity_engine.dispose()
    await app_engine.dispose()


# ---------------------------------------------------------------------------
# Seeding (owner) — one organization per test
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Org:
    org_id: str
    area_id: str
    level_id: str


async def _owner_exec(owner_url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for sql, params in statements:
                await conn.execute(sa.text(sql), params)
    finally:
        await engine.dispose()


async def _owner_scalar(owner_url: str, sql: str, params: dict[str, Any]) -> Any:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            return (await conn.execute(sa.text(sql), params)).scalar_one_or_none()
    finally:
        await engine.dispose()


async def _new_org(owner_url: str) -> _Org:
    org = _Org(org_id=str(uuid.uuid4()), area_id=str(uuid.uuid4()), level_id=str(uuid.uuid4()))
    await _owner_exec(
        owner_url,
        [
            ("INSERT INTO orgs (id, name) VALUES (:id, 'Org Ciclo')", {"id": org.org_id}),
            (
                "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Tecnologia')",
                {"id": org.area_id, "o": org.org_id},
            ),
            (
                "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                "VALUES (:id, :o, :a, 2, 'Jefatura')",
                {"id": org.level_id, "o": org.org_id, "a": org.area_id},
            ),
        ],
    )
    return org


async def _add_user(
    owner_url: str,
    org: _Org,
    *,
    status: str = "active",
    is_admin: bool = False,
    idp_subject: bool | None = None,
    email: str | None = None,
) -> str:
    """Insert one user. By default only a non-``pending`` row carries an ``idp_subject``."""
    user_id = str(uuid.uuid4())
    with_subject = status != "pending" if idp_subject is None else idp_subject
    await _owner_exec(
        owner_url,
        [
            (
                "INSERT INTO users (id, org_id, email, display_name, status, is_admin, "
                "idp_subject, level_id, tokens_valid_from) "
                f"VALUES (:id, :o, :e, :d, :s, :adm, :idp, :lvl, {_OLD_FLOOR_SQL})",
                {
                    "id": user_id,
                    "o": org.org_id,
                    "e": email or f"u.{user_id[:8]}@ciclo.test",
                    "d": f"Usuario {user_id[:8]}",
                    "s": status,
                    "adm": is_admin,
                    "idp": f"idp|{user_id}" if with_subject else None,
                    "lvl": None if is_admin else org.level_id,
                },
            )
        ],
    )
    return user_id


@dataclass(frozen=True)
class _UserRow:
    status: str
    is_admin: bool
    tokens_valid_from: Any
    idp_subject: str | None


async def _read_user(owner_url: str, user_id: str) -> _UserRow | None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT status, is_admin, tokens_valid_from, idp_subject "
                        "FROM users WHERE id = :id"
                    ),
                    {"id": user_id},
                )
            ).first()
    finally:
        await engine.dispose()
    if row is None:
        return None
    return _UserRow(
        status=str(row.status),
        is_admin=bool(row.is_admin),
        tokens_valid_from=row.tokens_valid_from,
        idp_subject=row.idp_subject,
    )


# ---------------------------------------------------------------------------
# HTTP client: real app, real sessionmaker as mobeats_app, fixed caller subject
# ---------------------------------------------------------------------------


class _FixedResolver:
    """Resolves every request to one caller with a fixed ``AccessProfile``."""

    def __init__(self, *, org: _Org, user_id: str, access: AccessProfile) -> None:
        self._org = org
        self._user_id = user_id
        self._access = access

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity()

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity()

    def _identity(self) -> ResolvedIdentity:
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org.org_id,
            status="active",
            email="caller@ciclo.test",
            display_name="Caller",
            access=self._access,
        )


_ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client(app_url: str) -> Iterator[_ClientFactory]:
    """Build a TestClient acting as ``(org, user_id, access)``; the LAST call wins.

    ``workspace_domains`` overrides ``google_workspace_hd`` (the raw comma list);
    ``None`` keeps the process settings.
    """
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    def _factory(
        org: _Org,
        user_id: str,
        access: AccessProfile = _FULL_ADMIN,
        *,
        workspace_domains: str | None = None,
    ) -> TestClient:
        mock_auth = AsyncMock()
        mock_auth.verify_token.return_value = Claims(
            sub=user_id,
            org_id=org.org_id,
            project_ids=(),
            roles={},
            jti="jti-lifecycle",
            exp=9_999_999_999,
        )
        app.dependency_overrides[get_auth_port] = lambda: mock_auth
        app.dependency_overrides[get_identity_resolver] = lambda: _FixedResolver(
            org=org, user_id=user_id, access=access
        )
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        if workspace_domains is not None:
            settings = get_settings().model_copy(update={"google_workspace_hd": workspace_domains})
            app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app, raise_server_exceptions=False)

    try:
        yield _factory
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


# ---------------------------------------------------------------------------
# POST /users — the domain rule runs before the duplicate check
# ---------------------------------------------------------------------------


def _new_user_body(email: str) -> dict[str, Any]:
    return {"first_name": "Nueva", "last_name": "Persona", "email": email, "is_admin": False}


async def test_post_users_domain_check_runs_before_the_duplicate_check(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: un email fuera de dominio no revela si ya existe.

    ``viejo@gmail.com`` predates the rule and has a row; ``nuevo@gmail.com`` has
    none. Both MUST get the SAME 422 — a 409 for the first would tell the caller
    which out-of-domain emails exist — and the existing row stays untouched.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    legacy = await _add_user(owner_url, org, status="pending", email="viejo@gmail.com")
    before = await _read_user(owner_url, legacy)
    client = make_client(org, admin, workspace_domains="tekiio.com")

    existing = client.post("/users", json=_new_user_body("viejo@gmail.com"), headers=_BEARER)
    fresh = client.post("/users", json=_new_user_body("nuevo@gmail.com"), headers=_BEARER)

    assert existing.status_code == 422, f"existing: {existing.status_code}: {existing.text}"
    assert fresh.status_code == 422, f"fresh: {fresh.status_code}: {fresh.text}"
    assert existing.json() == fresh.json(), "an out-of-domain email MUST NOT reveal its row"
    assert existing.json()["code"] == "email_domain_not_allowed"
    assert existing.json()["allowed_domains"] == ["tekiio.com"]
    assert await _read_user(owner_url, legacy) == before
    assert (
        await _owner_scalar(
            owner_url, "SELECT count(*) FROM users WHERE email = :e", {"e": "nuevo@gmail.com"}
        )
        == 0
    )


# ---------------------------------------------------------------------------
# DELETE /users/{user_id} — only a pending user, under a row lock
# ---------------------------------------------------------------------------


def _delete(client: TestClient, user_id: str) -> Any:
    return client.delete(f"/users/{user_id}", headers=_BEARER)


async def test_delete_users_removes_a_pending_user_with_204(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: borrar un pending devuelve 204 y la fila desaparece."""
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(owner_url, org, status="pending")
    bystander = await _add_user(owner_url, org, status="pending")
    client = make_client(org, admin)

    resp = _delete(client, pending)

    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"
    assert resp.content == b""
    assert await _read_user(owner_url, pending) is None, "the row MUST be gone"
    assert await _read_user(owner_url, bystander) is not None, "ONE row, never another"


async def test_delete_users_on_a_non_pending_user_returns_409_and_keeps_the_row(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: un active o un inactive no se borra.

    Both rows carry an ``idp_subject``: they logged in, so they may own data.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    active = await _add_user(owner_url, org, status="active")
    inactive = await _add_user(owner_url, org, status="inactive")
    before = {uid: await _read_user(owner_url, uid) for uid in (active, inactive)}
    client = make_client(org, admin)

    for target in (active, inactive):
        resp = _delete(client, target)
        assert resp.status_code == 409, f"{target}: {resp.status_code}: {resp.text}"
        assert resp.json()["code"] == "user_not_pending", resp.text
        assert await _read_user(owner_url, target) == before[target]


async def test_delete_users_on_self_returns_422(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: nadie se borra a sí mismo.

    The caller's OWN row is ``pending`` on purpose: every other check would
    let the delete through, so only the self check stands between the caller
    and a 204 on themselves.
    """
    org = await _new_org(owner_url)
    caller = await _add_user(owner_url, org, status="pending")
    before = await _read_user(owner_url, caller)
    client = make_client(org, caller)

    resp = _delete(client, caller)

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert resp.json()["code"] == "self_action_forbidden", resp.text
    assert await _read_user(owner_url, caller) == before


async def test_delete_users_rejects_without_permission_unknown_cross_org_and_non_uuid_ids(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: sin permiso, id inexistente, de otra org o no UUID.

    403; then 404 and 404 with the SAME body (no cross-tenant existence
    oracle); then 422 at the edge. Nothing is written in any case.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org)
    pending = await _add_user(owner_url, org, status="pending")
    foreign_org = await _new_org(owner_url)
    foreign_pending = await _add_user(owner_url, foreign_org, status="pending")

    without_key = make_client(org, member, AccessProfile(is_admin=False))
    forbidden = _delete(without_key, pending)
    assert forbidden.status_code == 403, f"{forbidden.status_code}: {forbidden.text}"

    client = make_client(org, admin)
    unknown = _delete(client, str(uuid.uuid4()))
    foreign = _delete(client, foreign_pending)
    malformed = client.delete("/users/not-a-uuid", headers=_BEARER)

    assert unknown.status_code == 404, f"unknown: {unknown.status_code}: {unknown.text}"
    assert foreign.status_code == 404, f"foreign: {foreign.status_code}: {foreign.text}"
    assert {k: v for k, v in foreign.json().items() if k != "instance"} == {
        k: v for k, v in unknown.json().items() if k != "instance"
    }, "no existence oracle across organizations"
    assert "code" not in foreign.json(), "a 404 carries no code"
    assert malformed.status_code == 422, f"malformed: {malformed.status_code}: {malformed.text}"
    assert await _read_user(owner_url, pending) is not None
    assert await _read_user(owner_url, foreign_pending) is not None


async def test_delete_users_referenced_by_a_foreign_key_returns_409_not_500(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: una FK que referencia la fila es 409, no 500.

    A ``pending`` never logged in, so nothing of its own references it; the
    row is planted by hand through ``conversations.shared_by_user_id``, whose
    foreign key declares no ``ON DELETE``. The delete MUST neither cascade nor
    crash.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(owner_url, org, status="pending")
    await _owner_exec(
        owner_url,
        [
            (
                "INSERT INTO conversations (id, org_id, owner_user_id, title, shared_by_user_id) "
                "VALUES (:id, :o, :owner, 'compartida', :by)",
                {"id": str(uuid.uuid4()), "o": org.org_id, "owner": admin, "by": pending},
            )
        ],
    )
    client = make_client(org, admin)

    resp = _delete(client, pending)

    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
    assert resp.json()["code"] == "user_referenced", resp.text
    assert await _read_user(owner_url, pending) is not None, "the row MUST survive"


# ---------------------------------------------------------------------------
# Concurrency: two real mobeats_app connections
# ---------------------------------------------------------------------------


def _claims_for(org: _Org, sub: str) -> Claims:
    return Claims(
        sub=sub, org_id=org.org_id, project_ids=(), roles={}, jti="jti-race", exp=9_999_999_999
    )


async def _assert_is_the_app_role_under_rls(conn: AsyncConnection) -> None:
    row = (
        await conn.execute(
            sa.text(
                "SELECT current_user AS who, r.rolsuper, r.rolbypassrls "
                "FROM pg_roles r WHERE r.rolname = current_user"
            )
        )
    ).one()
    assert row.who == _APP_USER, f"the concurrency test MUST run as {_APP_USER}, got {row.who}"
    assert row.rolsuper is False and row.rolbypassrls is False


def _activity_observer(owner_url: str) -> AsyncEngine:
    """``AUTOCOMMIT``: each poll reads ``pg_stat_activity`` as it is NOW (see
    ``test_users_admin_role.py`` for the frozen-snapshot failure this avoids)."""
    return create_async_engine(owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT")


async def _wait_until_another_app_backend_waits_on_a_lock(
    owner_url: str, *, not_pid: int, timeout_s: float = 15.0
) -> str | None:
    """``None`` once some ``mobeats_app`` backend other than ``not_pid`` waits on a
    lock; on timeout, a snapshot of the other backends (the caller fails with it)."""
    engine = _activity_observer(owner_url)
    try:
        async with engine.connect() as conn:
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                waiting = (
                    await conn.execute(
                        sa.text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE usename = :app AND pid <> :pid AND wait_event_type = 'Lock'"
                        ),
                        {"app": _APP_USER, "pid": not_pid},
                    )
                ).scalar_one()
                if int(waiting) > 0:
                    return None
                await asyncio.sleep(0.05)
            others = (
                await conn.execute(
                    sa.text(
                        "SELECT pid, state, wait_event_type, wait_event, left(query, 80) "
                        "FROM pg_stat_activity WHERE usename = :app AND pid <> :pid"
                    ),
                    {"app": _APP_USER, "pid": not_pid},
                )
            ).all()
            return f"other {_APP_USER} backends after {timeout_s}s: {[tuple(r) for r in others]}"
    finally:
        await engine.dispose()


async def _open_app_connection(engine: AsyncEngine) -> tuple[AsyncConnection, int]:
    conn = await engine.connect()
    await _assert_is_the_app_role_under_rls(conn)
    pid = int((await conn.execute(sa.text("SELECT pg_backend_pid()"))).scalar_one())
    await conn.commit()
    return conn, pid


async def test_delete_users_racing_the_first_login_never_deletes_an_active_user(
    owner_url: str,
    app_url: str,
    make_client: _ClientFactory,
    identity_adapter: PostgresIdentityAdapter,
) -> None:
    """spec api-endpoints §Scenario: la activación que gana la carrera impide el borrado.

    ORDER 1 — the first login holds the row: T1 runs the REAL activation
    (``_activate_pending``) and stays open; the ``DELETE`` (real route) is sent
    and the test waits until Postgres reports it waiting on a lock; T1 commits.
    The delete MUST re-read an ``active`` row and answer 409.

    ORDER 2 — the delete holds the row: T1 runs ``delete_pending_user`` and
    stays open; the REAL login (``resolve``) is started and waits on the
    activation's ``UPDATE``; T1 commits. The activation affects zero rows, the
    re-read finds nothing, and the login is a 401.
    """
    from mobeats_kb.api.routers.users import delete_pending_user

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    client = make_client(org, admin)

    # ORDER 1 — activation first.
    first_login = await _add_user(owner_url, org, status="pending")
    engine_1 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        conn_1, pid_1 = await _open_app_connection(engine_1)
        try:
            trans_1 = await conn_1.begin()
            await set_tenant_guc(conn_1, _claims_for(org, first_login))
            activated = await identity_adapter._activate_pending(  # noqa: SLF001
                conn_1, first_login, "sub-race-winner"
            )
            assert activated == "active"

            delete = asyncio.create_task(asyncio.to_thread(_delete, client, first_login))
            never_waited = await _wait_until_another_app_backend_waits_on_a_lock(
                owner_url, not_pid=pid_1
            )
            if never_waited is not None:
                await trans_1.rollback()
                late = await asyncio.wait_for(delete, timeout=15)
                raise AssertionError(
                    f"the DELETE never waited on the row lock; it answered "
                    f"{late.status_code}: {late.text}; {never_waited}"
                )
            await trans_1.commit()
            resp = await asyncio.wait_for(delete, timeout=15)
        finally:
            await conn_1.close()
    finally:
        await engine_1.dispose()

    assert resp.status_code == 409, f"order 1: {resp.status_code}: {resp.text}"
    assert resp.json()["code"] == "user_not_pending", resp.text
    winner = await _read_user(owner_url, first_login)
    assert winner is not None and winner.status == "active", winner

    # ORDER 2 — delete first.
    doomed_email = f"doomed.{uuid.uuid4().hex[:8]}@ciclo.test"
    doomed = await _add_user(owner_url, org, status="pending", email=doomed_email)
    engine_1 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        conn_1, pid_1 = await _open_app_connection(engine_1)
        try:
            trans_1 = await conn_1.begin()
            await set_tenant_guc(conn_1, _claims_for(org, admin))
            await delete_pending_user(conn_1, target_id=doomed, actor_id=admin)

            async def _login() -> str:
                try:
                    await identity_adapter.resolve(
                        email=doomed_email, sub="sub-race-loser", iat=_FRESH_IAT
                    )
                except IdentityResolutionError:
                    return "401"
                return "200"

            login = asyncio.create_task(_login())
            never_waited = await _wait_until_another_app_backend_waits_on_a_lock(
                owner_url, not_pid=pid_1
            )
            if never_waited is not None:
                await trans_1.rollback()
                raise AssertionError(
                    f"the login never waited on the row lock: "
                    f"{await asyncio.wait_for(login, timeout=15)}; {never_waited}"
                )
            await trans_1.commit()
            outcome = await asyncio.wait_for(login, timeout=15)
        finally:
            await conn_1.close()
    finally:
        await engine_1.dispose()

    assert outcome == "401", f"order 2: the login MUST be refused, got {outcome}"
    assert await _read_user(owner_url, doomed) is None, "the delete won: no row"


# ---------------------------------------------------------------------------
# Audit capture: the REAL root logger, never caplog (molde test_users_admin_role.py)
# ---------------------------------------------------------------------------

_AUDIT_MARKER = "user_lifecycle_changed:"


def _audit_fields(line: str) -> dict[str, str]:
    payload = line.split(_AUDIT_MARKER, 1)[1]
    return dict(pair.split("=", 1) for pair in payload.split())


async def _committed_status(owner_url: str, user_id: str) -> str:
    """The status ANOTHER connection sees right now; ``absent`` if there is no row."""
    value = await _owner_scalar(
        owner_url, "SELECT status FROM users WHERE id = :id", {"id": user_id}
    )
    return "absent" if value is None else str(value)


class _CommittedStateProbe(logging.Handler):
    """At the instant the audit line is emitted, read the target from ANOTHER connection.

    If the line were emitted inside the transaction, the other connection would
    still see the old status (or the deleted row): that is how "after the
    commit" is verified rather than assumed. The read runs in its own thread and
    event loop because ``emit`` is called from inside the app's loop.
    """

    def __init__(self, owner_url: str) -> None:
        super().__init__(level=logging.INFO)
        self._owner_url = owner_url
        self.seen: list[tuple[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if _AUDIT_MARKER not in message:
            return
        target = _audit_fields(message)["target_id"]
        box: list[str] = []
        reader = threading.Thread(
            target=lambda: box.append(asyncio.run(_committed_status(self._owner_url, target)))
        )
        reader.start()
        reader.join(timeout=15)
        self.seen.append((target, box[0] if box else "timeout"))


class _Audit:
    """Real logging, configured INSIDE the test body by ``start()``.

    ``configure_logging`` binds its handler to the ``sys.stdout`` of the moment,
    and pytest swaps a different capture stream in for the call phase than the
    one active during fixture setup: configured in a fixture, every line would
    go to a stream ``capsys`` no longer reads, and the negative tests would pass
    for the wrong reason. ``caplog`` is not used because it installs its own
    handler at level 0, so a ``.info`` -> ``.debug`` mutant would survive.
    """

    def __init__(self, capsys: pytest.CaptureFixture[str]) -> None:
        self._capsys = capsys

    def start(self) -> None:
        from mobeats_kb.api.logging_config import (
            _reset_log_configured_for_tests,
            configure_logging,
        )

        root = logging.getLogger()
        root.handlers.clear()
        root.setLevel(logging.WARNING)
        _reset_log_configured_for_tests()
        configure_logging("INFO")
        # Positive control: the capture path MUST work, or an empty result
        # would prove nothing about the code.
        logging.getLogger("mobeats_kb.audit").info("audit-capture-control")
        assert "audit-capture-control" in self._capsys.readouterr().out, (
            "the audit capture is blind: configure_logging's handler does not reach capsys"
        )

    def attach_probe(self, owner_url: str) -> _CommittedStateProbe:
        probe = _CommittedStateProbe(owner_url)
        logging.getLogger().addHandler(probe)
        return probe

    def lines(self) -> list[str]:
        return [
            line for line in self._capsys.readouterr().out.splitlines() if _AUDIT_MARKER in line
        ]


@pytest.fixture
def audit(capsys: pytest.CaptureFixture[str]) -> Iterator[_Audit]:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield _Audit(capsys)
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


# ---------------------------------------------------------------------------
# PUT /users/{user_id}/deactivation — deactivate and reactivate
# ---------------------------------------------------------------------------

#: The app's clock, frozen with a fraction (design N1 of asignar-rol-administrador). 2027-01-15.
_FROZEN_APP_CLOCK = 1_800_000_000.4
#: ``invitation`` joined the listing in usuarios-invitacion-y-borrado (B2b): every
#: route that answers "the same shape as GET /users" carries it, null unless pending.
_LISTING_KEYS = {"id", "email", "display_name", "status", "subject", "invitation"}


def _set_deactivated(client: TestClient, user_id: str, *, deactivated: bool) -> Any:
    return client.put(
        f"/users/{user_id}/deactivation", json={"deactivated": deactivated}, headers=_BEARER
    )


async def _token_passes(adapter: PostgresIdentityAdapter, user_id: str, iat: int) -> bool:
    """True if a session token of ``user_id`` with this ``iat`` survives resolution.

    ``IdentityResolutionError`` is what ``get_current_claims`` maps to 401.
    """
    try:
        await adapter.resolve_by_user_id(user_id=user_id, iat=iat)
    except IdentityResolutionError:
        return False
    return True


async def test_deactivation_of_an_active_user_moves_the_floor_and_returns_401_next(
    owner_url: str,
    make_client: _ClientFactory,
    identity_adapter: PostgresIdentityAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """spec api-endpoints §Scenario: desactivar un active corta su sesión.

    With the APP clock frozen at ``X.4`` the floor MUST be exactly ``X+1``: the
    shared ``revocation_floor()``, never Postgres' ``now()`` (design C1) — frozen
    in 2027, a floor taken from the database clock would land in the present.
    """
    from datetime import UTC, datetime

    from mobeats_kb.application.services import admin_role_audit

    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org)
    old_iat = int(time.time()) - 60
    assert await _token_passes(identity_adapter, member, old_iat), "control: passes today"
    monkeypatch.setattr(admin_role_audit, "_app_clock", lambda: _FROZEN_APP_CLOCK)
    client = make_client(org, admin)

    resp = _set_deactivated(client, member, deactivated=True)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert set(body) == _LISTING_KEYS
    assert body["id"] == member and body["status"] == "inactive", body
    row = await _read_user(owner_url, member)
    assert row is not None and row.status == "inactive"
    assert row.tokens_valid_from == datetime.fromtimestamp(1_800_000_001, tz=UTC), (
        row.tokens_valid_from
    )
    assert not await _token_passes(identity_adapter, member, old_iat), "the next request is 401"
    assert not await _token_passes(identity_adapter, member, _FRESH_IAT), (
        "and it is the status that refuses it, whatever the iat"
    )


async def test_deactivation_never_lowers_a_floor_already_in_the_future(
    owner_url: str,
    make_client: _ClientFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review RISK-001: a pod whose clock runs behind MUST NOT lower the floor.

    Another writer (a logout, a subject-type change) on a pod with a clock ahead
    already raised the floor past this app clock. Deactivating with the earlier
    clock writes ``GREATEST(tokens_valid_from, :floor)`` — the same rule as the
    logout — so the floor stays where it was; a plain ``= :floor`` would move it
    BACK and revive every token issued in between once the user is reactivated.
    """
    from datetime import UTC, datetime

    from mobeats_kb.application.services import admin_role_audit

    future_floor = datetime(2028, 3, 1, 12, 0, 0, tzinfo=UTC)
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org)
    await _owner_exec(
        owner_url,
        [
            (
                "UPDATE users SET tokens_valid_from = :f WHERE id = :id",
                {"f": future_floor, "id": member},
            )
        ],
    )
    # The app clock (2027-01-15) is EARLIER than the floor already stored (2028).
    monkeypatch.setattr(admin_role_audit, "_app_clock", lambda: _FROZEN_APP_CLOCK)
    client = make_client(org, admin)

    resp = _set_deactivated(client, member, deactivated=True)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    row = await _read_user(owner_url, member)
    assert row is not None and row.status == "inactive", row
    assert row.tokens_valid_from == future_floor, (
        f"the floor went DOWN to {row.tokens_valid_from}: deactivation MUST use GREATEST"
    )


async def test_deactivation_of_a_pending_user_leaves_it_inactive(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: desactivar un pending lo deja inactive."""
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(owner_url, org, status="pending")
    client = make_client(org, admin)

    resp = _set_deactivated(client, pending, deactivated=True)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["status"] == "inactive"
    row = await _read_user(owner_url, pending)
    assert row is not None and row.status == "inactive" and row.idp_subject is None, row


async def test_reactivation_returns_pending_without_idp_subject_and_active_with_it(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: reactivar devuelve a pending a quien nunca entró y
    a active a quien sí.

    ``active`` without ``idp_subject`` violates
    ``users_active_requires_idp_subject`` — so "always active" is not merely
    wrong, it is a 500. The floor never goes down.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    never_logged = await _add_user(owner_url, org, status="inactive", idp_subject=False)
    logged = await _add_user(owner_url, org, status="inactive", idp_subject=True)
    before = {uid: await _read_user(owner_url, uid) for uid in (never_logged, logged)}
    client = make_client(org, admin)

    first = _set_deactivated(client, never_logged, deactivated=False)
    second = _set_deactivated(client, logged, deactivated=False)

    assert first.status_code == 200, f"never logged: {first.status_code}: {first.text}"
    assert second.status_code == 200, f"logged: {second.status_code}: {second.text}"
    assert first.json()["status"] == "pending"
    assert second.json()["status"] == "active"
    # Back to pending means back to having an invitation state; active has none.
    assert first.json().get("invitation", "<missing>") == {
        "last_sent_at": None,
        "sends_last_24h": 0,
        "last_error": None,
    }, first.json()
    assert second.json().get("invitation", "<missing>") is None, second.json()
    for uid, expected in ((never_logged, "pending"), (logged, "active")):
        row = await _read_user(owner_url, uid)
        prior = before[uid]
        assert row is not None and prior is not None
        assert row.status == expected, row
        assert row.tokens_valid_from == prior.tokens_valid_from, "the floor MUST NOT move"


async def test_deactivation_to_the_current_state_is_a_noop_without_floor_or_audit(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """spec api-endpoints §Scenario: pedir el estado actual es un no-op.

    Three no-ops: deactivating an ``inactive``, reactivating an ``active`` and
    reactivating a ``pending``. Each answers 200 with the current row, writes
    nothing (the floor stays put) and emits no audit line.
    """
    audit.start()
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    inactive = await _add_user(owner_url, org, status="inactive")
    active = await _add_user(owner_url, org)
    pending = await _add_user(owner_url, org, status="pending")
    before = {uid: await _read_user(owner_url, uid) for uid in (inactive, active, pending)}
    client = make_client(org, admin)

    answers = {
        inactive: _set_deactivated(client, inactive, deactivated=True),
        active: _set_deactivated(client, active, deactivated=False),
        pending: _set_deactivated(client, pending, deactivated=False),
    }

    for uid, resp in answers.items():
        prior = before[uid]
        assert prior is not None
        assert resp.status_code == 200, f"{uid}: {resp.status_code}: {resp.text}"
        assert resp.json()["status"] == prior.status, resp.text
        assert await _read_user(owner_url, uid) == prior, "a no-op MUST NOT write"
    assert audit.lines() == [], "a no-op MUST NOT emit the audit line"


async def test_deactivation_on_self_returns_422(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: nadie se desactiva a sí mismo.

    The caller is NOT the last active Admin (another one exists), so the last-
    Admin guard cannot be what answers: only the self check does.
    """
    org = await _new_org(owner_url)
    caller = await _add_user(owner_url, org, is_admin=True)
    await _add_user(owner_url, org, is_admin=True)
    before = await _read_user(owner_url, caller)
    client = make_client(org, caller)

    resp = _set_deactivated(client, caller, deactivated=True)

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert resp.json()["code"] == "self_action_forbidden", resp.text
    assert await _read_user(owner_url, caller) == before


async def test_deactivation_without_permission_returns_403(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: sin permiso, 403."""
    org = await _new_org(owner_url)
    member = await _add_user(owner_url, org)
    target = await _add_user(owner_url, org)
    before = await _read_user(owner_url, target)
    client = make_client(org, member, AccessProfile(is_admin=False))

    resp = _set_deactivated(client, target, deactivated=True)

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert await _read_user(owner_url, target) == before


async def _count_active_admins(owner_url: str, org: _Org) -> int:
    value = await _owner_scalar(
        owner_url,
        "SELECT count(*) FROM users WHERE org_id = :o AND is_admin AND status = 'active'",
        {"o": org.org_id},
    )
    return int(value)


async def test_concurrent_deactivation_of_the_two_last_admins_leaves_one_active(
    owner_url: str, app_url: str
) -> None:
    """spec api-endpoints §Scenario: no se desactiva al último Admin activo, ni en carrera.

    The actor is a Member — neither of the two Admins — so the self check can
    never be what refuses one of them: only the guard can. T1 deactivates A and
    stays OPEN; T2 deactivates B and is observed waiting on a lock; T1 commits.
    Under READ COMMITTED, T2's ``FOR UPDATE`` re-reads the Admin set without A
    and counts no other active Admin: 409.
    """
    from mobeats_kb.api.routers.users import apply_deactivation_change
    from mobeats_kb.application.services.user_management_errors import UserManagementError

    org = await _new_org(owner_url)
    admin_a = await _add_user(owner_url, org, is_admin=True)
    admin_b = await _add_user(owner_url, org, is_admin=True)
    actor = await _add_user(owner_url, org)

    engine_1 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    engine_2 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    outcomes: list[str] = []
    try:
        conn_1, pid_1 = await _open_app_connection(engine_1)
        conn_2, _pid_2 = await _open_app_connection(engine_2)
        try:

            async def _second() -> str:
                async with conn_2.begin():
                    await set_tenant_guc(conn_2, _claims_for(org, actor))
                    try:
                        await apply_deactivation_change(
                            conn_2, target_id=admin_b, actor_id=actor, deactivate=True
                        )
                    except UserManagementError as exc:
                        return exc.code.value
                    return "200"

            trans_1 = await conn_1.begin()
            await set_tenant_guc(conn_1, _claims_for(org, actor))
            first = await apply_deactivation_change(
                conn_1, target_id=admin_a, actor_id=actor, deactivate=True
            )
            assert first.changed is True
            outcomes.append("200")

            second = asyncio.create_task(_second())
            never_waited = await _wait_until_another_app_backend_waits_on_a_lock(
                owner_url, not_pid=pid_1
            )
            if never_waited is not None:
                await trans_1.rollback()
                raise AssertionError(
                    f"T2 never waited on a lock: {await asyncio.wait_for(second, 15)}; "
                    f"{never_waited}"
                )
            await trans_1.commit()
            outcomes.append(await asyncio.wait_for(second, timeout=15))
        finally:
            await conn_1.close()
            await conn_2.close()
    finally:
        await engine_1.dispose()
        await engine_2.dispose()

    assert sorted(outcomes) == ["200", "last_active_admin"], outcomes
    assert await _count_active_admins(owner_url, org) == 1


async def test_deactivation_and_admin_role_change_take_locks_in_the_same_order(
    owner_url: str, app_url: str
) -> None:
    """spec api-endpoints §Scenario: desactivar y cambiar el rol en paralelo no producen
    deadlock.

    T1 is ``PUT /users/{id}/admin`` caught between its two locks: it holds the
    active-Admin set (the first statement of ``apply_admin_role_change``) and
    has not yet locked the target. T2 deactivates that same target and is
    observed waiting. Then T1 runs the real ``apply_admin_role_change``, which
    locks the target, and commits.

    Same order (Admins, then target): T2 is queued on the Admin set and never
    holds the target, so T1 gets it and both finish. Reversed order in T2
    (target first): T2 holds the target and waits on the Admin set while T1
    waits on the target — Postgres aborts one with a deadlock error.
    """
    from mobeats_kb.api.routers.users import (
        _LOCK_ACTIVE_ADMINS_SQL,
        apply_admin_role_change,
        apply_deactivation_change,
    )

    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    await _add_user(owner_url, org, is_admin=True)
    target = await _add_user(owner_url, org)

    engine_1 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    engine_2 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        conn_1, pid_1 = await _open_app_connection(engine_1)
        conn_2, _pid_2 = await _open_app_connection(engine_2)
        try:

            async def _deactivate() -> str:
                async with conn_2.begin():
                    await set_tenant_guc(conn_2, _claims_for(org, actor))
                    outcome = await apply_deactivation_change(
                        conn_2, target_id=target, actor_id=actor, deactivate=True
                    )
                    return outcome.after_status

            trans_1 = await conn_1.begin()
            await set_tenant_guc(conn_1, _claims_for(org, actor))
            await conn_1.execute(_LOCK_ACTIVE_ADMINS_SQL)

            second = asyncio.create_task(_deactivate())
            never_waited = await _wait_until_another_app_backend_waits_on_a_lock(
                owner_url, not_pid=pid_1
            )
            if never_waited is not None:
                await trans_1.rollback()
                raise AssertionError(f"T2 never waited on a lock; {never_waited}")
            # No deadlock_timeout games: Postgres detects a cycle in ~1 s and
            # raises in ONE of the two sessions; the bounded wait keeps a
            # regression from hanging the suite.
            promoted = await asyncio.wait_for(
                apply_admin_role_change(conn_1, target_id=target, make_admin=True), timeout=15
            )
            assert promoted.changed is True
            await trans_1.commit()
            after_status = await asyncio.wait_for(second, timeout=15)
        finally:
            await conn_1.close()
            await conn_2.close()
    finally:
        await engine_1.dispose()
        await engine_2.dispose()

    assert after_status == "inactive", after_status
    row = await _read_user(owner_url, target)
    assert row is not None and row.is_admin is True and row.status == "inactive", row


# ---------------------------------------------------------------------------
# Audit of the lifecycle (mobeats_kb.audit, INFO, after the commit, ids only)
# ---------------------------------------------------------------------------


async def test_user_lifecycle_audit_lines_carry_ids_and_statuses_only(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """spec api-endpoints §Scenario: cada acción efectiva emite una línea con ids.

    Delete a ``pending``, deactivate an ``active`` and reactivate it: exactly
    three INFO lines on ``mobeats_kb.audit``, each with exactly the six keys,
    and none with an email. ``probe.seen`` proves "after the commit": at the
    instant each line was emitted, another connection already saw the new
    status (``absent`` for the delete).
    """
    audit.start()
    probe = audit.attach_probe(owner_url)
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(owner_url, org, status="pending")
    active = await _add_user(owner_url, org)
    client = make_client(org, admin)

    assert _delete(client, pending).status_code == 204
    assert _set_deactivated(client, active, deactivated=True).status_code == 200
    assert _set_deactivated(client, active, deactivated=False).status_code == 200

    lines = audit.lines()
    assert len(lines) == 3, lines
    for line in lines:
        assert " INFO mobeats_kb.audit " in line, line
        assert "@" not in line, f"the audit line MUST carry ids only, never an email: {line}"
    common = {"org_id": org.org_id, "actor_id": admin}
    assert [_audit_fields(line) for line in lines] == [
        {
            **common,
            "target_id": pending,
            "action": "deleted",
            "before_status": "pending",
            "after_status": "absent",
        },
        {
            **common,
            "target_id": active,
            "action": "deactivated",
            "before_status": "active",
            "after_status": "inactive",
        },
        {
            **common,
            "target_id": active,
            "action": "reactivated",
            "before_status": "inactive",
            "after_status": "active",
        },
    ]
    assert probe.seen == [(pending, "absent"), (active, "inactive"), (active, "active")], (
        f"each line MUST be emitted after the commit, got {probe.seen}"
    )


async def test_rejected_lifecycle_actions_emit_no_audit_line(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """spec api-endpoints §Scenario: un rechazo no se audita.

    Deleting an ``active`` (409) and deactivating oneself (422), plus an
    unknown id (404) for both routes: no ``user_lifecycle_changed`` line.
    The control at the end — an effective delete — proves the capture sees a
    line when there is one.
    """
    audit.start()
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    await _add_user(owner_url, org, is_admin=True)
    active = await _add_user(owner_url, org)
    client = make_client(org, admin)

    assert _delete(client, active).status_code == 409
    assert _set_deactivated(client, admin, deactivated=True).status_code == 422
    assert _delete(client, str(uuid.uuid4())).status_code == 404
    assert _set_deactivated(client, str(uuid.uuid4()), deactivated=True).status_code == 404
    assert audit.lines() == [], "a rejected action MUST NOT emit the audit line"

    pending = await _add_user(owner_url, org, status="pending")
    assert _delete(client, pending).status_code == 204
    assert len(audit.lines()) == 1, "control: an effective action IS audited"
