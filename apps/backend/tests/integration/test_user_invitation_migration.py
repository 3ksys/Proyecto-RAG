"""Integration tests: the invitation-state migration on ``users`` (``c8d9e0f1a2b3``).

Spec: user-invitations §el-estado-de-invitacion-vive-en-la-fila-del-usuario and
§el-adapter-de-ses-tiene-techo-de-tiempo-y-errores-cerrados (the CHECK half).
Design: D1 (three columns, two CHECKs, no new GRANT, declared loss on downgrade).

WHY THE CHECK TESTS ASSERT ON THE SQLSTATE AND THE CONSTRAINT NAME
------------------------------------------------------------------
``pytest.raises(DBAPIError)`` alone would also catch "column does not exist"
(42703), so a test written against a missing migration would pass for the wrong
reason. Each rejection is pinned to SQLSTATE 23514 AND to the constraint's own
name, which is the only failure the requirement describes.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov \\
        tests/integration/test_user_invitation_migration.py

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
    from collections.abc import Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"

#: The revision the invitation migration is built on. EXPLICIT, never ``-1``: a
#: relative target reverts whatever happens to be head, and the first unrelated
#: migration on top would make this test revert THAT one instead.
_BASE_REVISION = "b7c8d9e0f1a2"

_INVITATION_COLUMNS = (
    "invitation_last_sent_at",
    "invitation_recent_sends",
    "invitation_last_error",
)
_SQLSTATE_CHECK_VIOLATION = "23514"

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


def _run_alembic(verb: str, target: str, database_url: str) -> None:
    """``alembic <verb> <target>`` as a subprocess, the way an operator runs it."""
    result = subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        pytest.fail(
            f"alembic {verb} {target} failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )


async def _column_shape(conn: AsyncConnection) -> dict[str, tuple[str, str, str | None]]:
    rows = (
        await conn.execute(
            sa.text(
                "SELECT column_name, data_type, is_nullable, column_default "
                "FROM information_schema.columns "
                "WHERE table_name = 'users' AND column_name LIKE 'invitation_%'"
            )
        )
    ).fetchall()
    return {str(r[0]): (str(r[1]), str(r[2]), None if r[3] is None else str(r[3])) for r in rows}


async def _seed_pending_user(owner_url: str) -> str:
    """One org and one ``pending`` user, as the (superuser) owner. Returns the user id."""
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'Invitation migration org')"),
                {"id": org_id},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name, status) "
                    "VALUES (:id, :o, :e, 'Pendiente', 'pending')"
                ),
                {"id": user_id, "o": org_id, "e": f"p.{user_id[:8]}@migration.test"},
            )
    finally:
        await engine.dispose()
    return user_id


def _sqlstate_and_constraint(error: sa_exc.DBAPIError) -> tuple[str | None, str | None]:
    orig = error.orig
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    constraint = getattr(orig, "constraint_name", None)
    if constraint is None:
        cause = getattr(orig, "__cause__", None)
        constraint = getattr(cause, "constraint_name", None)
        sqlstate = sqlstate or getattr(cause, "sqlstate", None)
    return sqlstate, constraint


async def _update_rejected_by(owner_url: str, sql: str, params: dict[str, object]) -> str:
    """Run ``sql`` as the owner; return the violated constraint name (fails on anything else)."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            with pytest.raises(sa_exc.DBAPIError) as info:
                await conn.execute(sa.text(sql), params)
            await conn.rollback()
    finally:
        await engine.dispose()
    sqlstate, constraint = _sqlstate_and_constraint(info.value)
    assert sqlstate == _SQLSTATE_CHECK_VIOLATION, (
        f"the write MUST be refused by a CHECK (23514), got sqlstate={sqlstate}: {info.value}"
    )
    return str(constraint)


async def _update_accepted(owner_url: str, sql: str, params: dict[str, object]) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(sa.text(sql), params)
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Upgrade and downgrade
# ---------------------------------------------------------------------------


