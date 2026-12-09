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
import logging
import threading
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
    AsyncEngine,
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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_IDENTITY_USER = "mobeats_identity"
_IDENTITY_PASSWORD = "mobeats_identity_dev"  # noqa: S105 - throwaway test container credential

_BEARER = {"Authorization": "Bearer some.valid.token"}
#: ``invitation`` joined the listing in usuarios-invitacion-y-borrado (B2b): every
#: route that answers "the same shape as GET /users" carries it, null unless pending.
_LISTING_KEYS = {"id", "email", "display_name", "status", "subject", "invitation"}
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
# Audit capture: the REAL root logger, never caplog
# ---------------------------------------------------------------------------
#
# `caplog` installs its own handler at level 0, so a `.info` -> `.debug` mutant
# would still be captured and survive. Here the production `configure_logging`
# builds the root handler on `sys.stdout` (swapped by `capsys`), and the line
# counts only if the root logger, at its real INFO level, lets it through.
# Precedent: `tests/unit/observability/test_logging_bootstrap.py`.

_AUDIT_MARKER = "admin_role_changed:"


async def _committed_is_admin(owner_url: str, user_id: str) -> bool | None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            value = (
                await conn.execute(
                    sa.text("SELECT is_admin FROM users WHERE id = :id"), {"id": user_id}
                )
            ).scalar_one_or_none()
    finally:
        await engine.dispose()
    return None if value is None else bool(value)


def _audit_fields(line: str) -> dict[str, str]:
    payload = line.split(_AUDIT_MARKER, 1)[1]
    return dict(pair.split("=", 1) for pair in payload.split())


class _CommittedStateProbe(logging.Handler):
    """At the instant the audit line is emitted, read the target from ANOTHER connection.

    If the line is emitted inside the transaction, the other connection still
    sees the old ``is_admin`` (or no row, for an ``INSERT``): that is how "after
    the commit" is verified rather than assumed. The read runs in its own thread
    and event loop because ``emit`` is called from inside the app's loop.
    """

    def __init__(self, owner_url: str) -> None:
        super().__init__(level=logging.INFO)
        self._owner_url = owner_url
        self.seen: list[tuple[str, bool | None | str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if _AUDIT_MARKER not in message:
            return
        target = _audit_fields(message)["target_id"]
        box: list[bool | None] = []
        reader = threading.Thread(
            target=lambda: box.append(asyncio.run(_committed_is_admin(self._owner_url, target)))
        )
        reader.start()
        reader.join(timeout=15)
        self.seen.append((target, box[0] if box else "timeout"))


class _Audit:
    """Real logging, configured INSIDE the test body by ``start()``.

    Not in the fixture, and it is not cosmetic: ``configure_logging`` binds its
    handler to the ``sys.stdout`` of the moment, and pytest swaps a DIFFERENT
    capture stream in for the call phase than the one active during fixture
    setup. Configured in the fixture, every line went to a stream ``capsys`` no
    longer reads, and ``lines()`` returned ``[]`` for a line that WAS emitted —
    which would have made the negative tests pass for the wrong reason.
    """

    def __init__(self, owner_url: str, capsys: pytest.CaptureFixture[str]) -> None:
        self._owner_url = owner_url
        self._capsys = capsys
        self.probe = _CommittedStateProbe(owner_url)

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
        root.addHandler(self.probe)
        # Positive control: the capture path MUST work, or an empty result
        # would prove nothing about the code.
        logging.getLogger("mobeats_kb.audit").info("audit-capture-control")
        assert "audit-capture-control" in self._capsys.readouterr().out, (
            "the audit capture is blind: configure_logging's handler does not reach capsys"
        )

    def lines(self) -> list[str]:
        return [
            line for line in self._capsys.readouterr().out.splitlines() if _AUDIT_MARKER in line
        ]


@pytest.fixture
def audit(owner_url: str, capsys: pytest.CaptureFixture[str]) -> Iterator[_Audit]:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield _Audit(owner_url, capsys)
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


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
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """Asking for the current type: 200 with the current row, floor and log untouched.

    Both directions: promoting an Admin, and demoting a Member (who keeps their
    Area and Level — a no-op MUST NOT run the clearing write).
    """
    audit.start()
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
    assert audit.lines() == [], "a no-op MUST NOT emit the audit line"


# ---------------------------------------------------------------------------
# B2 — the last-active-Admin guard
# ---------------------------------------------------------------------------


async def test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """The only active Admin demotes themselves: 409, and row, floor and log stay put."""
    audit.start()
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    await _add_user(owner_url, org, is_admin=False, member_subject=True)
    before = await _read_user(owner_url, admin)
    client = make_client(org, admin, _FULL_ADMIN)

    resp = _put_role(client, admin, is_admin=False)

    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")
    assert await _read_user(owner_url, admin) == before
    assert audit.lines() == [], "a rejected change MUST NOT emit the audit line"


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


def _activity_observer(owner_url: str) -> AsyncEngine:
    """An engine for POLLING ``pg_stat_activity``: every statement is its own transaction.

    Postgres snapshots ``pg_stat_activity`` at its FIRST read inside a
    transaction and serves that same snapshot until the transaction ends
    (``pg_stat_clear_snapshot``). A plain ``engine.connect()`` autobegins on
    the first ``execute`` and never commits inside the loop, so every poll
    after the first re-read a frozen picture: if the first read came before
    the other session reached the lock, the wait was invisible for the whole
    timeout. With ``AUTOCOMMIT`` each poll reads the server as it is now.

    Measured 2026-09-24: the PATCH test failed only on Linux (the CI runner),
    9 of 10 full-file runs in a ``python:3.12`` container, while the PATCH sat
    in its ``FOR UPDATE`` target read (asyncio await chain) and the
    observer reported zero other client backends. On Windows the observer's
    own connect was slow enough that its first read usually came late.
    """
    return create_async_engine(owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT")


async def _wait_until_waiting_on_a_lock(owner_url: str, pid: int, timeout_s: float = 15.0) -> None:
    engine = _activity_observer(owner_url)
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


async def _wait_until_some_other_app_backend_waits_on_a_lock(
    owner_url: str, *, not_pid: int, timeout_s: float = 15.0
) -> str | None:
    """Like ``_wait_until_waiting_on_a_lock``, for a request whose pid is unknown.

    The ``PATCH`` runs through the app's own sessionmaker inside a TestClient,
    so its backend pid is not observable from here. Any ``mobeats_app`` backend
    other than T1 that waits on a lock is the request: nothing else runs.

    Returns ``None`` once the wait is observed. On timeout it does NOT raise:
    it returns a snapshot of the other ``mobeats_app`` backends, so the caller
    can release T1, collect what the PATCH actually answered, and put both in
    the failure. Raising here lost the response, which is the one fact that
    tells "never reached the lock" apart from "waited on something else".
    """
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
                        "SELECT pid, datname, state, wait_event_type, wait_event, "
                        "left(query, 80) AS query FROM pg_stat_activity "
                        "WHERE usename = :app AND pid <> :pid"
                    ),
                    {"app": _APP_USER, "pid": not_pid},
                )
            ).all()
            return f"other {_APP_USER} backends after {timeout_s}s: {[tuple(r) for r in others]}"
    finally:
        await engine.dispose()


