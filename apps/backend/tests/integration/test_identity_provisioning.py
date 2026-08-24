"""Integration tests: identity resolution, mobeats_identity role, D6 paths.

Spec: identity-provisioning
  §ciclo-de-vida-de-usuario-por-estado-y-busqueda-por-email
  §mobeats-identity-rol-de-lectura-pre-guc
  §get-me-resuelve-identidad-permisos-y-colecciones-desde-la-base
  §activacion-idempotente-de-usuario-pending-bajo-concurrencia
  §revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist
Design: §3 (insertion point), §4 (mobeats_identity role), §5 (revocation).

THESE TESTS DO NOT RUN WITHOUT DOCKER
--------------------------------------
Every fixture skips when the Docker daemon is unreachable; with
``KB_REQUIRE_INTEGRATION=1`` a skip is fatal (``tests/support/integration_gate.py``).
"""

from __future__ import annotations

import time
import uuid
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.ports.identity_port import IdentityResolutionError
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_IDENTITY_USER = "mobeats_identity"
_IDENTITY_PASSWORD = "mobeats_identity_dev"  # noqa: S105 - throwaway test container credential

ORG_A = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def identity_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_IDENTITY_USER, _IDENTITY_PASSWORD)


@pytest.fixture(scope="module")
async def org(owner_engine_url: str) -> str:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": ORG_A, "n": "Org A"},
        )
    await engine.dispose()
    return ORG_A


