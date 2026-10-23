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
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.settings import get_settings
from mobeats_kb.domain.value_objects.access import ADMIN_PERMISSION_KEYS
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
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
