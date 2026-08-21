"""Integration tests: migration ``f7a8b9c0d1e2`` — catalogue shape and reversibility.

Spec: conversation-persistence
  §dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion
  §fk-compuesta-de-tres-columnas-cierra-los-dos-ejes (catalogue half)
  §updated-at-por-trigger-mas-touch-explicito-del-padre (catalogue half)
  §reversibilidad-de-la-migracion-a-revision-explicita-con-perdida-declarada
Design: Decision 10 (statement order, ``FOR ALL``, no duplicate index, no
``DELETE`` grant, no CSV dump)

Precedent: ``tests/integration/test_vector_persistence.py`` — module-scoped
container, ``alembic upgrade head``, explicit downgrade target, re-upgrade so the
remaining tests see the full schema.

WHAT THIS FILE DOES AND DOES NOT COVER
--------------------------------------
CATALOGUE assertions (does the policy text name both GUCs, is the trigger
depth-guarded, does the composite FK have three columns) plus REVERSIBILITY and
the ``GRANT`` boundary. The BEHAVIOURAL isolation proofs — org A cannot see org
B, owner A cannot see owner B inside one org, a foreign ``owner_sub`` is
rejected by WITH CHECK — live in ``test_conversation_persistence_rls.py``,
because reading a policy's text and observing what it does are different claims
and only the second one is worth trusting.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE WHOLE POINT OF THE GATE
-----------------------------------------------------------------------------
Every fixture below skips when the Docker daemon is unreachable, and ``pytest``
then exits 0 having exercised none of it. ``tests/support/integration_gate.py``
makes that visible (an always-on summary line) and, with
``KB_REQUIRE_INTEGRATION=1``, fatal. Run it as:

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_conversations_migration.py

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
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

#: The revision under test and the revision it is built on.
_REVISION = "f7a8b9c0d1e2"
_DOWN_REVISION = "e6f7a8b9c0d1"

#: Objects the migration owns. Enumerated once so "downgrade removes everything"
#: is a checked list rather than a sampled one.
_TABLES = ("conversations", "conversation_messages")
_POLICIES = (
    ("conversations", "tenant_owner_isolation_conversations"),
    ("conversation_messages", "tenant_owner_isolation_conversation_messages"),
)
_TRIGGER = "conversations_set_updated_at"
_TRIGGER_FUNCTION = "conversations_touch_updated_at"
_ACTIVITY_INDEX = "ix_conversations_owner_activity"

_BACKEND_DIR = Path(__file__).resolve().parents[2]

ORG_A = str(uuid.uuid4())
OWNER_A = "auth0|owner-a"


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


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """A connection as ``mobeats_app`` — no BYPASSRLS, subject to every policy."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_alembic(target: str, database_url: str) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <upgrade|downgrade> <target>`` the way production does.

    A subprocess, not the Python API: ``env.py`` builds ``Settings()`` at import
    time, and this is the exact command an operator runs.
    """
    verb = "upgrade" if target == "head" else "downgrade"
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=120,
    )


async def _set_gucs(conn: AsyncConnection, org_id: str, owner_sub: str) -> None:
    """Set both isolation GUCs with ``SET LOCAL`` semantics (``set_config(..., true)``)."""
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_sub', :s, true)"), {"s": owner_sub}
    )


async def _seed_org_project(conn: AsyncConnection, org_id: str, project_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": "Org A (conversations migration)"},
    )
    await conn.execute(
        sa.text("INSERT INTO projects (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": project_id, "org": org_id, "n": "Project A"},
    )


async def _table_exists(conn: AsyncConnection, table: str) -> bool:
    rows = (
        await conn.execute(
            sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
            {"t": table},
        )
    ).fetchall()
    return bool(rows)


# ---------------------------------------------------------------------------
# 2.2 — catalogue assertions
# ---------------------------------------------------------------------------


async def test_rls_enabled_and_forced_on_conversation_tables(owner_conn: AsyncConnection) -> None:
    """Spec §Scenario: RLS habilitada y forzada en las dos tablas.

    FORCE matters as much as ENABLE: without it the table OWNER is exempt, and
    the migration role plus anything that ever connects as owner would read
    across every tenant while the policy still looks present in review.
    """
    for table in _TABLES:
        row = (
            await owner_conn.execute(
                sa.text(
                    "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                    "WHERE relname = :t AND relkind = 'r'"
                ),
                {"t": table},
            )
        ).first()
        assert row is not None, f"{table} not found in pg_class"
        assert row[0] is True, f"{table} must have RLS ENABLED"
        assert row[1] is True, f"{table} must have RLS FORCED (owner is not exempt)"


async def test_conversation_policies_reference_both_gucs_with_nullif(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: las dos políticas nombran los dos GUC con NULLIF.

    All FOUR expressions (``USING`` and ``WITH CHECK``, on both tables) must
    name both GUCs and wrap each ``current_setting`` in ``NULLIF(..., '')``.
    The two ``NULLIF``s exist for DIFFERENT reasons and both are load-bearing —
    see the migration's own comment.
    """
    for table, policy in _POLICIES:
        row = (
            await owner_conn.execute(
                sa.text(
                    "SELECT qual, with_check FROM pg_policies "
                    "WHERE tablename = :t AND policyname = :p"
                ),
                {"t": table, "p": policy},
            )
        ).first()
        assert row is not None, f"policy {policy} not found on {table}"
        for label, expression in (("USING", row[0]), ("WITH CHECK", row[1])):
            assert expression is not None, f"{policy}: {label} must not be NULL"
            rendered = expression.lower()
            for guc in ("app.current_org_id", "app.current_user_sub"):
                assert guc in rendered, f"{policy} {label} must reference {guc}: {rendered}"
            # Two GUCs, so two NULLIFs — one per axis, not one shared wrapper.
            assert rendered.count("nullif") >= 2, (
                f"{policy} {label} must wrap EACH current_setting in NULLIF(..., ''): {rendered}"
            )


