"""Integration tests: RLS multi-tenant isolation against a REAL Postgres (B2 §6).

THE most critical data-isolation point of B2 (R7: cross-tenant leakage). RLS is a
Postgres-specific feature, so these tests run against a REAL Postgres via
``testcontainers`` (no sqlite, no fake). The fixture applies the Alembic migration
with ``alembic upgrade head`` after the container starts, then exercises the
policies as the app role ``mobeats_app`` (which has NO BYPASSRLS).

Strict TDD: these tests were written BEFORE the migration existed (RED → GREEN).
They cover spec ``rls-multitenancy``:
  - tablas-usuarios-roles-proyectos        (schema of users/projects/project_roles)
  - politicas-rls-por-org-y-proyecto       (RLS enabled + per-org filtering)
  - app-conecta-sin-bypassrls              (mobeats_app no BYPASSRLS, owner != app)
  - propagacion-de-tenant-desde-claims     (SET LOCAL GUC before query)
  - aislamiento-cross-tenant               (2-orgs count=3 not 5; JOIN isolation)

Plus the REAL R7 vector (design §6.4): the GUC set with ``SET LOCAL`` does NOT leak
to the next transaction on a reused pooled connection.

Requires a running Docker daemon. Skips cleanly if Docker/Postgres is unavailable.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

# Postgres 16 + pgvector binaries (pgvector/pgvector:pg16). We use a standalone image
# rather than the CNPG one (ghcr.io/cloudnative-pg/postgresql:16) because that image
# runs UNDER the CloudNativePG operator (custom entrypoint) and does not boot
# standalone via POSTGRES_USER/PASSWORD/DB — it exits immediately. The pgvector image
# is required because `alembic upgrade head` now includes the B4 migration
# (CREATE EXTENSION vector + vector(1024) column). RLS is identical across PG16 images.
_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
# Password the migration assigns to the runtime app role (dev/test only; in prod
# it comes from the Secret mobeats-kb-postgres-secret). Must match the migration.
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

# Base-seed orgs (3+2 users / 2+1 projects) — seeded ONCE per module.
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


def _async_url(host: str, port: int, user: str, password: str) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{_DB_NAME}"


async def _connect_with_retry(url: str, *, attempts: int = 30, delay: float = 1.0) -> None:
    """Block until Postgres genuinely accepts asyncpg connections (bounded).

    Postgres logs "database system is ready to accept connections" TWICE — once
    for the temporary initdb server, then again on the real start. ``wait_for_logs``
    matches the FIRST, so an immediate asyncpg connect can hit the post-initdb
    restart and raise ``connection_lost`` — and asyncpg may then retry without a
    bounded timeout (observed: a full-suite run hung for 4+ hours). This polls a
    real ``SELECT 1`` with a hard cap (~30s) so a not-yet-ready server is tolerated
    but a genuinely dead one fails fast instead of hanging.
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
    """Start a real Postgres container, apply the migration, yield (host, port).

    Ryuk (the testcontainers reaper) is disabled because on Docker Desktop for
    Windows its port mapping is unreliable; we clean up explicitly with
    ``container.stop()`` in ``finally``.

    The migration is applied with ``alembic upgrade head`` (real runner) by
    pointing ``DATABASE_URL`` at the container's OWNER role (``postgres``). The
    migration itself creates the ``mobeats_app`` runtime role (no BYPASSRLS).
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
        # Postgres logs the "ready" line twice (init, then real start); wait for
        # the second occurrence so the server actually accepts connections.
        wait_for_logs(
            container,
            r"database system is ready to accept connections",
            timeout=60,
        )
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(5432))

        # Apply the migration with the REAL alembic runner, as the OWNER role.
        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)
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
def owner_engine_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)


@pytest.fixture(scope="module")
def app_engine_url(pg_container: tuple[str, int]) -> str:
    host, port = pg_container
    return _async_url(host, port, _APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """An async connection as the RLS-bound app role ``mobeats_app`` (no BYPASSRLS).

    NullPool → each connection is a fresh physical connection, so the pool-leak
    test can reuse THIS connection across two transactions deterministically.
    """
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _insert_org(conn: AsyncConnection, org_id: str, name: str) -> None:
    """Insert an org as the owner; the GUC must equal the org id (FORCE RLS)."""
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": name},
    )


@pytest.fixture(scope="module")
async def seeded(owner_engine_url: str) -> dict[str, list[str]]:
    """Seed org A (3 users, 2 projects) and org B (2 users, 1 project) ONCE.

    Inserts run as the OWNER with the GUC set per-org because FORCE RLS applies
    even to the table owner. Module-scoped so the row counts (3 / 2) stay stable
    across the read-only isolation tests; mutating tests use their OWN org ids.
    """
    engine = create_async_engine(owner_engine_url)
    created: dict[str, list[str]] = {"users_a": [], "users_b": [], "proj_a": [], "proj_b": []}
    async with engine.begin() as conn:
        await _insert_org(conn, ORG_A, "Org A")
        for _ in range(3):
            uid = str(uuid.uuid4())
            created["users_a"].append(uid)
            await conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name) "
                    "VALUES (:id, :org, :email, :dn)"
                ),
                {"id": uid, "org": ORG_A, "email": f"{uid}@a.test", "dn": "A user"},
            )
        for _ in range(2):
            pid = str(uuid.uuid4())
            created["proj_a"].append(pid)
            await conn.execute(
                sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": pid, "org": ORG_A, "n": "Project A"},
            )
        await conn.execute(
            sa.text(
                "INSERT INTO project_roles (user_id, project_id, org_id, role) "
                "VALUES (:u, :p, :org, 'analyst')"
            ),
            {"u": created["users_a"][0], "p": created["proj_a"][0], "org": ORG_A},
        )

    async with engine.begin() as conn:
        await _insert_org(conn, ORG_B, "Org B")
        for _ in range(2):
            uid = str(uuid.uuid4())
            created["users_b"].append(uid)
            await conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name) "
                    "VALUES (:id, :org, :email, :dn)"
                ),
                {"id": uid, "org": ORG_B, "email": f"{uid}@b.test", "dn": "B user"},
            )
        pid = str(uuid.uuid4())
        created["proj_b"].append(pid)
        await conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": pid, "org": ORG_B, "n": "Project B"},
        )
        await conn.execute(
            sa.text(
                "INSERT INTO project_roles (user_id, project_id, org_id, role) "
                "VALUES (:u, :p, :org, 'qa')"
            ),
            {"u": created["users_b"][0], "p": created["proj_b"][0], "org": ORG_B},
        )
    await engine.dispose()
    return created


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    """Set the tenant GUC LOCAL to the current transaction."""
    await conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"),
        {"o": org_id},
    )


# ---------------------------------------------------------------------------- #
# 6.1 — schema + RLS enabled + app role without BYPASSRLS                       #
# ---------------------------------------------------------------------------- #


async def test_tables_exist_after_migration(app_conn: AsyncConnection) -> None:
    """orgs/users/projects/project_roles exist after ``alembic upgrade head``."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                "AND tablename IN ('orgs','users','projects','project_roles')"
            )
        )
    ).fetchall()
    names = {r[0] for r in rows}
    assert names == {"orgs", "users", "projects", "project_roles"}


