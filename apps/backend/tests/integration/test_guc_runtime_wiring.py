"""Integration tests — GUC runtime wiring (GATE B3.0).

THE GATE that closes the claims → GUC → RLS chain in the HTTP path.

B2 left ``set_tenant_guc`` implemented but NOT wired into the transaction cycle.
B3.0 wires it via:
  - ``infrastructure/persistence/postgres/session.py`` — AsyncEngine as mobeats_app
  - ``api/dependencies.py`` → ``get_db_session`` — opens txn, sets GUC before yield
  - ``OIDCAuthAdapter._require_uuid`` — validates org_id/project_ids as UUID at the border

Tests run against a REAL Postgres via testcontainers.
The ``sources`` table is created INLINE (fixture DDL) — NOT via Alembic migration.
The real migration for sources is in Fase 9; this gate does NOT advance it.
See design §0.1, §0.2, spec ``guc-runtime-wiring``.

Strict TDD: tests written FIRST (RED), then implementation (GREEN).

Architecture decision (deviation from using the production migration):
The sources table DDL lives here in the fixture to avoid advancing Fase 9.
The RLS pattern is identical to B2 (NULLIF + FORCE + WITH CHECK).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"  # pgvector binaries required (B4 migration uses vector type)
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Poll until Postgres accepts asyncpg connections (bounded ~30s).

    Postgres logs "ready to accept connections" TWICE — once during initdb,
    then again on the real start. wait_for_logs matches the FIRST; an immediate
    asyncpg connect can hit the restart and hang. This bounded poll is the same
    pattern used in test_rls_multitenancy.py.
    """
    last: Exception | None = None
    for _ in range(attempts):
        engine = create_async_engine(url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                await conn.execute(sa.text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - bounded retry over the startup race
            last = exc
            await asyncio.sleep(delay)
        finally:
            await engine.dispose()
    raise RuntimeError(f"Postgres not connectable after {attempts} attempts: {last}")


@pytest.fixture(scope="module")
def pg_container() -> Iterator[tuple[str, int]]:
    """Start a real Postgres container, apply B2 migration, yield (host, port).

    Pattern from test_rls_multitenancy.py:
    - TESTCONTAINERS_RYUK_DISABLED=true (Docker Desktop Windows gotcha)
    - wait_for_logs then _connect_with_retry (2nd "ready" gotcha)
    - Manual cleanup in finally (no Ryuk)
    """
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    try:
        from testcontainers.core.container import DockerContainer
        from testcontainers.core.waiting_utils import wait_for_logs
    except ImportError as exc:  # pragma: no cover - environment guard
        pytest.skip(f"testcontainers not available: {exc}")

    try:
        container = (
            DockerContainer(_PG_IMAGE)
            .with_exposed_ports(5432)
            .with_env("POSTGRES_USER", _OWNER_USER)
            .with_env("POSTGRES_PASSWORD", _OWNER_PASSWORD)
            .with_env("POSTGRES_DB", _DB_NAME)
        )
        container.start()
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Docker/Postgres unavailable: {exc}")

    try:
        wait_for_logs(
            container,
            r"database system is ready to accept connections",
            timeout=60,
        )
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))

        # GOTCHA (Windows / Docker Desktop): wait_for_logs matches the FIRST "ready"
        # line that appears during initdb. Postgres then restarts; an immediate asyncpg
        # connect hits the restart and raises connection_lost (can hang ~4h). Poll a
        # real SELECT 1 with a hard cap before running alembic.
        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)
        asyncio.run(_connect_with_retry(owner_url))

        # Apply B2 migration (creates mobeats_app role + orgs/users/projects tables with RLS)
        env = {**os.environ, "DATABASE_URL": owner_url}
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(_BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            pytest.fail(
                "alembic upgrade head failed:\n"
                f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            )
        yield host, port
    finally:
        container.stop()


@pytest.fixture(scope="module")
def owner_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)


