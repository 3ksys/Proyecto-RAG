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

_PG_IMAGE = "pgvector/pgvector:pg16"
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
