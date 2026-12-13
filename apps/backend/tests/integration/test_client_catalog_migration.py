"""Integration tests: the client-catalog migration (four new tenant tables).

Spec: client-catalog-extraction
  §el-catalogo-vive-en-cuatro-tablas-nuevas-sin-tocar-las-existentes
Spec: rls-multitenancy §rls-en-las-tablas-del-catalogo-de-clientes
Design: D5 (four tables, composite FKs, ENABLE + FORCE RLS, ``tenant_isolation_*``).

The RLS tests run as ``mobeats_app`` and never as the owner: the container owner
is a SUPERUSER and bypasses every policy, so a test run as the owner passes
exactly where production fails in silence.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov -v \\
        tests/integration/test_client_catalog_migration.py

and read the result as ``N passed / 0 skipped`` or not at all.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

#: EXPLICIT revision, never ``-1``: a relative target reverts whatever happens to
#: be head, and the first unrelated migration on top would change what is tested.
_BASE_REVISION = "c8d9e0f1a2b3"

_CATALOG_TABLES = ("clients", "client_aliases", "source_clients", "client_extractions")

_SQLSTATE_UNIQUE_VIOLATION = "23505"
_SQLSTATE_INSUFFICIENT_PRIVILEGE = "42501"

_BACKEND_DIR = Path(__file__).resolve().parents[2]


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
def owner_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def owner_conn(owner_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def app_conn(app_url: str) -> AsyncIterator[AsyncConnection]:
    """A connection as ``mobeats_app`` — no BYPASSRLS, only the API's privileges."""
    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


def _run_alembic(verb: str, target: str, database_url: str) -> None:
    """``alembic <verb> <target>`` as a subprocess, the way an operator runs it."""
    result = subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=180,
    )
    if result.returncode != 0:
        pytest.fail(
            f"alembic {verb} {target} failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


def _sqlstate(exc: sa_exc.DBAPIError) -> str | None:
    orig = exc.orig
    return getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _schema_snapshot(conn: AsyncConnection, *, excluding: tuple[str, ...]) -> list[tuple]:  # type: ignore[type-arg]
    """Every column of every public table but ``excluding``, plus constraints and policies."""
    columns = (
        await conn.execute(
            sa.text(
                "SELECT table_name, column_name, data_type, is_nullable, column_default "
                "FROM information_schema.columns "
                "WHERE table_schema = 'public' AND NOT (table_name = ANY(:skip)) "
                "ORDER BY table_name, column_name"
            ),
            {"skip": list(excluding)},
        )
    ).fetchall()
    constraints = (
        await conn.execute(
            sa.text(
                "SELECT c.conrelid::regclass::text, c.conname, pg_get_constraintdef(c.oid) "
                "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
                "JOIN pg_namespace n ON n.oid = t.relnamespace "
                "WHERE n.nspname = 'public' AND NOT (t.relname = ANY(:skip)) "
                "ORDER BY 1, 2"
            ),
            {"skip": list(excluding)},
        )
    ).fetchall()
    policies = (
        await conn.execute(
            sa.text(
                "SELECT tablename, policyname, qual, with_check FROM pg_policies "
                "WHERE schemaname = 'public' AND NOT (tablename = ANY(:skip)) "
                "ORDER BY 1, 2"
            ),
            {"skip": list(excluding)},
        )
    ).fetchall()
    return [tuple(r) for r in (*columns, *constraints, *policies)]


async def _existing_tables(conn: AsyncConnection) -> set[str]:
    rows = (
        await conn.execute(
            sa.text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename = ANY(:names)"
            ),
            {"names": list(_CATALOG_TABLES)},
        )
    ).scalars()
    return set(rows)