@pytest.fixture
async def owner_conn(owner_engine_url: str, org: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
def identity_sessionmaker(
    identity_engine_url: str,
) -> async_sessionmaker[AsyncSession]:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    engine = create_async_engine(identity_engine_url, poolclass=sa.pool.NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def app_sessionmaker(app_engine_url: str) -> async_sessionmaker[AsyncSession]:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def adapter(
    identity_sessionmaker: async_sessionmaker[AsyncSession],
    app_sessionmaker: async_sessionmaker[AsyncSession],
) -> PostgresIdentityAdapter:
    return PostgresIdentityAdapter(
        identity_sessionmaker=identity_sessionmaker, app_sessionmaker=app_sessionmaker
    )


async def _insert_user(
    owner_conn: AsyncConnection,
    *,
    org_id: str,
    email: str,
    status: str = "pending",
    idp_subject: str | None = None,
    tokens_valid_from: Any | None = None,
) -> str:
    user_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    params: dict[str, Any] = {
        "id": user_id,
        "org": org_id,
        "email": email,
        "name": email.split("@")[0],
        "status": status,
        "sub": idp_subject,
    }
    sql = (
        "INSERT INTO users (id, org_id, email, display_name, status, idp_subject"
        + (", tokens_valid_from" if tokens_valid_from is not None else "")
        + ") VALUES (:id, :org, :email, :name, :status, :sub"
        + (", :tvf" if tokens_valid_from is not None else "")
        + ")"
    )
    if tokens_valid_from is not None:
        params["tvf"] = tokens_valid_from
    await owner_conn.execute(sa.text(sql), params)
    await owner_conn.commit()
    return user_id


# ---------------------------------------------------------------------------
# D6: the four resolution paths
# ---------------------------------------------------------------------------


async def test_login_unknown_email_returns_401(adapter: PostgresIdentityAdapter, org: str) -> None:
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email="nobody@example.com", sub="sub-x", iat=None)


async def test_login_pending_user_activates_and_stores_idp_subject(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "pending@example.com"
    user_id = await _insert_user(owner_conn, org_id=org, email=email, status="pending")

    identity = await adapter.resolve(email=email, sub="sub-new", iat=None)
    assert identity.status == "active"
    assert identity.user_id == user_id

    row = (
        await owner_conn.execute(
            sa.text("SELECT status, idp_subject, activated_at FROM users WHERE id = :id"),
            {"id": user_id},
        )
    ).first()
    assert row is not None
    assert row.status == "active"
    assert row.idp_subject == "sub-new"
    assert row.activated_at is not None


async def test_login_inactive_user_returns_401(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "inactive@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="inactive", idp_subject="sub-i")
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-i", iat=None)


async def test_login_active_user_with_mismatched_subject_returns_401(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "active-mismatch@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="active", idp_subject="sub-A")
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-B", iat=None)


# ---------------------------------------------------------------------------
# mobeats_identity — the pre-GUC read role (R4)
# ---------------------------------------------------------------------------


async def test_mobeats_identity_sees_nothing_with_org_guc_set(
    identity_engine_url: str, owner_conn: AsyncConnection, org: str
) -> None:
    """``mobeats_identity`` sees 0 rows once ANY org GUC is set — R4/design §4.

    The GUC is set to an org that owns NO rows here on purpose, not to
    ``org`` itself: `users` also carries the pre-existing, TO-clause-less
    `tenant_isolation_users` policy (B2 migration), which is PERMISSIVE and
    therefore OR'd with `identity_lookup_users`. If the GUC matched an
    EXISTING row's org, that other policy — not this one — would explain a
    passing assertion, and the test would say nothing about
    `identity_lookup_users` specifically. A GUC that matches NOTHING makes
    both policies deny for the same, unambiguous reason: this role's window
    is closed the moment the GUC is non-empty, regardless of which org.
    """
    await _insert_user(owner_conn, org_id=org, email="visible-check@example.com")
    other_org = str(uuid.uuid4())

    # `set_config(..., true)` is SET LOCAL semantics: it only has an effect
    # inside an explicit transaction. `engine.begin()` (not bare `.connect()`)
    # is what keeps the SET and the SELECT in the SAME transaction — without
    # it Postgres warns and silently drops the GUC, and the SELECT would run
    # with no org GUC at all (a false pass for this negative test, not a
    # true one).
    engine = create_async_engine(identity_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": other_org}
            )
            rows = (await conn.execute(sa.text("SELECT id FROM users"))).all()
    finally:
        await engine.dispose()
    assert rows == []


async def test_mobeats_app_sees_nothing_without_org_guc(
    app_engine_url: str, owner_conn: AsyncConnection, org: str
) -> None:
    await _insert_user(owner_conn, org_id=org, email="app-role-check@example.com")

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            rows = (await conn.execute(sa.text("SELECT id FROM users"))).all()
    finally:
        await engine.dispose()
    assert rows == []


async def test_mobeats_identity_grant_covers_exactly_six_columns(
    owner_conn: AsyncConnection,
) -> None:
    rows = (
        await owner_conn.execute(
            sa.text(
                "SELECT column_name FROM information_schema.column_privileges "
                "WHERE grantee = 'mobeats_identity' AND table_name = 'users' "
                "AND privilege_type = 'SELECT'"
            )
        )
    ).all()
    columns = {r[0] for r in rows}
    assert columns == {"id", "org_id", "email", "status", "idp_subject", "tokens_valid_from"}


# ---------------------------------------------------------------------------
# Concurrent pending activation (R2)
# ---------------------------------------------------------------------------


async def test_concurrent_pending_activation_is_idempotent(
    identity_sessionmaker: async_sessionmaker[AsyncSession],
    app_sessionmaker: async_sessionmaker[AsyncSession],
    owner_conn: AsyncConnection,
    org: str,
) -> None:
    email = "concurrent@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="pending")

    adapter_a = PostgresIdentityAdapter(identity_sessionmaker, app_sessionmaker)
    adapter_b = PostgresIdentityAdapter(identity_sessionmaker, app_sessionmaker)

    import asyncio

    results = await asyncio.gather(
        adapter_a.resolve(email=email, sub="sub-race", iat=None),
        adapter_b.resolve(email=email, sub="sub-race", iat=None),
        return_exceptions=True,
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result
        assert result.status == "active"


# ---------------------------------------------------------------------------
# tokens_valid_from — per-token revocation (design §5)
# ---------------------------------------------------------------------------


async def test_tokens_valid_from_invalidates_older_iat_tokens(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "revoke-token@example.com"
    now = int(time.time())
    await _insert_user(
        owner_conn,
        org_id=org,
        email=email,
        status="active",
        idp_subject="sub-r",
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET tokens_valid_from = to_timestamp(:t) WHERE email = :e"),
        {"t": now, "e": email},
    )
    await owner_conn.commit()

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-r", iat=now - 100)

    identity = await adapter.resolve(email=email, sub="sub-r", iat=now + 100)
    assert identity.status == "active"


async def test_deactivating_user_blocks_next_request_without_logout(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "deactivate-me@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="active", idp_subject="sub-d")
    identity = await adapter.resolve(email=email, sub="sub-d", iat=None)
    assert identity.status == "active"

    await owner_conn.execute(
        sa.text("UPDATE users SET status = 'inactive' WHERE email = :e"), {"e": email}
    )
    await owner_conn.commit()

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-d", iat=None)


# ---------------------------------------------------------------------------
# GET /me — resolves from the database, not the token (design §7 S1)
# ---------------------------------------------------------------------------


def _http_claims(*, email: str, sub: str) -> Any:
    """A ``Claims``-shaped mock carrying STALE token custom claims on purpose.

    ``org_id``/``project_ids``/``roles`` here deliberately do NOT match what
    the database will resolve — that mismatch is the whole point of
    ``test_get_me_reflects_database_grants_not_token_claims``: if `/me`
    echoed these instead of the DB-resolved values, the test would fail.
    """
    from mobeats_kb.ports.auth_port import Claims

    return Claims(
        sub=sub,
        org_id=str(uuid.uuid4()),  # stale — MUST be overwritten by resolution
        project_ids=("stale-project",),  # stale
        roles={"stale-project": "org_admin"},  # stale
        jti="jti-me-test",
        exp=9_999_999_999,
        raw={"email": email, "sub": sub, "iat": int(time.time())},
    )


async def test_get_me_reflects_database_grants_not_token_claims(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    from fastapi.testclient import TestClient

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )
    from tests.conftest import make_auth_override

    email = "me-endpoint@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject="sub-me"
    )
    project_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": project_id, "org": org, "n": "Me Test Project"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO role_grants (id, org_id, user_id, scope_type, collection_id, role) "
            "VALUES (:id, :org, :uid, 'collection', :pid, 'analyst')"
        ),
        {"id": str(uuid.uuid4()), "org": org, "uid": user_id, "pid": project_id},
    )
    await owner_conn.commit()

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    get_identity_engine.cache_clear()
    get_identity_sessionmaker.cache_clear()
    get_identity_resolver.cache_clear()

    import os

    os.environ["APP_DATABASE_URL"] = app_engine_url
    os.environ["IDENTITY_DATABASE_URL"] = identity_engine_url

    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(
        _http_claims(email=email, sub="sub-me")
    )
    # This test wants the REAL PostgresIdentityAdapter, not the autouse
    # `_PassthroughIdentityResolver` default (tests/conftest.py) — that
    # default exists precisely so OTHER tests don't need to know identity
    # resolution exists; this one is the one that DOES care, so it removes
    # the default for its own duration.
    app.dependency_overrides.pop(get_identity_resolver, None)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/me", headers={"Authorization": "Bearer irrelevant"})
    finally:
        app.dependency_overrides.pop(get_auth_port, None)
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["org_id"] == org
    assert body["status"] == "active"
    assert body["project_ids"] == [project_id]
    assert body["roles"] == {project_id: "analyst"}


async def test_get_me_without_token_returns_401() -> None:
    from fastapi.testclient import TestClient

    from mobeats_kb.api.main import app

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/me")
    assert resp.status_code == 401
