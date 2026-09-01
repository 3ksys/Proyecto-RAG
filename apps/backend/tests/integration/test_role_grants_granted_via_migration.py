"""Integration tests: migration ``f3a4b5c6d7e8`` — ``role_grants.granted_via`` +
the ``display_name`` column GRANT to ``mobeats_identity``.

Spec: identity-provisioning
  §el-display-name-del-llamante-es-la-fuente-de-saludo
  §aprovisionamiento-self-service-en-el-primer-login (the `granted_via` column
  this migration adds is consumed there; provisioning itself is PR 2's scope)
Design: D3 (``granted_via`` — DEFAULT only, deliberately NO data UPDATE), D8
  touch point 1 (the ``display_name`` GRANT, same pattern ``email`` used).

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE WHOLE POINT OF THE GATE
-----------------------------------------------------------------------------
Every fixture below skips when the Docker daemon is unreachable, and ``pytest``
then exits 0 having exercised none of it. ``tests/support/integration_gate.py``
makes that visible (an always-on summary line) and, with
``KB_REQUIRE_INTEGRATION=1``, fatal. Run it as:

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_role_grants_granted_via_migration.py

and read the result as ``N passed / 0 skipped`` or not at all.

WHY THIS MIGRATION HAS NO DATA UPDATE, AND WHY THAT IS TESTED HERE
--------------------------------------------------------------------
Design D3: the migration Job runs in AWS as the RDS master, which is
``rds_superuser`` and NOT a real superuser — it IS subject to
``role_grants``'s ``FORCE ROW LEVEL SECURITY``. With no org GUC set, a bare
``UPDATE role_grants ...`` matches ``org_id = NULL`` and affects ZERO rows,
raising nothing. Every test environment (this one included) runs migrations as
the real ``postgres`` superuser, which BYPASSES RLS — an UPDATE here would
report success and prove nothing about the one place that matters. The fix is
a plain ``DEFAULT 'admin'`` on the new column, which needs no write at all;
``test_migration_adds_granted_via_column_defaulting_existing_rows_to_admin``
below exists to confirm the DEFAULT clause alone covers a pre-existing row,
not a data UPDATE this repo has never had and does not add here.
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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_IDENTITY_USER = "mobeats_identity"

#: The revision under test and the revision it is built on (the chain's head
#: BEFORE this migration lands — ``20260824_0004``, NOT the
#: ``20260824_0003_d1e2f3a4b5c6`` the tasks-phase artifact named. That artifact
#: was written before ``e2f3a4b5c6d7`` (conversations.shared_by_user_id) existed
#: on this branch; chaining onto the stale revision would fork the tree into
#: two heads, which ``test_alembic_single_head.py`` exists precisely to catch.
_REVISION = "f3a4b5c6d7e8"
_DOWN_REVISION = "e2f3a4b5c6d7"

_BACKEND_DIR = Path(__file__).resolve().parents[2]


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


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_alembic(
    target: str, database_url: str, *, verb: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <upgrade|downgrade> <target>`` the way production does.

    Same shape as ``test_conversations_migration.py``'s helper of the same name
    — a subprocess, not the Python API, because ``env.py`` builds ``Settings()``
    at import time and this is the exact command an operator runs.
    """
    resolved_verb = verb if verb is not None else ("upgrade" if target == "head" else "downgrade")
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", resolved_verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=120,
    )


async def _seed_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": "Org (granted_via migration)"},
    )


async def _seed_user(conn: AsyncConnection, *, org_id: str, email: str) -> str:
    """A ``pending`` user — enough to satisfy ``role_grants``'s composite FK.

    ``pending`` (not ``active``) so the seed never has to satisfy
    ``users_active_requires_idp_subject``: this file is about ``role_grants``,
    not user lifecycle, and the owner connection bypasses RLS regardless.
    """
    user_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO users (id, org_id, email, display_name, status) "
            "VALUES (:id, :org, :email, :name, 'pending')"
        ),
        {"id": user_id, "org": org_id, "email": email, "name": email.split("@")[0]},
    )
    return user_id


async def _seed_role_grant(
    conn: AsyncConnection,
    *,
    org_id: str,
    user_id: str,
    role: str = "org_admin",
    granted_via: str | None = None,
) -> str:
    """Insert a bare ``org``-scoped grant — no ``collection_id``/``area_id``.

    ``granted_via`` is omitted by default so this helper works BOTH before this
    migration exists (the column is not there yet) and after it (the DEFAULT
    applies). Passing it explicitly is only for the CHECK-constraint test,
    which must supply an out-of-range value.
    """
    grant_id = str(uuid.uuid4())
    columns = ["id", "org_id", "user_id", "scope_type", "role"]
    params: dict[str, object] = {
        "id": grant_id,
        "org": org_id,
        "uid": user_id,
        "role": role,
    }
    values = [":id", ":org", ":uid", "'org'", ":role"]
    if granted_via is not None:
        columns.append("granted_via")
        values.append(":gv")
        params["gv"] = granted_via
    sql = f"INSERT INTO role_grants ({', '.join(columns)}) VALUES ({', '.join(values)})"  # noqa: S608
    await conn.execute(sa.text(sql), params)
    return grant_id