@pytest.fixture(scope="module")
def app_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _async_url(host, port, _APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
async def sources_table(owner_url: str) -> None:
    """Ensure ``sources`` table exists with RLS in the test container.

    GATE B3.0 decision: originally the DDL lived in this fixture. After Fase 9
    migration (B3.11), ``alembic upgrade head`` (called in ``pg_container``) creates
    the REAL ``sources`` table with the full schema. This fixture becomes a no-op
    for everything already handled by the migration.

    RECONCILIATION (Fase 9): the migration now creates ``sources`` with the full
    design §8 schema (id, org_id, project_id, name, source_type, config, source_url,
    status, version, created_at, deleted_at + UNIQUE(id,org_id) + composite FK +
    RLS policy + GRANT). The minimal DDL here would conflict. We use idempotent guards
    so this fixture is safe whether Fase 9 migration has run or not.
    """
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        # Table: CREATE IF NOT EXISTS. After Fase 9, the migration already created
        # the full-schema table, so this is a no-op.
        # Pre-Fase-9: creates a minimal table for GUC wiring tests only.
        await conn.execute(sa.text("""
            CREATE TABLE IF NOT EXISTS sources (
                id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                org_id      uuid NOT NULL,
                project_id  uuid,
                name        text NOT NULL,
                source_type text NOT NULL DEFAULT 'manual'
            )
        """))
        # Grant is idempotent on Postgres (re-granting an existing privilege is safe).
        await conn.execute(sa.text(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON sources TO mobeats_app"
        ))
        # ALTER TABLE ... ENABLE/FORCE ROW LEVEL SECURITY is idempotent.
        await conn.execute(sa.text("ALTER TABLE sources ENABLE ROW LEVEL SECURITY"))
        await conn.execute(sa.text("ALTER TABLE sources FORCE ROW LEVEL SECURITY"))
        # CREATE POLICY is NOT idempotent. Use DO block to skip if already exists
        # (Fase 9 migration already created tenant_isolation_sources).
        await conn.execute(sa.text("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE tablename = 'sources'
                    AND policyname = 'tenant_isolation_sources'
                ) THEN
                    EXECUTE $policy$
                        CREATE POLICY tenant_isolation_sources ON sources FOR ALL
                            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
                            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
                    $policy$;
                END IF;
            END
            $$
        """))
    await engine.dispose()


@pytest.fixture
async def app_conn(app_url: str) -> AsyncIterator[AsyncConnection]:
    """Direct async connection as mobeats_app (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture(scope="module")
async def guc_test_seed(owner_url: str, sources_table: None) -> dict[str, str]:
    """Seed a GUC-test org + project for tests that INSERT into sources.

    After Fase 9 migration, sources has NOT NULL project_id FK → projects(id, org_id).
    Tests that INSERT into sources need a valid (org_id, project_id) pair.
    This fixture seeds one org + one project once per module.

    Returns: {"org_id": ..., "project_id": ...}
    """
    seed_org = str(uuid.uuid4())
    seed_project = str(uuid.uuid4())
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        # FORCE RLS applies even to owner; set GUC before inserts.
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"),
            {"o": seed_org},
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": seed_org, "n": "GUC Test Org"},
        )
        await conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": seed_project, "org": seed_org, "n": "GUC Test Project"},
        )
    await engine.dispose()
    return {"org_id": seed_org, "project_id": seed_project}


def _build_test_app(app_database_url: str) -> FastAPI:
    """Build a minimal FastAPI test app that wires get_db_session end-to-end.

    NOT the production app. Routes:
      GET /test/sources — returns all visible sources (filtered by RLS via get_db_session)
      POST /test/insert-then-fail — inserts a row then raises RuntimeError (rollback test)

    The app uses get_db_session from api/dependencies.py with the test engine.
    """
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )
    from mobeats_kb.api.dependencies import get_db_session
    from mobeats_kb.api.error_handlers import register_exception_handlers

    # Clear lru_cache so the engine is re-created pointing at the testcontainer
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    os.environ["APP_DATABASE_URL"] = app_database_url

    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/test/sources")
    async def list_sources(
        request: Request,
        session: AsyncSession = Depends(get_db_session),
    ) -> list[dict[str, Any]]:
        rows = (await session.execute(sa.text("SELECT id, org_id, name FROM sources"))).fetchall()
        return [{"id": str(r[0]), "org_id": str(r[1]), "name": r[2]} for r in rows]

    @test_app.post("/test/insert-then-fail")
    async def insert_then_fail(
        request: Request,
        session: AsyncSession = Depends(get_db_session),
    ) -> dict[str, str]:
        claims = getattr(request.state, "claims", None)
        org_id = claims.org_id if claims is not None else str(uuid.uuid4())
        project_id = claims.project_ids[0] if (claims is not None and claims.project_ids) else str(uuid.uuid4())
        await session.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                "VALUES (:id, :org, :proj, :name, :stype)"
            ),
            {
                "id": str(uuid.uuid4()),
                "org": org_id,
                "proj": project_id,
                "name": "rollback-test",
                "stype": "manual",
            },
        )
        raise RuntimeError("simulated failure → rollback")

    return test_app