async def test_user_invitation_migration_upgrades_and_downgrades_to_b7c8d9e0f1a2(
    owner_url: str,
) -> None:
    """Spec §Scenario: la migración sube y baja a la revisión explícita.

    A user seeded BELOW the migration must come out of the upgrade with the
    three columns at their defaults (no send, empty history, no error); the
    explicit downgrade to ``b7c8d9e0f1a2`` must drop the three again.
    """
    _run_alembic("downgrade", _BASE_REVISION, owner_url)
    try:
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                assert await _column_shape(conn) == {}, (
                    "setup: below the invitation migration the columns MUST NOT exist"
                )
        finally:
            await engine.dispose()
        legacy_user = await _seed_pending_user(owner_url)
    finally:
        _run_alembic("upgrade", "head", owner_url)

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            shape = await _column_shape(conn)
            assert {name: shape[name][:2] for name in shape} == {
                "invitation_last_sent_at": ("timestamp with time zone", "YES"),
                "invitation_recent_sends": ("ARRAY", "NO"),
                "invitation_last_error": ("text", "YES"),
            }, f"unexpected invitation column shape: {shape!r}"
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT invitation_last_sent_at, cardinality(invitation_recent_sends), "
                        "invitation_last_error FROM users WHERE id = :id"
                    ),
                    {"id": legacy_user},
                )
            ).one()
            assert tuple(row) == (None, 0, None), (
                f"a user that predates the migration MUST have no invitation state: {tuple(row)!r}"
            )
    finally:
        await engine.dispose()

    _run_alembic("downgrade", _BASE_REVISION, owner_url)
    try:
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                assert await _column_shape(conn) == {}, (
                    "after the explicit downgrade the three invitation columns MUST be gone"
                )
                survivor = (
                    await conn.execute(
                        sa.text("SELECT status FROM users WHERE id = :id"), {"id": legacy_user}
                    )
                ).scalar_one()
                assert survivor == "pending", "the downgrade drops columns, never rows"
        finally:
            await engine.dispose()
    finally:
        _run_alembic("upgrade", "head", owner_url)


# ---------------------------------------------------------------------------
# CHECKs
# ---------------------------------------------------------------------------


async def test_invitation_recent_sends_check_rejects_more_than_five(owner_url: str) -> None:
    """Spec §Scenario: la base no admite más de cinco envíos registrados.

    Five is accepted (control: the CHECK is a ceiling, not a ban); six is
    refused by ``users_invitation_recent_sends_max_check`` and nothing else.
    """
    user_id = await _seed_pending_user(owner_url)
    sql = (
        "UPDATE users SET invitation_recent_sends = "
        "ARRAY(SELECT now() - make_interval(mins => g) FROM generate_series(1, :n) g) "
        "WHERE id = :id"
    )

    constraint = await _update_rejected_by(owner_url, sql, {"n": 6, "id": user_id})
    assert constraint == "users_invitation_recent_sends_max_check", constraint

    await _update_accepted(owner_url, sql, {"n": 5, "id": user_id})


async def test_invitation_last_error_check_rejects_a_code_outside_the_closed_set(
    owner_url: str,
) -> None:
    """Spec §Scenario: la base rechaza un código fuera del conjunto cerrado.

    ``'boom'`` is refused by ``users_invitation_last_error_check``; each of the
    five closed codes is accepted, so the set is exactly the closed one.
    """
    user_id = await _seed_pending_user(owner_url)
    sql = "UPDATE users SET invitation_last_error = :code WHERE id = :id"

    constraint = await _update_rejected_by(owner_url, sql, {"code": "boom", "id": user_id})
    assert constraint == "users_invitation_last_error_check", constraint

    for code in ("timeout", "rejected", "throttled", "unavailable", "unexpected"):
        await _update_accepted(owner_url, sql, {"code": code, "id": user_id})


# ---------------------------------------------------------------------------
# Privileges
# ---------------------------------------------------------------------------


async def test_mobeats_identity_has_no_privilege_on_the_invitation_columns(
    owner_url: str,
) -> None:
    """Spec §Scenario: el rol de identidad no lee el estado de invitación.

    ``mobeats_identity`` holds column-level grants on ``users``; the migration
    adds none. ``email`` is the positive control: it proves the query reads
    the grant table rather than answering false for everything.
    """
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            assert set(_INVITATION_COLUMNS) <= set(await _column_shape(conn)), (
                "the three invitation columns MUST exist before their privileges mean anything"
            )
            control = (
                await conn.execute(
                    sa.text(
                        "SELECT has_column_privilege('mobeats_identity', 'users', 'email', "
                        "'SELECT')"
                    )
                )
            ).scalar_one()
            assert control is True, "control: mobeats_identity MUST still read users.email"
            granted = {
                column: (
                    await conn.execute(
                        sa.text(
                            "SELECT has_column_privilege('mobeats_identity', 'users', :c, 'SELECT')"
                        ),
                        {"c": column},
                    )
                ).scalar_one()
                for column in _INVITATION_COLUMNS
            }
    finally:
        await engine.dispose()
    assert granted == dict.fromkeys(_INVITATION_COLUMNS, False), granted