async def test_users_table_schema(app_conn: AsyncConnection) -> None:
    """users has id/org_id (uuid) + email/display_name (text) + created_at (tz)."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_name='users'"
            )
        )
    ).fetchall()
    cols = dict(rows)
    assert cols["id"] == "uuid"
    assert cols["org_id"] == "uuid"
    assert cols["email"] == "text"
    assert cols["display_name"] == "text"
    assert "timestamp" in cols["created_at"]


async def test_project_roles_table_schema(app_conn: AsyncConnection) -> None:
    """project_roles has FK columns, a role CHECK over the 5 roles + none, PK (user,project)."""
    cols = (
        await app_conn.execute(
            sa.text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='project_roles'"
            )
        )
    ).fetchall()
    colset = {c[0] for c in cols}
    assert {"user_id", "project_id", "org_id", "role"}.issubset(colset)

    # CHECK constraint enumerates the 5 roles + 'none'.
    check_clauses = (
        await app_conn.execute(
            sa.text(
                "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname='project_roles' AND c.contype='c'"
            )
        )
    ).fetchall()
    check_text = " ".join(row[0] for row in check_clauses)
    for role in ("org_admin", "project_manager", "analyst", "qa", "viewer", "none"):
        assert role in check_text, f"role {role} missing from CHECK: {check_text}"

    # Composite PK on (user_id, project_id).
    pk = (
        await app_conn.execute(
            sa.text(
                "SELECT a.attname FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
                "JOIN pg_class t ON t.oid = i.indrelid "
                "WHERE t.relname='project_roles' AND i.indisprimary"
            )
        )
    ).fetchall()
    assert {r[0] for r in pk} == {"user_id", "project_id"}


async def test_rls_enabled_on_tenant_tables(app_conn: AsyncConnection) -> None:
    """rowsecurity = t on orgs/users/projects/project_roles (orgs IS a tenant table)."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename, rowsecurity FROM pg_tables "
                "WHERE tablename IN ('orgs','users','projects','project_roles')"
            )
        )
    ).fetchall()
    flags = dict(rows)
    assert flags["orgs"] is True
    assert flags["users"] is True
    assert flags["projects"] is True
    assert flags["project_roles"] is True


