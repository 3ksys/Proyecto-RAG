"""Integration tests: `scripts/bootstrap_admin.py` — idempotent first-admin CLI.

Spec: identity-provisioning
  §bootstrap-del-primer-admin-por-comando-cli-idempotente
"""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from tests.support.postgres_endpoint import PostgresEndpoint, postgres_endpoint, run_alembic_upgrade

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/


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


def _run_bootstrap(database_url: str, email: str, org_id: str) -> subprocess.CompletedProcess[str]:
    import os

    return subprocess.run(  # noqa: S603
        [
            sys.executable,
            "scripts/bootstrap_admin.py",
            "--email",
            email,
            "--org-id",
            org_id,
        ],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=60,
    )


async def test_bootstrap_cli_creates_first_admin_pending_with_org_grant(
    pg_container: PostgresEndpoint,
) -> None:
    org_id = str(uuid.uuid4())
    owner_url = pg_container.owner_url()
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": org_id, "n": "Bootstrap Org"},
        )
    await engine.dispose()

    email = "first-admin@example.com"
    result = _run_bootstrap(owner_url, email, org_id)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    # READ-003: the closing line told the operator the new admin "puede entrar con
    # Google". In S1 the IdP is still Cognito — Google is S2. The message has to
    # name the state the code actually ships in, otherwise the operator waits for a
    # login flow that does not exist yet. When S2 lands this assertion is the thing
    # that forces the copy to be updated deliberately instead of drifting.
    assert "Google" not in result.stdout, (
        f"the CLI must not promise a Google login while S1 ships Cognito (stdout={result.stdout!r})"
    )
    assert "Cognito" in result.stdout, (
        f"the CLI should name the IdP that is actually wired (stdout={result.stdout!r})"
    )

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        user_row = (
            await conn.execute(
                sa.text("SELECT id, status FROM users WHERE email = :e"), {"e": email}
            )
        ).first()
        assert user_row is not None
        assert user_row.status == "pending"

        grant_row = (
            await conn.execute(
                sa.text("SELECT role, scope_type, granted_by FROM role_grants WHERE user_id = :id"),
                {"id": user_row.id},
            )
        ).first()
        assert grant_row is not None
        assert grant_row.role == "org_admin"
        assert grant_row.scope_type == "org"
        assert grant_row.granted_by is None
    await engine.dispose()


async def test_bootstrap_cli_rerun_on_existing_email_is_idempotent(
    pg_container: PostgresEndpoint,
) -> None:
    org_id = str(uuid.uuid4())
    owner_url = pg_container.owner_url()
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": org_id, "n": "Bootstrap Org Rerun"},
        )
    await engine.dispose()

    email = "rerun-admin@example.com"
    first = _run_bootstrap(owner_url, email, org_id)
    assert first.returncode == 0, f"stdout={first.stdout}\nstderr={first.stderr}"

    second = _run_bootstrap(owner_url, email, org_id)
    assert second.returncode == 0, f"stdout={second.stdout}\nstderr={second.stderr}"

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        user_rows = (
            await conn.execute(sa.text("SELECT id FROM users WHERE email = :e"), {"e": email})
        ).all()
        assert len(user_rows) == 1, "re-running the bootstrap MUST NOT create a duplicate row"

        grant_rows = (
            await conn.execute(
                sa.text("SELECT id FROM role_grants WHERE user_id = :id"),
                {"id": user_rows[0].id},
            )
        ).all()
        assert len(grant_rows) == 1, "re-running the bootstrap MUST NOT create a duplicate grant"
    await engine.dispose()