async def test_patch_users_concurrent_with_a_promotion_answers_422_not_500(
    owner_url: str, app_url: str, make_client: _ClientFactory
) -> None:
    """A ``PATCH`` racing a promotion of the same user waits, re-reads, and answers 422.

    RESILIENCE-001 of the 4R. T1 promotes an unassigned Member and stays OPEN.
    The ``PATCH`` (real route, real sessionmaker as ``mobeats_app``) assigns an
    Area+Level to that same user. Without a lock on the target read, the PATCH
    sees ``is_admin = false`` (T1 has not committed), passes the 422 check, and
    its ``UPDATE`` blocks on the row; when T1 commits, READ COMMITTED re-applies
    the ``UPDATE`` on the new version and ``users_subject_shape`` rejects a
    Level on an Admin: a 500. With ``FOR UPDATE`` on the target read the PATCH
    waits THERE, re-reads an Admin, and gives the 422 the handler promises.

    The test waits until Postgres reports the request waiting on a lock before
    T1 commits, so it reads an outcome, not a timing.
    """
    from mobeats_kb.api.routers.users import apply_admin_role_change

    org = await _new_org(owner_url)
    caller = await _add_user(owner_url, org, is_admin=True)
    target = await _add_user(owner_url, org, is_admin=False)
    client = make_client(org, caller, _FULL_ADMIN)
    body = {"area_id": org.area_id, "level_id": org.level_id}

    # Control: the SAME body on an uncontended Member is a 200. The route masks
    # the detail of a 422 ("HTTP Error"), so this is what ties the 422 below to
    # the "target is an administrator" branch and not to an incoherent body.
    control = client.patch(
        f"/users/{await _add_user(owner_url, org, is_admin=False)}", json=body, headers=_BEARER
    )
    assert control.status_code == 200, f"control: {control.status_code}: {control.text}"

    engine_1 = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    try:
        async with engine_1.connect() as conn_1:
            await _assert_is_the_app_role_under_rls(conn_1)
            pid_1 = int((await conn_1.execute(sa.text("SELECT pg_backend_pid()"))).scalar_one())
            await conn_1.commit()

            trans_1 = await conn_1.begin()
            await set_tenant_guc(
                conn_1,
                Claims(
                    sub=caller,
                    org_id=org.org_id,
                    project_ids=(),
                    roles={},
                    jti="jti-patch-race",
                    exp=9_999_999_999,
                ),
            )
            promoted = await apply_admin_role_change(conn_1, target_id=target, make_admin=True)
            assert promoted.changed is True

            patch = asyncio.create_task(
                asyncio.to_thread(
                    client.patch,
                    f"/users/{target}",
                    json=body,
                    headers=_BEARER,
                )
            )
            never_waited = await _wait_until_some_other_app_backend_waits_on_a_lock(
                owner_url, not_pid=pid_1
            )
            if never_waited is not None:
                # Release T1 and collect the PATCH anyway: its answer is the
                # diagnosis (e.g. a 500 from a connection it could not open).
                await trans_1.rollback()
                late = await asyncio.wait_for(patch, timeout=15)
                raise AssertionError(
                    f"the PATCH never waited on a lock; it answered "
                    f"{late.status_code}: {late.text}; {never_waited}"
                )
            await trans_1.commit()
            resp = await asyncio.wait_for(patch, timeout=15)
    finally:
        await engine_1.dispose()

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")
    row = await _read_user(owner_url, target)
    assert row.is_admin is True
    assert row.level_id is None and row.subarea_id is None, (
        "the promotion MUST stand untouched: the PATCH wrote nothing"
    )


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
    from mobeats_kb.application.services import admin_role_audit

    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    monkeypatch.setattr(admin_role_audit, "_app_clock", lambda: _FROZEN_APP_CLOCK)

    resp = _put_role(make_client(org, actor, _FULL_ADMIN), member, is_admin=True)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    floor = (await _read_user(owner_url, member)).tokens_valid_from
    assert floor == datetime.fromtimestamp(1_800_000_001, tz=UTC), floor
    assert floor.microsecond == 0
    assert not await _token_passes(identity_adapter, member, 1_800_000_000), "same second: 401"
    assert await _token_passes(identity_adapter, member, 1_800_000_001), "next second passes"