async def test_force_rls_active_on_tenant_tables(app_conn: AsyncConnection) -> None:
    """relforcerowsecurity = t — FORCE RLS so even the table owner is filtered."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT relname, relforcerowsecurity FROM pg_class "
                "WHERE relname IN ('orgs','users','projects','project_roles')"
            )
        )
    ).fetchall()
    forced = dict(rows)
    assert forced["orgs"] is True
    assert forced["users"] is True
    assert forced["projects"] is True
    assert forced["project_roles"] is True


async def test_app_role_has_no_bypassrls(app_conn: AsyncConnection) -> None:
    """mobeats_app must NOT have BYPASSRLS (rolbypassrls = f) — the R7 guard."""
    row = (
        await app_conn.execute(
            sa.text("SELECT rolbypassrls FROM pg_roles WHERE rolname = :n"),
            {"n": _APP_USER},
        )
    ).fetchone()
    assert row is not None, "mobeats_app role does not exist"
    assert row[0] is False


async def test_app_role_is_not_superuser(app_conn: AsyncConnection) -> None:
    """mobeats_app must not be a superuser (superusers also bypass RLS)."""
    row = (
        await app_conn.execute(
            sa.text("SELECT rolsuper FROM pg_roles WHERE rolname = :n"),
            {"n": _APP_USER},
        )
    ).fetchone()
    assert row is not None
    assert row[0] is False


async def test_table_owner_is_not_app_role(app_conn: AsyncConnection) -> None:
    """The tables are owned by the migration role, never by mobeats_app."""
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename, tableowner FROM pg_tables "
                "WHERE tablename IN ('orgs','users','projects','project_roles')"
            )
        )
    ).fetchall()
    assert {r[0] for r in rows} == {"orgs", "users", "projects", "project_roles"}
    for _name, owner in rows:
        assert owner != _APP_USER


# ---------------------------------------------------------------------------- #
# 6.2 — cross-tenant isolation + GUC propagation + pool reset                   #
# ---------------------------------------------------------------------------- #


async def test_query_without_guc_returns_zero_rows(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """No GUC set → current_setting(...,true) is NULL → policy returns 0 rows."""
    async with app_conn.begin():
        # Deliberately do NOT set the GUC.
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count == 0


async def test_rls_users_filtered_by_org_id(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """GUC=org A → SELECT users sees ONLY org A rows (org B invisible)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM users"))).fetchall()
    assert rows, "expected org A users"
    assert all(str(r[0]) == ORG_A for r in rows)


