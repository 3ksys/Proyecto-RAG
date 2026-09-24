"""Integration: ``PUT /users/{user_id}/admin`` against REAL Postgres, as ``mobeats_app``.

Spec: api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto and
§post-users-crea-usuario-pending-con-area-y-nivel-o-admin; level-access-grants
§el-admin-es-un-sujeto-de-la-misma-tabla-de-grants (change
``asignar-rol-administrador``, design D2, D3, D7, D8, D9).

WHY THIS FILE NEEDS A REAL DATABASE
-----------------------------------
Every property below belongs to the ENGINE, not to the handler:

- the guard's ``SELECT id ... FOR UPDATE`` is what serialises two cross
  demotions; against a double, "two transactions" is a story the fixture tells;
- RLS is what keeps another organization's Admins out of the count (V7) — the
  code has no ``WHERE org_id`` on purpose;
- ``users_subject_shape`` covers the Level but NOT the Sub-area, so only the
  engine can show that a residual Sub-area is cleared;
- the revocation floor is compared by the REAL identity adapter
  (``PostgresIdentityAdapter._require_iat_after_revocation_floor``), which
  truncates to the second.

ROLES: seeding and inspection use the container's owner (a superuser that
bypasses RLS, which is what an inspection wants). EVERY request and the
concurrency test run as ``mobeats_app`` — the concurrency test asserts it, since
a superuser would make the RLS half of the guard pass by accident.

ISOLATION: each test seeds its OWN organization. The tests flip ``is_admin``,
and a shared organization would make the guard's count depend on test order.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    async_sessionmaker,
    create_async_engine,
)

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    MINIMUM_ADMIN_PERMISSION_KEY,
    PLATFORM_PERMISSION_KEYS,
)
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

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_IDENTITY_USER = "mobeats_identity"
_IDENTITY_PASSWORD = "mobeats_identity_dev"  # noqa: S105 - throwaway test container credential

_BEARER = {"Authorization": "Bearer some.valid.token"}
_LISTING_KEYS = {"id", "email", "display_name", "status", "subject"}
_EMPTY_SUBJECT = {
    "is_admin": False,
    "area_id": None,
    "area_name": None,
    "subarea_id": None,
    "subarea_name": None,
    "level_id": None,
    "level_number": None,
    "level_alias": None,
}
_ADMIN_SUBJECT = {**_EMPTY_SUBJECT, "is_admin": True}
#: Seeded users start with an OLD floor, so a token issued 60 s ago passes
#: before the change. The column defaults to ``now()``, which would already
#: reject it and make the "revoked" assertions pass for the wrong reason.
_OLD_FLOOR_SQL = "now() - interval '1 day'"
#: The app's clock, frozen with a fraction (design N1). 2027-01-15.
_FROZEN_APP_CLOCK = 1_800_000_000.4


# ---------------------------------------------------------------------------
# Container and engines
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def role_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_url(role_pg_container: PostgresEndpoint) -> str:
    return role_pg_container.owner_url()


@pytest.fixture(scope="module")
def app_url(role_pg_container: PostgresEndpoint) -> str:
    return role_pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def identity_url(role_pg_container: PostgresEndpoint) -> str:
    return role_pg_container.async_url(_IDENTITY_USER, _IDENTITY_PASSWORD)


# ---------------------------------------------------------------------------
# Seeding (owner) — one organization per test
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Org:
    org_id: str
    area_id: str
    level_id: str
    subarea_id: str


async def _owner_exec(owner_url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for sql, params in statements:
                await conn.execute(sa.text(sql), params)
    finally:
        await engine.dispose()


async def _new_org(owner_url: str) -> _Org:
    org = _Org(
        org_id=str(uuid.uuid4()),
        area_id=str(uuid.uuid4()),
        level_id=str(uuid.uuid4()),
        subarea_id=str(uuid.uuid4()),
    )
    await _owner_exec(
        owner_url,
        [
            ("INSERT INTO orgs (id, name) VALUES (:id, :n)", {"id": org.org_id, "n": "Org Rol"}),
            (
                "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Tecnologia')",
                {"id": org.area_id, "o": org.org_id},
            ),
            (
                "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                "VALUES (:id, :o, :a, 2, 'Jefatura')",
                {"id": org.level_id, "o": org.org_id, "a": org.area_id},
            ),
            (
                "INSERT INTO subareas (id, org_id, area_id, name) "
                "VALUES (:id, :o, :a, 'Plataforma')",
                {"id": org.subarea_id, "o": org.org_id, "a": org.area_id},
            ),
        ],
    )
    return org


async def _add_user(
    owner_url: str,
    org: _Org,
    *,
    is_admin: bool,
    status: str = "active",
    member_subject: bool = False,
    residual_subarea: bool = False,
) -> str:
    """Insert one user. ``pending`` rows carry no ``idp_subject`` (the CHECK demands it)."""
    user_id = str(uuid.uuid4())
    level_id = org.level_id if member_subject else None
    subarea_id = org.subarea_id if (member_subject or residual_subarea) else None
    await _owner_exec(
        owner_url,
        [
            (
                "INSERT INTO users (id, org_id, email, display_name, status, is_admin, "
                "idp_subject, level_id, subarea_id, tokens_valid_from) "
                f"VALUES (:id, :o, :e, :d, :s, :adm, :idp, :lvl, :sa, {_OLD_FLOOR_SQL})",
                {
                    "id": user_id,
                    "o": org.org_id,
                    "e": f"u.{user_id[:8]}@rol.test",
                    "d": f"Usuario {user_id[:8]}",
                    "s": status,
                    "adm": is_admin,
                    "idp": None if status == "pending" else f"idp|{user_id}",
                    "lvl": level_id,
                    "sa": subarea_id,
                },
            )
        ],
    )
    return user_id


@dataclass(frozen=True)
class _UserRow:
    is_admin: bool
    level_id: Any
    subarea_id: Any
    status: str
    tokens_valid_from: datetime


async def _read_user(owner_url: str, user_id: str) -> _UserRow:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT is_admin, level_id, subarea_id, status, tokens_valid_from "
                        "FROM users WHERE id = :id"
                    ),
                    {"id": user_id},
                )
            ).first()
    finally:
        await engine.dispose()
    assert row is not None, f"user {user_id} MUST exist"
    return _UserRow(
        is_admin=bool(row.is_admin),
        level_id=row.level_id,
        subarea_id=row.subarea_id,
        status=str(row.status),
        tokens_valid_from=row.tokens_valid_from,
    )


async def _count_active_admins(owner_url: str, org: _Org) -> int:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            value = (
                await conn.execute(
                    sa.text(
                        "SELECT count(*) FROM users "
                        "WHERE org_id = :o AND is_admin AND status = 'active'"
                    ),
                    {"o": org.org_id},
                )
            ).scalar_one()
    finally:
        await engine.dispose()
    return int(value)


# ---------------------------------------------------------------------------
# HTTP client: real app, real sessionmaker as mobeats_app, fixed caller subject
# ---------------------------------------------------------------------------


class _FixedResolver:
    """Resolves every request to one caller with a fixed ``AccessProfile``.

    The resolver is replaced because what this module tests is the route's SQL
    against the engine; identity resolution has its own tests. The revocation
    floor, which IS identity resolution, is checked below with the REAL adapter.
    """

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
            email="caller@rol.test",
            display_name="Caller",
            access=self._access,
        )


_ClientFactory = Callable[[_Org, str, AccessProfile], TestClient]


@pytest.fixture
def make_client(app_url: str) -> Iterator[_ClientFactory]:
    """Build a TestClient acting as ``(org, user_id, access)``; the LAST call wins."""
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    def _factory(org: _Org, user_id: str, access: AccessProfile) -> TestClient:
        mock_auth = AsyncMock()
        mock_auth.verify_token.return_value = Claims(
            sub=user_id,
            org_id=org.org_id,
            project_ids=(),
            roles={},
            jti="jti-admin-role",
            exp=9_999_999_999,
        )
        app.dependency_overrides[get_auth_port] = lambda: mock_auth
        app.dependency_overrides[get_identity_resolver] = lambda: _FixedResolver(
            org=org, user_id=user_id, access=access
        )
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        return TestClient(app, raise_server_exceptions=False)

    try:
        yield _factory
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


_FULL_ADMIN = AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS)


def _put_role(client: TestClient, target_id: str, *, is_admin: bool) -> Any:
    return client.put(f"/users/{target_id}/admin", json={"is_admin": is_admin}, headers=_BEARER)


# ---------------------------------------------------------------------------
# Real identity adapter — the one that turns the floor into a 401
# ---------------------------------------------------------------------------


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


async def _token_passes(adapter: PostgresIdentityAdapter, user_id: str, iat: int) -> bool:
    """True if a session token of ``user_id`` with this ``iat`` survives resolution.

    ``IdentityResolutionError`` is what ``get_current_claims`` maps to 401, so
    "False" here is the 401 of the spec.
    """
    try:
        await adapter.resolve_by_user_id(user_id=user_id, iat=iat)
    except IdentityResolutionError:
        return False
    return True


# ---------------------------------------------------------------------------
# B2 — effect of a change
# ---------------------------------------------------------------------------


async def test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """Promote a Member with Area, Sub-area and Level: the three go, the shape is GET's.

    The Sub-area half is the one only the endpoint holds: ``users_subject_shape``
    rejects an Admin WITH a Level but says nothing about a Sub-area.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    client = make_client(org, admin, _FULL_ADMIN)

    resp = _put_role(client, member, is_admin=True)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert set(body) == _LISTING_KEYS
    assert body["subject"] == _ADMIN_SUBJECT
    listed = {row["id"]: row for row in client.get("/users", headers=_BEARER).json()["users"]}
    assert body == listed[member], "the PUT response MUST be the same row GET /users returns"

    row = await _read_user(owner_url, member)
    assert row.is_admin is True
    assert row.level_id is None
    assert row.subarea_id is None
    assert row.status == "active", "status MUST NOT change"