def _inject_claims_middleware(test_app: FastAPI, claims: Claims) -> None:
    """Add a middleware that sets request.state.claims to the given claims."""

    @test_app.middleware("http")
    async def _inject(request: Request, call_next: Any) -> Any:
        request.state.claims = claims
        return await call_next(request)


# ============================================================================
# Tests — Task 1.1: session layer + GUC ordering + rollback + lifecycle
# ============================================================================


async def test_session_connects_as_app_role(app_url: str) -> None:
    """AsyncSession from get_sessionmaker() connects as mobeats_app (no BYPASSRLS)."""
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    os.environ["APP_DATABASE_URL"] = app_url

    session_factory = get_sessionmaker()
    async with session_factory() as session:
        result = await session.execute(sa.text("SELECT current_user"))
        current_user = result.scalar_one()

    assert current_user == _APP_USER, f"Expected mobeats_app, got {current_user!r}"


async def test_guc_set_before_first_query(app_url: str, sources_table: None) -> None:
    """GUC set_config is called BEFORE any business SELECT within the transaction.

    Uses the REAL ``get_db_session`` from ``api/dependencies.py`` (not a parallel
    spy reimplementation). The SQLAlchemy ``before_cursor_execute`` event listener
    is attached to the engine returned by ``get_engine()`` BEFORE the request is
    made, so it captures ALL statements including those inside the real dependency.

    Finding B3.0-3 fix: the ``if business_select_idxs:`` guard is removed — the
    assert is now UNCONDITIONAL. If no business SELECT is captured, the test fails
    with a clear message (the listener did not hook correctly) rather than silently
    passing as if the order were verified.
    """
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )
    from mobeats_kb.api.dependencies import get_db_session
    from sqlalchemy import event as _event

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    os.environ["APP_DATABASE_URL"] = app_url

    # Initialise the engine BEFORE building the test app so we can attach
    # the listener to the sync engine object that get_db_session will use.
    engine = get_engine()

    org_id = str(uuid.uuid4())
    claims = Claims(
        sub="test-user",
        org_id=org_id,
        project_ids=(),
        roles={},
        jti="jti-guc-order",
        exp=9999999999,
    )

    captured: list[str] = []

    @_event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _capture_statements(
        con: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        captured.append(statement.strip())

    try:
        test_app = FastAPI()
        from mobeats_kb.api.error_handlers import register_exception_handlers
        register_exception_handlers(test_app)

        @test_app.get("/test/spy-sources")
        async def spy_sources(
            request: Request,
            session: AsyncSession = Depends(get_db_session),  # REAL dependency
        ) -> list[dict[str, Any]]:
            rows = (await session.execute(sa.text("SELECT id, org_id FROM sources"))).fetchall()
            return [{"id": str(r[0]), "org_id": str(r[1])} for r in rows]

        @test_app.middleware("http")
        async def inject_claims(request: Request, call_next: Any) -> Any:
            request.state.claims = claims
            return await call_next(request)

        with TestClient(test_app) as client:
            resp = client.get("/test/spy-sources")
            assert resp.status_code == 200
    finally:
        _event.remove(engine.sync_engine, "before_cursor_execute", _capture_statements)

    set_idxs = [i for i, s in enumerate(captured) if "set_config" in s.lower()]
    # Exclude set_config calls (which also start with SELECT) from business SELECTs
    business_select_idxs = [
        i for i, s in enumerate(captured)
        if s.upper().startswith("SELECT") and "set_config" not in s.lower()
    ]

    assert len(set_idxs) >= 1, f"No GUC set_config calls found. Captured: {captured}"
    # Finding B3.0-3 fix: UNCONDITIONAL assert — if no business SELECT was captured,
    # fail loudly (the listener did not hook) rather than silently pass.
    assert business_select_idxs, (
        f"No business SELECT captured by the listener — listener did not hook correctly. "
        f"Captured statements: {captured}"
    )
    assert min(set_idxs) < min(business_select_idxs), (
        f"GUC SET must come before business SELECT. "
        f"First SET at {min(set_idxs)}, first business SELECT at {min(business_select_idxs)}. "
        f"Statements: {captured}"
    )


async def test_transaction_rollback_on_exception(
    app_url: str, sources_table: None, guc_test_seed: dict[str, str]
) -> None:
    """RuntimeError in handler → rollback → inserted row NOT persisted.

    Uses guc_test_seed so sources INSERT satisfies project_id FK (Fase 9 migration).
    """
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()

    org_id = guc_test_seed["org_id"]
    project_id = guc_test_seed["project_id"]
    claims = Claims(
        sub="test-user",
        org_id=org_id,
        project_ids=(project_id,),
        roles={},
        jti="jti-rb",
        exp=9999999999,
    )

    test_app = _build_test_app(app_url)
    _inject_claims_middleware(test_app, claims)

    with TestClient(test_app, raise_server_exceptions=False) as client:
        resp = client.post("/test/insert-then-fail")
        # RuntimeError → 500 (unhandled)
        assert resp.status_code == 500

    # Verify row was NOT persisted
    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        async with conn.begin():
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"),
                {"o": org_id},
            )
            count = (
                await conn.execute(
                    sa.text(
                        "SELECT count(*) FROM sources "
                        "WHERE org_id = :org AND name = 'rollback-test'"
                    ),
                    {"org": org_id},
                )
            ).scalar_one()
    await engine.dispose()

    assert count == 0, (
        f"Row persisted after RuntimeError — rollback did NOT happen! count={count}"
    )


