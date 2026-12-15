"""Integration tests: the answer-feedback migration on ``conversation_messages``.

Spec: conversation-persistence (delta of ``streaming-e-hilo-de-conversacion``)
  §las-columnas-de-feedback-son-lo-unico-actualizable-del-turno
  §el-downgrade-de-la-migracion-de-feedback-pierde-los-votos-y-restaura-el-grant
Spec: answer-feedback §semantica-del-voto-y-del-comentario (the CHECK half)
Design: D6 (three nullable columns, three CHECKs, table ``REVOKE UPDATE`` +
column ``GRANT UPDATE``).

WHY THE PRIVILEGE TESTS RUN AS ``mobeats_app`` AND NEVER AS THE OWNER
---------------------------------------------------------------------
The container's owner is ``postgres``, a SUPERUSER: it bypasses every grant and
every RLS policy, so an ``UPDATE ... SET answer`` issued by it succeeds whatever
the migration did. Proving that the APP cannot rewrite a turn's answer or its
provenance (a D8 bypass) only means something on a connection that holds exactly
the privileges the API holds — ``mobeats_app``, with both tenant GUCs armed so
the two-axis policy lets the row through and the GRANT is the only thing left
to refuse.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_conversation_feedback_migration.py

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

#: The revision the feedback migration is built on. EXPLICIT, never ``-1``: a
#: relative target reverts whatever happens to be head, and the first unrelated
#: migration on top would make this test revert THAT one instead.
_BASE_REVISION = "a6b7c8d9e0f1"

_FEEDBACK_COLUMNS = ("feedback_value", "feedback_comment", "feedback_updated_at")
#: Every content column of a turn the app role MUST NOT be able to UPDATE.
_NON_FEEDBACK_COLUMNS = (
    "answer",
    "question",
    "sources",
    "source_collection_ids",
    "turn_index",
    "owner_user_id",
)

_SQLSTATE_INSUFFICIENT_PRIVILEGE = "42501"
_SQLSTATE_CHECK_VIOLATION = "23514"

_BACKEND_DIR = Path(__file__).resolve().parents[2]

ORG = str(uuid.uuid4())
OWNER = "auth0|feedback-migration-owner"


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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


async def _set_gucs(conn: AsyncConnection) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
    await conn.execute(sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": OWNER})


async def _seed_turn(owner_url: str, *, answer: str | None = "an answer") -> str:
    """Seed one conversation with one turn, as the (superuser) owner. Returns the turn id."""
    conversation_id = str(uuid.uuid4())
    message_id = str(uuid.uuid4())
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": ORG, "n": "Feedback migration org"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO conversations (id, org_id, owner_user_id, title) "
                    "VALUES (:id, :org, :sub, 'feedback')"
                ),
                {"id": conversation_id, "org": ORG, "sub": OWNER},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO conversation_messages "
                    "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
                    "source_collection_ids) "
                    "VALUES (:id, :org, :sub, :conv, 0, 'q', :a, '{}'::uuid[])"
                ),
                {"id": message_id, "org": ORG, "sub": OWNER, "conv": conversation_id, "a": answer},
            )
    finally:
        await engine.dispose()
    return message_id


async def _column_names(conn: AsyncConnection) -> set[str]:
    rows = (
        await conn.execute(
            sa.text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'conversation_messages'"
            )
        )
    ).fetchall()
    return {row[0] for row in rows}


async def _privileges(conn: AsyncConnection) -> dict[str, bool]:
    """Table ``UPDATE`` plus column ``UPDATE`` on every relevant column, for ``mobeats_app``."""
    table = (
        await conn.execute(
            sa.text("SELECT has_table_privilege(:r, 'conversation_messages', 'UPDATE')"),
            {"r": _APP_USER},
        )
    ).scalar_one()
    result: dict[str, bool] = {"<table>": bool(table)}
    present = await _column_names(conn)
    for column in (*_FEEDBACK_COLUMNS, *_NON_FEEDBACK_COLUMNS):
        if column not in present:
            continue
        result[column] = bool(
            (
                await conn.execute(
                    sa.text(
                        "SELECT has_column_privilege(:r, 'conversation_messages', :c, 'UPDATE')"
                    ),
                    {"r": _APP_USER, "c": column},
                )
            ).scalar_one()
        )
    return result


def _sqlstate(exc: sa_exc.DBAPIError) -> str | None:
    orig = exc.orig
    return getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)


# ---------------------------------------------------------------------------
# Columns and CHECKs
# ---------------------------------------------------------------------------


async def test_feedback_migration_adds_nullable_columns_with_checks(owner_url: str) -> None:
    """Spec §Scenario: las columnas nacen nulas y con sus CHECK.

    A turn seeded BELOW the migration must come out of the upgrade with the
    three columns NULL (no vote), and ``pg_constraint`` must carry the three
    CHECKs: the value domain, the comment length, and comment-only-with-down.
    """
    _run_alembic("downgrade", _BASE_REVISION, owner_url)
    try:
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                assert not set(_FEEDBACK_COLUMNS) & await _column_names(conn), (
                    "setup: below the feedback migration the columns MUST NOT exist"
                )
        finally:
            await engine.dispose()
        legacy_turn = await _seed_turn(owner_url)
    finally:
        _run_alembic("upgrade", "head", owner_url)

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            shape = {
                row[0]: (row[1], row[2])
                for row in (
                    await conn.execute(
                        sa.text(
                            "SELECT column_name, data_type, is_nullable "
                            "FROM information_schema.columns "
                            "WHERE table_name = 'conversation_messages' "
                            "AND column_name LIKE 'feedback_%'"
                        )
                    )
                ).fetchall()
            }
            assert shape == {
                "feedback_value": ("text", "YES"),
                "feedback_comment": ("text", "YES"),
                "feedback_updated_at": ("timestamp with time zone", "YES"),
            }, f"unexpected feedback column shape: {shape!r}"

            row = (
                await conn.execute(
                    sa.text(
                        "SELECT feedback_value, feedback_comment, feedback_updated_at "
                        "FROM conversation_messages WHERE id = :id"
                    ),
                    {"id": legacy_turn},
                )
            ).one()
            assert tuple(row) == (None, None, None), (
                f"a turn that predates the migration MUST have no vote; got {tuple(row)!r}"
            )

            checks = [
                str(r[0])
                for r in (
                    await conn.execute(
                        sa.text(
                            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                            "WHERE conrelid = 'conversation_messages'::regclass "
                            "AND contype = 'c' AND pg_get_constraintdef(oid) LIKE '%feedback_%'"
                        )
                    )
                ).fetchall()
            ]
    finally:
        await engine.dispose()

    joined = " | ".join(checks)
    assert len(checks) == 3, f"expected exactly three feedback CHECKs, got {checks!r}"
    assert any("'up'" in c and "'down'" in c and "feedback_comment" not in c for c in checks), (
        f"missing the value-domain CHECK (up/down): {joined}"
    )
    assert any("char_length(feedback_comment)" in c and "1000" in c for c in checks), (
        f"missing the comment-length CHECK (1..1000): {joined}"
    )
    assert any(
        "feedback_comment IS NULL" in c and "feedback_value = 'down'" in c for c in checks
    ), f"missing the comment-only-with-down CHECK: {joined}"


async def test_db_check_rejects_a_comment_without_down(
    owner_url: str, app_conn: AsyncConnection
) -> None:
    """Spec (answer-feedback) §Scenario: la base rechaza un comentario sin down.

    Issued as ``mobeats_app`` with the owner's GUCs, bypassing every request
    validator: the invariant MUST hold in the database too. Three refusals and
    one positive control — without the control, a migration that made the
    columns un-updatable altogether would pass every refusal for the wrong
    reason.
    """
    message_id = await _seed_turn(owner_url)

    refused = (
        ("up", "x"),  # a comment next to `up`
        ("down", "x" * 1001),  # a comment over the limit
        ("down", ""),  # an empty comment is not "no comment"
        ("meh", None),  # a value outside the domain
    )
    for value, comment in refused:
        with pytest.raises(sa_exc.DBAPIError) as excinfo:
            async with app_conn.begin():
                await _set_gucs(app_conn)
                await app_conn.execute(
                    sa.text(
                        "UPDATE conversation_messages "
                        "SET feedback_value = :v, feedback_comment = :c WHERE id = :id"
                    ),
                    {"v": value, "c": comment, "id": message_id},
                )
        assert _sqlstate(excinfo.value) == _SQLSTATE_CHECK_VIOLATION, (
            f"({value!r}, comment of {len(comment or '')} chars) MUST violate a CHECK; "
            f"got {excinfo.value!r}"
        )

    async with app_conn.begin():
        await _set_gucs(app_conn)
        accepted = await app_conn.execute(
            sa.text(
                "UPDATE conversation_messages "
                "SET feedback_value = 'down', feedback_comment = 'x' WHERE id = :id"
            ),
            {"id": message_id},
        )
        assert accepted.rowcount == 1, "positive control: down + comment MUST be accepted"


# ---------------------------------------------------------------------------
# The column-level GRANT
# ---------------------------------------------------------------------------


async def test_app_role_cannot_update_answer_or_provenance_only_feedback_columns(
    owner_url: str, app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """Spec §Scenario: el rol de la app no puede reescribir la respuesta ni la procedencia.

    Frontera de seguridad (mutation target: column GRANT -> table GRANT). With
    table-level UPDATE, a bug in the feedback path could rewrite ``answer`` or
    ``source_collection_ids``, and rewriting the provenance is a D8 bypass.
    """
    message_id = await _seed_turn(owner_url)

    for statement in (
        "UPDATE conversation_messages SET answer = 'x' WHERE id = :id",
        "UPDATE conversation_messages SET source_collection_ids = '{}'::uuid[] WHERE id = :id",
    ):
        with pytest.raises(sa_exc.DBAPIError) as excinfo:
            async with app_conn.begin():
                await _set_gucs(app_conn)
                await app_conn.execute(sa.text(statement), {"id": message_id})
        assert _sqlstate(excinfo.value) == _SQLSTATE_INSUFFICIENT_PRIVILEGE, (
            f"{statement!r} MUST fail with permission denied (42501); got {excinfo.value!r}"
        )

    row = (
        await owner_conn.execute(
            sa.text(
                "SELECT answer, source_collection_ids::text FROM conversation_messages "
                "WHERE id = :id"
            ),
            {"id": message_id},
        )
    ).one()
    assert tuple(row) == ("an answer", "{}"), f"the turn MUST be unchanged; got {tuple(row)!r}"

    async with app_conn.begin():
        await _set_gucs(app_conn)
        voted = await app_conn.execute(
            sa.text("UPDATE conversation_messages SET feedback_value = 'up' WHERE id = :id"),
            {"id": message_id},
        )
        assert voted.rowcount == 1, "positive control: the feedback column MUST be updatable"


async def test_feedback_migration_downgrade_loses_votes_and_restores_the_table_grant(
    owner_url: str,
) -> None:
    """Spec §Scenario: downgrade explícito borra los votos y restaura el UPDATE de tabla.

    Downgrade to the EXPLICIT base revision, never ``-1``. Declared loss: the
    vote does not survive the round trip, and nothing dumps it elsewhere.
    """
    message_id = await _seed_turn(owner_url)
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "UPDATE conversation_messages "
                    "SET feedback_value = 'down', feedback_comment = 'faltó el paso 3', "
                    "feedback_updated_at = now() WHERE id = :id"
                ),
                {"id": message_id},
            )
    finally:
        await engine.dispose()

    _run_alembic("downgrade", _BASE_REVISION, owner_url)
    try:
        engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                assert not set(_FEEDBACK_COLUMNS) & await _column_names(conn), (
                    "after the downgrade the feedback columns MUST be gone"
                )
                privileges = await _privileges(conn)
                assert privileges["<table>"] is True, (
                    f"the downgrade MUST restore the table-level UPDATE of {_BASE_REVISION}; "
                    f"got {privileges!r}"
                )
        finally:
            await engine.dispose()
    finally:
        _run_alembic("upgrade", "head", owner_url)

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "SELECT feedback_value, feedback_comment, feedback_updated_at "
                        "FROM conversation_messages WHERE id = :id"
                    ),
                    {"id": message_id},
                )
            ).one()
            assert tuple(row) == (None, None, None), (
                f"the vote is a DECLARED loss of the downgrade; got {tuple(row)!r}"
            )
            privileges = await _privileges(conn)
    finally:
        await engine.dispose()

    assert privileges == {
        "<table>": False,
        **dict.fromkeys(_FEEDBACK_COLUMNS, True),
        **dict.fromkeys(_NON_FEEDBACK_COLUMNS, False),
    }, (
        f"back at head, UPDATE MUST be column-level on the three feedback columns only: {privileges!r}"
    )