async def test_put_admin_role_demote_clears_a_residual_subarea(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """An Admin carrying a residual Sub-area ends "Sin asignar": nothing left over."""
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    residual = await _add_user(owner_url, org, is_admin=True, residual_subarea=True)
    client = make_client(org, admin, _FULL_ADMIN)

    resp = _put_role(client, residual, is_admin=False)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["subject"] == _EMPTY_SUBJECT
    row = await _read_user(owner_url, residual)
    assert row.is_admin is False
    assert row.level_id is None
    assert row.subarea_id is None, "the residual Sub-area MUST be cleared on demotion too"


async def test_put_admin_role_member_with_every_platform_permission_gets_403_and_row_unchanged(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """A Member holding all 5 platform permissions is still not the Admin subject."""
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    before = await _read_user(owner_url, admin)
    client = make_client(
        org, member, AccessProfile(is_admin=False, platform_permissions=PLATFORM_PERMISSION_KEYS)
    )

    resp = _put_role(client, admin, is_admin=False)

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert await _read_user(owner_url, admin) == before


async def test_put_admin_role_admin_with_every_toggleable_admin_key_off_can_promote_and_demote(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """With only the minimum key (the other 5 unchecked), both directions still work.

    Kills a gate expressed through any toggleable key — ``crear_editar_desactivar_usuarios``
    being the tempting one, since it gates the listing of the same screen.
    """
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    other_admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    client = make_client(
        org,
        actor,
        AccessProfile(is_admin=True, admin_permissions=(MINIMUM_ADMIN_PERMISSION_KEY,)),
    )

    promote = _put_role(client, member, is_admin=True)
    demote = _put_role(client, other_admin, is_admin=False)

    assert promote.status_code == 200, f"promote: {promote.status_code}: {promote.text}"
    assert demote.status_code == 200, f"demote: {demote.status_code}: {demote.text}"


async def test_put_admin_role_unknown_or_foreign_user_returns_404(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """A random id and a user of ANOTHER organization get the same 404, and nothing moves."""
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    foreign_org = await _new_org(owner_url)
    foreign_member = await _add_user(owner_url, foreign_org, is_admin=False, member_subject=True)
    before = await _read_user(owner_url, foreign_member)
    client = make_client(org, admin, _FULL_ADMIN)

    unknown = _put_role(client, str(uuid.uuid4()), is_admin=True)
    foreign = _put_role(client, foreign_member, is_admin=True)

    assert unknown.status_code == 404, f"unknown: {unknown.status_code}: {unknown.text}"
    assert foreign.status_code == 404, f"foreign: {foreign.status_code}: {foreign.text}"
    assert foreign.json()["detail"] == unknown.json()["detail"], "no existence oracle"
    assert await _read_user(owner_url, foreign_member) == before


async def test_put_admin_role_noop_does_not_write_raise_the_floor_or_log(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """Asking for the current type: 200 with the current row, and the floor untouched.

    Both directions: promoting an Admin, and demoting a Member (who keeps their
    Area and Level — a no-op MUST NOT run the clearing write).
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    other_admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    admin_before = await _read_user(owner_url, other_admin)
    member_before = await _read_user(owner_url, member)
    client = make_client(org, admin, _FULL_ADMIN)

    promote_admin = _put_role(client, other_admin, is_admin=True)
    demote_member = _put_role(client, member, is_admin=False)

    assert promote_admin.status_code == 200, promote_admin.text
    assert promote_admin.json()["subject"] == _ADMIN_SUBJECT
    assert demote_member.status_code == 200, demote_member.text
    assert demote_member.json()["subject"]["level_id"] == org.level_id
    assert await _read_user(owner_url, other_admin) == admin_before
    assert await _read_user(owner_url, member) == member_before


# ---------------------------------------------------------------------------
# B2 — the last-active-Admin guard
# ---------------------------------------------------------------------------


async def test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """The only active Admin demotes themselves: 409, and row and floor stay put."""
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    await _add_user(owner_url, org, is_admin=False, member_subject=True)
    before = await _read_user(owner_url, admin)
    client = make_client(org, admin, _FULL_ADMIN)

    resp = _put_role(client, admin, is_admin=False)

    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")
    assert await _read_user(owner_url, admin) == before


async def test_put_admin_role_self_demotion_succeeds_when_another_active_admin_exists(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """Self-demotion is the same predicate with target = actor, not a separate rule."""
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    await _add_user(owner_url, org, is_admin=True)
    client = make_client(org, actor, _FULL_ADMIN)

    resp = _put_role(client, actor, is_admin=False)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["subject"] == _EMPTY_SUBJECT
    assert (await _read_user(owner_url, actor)).is_admin is False


async def test_put_admin_role_pending_admin_does_not_count_for_the_guard(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """A ``pending`` Admin (never logged in, like the bootstrap one) cannot save the org."""
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    await _add_user(owner_url, org, is_admin=True, status="pending")
    client = make_client(org, actor, _FULL_ADMIN)

    resp = _put_role(client, actor, is_admin=False)

    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
    assert (await _read_user(owner_url, actor)).is_admin is True


async def test_put_admin_role_admins_of_another_org_do_not_count_for_the_guard(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """Org B's active Admins are invisible under org A's RLS, so they save nobody."""
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    other_org = await _new_org(owner_url)
    await _add_user(owner_url, other_org, is_admin=True)
    await _add_user(owner_url, other_org, is_admin=True)
    client = make_client(org, actor, _FULL_ADMIN)

    resp = _put_role(client, actor, is_admin=False)

    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
    assert await _count_active_admins(owner_url, org) == 1
    assert await _count_active_admins(owner_url, other_org) == 2


async def test_promoted_user_reaches_the_admin_areas_without_seeding_any_row(
    owner_url: str, make_client: _ClientFactory, identity_adapter: PostgresIdentityAdapter
) -> None:
    """Promotion writes ``users`` only: access comes from the GLOBAL Admin rows.

    Seeded: an Admin-subject row on area X, and a Level row on the Member's own
    area T. After promotion the resolved identity carries X and not T, and the
    two grant tables have exactly the rows they had.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    admin_area = str(uuid.uuid4())
    await _owner_exec(
        owner_url,
        [
            (
                "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Direccion')",
                {"id": admin_area, "o": org.org_id},
            ),
            (
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'admin', NULL, :a, 'confidencial')",
                {"id": str(uuid.uuid4()), "o": org.org_id, "a": admin_area},
            ),
            (
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'level', :lvl, :a, 'publico_interno')",
                {"id": str(uuid.uuid4()), "o": org.org_id, "lvl": org.level_id, "a": org.area_id},
            ),
            (
                "INSERT INTO platform_permission_grants "
                "(id, org_id, subject_kind, subject_level_id, permission_key) "
                "VALUES (:id, :o, 'level', :lvl, 'crear_proyectos')",
                {"id": str(uuid.uuid4()), "o": org.org_id, "lvl": org.level_id},
            ),
        ],
    )
    counts_before = await _grant_counts(owner_url, org)
    as_member = await identity_adapter.resolve_by_user_id(user_id=member, iat=int(time.time()))
    assert org.area_id in {entry.area_id for entry in as_member.access.area_access}, (
        "control: before promotion the Level row MUST reach the Member, or the "
        "'nothing survives' assertion below proves nothing"
    )

    resp = _put_role(make_client(org, admin, _FULL_ADMIN), member, is_admin=True)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    assert await _grant_counts(owner_url, org) == counts_before, "promotion MUST seed nothing"
    floor = (await _read_user(owner_url, member)).tokens_valid_from
    identity = await identity_adapter.resolve_by_user_id(user_id=member, iat=int(floor.timestamp()))
    areas = {entry.area_id for entry in identity.access.area_access}
    assert identity.access.is_admin is True
    assert identity.access.level is None
    assert admin_area in areas, f"the Admin rows MUST reach the promoted user: {areas}"
    assert org.area_id not in areas, "nothing of the previous Level may survive"
    assert "crear_proyectos" not in identity.access.platform_permissions


async def _grant_counts(owner_url: str, org: _Org) -> tuple[int, int]:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            laa = (
                await conn.execute(
                    sa.text("SELECT count(*) FROM level_area_access WHERE org_id = :o"),
                    {"o": org.org_id},
                )
            ).scalar_one()
            ppg = (
                await conn.execute(
                    sa.text("SELECT count(*) FROM platform_permission_grants WHERE org_id = :o"),
                    {"o": org.org_id},
                )
            ).scalar_one()
    finally:
        await engine.dispose()
    return int(laa), int(ppg)


# ---------------------------------------------------------------------------
# B2 — concurrency: two real mobeats_app connections
# ---------------------------------------------------------------------------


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
    assert row.rolsuper is False and row.rolbypassrls is False, (
        "a superuser or BYPASSRLS role would make the RLS half of the guard pass by accident"
    )


async def _wait_until_waiting_on_a_lock(owner_url: str, pid: int, timeout_s: float = 15.0) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                wait = (
                    await conn.execute(
                        sa.text("SELECT wait_event_type FROM pg_stat_activity WHERE pid = :pid"),
                        {"pid": pid},
                    )
                ).scalar_one_or_none()
                if wait == "Lock":
                    return
                await asyncio.sleep(0.05)
    finally:
        await engine.dispose()
    raise AssertionError(f"T2 (pid {pid}) never waited on a lock within {timeout_s}s")


async def test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin(
    owner_url: str, app_url: str
) -> None:
    """A demotes B while B demotes A: exactly one applies, the other is 409, one Admin left.

    T1 takes the locks and stays OPEN; T2 is launched in a task and the test
    waits until Postgres reports T2 waiting on a lock (``pg_stat_activity``).
    Only then T1 commits. Under READ COMMITTED, T2's ``FOR UPDATE`` re-evaluates
    its ``WHERE`` on the new version: B is no longer an Admin, so T2 counts zero
    others and refuses. The final assertion reads the outcome, not a timing.
    """
    from mobeats_kb.api.routers.users import LastActiveAdminError, apply_admin_role_change

    org = await _new_org(owner_url)
    admin_a = await _add_user(owner_url, org, is_admin=True)
    admin_b = await _add_user(owner_url, org, is_admin=True)

    def _claims(sub: str) -> Claims:
        return Claims(
            sub=sub, org_id=org.org_id, project_ids=(), roles={}, jti="jti-race", exp=9_999_999_999
        )

    engine_1 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    engine_2 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    outcomes: list[str] = []
    try:
        async with engine_1.connect() as conn_1, engine_2.connect() as conn_2:
            await _assert_is_the_app_role_under_rls(conn_1)
            await _assert_is_the_app_role_under_rls(conn_2)
            pid_2 = int((await conn_2.execute(sa.text("SELECT pg_backend_pid()"))).scalar_one())
            # Close the autobegun read-only transactions, so each side opens its own.
            await conn_1.commit()
            await conn_2.commit()

            async def _second() -> str:
                async with conn_2.begin():
                    await set_tenant_guc(conn_2, _claims(admin_b))
                    try:
                        await apply_admin_role_change(conn_2, target_id=admin_a, make_admin=False)
                    except LastActiveAdminError:
                        return "409"
                    return "200"

            trans_1 = await conn_1.begin()
            await set_tenant_guc(conn_1, _claims(admin_a))
            first = await apply_admin_role_change(conn_1, target_id=admin_b, make_admin=False)
            assert first.changed is True
            outcomes.append("200")

            second = asyncio.create_task(_second())
            await _wait_until_waiting_on_a_lock(owner_url, pid_2)
            await trans_1.commit()
            outcomes.append(await asyncio.wait_for(second, timeout=15))
    finally:
        await engine_1.dispose()
        await engine_2.dispose()

    assert sorted(outcomes) == ["200", "409"], outcomes
    assert await _count_active_admins(owner_url, org) == 1


# ---------------------------------------------------------------------------
# B2 — the revocation floor (app clock, ceiling to the next second)
# ---------------------------------------------------------------------------


async def test_put_admin_role_revokes_older_tokens_on_promote_and_on_demote(
    owner_url: str, make_client: _ClientFactory, identity_adapter: PostgresIdentityAdapter
) -> None:
    """A token issued 60 s ago passes before, and is 401 after, in BOTH directions.

    And a token whose ``iat`` equals the new floor passes: the floor revokes the
    old session, it does not lock the user out.
    """
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    admin_b = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    old_iat = int(time.time()) - 60
    assert await _token_passes(identity_adapter, member, old_iat)
    assert await _token_passes(identity_adapter, admin_b, old_iat)
    client = make_client(org, actor, _FULL_ADMIN)

    assert _put_role(client, member, is_admin=True).status_code == 200
    assert _put_role(client, admin_b, is_admin=False).status_code == 200

    assert not await _token_passes(identity_adapter, member, old_iat), "promote MUST revoke"
    assert not await _token_passes(identity_adapter, admin_b, old_iat), "demote MUST revoke"
    for user_id in (member, admin_b):
        floor = int((await _read_user(owner_url, user_id)).tokens_valid_from.timestamp())
        assert await _token_passes(identity_adapter, user_id, floor)


async def test_put_admin_role_floor_is_the_next_whole_second(
    owner_url: str,
    make_client: _ClientFactory,
    identity_adapter: PostgresIdentityAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the APP clock frozen at ``X.4``: floor = ``X+1``, a token of ``X`` is 401.

    Design N1: the floor comes from the same clock that stamps ``iat``
    (``int(time.time())`` in the session token adapter), never from Postgres'
    ``now()``. Frozen in 2027, a floor taken from the database clock would land
    in the present and let the ``X`` token through.
    """
    from mobeats_kb.api.routers import users as users_router

    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    monkeypatch.setattr(users_router, "_app_clock", lambda: _FROZEN_APP_CLOCK)

    resp = _put_role(make_client(org, actor, _FULL_ADMIN), member, is_admin=True)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    floor = (await _read_user(owner_url, member)).tokens_valid_from
    assert floor == datetime.fromtimestamp(1_800_000_001, tz=UTC), floor
    assert floor.microsecond == 0
    assert not await _token_passes(identity_adapter, member, 1_800_000_000), "same second: 401"
    assert await _token_passes(identity_adapter, member, 1_800_000_001), "next second passes"