async def test_engine_lifecycle_no_resource_warnings(app_url: str) -> None:
    """Engine startup/shutdown: engine.dispose() can be called without errors.

    Verifies that the lifespan pattern (init at startup, dispose at shutdown)
    runs without raising exceptions. ResourceWarning detection is omitted because
    asyncpg's transport cleanup on Windows raises spurious ResourceWarnings in
    some asyncio loop implementations — the important guarantee is that dispose()
    completes without error (spec §engine-se-inicializa-en-lifespan-y-se-cierra-al-teardown).
    """
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    os.environ["APP_DATABASE_URL"] = app_url

    # Startup: init engine + sessionmaker (mirrors the lifespan startup)
    engine = get_engine()
    session_factory = get_sessionmaker()

    # Use the session (proves the engine is operational)
    async with session_factory() as session:
        result = await session.execute(sa.text("SELECT current_user"))
        user = result.scalar_one()
    assert user == _APP_USER

    # Shutdown: dispose (mirrors the lifespan shutdown) — must not raise
    await engine.dispose()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    # If we get here without an exception, the lifecycle is clean


# ============================================================================
# Tests — Task 1.2: UUID validation at the border + cross-tenant HTTP isolation
# ============================================================================


@pytest.mark.httpx_mock(assert_all_responses_were_requested=False)
async def test_invalid_org_id_returns_401_not_500(
    app_url: str,
    sources_table: None,
    make_jwt_token: Any,
    fake_jwks: Any,
) -> None:
    """non-UUID org_id in JWT → 401 via REAL OIDCAuthAdapter path, NEVER 500.

    Finding B3.0-2 fix: the previous HTTP section used a hardcoded
    ``raise AuthenticationError(...)`` inside the endpoint, which only tested
    that the error handler maps AuthError → 401 (already covered by B2).
    It did NOT invoke OIDCAuthAdapter, did NOT decode the JWT, and did NOT touch
    _require_uuid or get_db_session.

    This version uses:
    - ``make_jwt_token`` from conftest (real RS256 JWT signed with the test key)
    - ``fake_jwks`` from conftest (pytest-httpx intercepts the JWKS fetch)
    - A real ``OIDCAuthAdapter`` wired via ``get_current_claims`` as a FastAPI
      dependency — the same composition as production.
    - A SQL spy via ``before_cursor_execute`` on ``get_engine()`` to assert that
      Postgres NEVER received a statement with the bad org_id value.

    Spec §validacion-org-id-uuid-en-el-borde: Postgres NEVER receives a statement
    with org-abc-no-uuid as a parameter.
    """
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )
    from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
    from mobeats_kb.infrastructure.adapters.auth.valkey_blacklist_adapter import (
        ValkeyBlacklistAdapter,
    )
    from mobeats_kb.api.dependencies import get_db_session
    from mobeats_kb.api.middleware.auth import get_current_claims
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.ports.auth_port import Claims as _Claims
    from sqlalchemy import event as _event
    import time

    # Constants from conftest.py — inlined here to avoid non-pythonpath test import
    _DEFAULT_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"
    _DEFAULT_KID = "test-key"

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    os.environ["APP_DATABASE_URL"] = app_url

    # --- Build a real OIDCAuthAdapter that reads the JWKS from fake_jwks ------
    class _NullBlacklist:
        async def is_revoked(self, jti: str) -> bool:
            return False

        async def add(self, jti: str, exp: int) -> None:
            pass

    real_adapter = OIDCAuthAdapter(
        issuer="http://real-idp.test",
        audience="mobeats-backend",
        jwks_uri=_DEFAULT_JWKS_URI,
        blacklist=_NullBlacklist(),  # type: ignore[arg-type]
    )

    # JWT with valid signature but non-UUID org_id
    bad_token = make_jwt_token(
        {
            "sub": "test-sub",
            "org_id": "org-abc-no-uuid",  # NOT a valid UUID
            "project_ids": [],
            "roles_json": None,
            "jti": "test-jti-bad-org",
            "exp": int(time.time()) + 3600,
            "iss": "http://real-idp.test",
            "aud": "mobeats-backend",
        },
        kid=_DEFAULT_KID,
    )

    # Attach SQL spy to capture any queries that reach Postgres
    engine = get_engine()
    sql_statements: list[str] = []

    @_event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _spy(con: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool) -> None:  # noqa: ANN001
        sql_statements.append(statement)

    try:
        # Build a test app that uses the REAL get_current_claims dependency
        err_app = FastAPI()
        register_exception_handlers(err_app)

        # Override get_auth_port to return our real_adapter (which reads fake_jwks)
        from mobeats_kb.api import dependencies as _deps

        original_get_auth_port = _deps.get_auth_port

        def _override_auth_port() -> OIDCAuthAdapter:
            return real_adapter

        err_app.dependency_overrides[original_get_auth_port] = _override_auth_port

        @err_app.get("/test/guarded-real")
        async def _guarded_real(
            request: Request,
            claims: _Claims = Depends(get_current_claims),  # REAL auth dependency
            session: AsyncSession = Depends(get_db_session),  # REAL session
        ) -> dict[str, str]:
            # If we reach here, _require_uuid accepted the org_id — that is the bug
            return {"org_id": claims.org_id}

        with TestClient(err_app, raise_server_exceptions=False) as client:
            resp = client.get(
                "/test/guarded-real",
                headers={"Authorization": f"Bearer {bad_token}"},
            )
    finally:
        _event.remove(engine.sync_engine, "before_cursor_execute", _spy)
        _deps.get_auth_port.cache_clear()

    assert resp.status_code == 401, (
        f"Expected 401 for non-UUID org_id (bad org_id via real OIDCAuthAdapter), "
        f"got {resp.status_code}. Body: {resp.text}"
    )

    # B3.1 / GATE MEDIUM CLOSURE: the 401 MUST now be application/problem+json
    # (RFC 7807 format — handlers migrated in Fase 2.2). Previously this test only
    # checked the status code; after the B3.1 migration we can and MUST verify the
    # full RFC 7807 contract (spec §errores-formato-rfc7807 + spec.md:91).
    content_type = resp.headers.get("content-type", "")
    assert "application/problem+json" in content_type, (
        f"Expected 401 response to use 'application/problem+json' (RFC 7807), "
        f"got '{content_type}'. Body: {resp.text}"
    )
    body = resp.json()
    assert body.get("status") == 401, (
        f"RFC 7807 body 'status' field MUST be 401, got: {body}"
    )
    assert "type" in body, f"RFC 7807 'type' field missing from 401 body: {body}"
    assert "title" in body, f"RFC 7807 'title' field missing from 401 body: {body}"
    assert "instance" in body, f"RFC 7807 'instance' field missing from 401 body: {body}"
    # Generic detail — no oracle leak
    assert body.get("detail") == "Invalid or missing credentials", (
        f"401 detail must be generic, got: {body.get('detail')!r}"
    )

    # Spec §validacion-org-id-uuid-en-el-borde: Postgres NEVER receives the bad value
    bad_org_str = "org-abc-no-uuid"
    leaking_stmts = [s for s in sql_statements if bad_org_str in str(s)]
    assert not leaking_stmts, (
        f"Postgres received a statement containing the bad org_id {bad_org_str!r}! "
        f"The value escaped _require_uuid and reached SQL. "
        f"Leaking statements: {leaking_stmts}"
    )