async def _seed_two_orgs(owner_url: str) -> dict[str, str]:
    """Two orgs, each with a collection, a source, a client, an alias, a link and an extraction.

    Ids are fresh per call so tests never depend on each other's rows.
    """
    ids: dict[str, str] = {}
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for label in ("a", "b"):
                org, coll, src, cli = (str(uuid.uuid4()) for _ in range(4))
                ids.update({f"org_{label}": org, f"client_{label}": cli, f"source_{label}": src})
                await conn.execute(
                    sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
                    {"id": org, "n": f"Catalog org {label}"},
                )
                await conn.execute(
                    sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :o, :n)"),
                    {"id": coll, "o": org, "n": f"Coll {label}"},
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO sources (id, org_id, collection_id, name, source_type, "
                        "status, config) VALUES (:id, :o, :c, :n, 'manual', 'completed', "
                        "CAST('{}' AS jsonb))"
                    ),
                    {"id": src, "o": org, "c": coll, "n": f"doc-{label}.pdf"},
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO clients (id, org_id, canonical_name) VALUES (:id, :o, :n)"
                    ),
                    {"id": cli, "o": org, "n": f"Cliente {label}"},
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO client_aliases (org_id, client_id, alias, alias_normalized) "
                        "VALUES (:o, :c, :a, :an)"
                    ),
                    {"o": org, "c": cli, "a": f"Cliente {label}", "an": f"cliente {label}"},
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO source_clients (org_id, source_id, client_id, "
                        "source_version, mention, evidence, evidence_location) "
                        "VALUES (:o, :s, :c, 1, 'Cliente', 'BRD de Cliente', 'filename')"
                    ),
                    {"o": org, "s": src, "c": cli},
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO client_extractions (org_id, source_id, source_version, "
                        "status, attempts, extractor_version) "
                        "VALUES (:o, :s, 1, 'done', 1, 'v1')"
                    ),
                    {"o": org, "s": src},
                )
    finally:
        await engine.dispose()
    return ids


# ---------------------------------------------------------------------------
# 1. additive and reversible
# ---------------------------------------------------------------------------


async def test_client_catalog_migration_is_additive_and_reversible(owner_url: str) -> None:
    """Spec §Scenario: upgrade y downgrade son simétricos y no tocan tablas existentes."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        _run_alembic("downgrade", _BASE_REVISION, owner_url)
        try:
            async with engine.connect() as conn:
                below = await _schema_snapshot(conn, excluding=_CATALOG_TABLES)
                assert await _existing_tables(conn) == set(), (
                    "setup: below the migration none of the four tables may exist"
                )
            _run_alembic("upgrade", "head", owner_url)
            async with engine.connect() as conn:
                assert await _existing_tables(conn) == set(_CATALOG_TABLES)
                above = await _schema_snapshot(conn, excluding=_CATALOG_TABLES)
            assert above == below, "the upgrade MUST NOT alter any pre-existing table"
            _run_alembic("downgrade", _BASE_REVISION, owner_url)
            async with engine.connect() as conn:
                assert await _existing_tables(conn) == set(), "downgrade drops the four tables"
                assert await _schema_snapshot(conn, excluding=_CATALOG_TABLES) == below
        finally:
            _run_alembic("upgrade", "head", owner_url)
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# 2. alias uniqueness
# ---------------------------------------------------------------------------


async def test_client_alias_normalized_is_unique_per_org(owner_url: str) -> None:
    """Spec §Scenario: un alias normalizado repetido en la misma org es rechazado."""
    ids = await _seed_two_orgs(owner_url)
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    insert = sa.text(
        "INSERT INTO client_aliases (org_id, client_id, alias, alias_normalized) "
        "VALUES (:o, :c, 'Lopez Hnos', 'lopez hermanos')"
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(insert, {"o": ids["org_a"], "c": ids["client_a"]})
        with pytest.raises(sa_exc.IntegrityError) as dup:
            async with engine.begin() as conn:
                await conn.execute(insert, {"o": ids["org_a"], "c": ids["client_a"]})
        assert _sqlstate(dup.value) == _SQLSTATE_UNIQUE_VIOLATION
        async with engine.begin() as conn:  # same normalized value, OTHER org: accepted
            await conn.execute(insert, {"o": ids["org_b"], "c": ids["client_b"]})
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# 3. RLS shape
# ---------------------------------------------------------------------------


async def test_client_catalog_tables_have_rls_enabled_and_forced(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: las cuatro tablas tienen RLS habilitada y forzada."""
    rows = (
        await owner_conn.execute(
            sa.text(
                "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
                "WHERE relname = ANY(:names) AND relkind = 'r'"
            ),
            {"names": list(_CATALOG_TABLES)},
        )
    ).fetchall()
    assert {r[0]: (r[1], r[2]) for r in rows} == dict.fromkeys(_CATALOG_TABLES, (True, True))
    policies = (
        await owner_conn.execute(
            sa.text(
                "SELECT tablename, policyname, roles::text, qual, with_check FROM pg_policies "
                "WHERE tablename = ANY(:names)"
            ),
            {"names": list(_CATALOG_TABLES)},
        )
    ).fetchall()
    assert {p[0] for p in policies} == set(_CATALOG_TABLES)
    for table, name, roles, qual, with_check in policies:
        assert name == f"tenant_isolation_{table}"
        assert roles == "{public}", f"{table}: the policy MUST carry no TO clause"
        for predicate in (qual, with_check):
            assert "NULLIF" in predicate.upper(), f"{table}: predicate lacks NULLIF: {predicate}"
            assert "current_setting('app.current_org_id'" in predicate