async def test_rls_projects_filtered_by_org_id(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """GUC=org A → 2 projects of org A, not the 1 of org B."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM projects"))).fetchall()
    assert len(rows) == 2
    assert all(str(r[0]) == ORG_A for r in rows)


async def test_rls_project_roles_filtered_by_org(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """GUC=org A → project_roles only for org A's projects."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM project_roles"))).fetchall()
    assert rows, "expected org A project_roles"
    assert all(str(r[0]) == ORG_A for r in rows)


async def test_cross_tenant_isolation_users(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """Org A has 3 users, org B has 2 → with GUC=org A, count is 3, NOT 5 (R7)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count == 3


async def test_cross_tenant_isolation_reverse(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """Symmetry: with GUC=org B, count is 2 (org A's 3 are invisible)."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count == 2


async def test_cross_tenant_join_isolation(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """JOIN users x project_roles with GUC=org A returns no org B rows."""
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        rows = (
            await app_conn.execute(
                sa.text(
                    "SELECT u.org_id FROM users u "
                    "JOIN project_roles pr ON u.id = pr.user_id"
                )
            )
        ).fetchall()
    assert all(str(r[0]) == ORG_A for r in rows)


async def test_insert_other_org_rejected_by_with_check(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """WITH CHECK: inserting a row whose org_id != GUC is rejected by the policy."""
    with pytest.raises(Exception) as excinfo:  # asyncpg raises a policy-violation error
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name) "
                    "VALUES (:id, :org, :e, :dn)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": ORG_B,  # mismatches the GUC (org A)
                    "e": f"{uuid.uuid4()}@x.test",
                    "dn": "x",
                },
            )
    msg = str(excinfo.value).lower()
    assert "policy" in msg or "row-level security" in msg or "row level security" in msg


async def test_update_moving_row_to_other_org_rejected_by_with_check(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """WITH CHECK on UPDATE: moving an OWN row to another org is rejected.

    The INSERT vector is covered above; UPDATE is a DISTINCT WITH CHECK path. With
    GUC=org A, ``UPDATE users SET org_id = <org B>`` on an org-A row would smuggle a
    row out of the tenant — the policy's WITH CHECK must reject the post-image whose
    org_id != GUC.
    """
    with pytest.raises(Exception) as excinfo:  # asyncpg policy-violation error
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text("UPDATE users SET org_id = :other WHERE id = :id"),
                {"other": ORG_B, "id": seeded["users_a"][0]},
            )
    msg = str(excinfo.value).lower()
    assert "policy" in msg or "row-level security" in msg or "row level security" in msg


async def test_project_roles_cross_tenant_project_id_rejected(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """CRITICAL integrity vector: a project_role row whose org_id matches the GUC but
    whose project_id/user_id belong to ANOTHER org MUST be rejected.

    The naive policy only checked ``org_id = GUC``. An attacker authenticated as org A
    (GUC=org A) could INSERT a project_role with ``org_id = org A`` (passes the org
    check) but ``project_id`` / ``user_id`` pointing at org B's rows — the FK is
    validated as the constraint owner and is NOT subject to projects/users RLS, so
    org B's rows are visible to the FK. The result is a cross-tenant grant: org A
    writes a row that references org B's resources. The policy MUST tie the project
    AND the user to the tenant, not just the literal org_id column.
    """
    with pytest.raises(Exception) as excinfo:  # FK or policy violation — both are deny
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO project_roles (user_id, project_id, org_id, role) "
                    "VALUES (:u, :p, :org, 'analyst')"
                ),
                {
                    # users_b[1] has NO seeded role on proj_b[0], so the composite PK
                    # (user_id, project_id) is free — the rejection comes from the
                    # cross-tenant guard, NOT from a PK collision with the seeded grant.
                    "u": seeded["users_b"][1],  # user of org B
                    "p": seeded["proj_b"][0],  # project of org B
                    "org": ORG_A,  # forged org_id matches the GUC → passes naive check
                },
            )
    msg = str(excinfo.value).lower()
    # The composite FK (user_id, org_id)/(project_id, org_id) rejects with a FK
    # violation; a policy predicate would reject with an RLS error. Either is a
    # legitimate cross-tenant deny — the row MUST NOT be created.
    assert any(
        token in msg
        for token in (
            "foreign key",
            "violates foreign key",
            "policy",
            "row-level security",
            "row level security",
        )
    ), f"expected a cross-tenant rejection, got: {msg}"


async def test_project_roles_org_a_user_cross_org_project_rejected(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """Variant: own user (org A) granted on ANOTHER org's project must be rejected.

    Even when the user_id belongs to org A, attaching it to a project_id of org B
    (with the forged org_id = GUC) crosses the tenant boundary. The policy must
    reject because the referenced project does not belong to the GUC tenant.
    """
    with pytest.raises(Exception) as excinfo:  # FK or policy violation — both are deny
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO project_roles (user_id, project_id, org_id, role) "
                    "VALUES (:u, :p, :org, 'analyst')"
                ),
                {
                    "u": seeded["users_a"][1],  # user of org A
                    "p": seeded["proj_b"][0],  # project of org B
                    "org": ORG_A,
                },
            )
    msg = str(excinfo.value).lower()
    assert any(
        token in msg
        for token in (
            "foreign key",
            "violates foreign key",
            "policy",
            "row-level security",
            "row level security",
        )
    ), f"expected a cross-tenant rejection, got: {msg}"