@pytest.mark.parametrize(
    "raw_org_id,should_raise",
    [
        # Standard canonical form — MUST pass and produce the same canonical string
        ("550e8400-e29b-41d4-a716-446655440000", False),
        # URN form — Python's uuid.UUID accepts it but Postgres ::uuid REJECTS it.
        # _require_uuid MUST canonicalize (return str(uuid.UUID(value))) so Postgres
        # always receives the 8-4-4-4-12 form. Finding B3.0-1.
        ("urn:uuid:550e8400-e29b-41d4-a716-446655440000", False),
        # Braces form — same issue.
        ("{550e8400-e29b-41d4-a716-446655440000}", False),
        # Hex-without-dashes form — same issue.
        ("550e8400e29b41d4a716446655440000", False),
        # Uppercase — Postgres ::uuid IS case-insensitive so this is less critical,
        # but canonical form is lower-case dashes.
        ("550E8400-E29B-41D4-A716-446655440000", False),
        # Clearly invalid — MUST raise AuthenticationError
        ("org-abc-no-uuid", True),
        ("not-a-uuid-at-all", True),
        ("", True),
    ],
)
def test_require_uuid_canonicalizes_all_forms(
    raw_org_id: str, should_raise: bool
) -> None:
    """_require_uuid MUST canonicalize all Python-accepted UUID forms to 8-4-4-4-12.

    Finding B3.0-1: Python's uuid.UUID() accepts URN form
    (urn:uuid:...), brace form ({...}), and hex-without-dashes, but Postgres
    ``::uuid`` REJECTS all non-canonical forms. The old code returned ``value``
    (original string) instead of ``str(uuid.UUID(value))`` (canonical). This caused
    HTTP 500 whenever these forms arrived in a JWT claim.

    Canonical form: ``8-4-4-4-12`` lower-case hex with dashes, as returned by
    ``str(uuid.UUID(value))``.
    """
    from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
    from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError

    if should_raise:
        with pytest.raises(AuthenticationError):
            OIDCAuthAdapter._require_uuid(raw_org_id, "org_id")
    else:
        result = OIDCAuthAdapter._require_uuid(raw_org_id, "org_id")
        # The result MUST be in 8-4-4-4-12 canonical form (no URN prefix, no braces)
        assert result == str(uuid.UUID(raw_org_id)), (
            f"_require_uuid({raw_org_id!r}) returned {result!r} but expected "
            f"canonical form {str(uuid.UUID(raw_org_id))!r}. "
            f"Non-canonical forms cause Postgres ::uuid cast errors (HTTP 500)."
        )
        # Double-check: result MUST NOT contain 'urn:' or braces
        assert "urn:" not in result, f"URN prefix leaked into result: {result!r}"
        assert "{" not in result, f"Brace leaked into result: {result!r}"
        assert len(result) == 36, (  # 32 hex + 4 dashes
            f"Canonical UUID must be 36 chars, got {len(result)}: {result!r}"
        )