# ---------------------------------------------------------------------------
# B3 — audit line (mobeats_kb.audit, INFO, after the commit, ids only)
# ---------------------------------------------------------------------------


async def test_admin_role_change_emits_one_audit_line_after_commit(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """Promote then demote: exactly two INFO lines, full "before/after", no email.

    ``probe.seen`` is what proves "after the commit": at the instant each line
    was emitted, another connection already saw the new ``is_admin``.
    """
    audit.start()
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    admin_b = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    client = make_client(org, actor, _FULL_ADMIN)

    assert _put_role(client, member, is_admin=True).status_code == 200
    assert _put_role(client, admin_b, is_admin=False).status_code == 200

    lines = audit.lines()
    assert len(lines) == 2, lines
    for line in lines:
        assert " INFO mobeats_kb.audit " in line, line
        assert "@" not in line, f"the audit line MUST carry ids only, never an email: {line}"
    promote, demote = (_audit_fields(line) for line in lines)
    assert promote == {
        "org_id": org.org_id,
        "actor_id": actor,
        "target_id": member,
        "before_is_admin": "false",
        "after_is_admin": "true",
        "before_level_id": org.level_id,
        "before_subarea_id": org.subarea_id,
        "via": "put_admin_role",
    }
    assert demote == {
        "org_id": org.org_id,
        "actor_id": actor,
        "target_id": admin_b,
        "before_is_admin": "true",
        "after_is_admin": "false",
        "before_level_id": "none",
        "before_subarea_id": "none",
        "via": "put_admin_role",
    }
    assert audit.probe.seen == [(member, True), (admin_b, False)], (
        "each line MUST be emitted after the commit: another connection has to see the "
        f"new type at emission time, got {audit.probe.seen}"
    )


async def test_admin_role_change_rejected_or_noop_emits_no_audit_line(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """A 409, a no-op and a 403 leave no audit trace."""
    audit.start()
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    as_admin = make_client(org, admin, _FULL_ADMIN)

    assert _put_role(as_admin, admin, is_admin=False).status_code == 409
    assert _put_role(as_admin, admin, is_admin=True).status_code == 200
    as_member = make_client(
        org, member, AccessProfile(is_admin=False, platform_permissions=PLATFORM_PERMISSION_KEYS)
    )
    assert _put_role(as_member, member, is_admin=True).status_code == 403

    assert audit.lines() == []
    assert audit.probe.seen == []


def _new_user_body(*, is_admin: bool) -> dict[str, Any]:
    return {
        "first_name": "Nueva",
        "last_name": "Persona",
        "email": f"alta.{uuid.uuid4().hex[:8]}@rol.test",
        "is_admin": is_admin,
    }


async def test_post_users_admin_emits_the_audit_line_and_member_does_not(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """Creating an Admin logs ``via=post_users`` with ``before_is_admin=absent``; a Member, nothing."""
    audit.start()
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    client = make_client(org, actor, _FULL_ADMIN)

    created_admin = client.post("/users", json=_new_user_body(is_admin=True), headers=_BEARER)
    created_member = client.post("/users", json=_new_user_body(is_admin=False), headers=_BEARER)

    assert created_admin.status_code == 201, created_admin.text
    assert created_member.status_code == 201, created_member.text
    lines = audit.lines()
    assert len(lines) == 1, lines
    assert " INFO mobeats_kb.audit " in lines[0], lines[0]
    assert "@" not in lines[0], lines[0]
    new_id = created_admin.json()["id"]
    assert _audit_fields(lines[0]) == {
        "org_id": org.org_id,
        "actor_id": actor,
        "target_id": new_id,
        "before_is_admin": "absent",
        "after_is_admin": "true",
        "before_level_id": "none",
        "before_subarea_id": "none",
        "via": "post_users",
    }
    assert audit.probe.seen == [(new_id, True)], (
        f"the alta line MUST be emitted after the INSERT commits: {audit.probe.seen}"
    )


async def test_post_users_admin_rejected_with_409_or_422_emits_no_audit_line(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """An Admin alta that answers 409 (duplicate email) or 422 leaves no audit trace.

    RELIABILITY-001 of the 4R. The line is emitted after the ``try`` that holds
    the transaction; the 409 is an ``HTTPException`` raised INSIDE that ``try``.
    Moving the log into a ``finally:`` would emit it for an alta that never
    committed, naming a ``target_id`` that does not exist. The 409 is what kills
    that mutant.

    The 422 half is a guard of a different kind: with ``is_admin=true`` the
    only 422 is the SHAPE one (an Admin with an Area/Level), which Pydantic
    raises before the handler runs, so no placement of the log inside the
    handler can emit it. There is no coherence 422 on this branch: the
    coherence check only runs for a Member.
    """
    audit.start()
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    existing = await _add_user(owner_url, org, is_admin=False)
    client = make_client(org, actor, _FULL_ADMIN)

    duplicate = client.post(
        "/users",
        json={**_new_user_body(is_admin=True), "email": f"u.{existing[:8]}@rol.test"},
        headers=_BEARER,
    )
    incoherent = client.post(
        "/users",
        json={**_new_user_body(is_admin=True), "area_id": org.area_id, "level_id": org.level_id},
        headers=_BEARER,
    )

    assert duplicate.status_code == 409, duplicate.text
    assert incoherent.status_code == 422, incoherent.text
    assert audit.lines() == [], "a rejected alta MUST NOT leave an admin_role_changed line"
    assert audit.probe.seen == []


# ---------------------------------------------------------------------------
# 1.10 — pins of the POST /users gate for the admin flag (born green: the gate
# exists; their red is proven by mutation in the gates cluster)
# ---------------------------------------------------------------------------


async def _email_exists(owner_url: str, email: str) -> bool:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(sa.text("SELECT 1 FROM users WHERE email = :e"), {"e": email})
            ).first()
    finally:
        await engine.dispose()
    return row is not None


async def test_post_users_admin_by_admin_without_the_creation_key_returns_403(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """An Admin with ``crear_editar_desactivar_usuarios`` unchecked creates nobody."""
    org = await _new_org(owner_url)
    actor = await _add_user(owner_url, org, is_admin=True)
    keys_without_creation = tuple(
        key for key in ADMIN_PERMISSION_KEYS if key != "crear_editar_desactivar_usuarios"
    )
    client = make_client(
        org, actor, AccessProfile(is_admin=True, admin_permissions=keys_without_creation)
    )
    body = _new_user_body(is_admin=True)

    resp = client.post("/users", json=body, headers=_BEARER)

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert not await _email_exists(owner_url, body["email"])


async def test_post_users_admin_by_a_member_returns_403(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """A Member holding every platform permission cannot create an Admin."""
    org = await _new_org(owner_url)
    member = await _add_user(owner_url, org, is_admin=False, member_subject=True)
    client = make_client(
        org,
        member,
        AccessProfile(
            is_admin=False,
            platform_permissions=PLATFORM_PERMISSION_KEYS,
            admin_permissions=("crear_editar_desactivar_usuarios",),
        ),
    )
    body = _new_user_body(is_admin=True)

    resp = client.post("/users", json=body, headers=_BEARER)

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert not await _email_exists(owner_url, body["email"])
