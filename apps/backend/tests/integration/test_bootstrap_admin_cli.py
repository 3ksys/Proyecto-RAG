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

    # The CLI's closing line must name the IdP that is ACTUALLY wired, because an
    # operator who is told the wrong one waits for a login flow that does not exist.
    #
    # FLIPPED 2026-09-01, and the flip is the mechanism working rather than failing.
    # READ-003 originally pinned the opposite — "Google" absent, "Cognito" present —
    # which was correct while S1 shipped Cognito, and it said so: "when S2 lands this
    # assertion is the thing that forces the copy to be updated deliberately instead
    # of drifting." S2 landed on 2026-08-27 (Google Workspace live in dev, Cognito
    # kept only as a commented rollback in `values-dev.yaml`), so the assertion came
    # due. Until this edit it was ENFORCING the stale copy: anyone correcting the
    # script would have been failed by the test, which is the strongest form of stale
    # prose — not merely wrong, but blocking its own fix.
    assert "Cognito" not in result.stdout, (
        "the CLI must not promise a Cognito login now that Google is the live IdP "
        f"(stdout={result.stdout!r})"
    )
    assert "Google" in result.stdout, (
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
                sa.text(
                    "SELECT role, scope_type, granted_by, granted_via "
                    "FROM role_grants WHERE user_id = :id"
                ),
                {"id": user_row.id},
            )
        ).first()
        assert grant_row is not None
        assert grant_row.role == "org_admin"
        assert grant_row.scope_type == "org"
        assert grant_row.granted_by is None
        # `granted_via` — added because `sdd-verify` found the fix that introduced it
        # (commit d773e21) had NO test pinning it: this test passed identically before
        # and after, so a silent regression to the column DEFAULT would have gone
        # unnoticed. The column's whole purpose is letting someone later find exactly
        # the auto-created grants without touching admin-made ones, so a provenance
        # value nothing asserts is a provenance value nothing protects.
        #
        # It must be 'bootstrap' and NOT the DEFAULT 'admin': this writer is the
        # bootstrap CLI, and labelling its grant as admin-made is precisely the
        # mislabel the column exists to prevent.
        assert grant_row.granted_via == "bootstrap", (
            "the bootstrap CLI must label its own grant 'bootstrap', not fall through to "
            f"the column DEFAULT 'admin' (got {grant_row.granted_via!r})"
        )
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