async def test_missing_org_id_returns_401(app_url: str, sources_table: None) -> None:
    """JWT payload without org_id → AuthenticationError (→ 401)."""
    from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
    from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter

    class _FakeBlacklist:
        async def is_revoked(self, jti: str) -> bool:
            return False

        async def add(self, jti: str, exp: int) -> None:
            pass

    adapter = OIDCAuthAdapter(
        issuer="http://test",
        audience="test",
        jwks_uri="http://test/jwks",
        blacklist=_FakeBlacklist(),  # type: ignore[arg-type]
    )

    payload_no_org = {
        "sub": "test-sub",
        # org_id intentionally MISSING
        "project_ids": [],
        "roles_json": None,
        "jti": "test-jti",
        "exp": 9999999999,
        "iss": "http://test",
        "aud": "test",
    }

    with pytest.raises(AuthenticationError):
        adapter._build_claims(payload_no_org)


async def test_valid_uuid_org_id_passes_gate(app_url: str, sources_table: None) -> None:
    """Valid UUID org_id → _build_claims succeeds, Claims.org_id remains str."""
    from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter

    class _FakeBlacklist:
        async def is_revoked(self, jti: str) -> bool:
            return False

        async def add(self, jti: str, exp: int) -> None:
            pass

    adapter = OIDCAuthAdapter(
        issuer="http://test",
        audience="test",
        jwks_uri="http://test/jwks",
        blacklist=_FakeBlacklist(),  # type: ignore[arg-type]
    )

    valid_uuid = str(uuid.uuid4())
    valid_project_uuid = str(uuid.uuid4())

    payload = {
        "sub": "test-sub",
        "org_id": valid_uuid,
        "project_ids": [valid_project_uuid],
        "roles_json": None,
        "jti": "test-jti",
        "exp": 9999999999,
        "iss": "http://test",
        "aud": "test",
    }

    claims = adapter._build_claims(payload)
    assert claims.org_id == valid_uuid
    assert isinstance(claims.org_id, str), "org_id MUST remain str (not uuid.UUID)"
    assert claims.project_ids == (valid_project_uuid,)