# ---------------------------------------------------------------------------
# granted_via — D3
# ---------------------------------------------------------------------------


async def test_migration_adds_granted_via_column_defaulting_existing_rows_to_admin(
    owner_engine_url: str,
) -> None:
    """Spec: `granted_via` MUST NOT depend on `granted_by IS NULL` (Decision A).

    Seeds a role_grants row at `_DOWN_REVISION` — the shape a REAL pre-existing
    row has, `granted_via` column absent entirely — then upgrades to head and
    reads it back. This is the test that would fail if the migration's DEFAULT
    clause were dropped in favour of a data UPDATE: D3 explains why an UPDATE
    is a silent no-op in AWS specifically, which a testcontainer (running as a
    real superuser) cannot reproduce — so THIS test's only honest job is to
    prove the DEFAULT clause alone accounts for the pre-existing row, which is
    the mechanism the migration actually uses.
    """
    down = _run_alembic(_DOWN_REVISION, owner_engine_url)
    if down.returncode != 0:
        pytest.fail(
            f"alembic downgrade {_DOWN_REVISION} failed:\n"
            f"STDOUT:\n{down.stdout}\nSTDERR:\n{down.stderr}"
        )

    org_id = str(uuid.uuid4())
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await _seed_org(conn, org_id)
            user_id = await _seed_user(conn, org_id=org_id, email="pre-migration@example.com")
            grant_id = await _seed_role_grant(conn, org_id=org_id, user_id=user_id)
    finally:
        await engine.dispose()

    up = _run_alembic("head", owner_engine_url)
    if up.returncode != 0:
        pytest.fail(f"alembic upgrade head failed:\nSTDOUT:\n{up.stdout}\nSTDERR:\n{up.stderr}")

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text("SELECT granted_via FROM role_grants WHERE id = :id"),
                    {"id": grant_id},
                )
            ).first()
    finally:
        await engine.dispose()

    assert row is not None, "the seeded pre-migration row must survive the upgrade"
    assert row[0] == "admin", (
        f"a role_grants row that existed BEFORE this migration must default to "
        f"granted_via='admin' (the DEFAULT clause, not a data UPDATE), got {row[0]!r}"
    )


async def test_migration_granted_via_check_rejects_a_fourth_value(
    owner_conn: AsyncConnection,
) -> None:
    """The CHECK constraint admits exactly `('admin','bootstrap','self_service')`."""
    org_id = str(uuid.uuid4())
    async with owner_conn.begin() as txn:
        await _seed_org(owner_conn, org_id)
        user_id = await _seed_user(owner_conn, org_id=org_id, email="bogus-value@example.com")
        with pytest.raises(IntegrityError, match="role_grants_granted_via_check"):
            await _seed_role_grant(owner_conn, org_id=org_id, user_id=user_id, granted_via="bogus")
        await txn.rollback()


async def test_migration_grants_mobeats_identity_select_on_display_name(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §GET /me devuelve el display_name real — the GRANT this needs.

    Column-level privilege check via `has_column_privilege`, same instrument
    `test_conversations_migration.py` uses for table-level grants
    (`has_table_privilege`). This is a catalog check, not a behavioural RLS
    probe: Postgres enforces column privileges independently of row security,
    so it is the right instrument for "can this role even SELECT the column"
    without needing to connect as `mobeats_identity` itself.
    """
    row = (
        await owner_conn.execute(
            sa.text("SELECT has_column_privilege(:role, 'users', 'display_name', 'SELECT')"),
            {"role": _IDENTITY_USER},
        )
    ).first()
    assert row is not None and row[0] is True, (
        f"{_IDENTITY_USER} must hold SELECT on users.display_name after this migration"
    )


# ---------------------------------------------------------------------------
# Reversibility
# ---------------------------------------------------------------------------


async def test_migration_downgrade_drops_granted_via_column(
    owner_engine_url: str,
) -> None:
    """Downgrade to `_DOWN_REVISION` removes `granted_via` entirely; re-upgrade restores it.

    Re-upgrades to head at the end — the module-scoped container is shared
    with the tests above/below, which assume the full migration chain applied.
    """
    down = _run_alembic(_DOWN_REVISION, owner_engine_url)
    if down.returncode != 0:
        pytest.fail(
            f"alembic downgrade {_DOWN_REVISION} failed:\n"
            f"STDOUT:\n{down.stdout}\nSTDERR:\n{down.stderr}"
        )

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            cols = (
                await conn.execute(
                    sa.text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'role_grants'"
                    )
                )
            ).fetchall()
            names = {r[0] for r in cols}
    finally:
        await engine.dispose()
    assert "granted_via" not in names, (
        f"granted_via must not exist after downgrade to {_DOWN_REVISION}; found columns {sorted(names)!r}"
    )

    up = _run_alembic("head", owner_engine_url)
    if up.returncode != 0:
        pytest.fail(
            f"alembic upgrade head (restore) failed:\nSTDOUT:\n{up.stdout}\nSTDERR:\n{up.stderr}"
        )

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            cols = (
                await conn.execute(
                    sa.text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'role_grants'"
                    )
                )
            ).fetchall()
            names = {r[0] for r in cols}
    finally:
        await engine.dispose()
    assert "granted_via" in names, "granted_via must come back after re-upgrading to head"