async def test_client_catalog_tables_fail_closed_without_guc(
    owner_url: str, app_conn: AsyncConnection
) -> None:
    """Spec §Scenario: sin GUC o con GUC vacío devuelven 0 filas."""
    await _seed_two_orgs(owner_url)
    for table in _CATALOG_TABLES:
        # No GUC at all.
        count = (await app_conn.execute(sa.text(f"SELECT count(*) FROM {table}"))).scalar_one()  # noqa: S608
        assert count == 0, f"{table}: no GUC MUST read 0 rows, read {count}"
        await app_conn.rollback()
        # The empty string a pooled connection keeps after a COMMIT.
        await app_conn.execute(sa.text("SELECT set_config('app.current_org_id', '', true)"))
        count = (await app_conn.execute(sa.text(f"SELECT count(*) FROM {table}"))).scalar_one()  # noqa: S608
        assert count == 0, f"{table}: empty GUC MUST read 0 rows, read {count}"
        await app_conn.rollback()


async def test_client_catalog_rls_filters_by_org_and_rejects_foreign_inserts(
    owner_url: str, app_conn: AsyncConnection
) -> None:
    """Spec §Scenario: la política filtra por org y el WITH CHECK rechaza una org ajena."""
    ids = await _seed_two_orgs(owner_url)
    await _set_org(app_conn, ids["org_a"])
    for table in _CATALOG_TABLES:
        orgs = (
            await app_conn.execute(sa.text(f"SELECT DISTINCT org_id::text FROM {table}"))  # noqa: S608
        ).scalars()
        seen = set(orgs)
        assert ids["org_b"] not in seen, f"{table}: leaked a foreign org's rows"
        assert ids["org_a"] in seen, f"{table}: lost the caller's own rows"

    # Valid in every other respect (org B's own source and client): only the
    # WITH CHECK can refuse it.
    with pytest.raises(sa_exc.DBAPIError) as refused:
        await app_conn.execute(
            sa.text(
                "INSERT INTO source_clients (org_id, source_id, client_id, source_version, "
                "mention, evidence, evidence_location) "
                "VALUES (:o, :s, :c, 2, 'x', 'x', 'path')"
            ),
            {"o": ids["org_b"], "s": ids["source_b"], "c": ids["client_b"]},
        )
    assert _sqlstate(refused.value) == _SQLSTATE_INSUFFICIENT_PRIVILEGE
    assert "row-level security" in str(refused.value.orig)


# ---------------------------------------------------------------------------
# 4. composite FKs
# ---------------------------------------------------------------------------


async def test_client_catalog_foreign_keys_are_composite_with_org_id(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: ninguna FK nueva hacia una tabla de tenant es simple."""
    rows = (
        await owner_conn.execute(
            sa.text(
                """
                SELECT c.conrelid::regclass::text AS tbl,
                       c.confrelid::regclass::text AS ref,
                       ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(n, o)
                              JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.n
                              ORDER BY k.o) AS cols
                  FROM pg_constraint c
                 WHERE c.contype = 'f' AND c.conrelid::regclass::text = ANY(:names)
                """
            ),
            {"names": list(_CATALOG_TABLES)},
        )
    ).fetchall()
    to_tenant = [(t, ref, cols) for t, ref, cols in rows if ref in ("sources", "clients")]
    assert {(t, ref) for t, ref, _ in to_tenant} == {
        ("client_aliases", "clients"),
        ("source_clients", "sources"),
        ("source_clients", "clients"),
        ("client_extractions", "sources"),
    }
    for table, ref, cols in to_tenant:
        assert "org_id" in cols and len(cols) == 2, (
            f"{table} -> {ref}: FK MUST be composite with org_id, got {cols}"
        )
    # The one simple FK is the tenant key itself.
    simple = [(t, ref) for t, ref, cols in rows if ref not in ("sources", "clients")]
    assert simple and all(ref == "orgs" for _, ref in simple)