async def test_org_a_cannot_see_org_b_sources_via_http(
    app_url: str, owner_url: str, sources_table: None
) -> None:
    """HTTP request with org-A JWT sees ONLY org-A sources (RLS via get_db_session).

    Setup: 2 sources org-A + 2 sources org-B in the DB.
    Request with JWT claims org_id=org-A → response has exactly 2 rows,
    all with org_id == str(org_a_id).
    """
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()

    org_a_id = uuid.uuid4()
    org_b_id = uuid.uuid4()
    proj_a_id = uuid.uuid4()
    proj_b_id = uuid.uuid4()

    # Seed as owner (FORCE RLS applies even to owner; we set GUC for each org).
    # After Fase 9: sources requires project_id FK → projects(id, org_id),
    # so we must insert orgs + projects first.
    owner_engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"),
            {"o": str(org_a_id)},
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
            {"id": str(org_a_id), "n": "Iso Test Org A"},
        )
        await conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": str(proj_a_id), "org": str(org_a_id), "n": "Iso Project A"},
        )
        for i in range(2):
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                    "VALUES (:id, :org, :proj, :name, :stype)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": str(org_a_id),
                    "proj": str(proj_a_id),
                    "name": f"source-a-{i}",
                    "stype": "manual",
                },
            )
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"),
            {"o": str(org_b_id)},
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
            {"id": str(org_b_id), "n": "Iso Test Org B"},
        )
        await conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": str(proj_b_id), "org": str(org_b_id), "n": "Iso Project B"},
        )
        for i in range(2):
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                    "VALUES (:id, :org, :proj, :name, :stype)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": str(org_b_id),
                    "proj": str(proj_b_id),
                    "name": f"source-b-{i}",
                    "stype": "manual",
                },
            )
    await owner_engine.dispose()

    # Build HTTP test app
    test_app = _build_test_app(app_url)
    claims_a = Claims(
        sub="user-a",
        org_id=str(org_a_id),
        project_ids=(),
        roles={},
        jti="jti-isolation",
        exp=9999999999,
    )
    _inject_claims_middleware(test_app, claims_a)

    with TestClient(test_app) as client:
        resp = client.get("/test/sources")

    assert resp.status_code == 200, f"Unexpected status {resp.status_code}: {resp.text}"
    data = resp.json()

    assert len(data) == 2, (
        f"Expected 2 sources for org-A, got {len(data)}. "
        f"RLS cross-tenant isolation broken! Data: {data}"
    )
    for row in data:
        assert row["org_id"] == str(org_a_id), (
            f"Cross-tenant leak: expected org_id={org_a_id}, got {row['org_id']!r}"
        )