async def test_conversation_messages_policy_includes_owner_sub_term(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: la política de la tabla hija incluye el término owner_sub.

    This is the assertion that fails if the CHILD policy is written with only
    the ``org_id`` term. That defect is invisible in a single-owner fixture and
    lets a colleague in the same organization read someone else's turns by
    guessing a conversation id. ``test_conversation_persistence_rls.py`` catches
    the same defect by behaviour; this catches it in the catalogue.
    """
    row = (
        await owner_conn.execute(
            sa.text(
                "SELECT qual, with_check FROM pg_policies WHERE tablename = 'conversation_messages'"
            )
        )
    ).first()
    assert row is not None, "conversation_messages has no policy at all"
    for label, expression in (("USING", row[0]), ("WITH CHECK", row[1])):
        assert "owner_sub" in (expression or "").lower(), (
            f"the child policy's {label} must constrain owner_sub, not just org_id: {expression}"
        )


async def test_conversations_activity_index_covers_org_owner_project_updated_at(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: el índice de actividad existe con las columnas esperadas.

    Column ORDER is asserted, not just membership: it is the exact tuple of the
    listing query, and isolation is per person AND per project (question Q2), so
    ``project_id`` belongs inside the key rather than as a filter afterwards.
    ``updated_at DESC`` is part of the assertion because the list is ordered by
    activity.
    """
    row = (
        await owner_conn.execute(
            sa.text("SELECT indexdef FROM pg_indexes WHERE indexname = :i"),
            {"i": _ACTIVITY_INDEX},
        )
    ).first()
    assert row is not None, f"{_ACTIVITY_INDEX} not found"
    indexdef = row[0].lower()
    columns = indexdef.split("(", 1)[1].rsplit(")", 1)[0]
    normalized = [part.strip() for part in columns.split(",")]
    assert normalized == ["org_id", "owner_sub", "project_id", "updated_at desc"], (
        f"{_ACTIVITY_INDEX} must cover (org_id, owner_sub, project_id, updated_at DESC) in "
        f"that order; got {normalized!r} from {indexdef!r}"
    )


async def test_conversation_updated_at_trigger_is_depth_guarded(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: el trigger está guardado por pg_trigger_depth.

    ``WHEN (pg_trigger_depth() = 0)`` is a no-op today and a recursion hazard
    the moment a second trigger lands on this table — the same reason the
    ``sources`` precedent carries it.
    """
    row = (
        await owner_conn.execute(
            sa.text("SELECT pg_get_triggerdef(oid) FROM pg_trigger WHERE tgname = :t"),
            {"t": _TRIGGER},
        )
    ).first()
    assert row is not None, f"trigger {_TRIGGER} not found"
    triggerdef = row[0].lower()
    assert "pg_trigger_depth() = 0" in triggerdef, (
        f"{_TRIGGER} must carry WHEN (pg_trigger_depth() = 0): {triggerdef}"
    )
    assert "before update" in triggerdef, f"{_TRIGGER} must be BEFORE UPDATE: {triggerdef}"
    assert "for each row" in triggerdef, f"{_TRIGGER} must be FOR EACH ROW: {triggerdef}"


async def test_conversation_messages_composite_fk_has_three_columns(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: la FK de la tabla hija tiene exactamente tres columnas.

    ONE constraint closes BOTH axes, and foreign-key validation is not subject
    to RLS — the same mechanism that closes R3/R7 for ``chunks``. It is also
    what makes the denormalized ``owner_sub`` on the child impossible to get out
    of sync with its parent.
    """
    rows = (
        await owner_conn.execute(
            sa.text(
                """
                SELECT
                    con.conname,
                    (SELECT array_agg(att.attname ORDER BY u.ord)
                       FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, ord)
                       JOIN pg_attribute att
                         ON att.attrelid = con.conrelid AND att.attnum = u.attnum) AS cols,
                    (SELECT array_agg(att.attname ORDER BY u.ord)
                       FROM unnest(con.confkey) WITH ORDINALITY AS u(attnum, ord)
                       JOIN pg_attribute att
                         ON att.attrelid = con.confrelid AND att.attnum = u.attnum) AS refcols,
                    ref.relname AS reftable
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                JOIN pg_class ref ON ref.oid = con.confrelid
                WHERE con.contype = 'f'
                  AND rel.relname = 'conversation_messages'
                  AND ref.relname = 'conversations'
                """
            )
        )
    ).fetchall()
    assert len(rows) == 1, f"expected exactly one FK to conversations, got {rows!r}"
    _, cols, refcols, _ = rows[0]
    assert list(cols) == ["conversation_id", "org_id", "owner_sub"], (
        f"the FK columns must be exactly (conversation_id, org_id, owner_sub), got {cols!r}"
    )
    assert list(refcols) == ["id", "org_id", "owner_sub"], (
        f"the FK must reference conversations(id, org_id, owner_sub), got {refcols!r}"
    )


async def test_conversations_unique_tuple_backs_the_composite_fk(
    owner_conn: AsyncConnection,
) -> None:
    """The parent's ``UNIQUE (id, org_id, owner_sub)`` is what makes the child FK legal.

    Postgres requires an explicit unique constraint on the EXACT referenced
    tuple; ``id`` already being the primary key is not enough. Asserted
    separately from the FK so a reviewer can see the two halves of one mechanism.
    """
    rows = (
        await owner_conn.execute(
            sa.text(
                """
                SELECT (SELECT array_agg(att.attname ORDER BY u.ord)
                          FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, ord)
                          JOIN pg_attribute att
                            ON att.attrelid = con.conrelid AND att.attnum = u.attnum)
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                WHERE con.contype = 'u' AND rel.relname = 'conversations'
                """
            )
        )
    ).fetchall()
    tuples = [sorted(row[0]) for row in rows]
    assert sorted(["id", "org_id", "owner_sub"]) in tuples, (
        f"conversations must declare UNIQUE (id, org_id, owner_sub); found {tuples!r}"
    )


async def test_turn_index_unique_constraint_admits_zero(owner_conn: AsyncConnection) -> None:
    """``UNIQUE (conversation_id, turn_index)`` must exist and must permit index 0.

    ``turn_index`` is BASE 0 (``COALESCE(MAX(m.turn_index) + 1, 0)``), so a
    constraint or column definition that treated 0 as absent would reject the
    very first turn of every conversation.
    """
    rows = (
        await owner_conn.execute(
            sa.text(
                """
                SELECT (SELECT array_agg(att.attname ORDER BY u.ord)
                          FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, ord)
                          JOIN pg_attribute att
                            ON att.attrelid = con.conrelid AND att.attnum = u.attnum)
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                WHERE con.contype = 'u' AND rel.relname = 'conversation_messages'
                """
            )
        )
    ).fetchall()
    tuples = [list(row[0]) for row in rows]
    assert ["conversation_id", "turn_index"] in tuples, (
        f"conversation_messages must declare UNIQUE (conversation_id, turn_index); got {tuples!r}"
    )

    check = (
        await owner_conn.execute(
            sa.text(
                "SELECT pg_get_constraintdef(con.oid) FROM pg_constraint con "
                "JOIN pg_class rel ON rel.oid = con.conrelid "
                "WHERE con.contype = 'c' AND rel.relname = 'conversation_messages'"
            )
        )
    ).fetchall()
    for row in check:
        assert "turn_index" not in row[0].lower(), (
            f"no CHECK may constrain turn_index — it is base 0: {row[0]!r}"
        )


# ---------------------------------------------------------------------------
# 2.5 — the GRANT boundary
# ---------------------------------------------------------------------------


async def test_conversation_delete_is_denied_by_grants(
    app_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """``mobeats_app`` was granted SELECT, INSERT, UPDATE — and NOT DELETE.

    Spec §dos-tablas-con-rls-de-dos-ejes: deletion is out of scope with an open
    product decision (soft vs hard), and Postgres refusing the statement is a
    stronger guarantee than a convention nobody re-reads. Precedent:
    ``test_reconciler_role_policy.py::test_cannot_delete_or_insert``.

    Note this asserts a PRIVILEGE failure ("permission denied"), which is a
    different mechanism from RLS returning zero rows: a DELETE filtered to zero
    rows by a policy would succeed with a 0 row count and look identical to a
    successful no-op.
    """
    for table in _TABLES:
        with pytest.raises(Exception, match="permission denied|denegado"):
            async with app_conn.begin():
                await _set_gucs(app_conn, ORG_A, OWNER_A)
                await app_conn.execute(sa.text(f"DELETE FROM {table}"))  # noqa: S608


async def test_conversation_select_insert_update_are_granted(
    owner_conn: AsyncConnection,
) -> None:
    """The negative above must not pass vacuously: the other three ARE granted.

    Without this, revoking every privilege by accident would make
    ``test_conversation_delete_is_denied_by_grants`` pass for the wrong reason.
    """
    for table in _TABLES:
        for privilege in ("SELECT", "INSERT", "UPDATE"):
            row = (
                await owner_conn.execute(
                    sa.text("SELECT has_table_privilege(:role, :t, :p)"),
                    {"role": _APP_USER, "t": table, "p": privilege},
                )
            ).first()
            assert row is not None and row[0] is True, (
                f"{_APP_USER} must hold {privilege} on {table}"
            )
        row = (
            await owner_conn.execute(
                sa.text("SELECT has_table_privilege(:role, :t, 'DELETE')"),
                {"role": _APP_USER, "t": table},
            )
        ).first()
        assert row is not None and row[0] is False, (
            f"{_APP_USER} must NOT hold DELETE on {table} (design deviation C)"
        )


# ---------------------------------------------------------------------------
# 2.1 — reversibility, to an EXPLICIT revision
# ---------------------------------------------------------------------------


async def test_conversation_migration_downgrade_removes_everything_and_upgrade_restores(
    owner_engine_url: str,
) -> None:
    """Spec §Scenario: downgrade explícito borra todo y upgrade head lo restaura.

    THE DOWNGRADE TARGET IS THE EXPLICIT REVISION ``e6f7a8b9c0d1``, NEVER
    ``-1``. A relative ``-1`` means "revert whatever the head happens to be
    right now", so the first unrelated migration that lands on top makes this
    test revert THAT one and then fail while pointing at nothing that is
    actually broken. It has already happened once in this repo
    (``d5e6f7a8b9c0``); the precedent's docstring
    (``test_vector_persistence.py``) says so explicitly. Do NOT change it back.

    The module-scoped container persists, so this re-upgrades to head before
    returning — the remaining tests need the full schema.
    """
    result = _run_alembic(_DOWN_REVISION, owner_engine_url)
    if result.returncode != 0:
        pytest.fail(
            f"alembic downgrade {_DOWN_REVISION} failed:\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            for table in _TABLES:
                assert not await _table_exists(conn, table), (
                    f"{table} still exists after downgrade to {_DOWN_REVISION}"
                )
            # Policies vanish with their tables; the trigger FUNCTION and the
            # index do not, so they are checked explicitly. A leftover
            # `conversations_touch_updated_at()` is exactly the residue a
            # downgrade that only drops tables leaves behind.
            fn = (
                await conn.execute(
                    sa.text("SELECT 1 FROM pg_proc WHERE proname = :p"),
                    {"p": _TRIGGER_FUNCTION},
                )
            ).fetchall()
            assert not fn, f"{_TRIGGER_FUNCTION}() survived the downgrade"
            idx = (
                await conn.execute(
                    sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :i"),
                    {"i": _ACTIVITY_INDEX},
                )
            ).fetchall()
            assert not idx, f"{_ACTIVITY_INDEX} survived the downgrade"
            trg = (
                await conn.execute(
                    sa.text("SELECT 1 FROM pg_trigger WHERE tgname = :t"), {"t": _TRIGGER}
                )
            ).fetchall()
            assert not trg, f"{_TRIGGER} survived the downgrade"
    finally:
        await engine.dispose()

    result_up = _run_alembic("head", owner_engine_url)
    if result_up.returncode != 0:
        pytest.fail(
            "alembic upgrade head (re-apply after downgrade) failed:\n"
            f"STDOUT:\n{result_up.stdout}\nSTDERR:\n{result_up.stderr}"
        )

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            for table in _TABLES:
                assert await _table_exists(conn, table), f"{table} did not come back"
                row = (
                    await conn.execute(
                        sa.text(
                            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                            "WHERE relname = :t AND relkind = 'r'"
                        ),
                        {"t": table},
                    )
                ).first()
                assert row is not None and row[0] is True and row[1] is True, (
                    f"{table} came back without RLS enabled AND forced"
                )
            for table, policy in _POLICIES:
                pol = (
                    await conn.execute(
                        sa.text(
                            "SELECT 1 FROM pg_policies WHERE tablename = :t AND policyname = :p"
                        ),
                        {"t": table, "p": policy},
                    )
                ).fetchall()
                assert pol, f"policy {policy} did not come back on {table}"
            trg = (
                await conn.execute(
                    sa.text("SELECT 1 FROM pg_trigger WHERE tgname = :t"), {"t": _TRIGGER}
                )
            ).fetchall()
            assert trg, f"{_TRIGGER} did not come back"
            # And the stamped revision is THIS one, not merely "some head": if an
            # unrelated migration lands on top, `upgrade head` would restore the
            # schema and still leave a different version_num, and the assertions
            # above would all pass while testing the wrong revision.
            stamped = (
                await conn.execute(sa.text("SELECT version_num FROM alembic_version"))
            ).scalar()
            assert stamped == _REVISION, (
                f"after re-upgrade the stamped revision must be {_REVISION}, got {stamped!r} — "
                f"this test targets one specific migration, not whatever the head happens to be"
            )
    finally:
        await engine.dispose()


async def test_conversation_downgrade_loses_persisted_rows_by_design(
    owner_engine_url: str,
) -> None:
    """Spec §Scenario: la pérdida de datos del rollback es un hecho declarado.

    The rollback DELETES persisted conversations, and ``downgrade()``
    deliberately does not dump them anywhere (question Q3 / deviation D): the
    capability is new, there is no prior data to preserve, and a dump would add
    real DDL/DML surface to the migration and to this very test for zero value.
    The honest mechanism is an operational
    ``pg_dump -t conversations -t conversation_messages`` BEFORE the rollback.

    This test asserts the loss so nobody discovers it in production and reads it
    as a bug.
    """
    project_id = str(uuid.uuid4())
    conversation_id = str(uuid.uuid4())
    message_id = str(uuid.uuid4())

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await _seed_org_project(conn, ORG_A, project_id)
            await _set_gucs(conn, ORG_A, OWNER_A)
            await conn.execute(
                sa.text(
                    "INSERT INTO conversations (id, org_id, project_id, owner_sub, title) "
                    "VALUES (:id, :org, :proj, :sub, :title)"
                ),
                {
                    "id": conversation_id,
                    "org": ORG_A,
                    "proj": project_id,
                    "sub": OWNER_A,
                    "title": "Doomed by design",
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO conversation_messages "
                    "(id, org_id, owner_sub, conversation_id, turn_index, question) "
                    "VALUES (:id, :org, :sub, :conv, 0, :q)"
                ),
                {
                    "id": message_id,
                    "org": ORG_A,
                    "sub": OWNER_A,
                    "conv": conversation_id,
                    "q": "will this survive a rollback?",
                },
            )
    finally:
        await engine.dispose()

    down = _run_alembic(_DOWN_REVISION, owner_engine_url)
    assert down.returncode == 0, f"downgrade failed: {down.stderr}"
    up = _run_alembic("head", owner_engine_url)
    assert up.returncode == 0, f"re-upgrade failed: {up.stderr}"

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            await _set_gucs(conn, ORG_A, OWNER_A)
            for table in _TABLES:
                count = (
                    await conn.execute(sa.text(f"SELECT count(*) FROM {table}"))  # noqa: S608
                ).scalar()
                assert count == 0, (
                    f"{table} must come back EMPTY — the rollback loses data by design, and a "
                    f"non-zero count here would mean this test is not measuring what it claims"
                )
    finally:
        await engine.dispose()