async def test_org_id_guc_set_before_query(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """``set_tenant_guc`` (persistence helper) sets the LOCAL GUC in the txn.

    After calling the helper the GUC is readable within the SAME transaction, and
    the subsequent query is scoped to org A — proving the SET LOCAL fired before
    the query (spec §propagacion-de-tenant §Scenario GUC set before query).
    """
    claims = Claims(sub="u1", org_id=ORG_A, project_ids=(), roles={}, jti="j1", exp=0)
    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        guc = (
            await app_conn.execute(
                sa.text("SELECT current_setting('app.current_org_id', true)")
            )
        ).scalar_one()
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert guc == ORG_A
    assert count == 3


async def test_guc_does_not_leak_across_pooled_connections(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """THE real R7 vector: SET LOCAL does not survive into the next transaction.

    Reuse the SAME physical connection (NullPool engine, one connection): txn-1
    sets GUC=org A and commits; txn-2 sets NO GUC on the same connection. If the
    GUC leaked, txn-2 would still see org A's 3 rows. It MUST see 0 — SET LOCAL is
    reset at COMMIT (design §6.4).
    """
    # txn-1: scoped to org A, commit.
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count_a = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count_a == 3

    # txn-2 on the SAME connection: no GUC. The local setting must have reset.
    async with app_conn.begin():
        leaked_guc = (
            await app_conn.execute(
                sa.text("SELECT current_setting('app.current_org_id', true)")
            )
        ).scalar_one()
        count_after = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert leaked_guc in (None, ""), f"GUC leaked across transactions: {leaked_guc!r}"
    assert count_after == 0, "RLS leaked org A rows into a GUC-less transaction (R7)"


async def test_guc_does_not_leak_after_rollback(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """R7 (ROLLBACK path): SET LOCAL is reset on ROLLBACK too, not only on COMMIT.

    A request that ends in an exception rolls back. SET LOCAL must be discarded on
    ROLLBACK exactly as on COMMIT — otherwise a failed org-A request could leave its
    GUC on a pooled connection and contaminate the next request.
    """
    # txn-1: scope to org A, then force a ROLLBACK by raising inside the block.
    with pytest.raises(RuntimeError):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(sa.text("SELECT count(*) FROM users"))
            raise RuntimeError("simulated request failure → rollback")

    # txn-2 on the SAME physical connection: no GUC. Must see 0 (no leak after rollback).
    async with app_conn.begin():
        leaked_guc = (
            await app_conn.execute(
                sa.text("SELECT current_setting('app.current_org_id', true)")
            )
        ).scalar_one()
        count_after = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert leaked_guc in (None, ""), f"GUC leaked after rollback: {leaked_guc!r}"
    assert count_after == 0, "RLS leaked org A rows after a rolled-back transaction (R7)"


async def test_guc_directional_no_positive_leak_across_tenants(
    app_conn: AsyncConnection,
    seeded: dict[str, list[str]],
) -> None:
    """R7 (positive-leak direction): org A's GUC never contaminates an org-B request.

    Stronger than the count==0 assertion: txn-1 is org A (sees 3), txn-2 reuses the
    SAME connection with NO re-set (sees 0 — the fail-safe), and txn-3 explicitly
    scopes to org B (sees exactly 2 and NEVER the 3 of A). Proves request N's tenant
    cannot bleed into request N+1 of a DIFFERENT tenant on a reused connection.
    """
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count_a = (await app_conn.execute(sa.text("SELECT count(*) FROM users"))).scalar_one()
    assert count_a == 3

    async with app_conn.begin():
        count_none = (
            await app_conn.execute(sa.text("SELECT count(*) FROM users"))
        ).scalar_one()
    assert count_none == 0, "org A's GUC leaked into a GUC-less transaction"

    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        rows_b = (await app_conn.execute(sa.text("SELECT org_id FROM users"))).fetchall()
    assert len(rows_b) == 2, "org B must see exactly its 2 users"
    assert all(str(r[0]) == ORG_B for r in rows_b), "org A rows leaked into org B's view"


async def test_preexisting_role_with_bypassrls_is_corrected_by_migration() -> None:
    """The migration MUST be fail-closed about the app role's attributes.

    If ``mobeats_app`` already exists in the cluster (created out-of-band) WITH
    BYPASSRLS, the idempotent ``IF NOT EXISTS`` CREATE ROLE would skip creation and
    silently leave a role that BYPASSES RLS → total cross-tenant leak. This spins up
    a dedicated container, pre-creates the role WITH BYPASSRLS BEFORE the migration,
    runs the migration, and asserts the role ended up WITHOUT BYPASSRLS (and not a
    superuser). The shared module fixture cannot cover this — there the role never
    pre-exists.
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
        owner_url = _async_url(host, port, _OWNER_USER, _OWNER_PASSWORD)

        # wait_for_logs matched the initdb "ready" line; the server then restarts.
        # Wait (bounded) for the REAL server before the first asyncpg connect, or it
        # hits the restart and raises connection_lost (and can hang). See helper.
        await _connect_with_retry(owner_url)

        # Pre-create the role WITH BYPASSRLS, out-of-band, BEFORE the migration runs.
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        async with engine.begin() as conn:
            await conn.execute(
                sa.text(
                    f"CREATE ROLE {_APP_USER} LOGIN BYPASSRLS "
                    f"PASSWORD '{_APP_PASSWORD}'"
                )
            )
        await engine.dispose()

        # Run the real migration as the owner. subprocess.run is blocking, but the
        # alembic CLI is a one-shot child process and there is no event-loop work to
        # interleave here — the same pattern the module fixture uses (ASYNC221 noqa).
        env = {**os.environ, "DATABASE_URL": owner_url}
        result = subprocess.run(  # noqa: S603, ASYNC221
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(_BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            pytest.fail(
                "alembic upgrade head failed on pre-existing role:\n"
                f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
            )

        # The migration MUST have stripped BYPASSRLS / superuser from the role.
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = :n"
                    ),
                    {"n": _APP_USER},
                )
            ).fetchone()
        await engine.dispose()
        assert row is not None, "mobeats_app role missing after migration"
        assert row[0] is False, "migration failed to strip BYPASSRLS from a pre-existing role (R7)"
        assert row[1] is False, "migration left a superuser app role (R7)"
    finally:
        container.stop()


async def test_persisted_role_none_grants_no_access(
    app_conn: AsyncConnection,
    owner_engine_url: str,
) -> None:
    """A project_role with role='none' is storable but grants no effective access.

    Aligns with rbac.py: a persisted 'none' is indistinguishable from absence in
    authorization. Uses its OWN org (isolated from the base seed) so it does not
    perturb the 3/2 counts of the cross-tenant tests.
    """
    org_c = str(uuid.uuid4())
    uid = str(uuid.uuid4())
    pid = str(uuid.uuid4())
    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await _insert_org(conn, org_c, "Org C")
        await conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name) "
                "VALUES (:id, :org, :e, :dn)"
            ),
            {"id": uid, "org": org_c, "e": f"{uid}@none.test", "dn": "none user"},
        )
        await conn.execute(
            sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": pid, "org": org_c, "n": "P none"},
        )
        # CHECK must ACCEPT 'none' (completeness of the Role value object).
        await conn.execute(
            sa.text(
                "INSERT INTO project_roles (user_id, project_id, org_id, role) "
                "VALUES (:u, :p, :org, 'none')"
            ),
            {"u": uid, "p": pid, "org": org_c},
        )
    await engine.dispose()

    # The row exists and is just data; role='none' carries no permission (rbac.py
    # maps it to an empty permission set, indistinguishable from absence).
    async with app_conn.begin():
        await _set_org(app_conn, org_c)
        role = (
            await app_conn.execute(
                sa.text("SELECT role FROM project_roles WHERE user_id = :u"),
                {"u": uid},
            )
        ).scalar_one()
    assert role == "none"