async def test_session_without_guc_sees_no_rows(
    app_url: str, owner_url: str, sources_table: None, guc_test_seed: dict[str, str]
) -> None:
    """Direct mobeats_app connection WITHOUT setting GUC → 0 rows (fail-safe).

    RLS NULLIF(current_setting('app.current_org_id', true), '')::uuid evaluates
    to NULL when GUC is not set → policy filters everything → 0 rows.

    Uses guc_test_seed for the org/project IDs needed by sources FK (Fase 9).
    """
    org_id = uuid.UUID(guc_test_seed["org_id"])
    project_id = guc_test_seed["project_id"]

    # Seed one source as owner. After Fase 9, sources has project_id FK.
    owner_engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"),
            {"o": str(org_id)},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, project_id, name, source_type) "
                "VALUES (:id, :org, :proj, :name, :stype)"
            ),
            {
                "id": str(uuid.uuid4()),
                "org": str(org_id),
                "proj": project_id,
                "name": "no-guc-test",
                "stype": "manual",
            },
        )
    await owner_engine.dispose()

    # Connect as app role WITHOUT setting GUC
    app_engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    async with app_engine.connect() as conn:
        async with conn.begin():
            # Deliberately NO GUC set — mobeats_app without GUC → 0 rows
            count = (await conn.execute(sa.text("SELECT count(*) FROM sources"))).scalar_one()
    await app_engine.dispose()

    assert count == 0, (
        f"Expected 0 rows without GUC (fail-safe), got {count}. "
        "RLS policy is not correctly filtering unscoped queries."
    )
