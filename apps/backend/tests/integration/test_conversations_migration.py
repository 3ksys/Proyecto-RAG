"""Integration tests: migrations ``f7a8b9c0d1e2`` and ``a8b9c0d1e2f3`` — catalogue
shape and reversibility.

Spec: conversation-persistence
  §dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion
  §fk-compuesta-de-tres-columnas-cierra-los-dos-ejes (catalogue half)
  §updated-at-por-trigger-mas-touch-explicito-del-padre (catalogue half)
  §reversibilidad-de-la-migracion-a-revision-explicita-con-perdida-declarada
  §migracion-a8b9c0d1e2f3-amplia-el-grant-en-un-privilegio-sin-politica-nueva
  §borrado-acotado-por-rls-en-los-dos-ejes-verificado-por-comportamiento
  §el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene
Design: Decision 10 (statement order, ``FOR ALL``, no duplicate index, no
``DELETE`` grant, no CSV dump)

EXTENDED BY ``conversation-hard-delete`` (U1, 2026-08-21) — ``a8b9c0d1e2f3``
widens the grant by exactly ``DELETE`` on both tables, on top of
``f7a8b9c0d1e2``. No new policy, FK, index or column. The most important
consequence for THIS file: once ``a8b9c0d1e2f3`` exists, ``f7a8b9c0d1e2`` is no
longer ``head`` — see the fix inside
``test_conversation_migration_downgrade_removes_everything_and_upgrade_restores``
below, which used to compare the re-upgraded ``alembic_version`` against a
hardcoded ``f7a8b9c0d1e2`` and would otherwise fail the moment any migration
lands on top of it.

Precedent: ``tests/integration/test_vector_persistence.py`` — module-scoped
container, ``alembic upgrade head``, explicit downgrade target, re-upgrade so the
remaining tests see the full schema.

WHAT THIS FILE DOES AND DOES NOT COVER
--------------------------------------
CATALOGUE assertions (does the policy text name both GUCs, is the trigger
depth-guarded, does the composite FK have three columns) plus REVERSIBILITY and
the ``GRANT`` boundary. The BEHAVIOURAL isolation proofs — org A cannot see org
B, owner A cannot see owner B inside one org, a foreign ``owner_user_id`` is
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
from alembic.script import ScriptDirectory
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

#: The revision under test and the revision it is built on.
_REVISION = "f7a8b9c0d1e2"
_DOWN_REVISION = "e6f7a8b9c0d1"

#: ``conversation-hard-delete`` (U1): the revision directly on top of
#: ``_REVISION``. Declared separately because, once this file exists on disk,
#: "head" no longer equals ``_REVISION`` — every assertion below that used to
#: compare a re-upgraded ``alembic_version`` against ``_REVISION`` had to be
#: re-checked for that assumption (see the fix on the pre-existing
#: reversibility test further down).
_HARD_DELETE_REVISION = "a8b9c0d1e2f3"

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
_PROJECT_ACTIVITY_INDEX = "ix_conversations_project_activity"

#: The exact column sets these tables carry TODAY — used by
#: ``test_conversation_tables_have_no_soft_delete_column`` to catch ANY new
#: column, not merely one literally named ``deleted_at``.
#:
#: The set is deliberately exact, so EVERY migration that adds a column to
#: either table has to come here and say so. That is the point of the test, not
#: friction to route around: an addition nobody declared is exactly what a
#: soft-delete flag would look like on its way in.
#:
#: Provenance: ``f7a8b9c0d1e2`` created both tables; ``b9c0d1e2f3a4`` renamed
#: ``owner_sub`` to ``owner_user_id``; ``e2f3a4b5c6d7`` added
#: ``conversations.shared_by_user_id`` (identity-authz-and-areas task 5.5 —
#: provenance of a shared COPY, nullable, NOT a visibility marker: the delete
#: stays hard). ``a8b9c0d1e2f3`` added nothing to either.
#: ``a4b5c6d7e8f9`` (areas-niveles-proyectos-mvp1 PR1) renamed ``project_id`` to
#: ``collection_id`` AND added a NEW, unrelated ``project_id`` — the personal
#: grouper of the MVP1. Both names appear below on purpose: the old one is not
#: a leftover, it is a different axis that happens to reuse the freed word.
#: ``b5c6d7e8f9a0`` (PR2a) added ``scope_kind`` + ``area_id``: el eje de scope
#: de la consulta (Area o General). ``scope_kind`` entra con DEFAULT 'general'
#: y NO 'area' — con 'area' el CHECK ``conversations_scope_shape`` exige
#: ``area_id NOT NULL`` y rechaza todo INSERT que no nombre las dos columnas,
#: o sea el unico camino de creacion que existe hasta la unidad 3.5.
#: ``a6b7c8d9e0f1`` (consulta-multi-area-coleccion, design D7) DROPS
#: ``collection_id`` and ``area_id`` from ``conversations`` (the scope moved to
#: ``conversation_scope_entries``) and ADDS ``conversation_messages.
#: source_collection_ids`` (D5: per-turn provenance, server-only). The entry
#: table joins the exact set too: it is a third table of the same aggregate,
#: and an undeclared column there would be the same smell.
_EXPECTED_COLUMNS = {
    "conversations": frozenset(
        {
            "id",
            "org_id",
            "project_id",
            "owner_user_id",
            "title",
            "created_at",
            "updated_at",
            "shared_by_user_id",
            "scope_kind",
        }
    ),
    "conversation_scope_entries": frozenset(
        {
            "conversation_id",
            "org_id",
            "owner_user_id",
            "position",
            "area_id",
            "sensitivities",
        }
    ),
    "conversation_messages": frozenset(
        {
            "id",
            "org_id",
            "owner_user_id",
            "conversation_id",
            "turn_index",
            "question",
            "answer",
            "confidence",
            "retrieval_agreement",
            "sources",
            "usage",
            "created_at",
            "source_collection_ids",
            # streaming-e-hilo-de-conversacion D6: the owner's vote on the turn.
            # The only columns of this table the app role may UPDATE.
            "feedback_value",
            "feedback_comment",
            "feedback_updated_at",
        }
    ),
}

_BACKEND_DIR = Path(__file__).resolve().parents[2]

#: The real ``script_location``, resolved absolutely — same technique as
#: ``test_alembic_single_head.py``: ``ScriptDirectory`` must never resolve a
#: relative ``alembic.ini`` path against the process CWD.
_SCRIPT_LOCATION = (
    _BACKEND_DIR / "src" / "mobeats_kb" / "infrastructure" / "persistence" / "postgres"
)

ORG_A = str(uuid.uuid4())
OWNER_A = "auth0|owner-a"

#: A second, REAL organization — used only by the grant-boundary test below. A
#: bare, unfiltered ``DELETE`` run under ``ORG_A``/``OWNER_A`` must still
#: affect zero of org B's rows, because RLS rewrites the statement with an
#: implicit ``WHERE`` the caller never wrote. Nothing else in this module may
#: seed rows under ``ORG_B``/``OWNER_B`` before that test runs.
ORG_B = str(uuid.uuid4())
OWNER_B = "auth0|owner-b"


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


@pytest.fixture(scope="module")
async def org_b_seeded_conversation(owner_engine_url: str) -> dict[str, str]:
    """Seed ONE conversation (+ one turn) for org B, with the OWNER role.

    Module-scoped and shared by the grant-boundary probe below and its
    survivorship check, so "the rows still exist" is valid regardless of which
    of the two pytest happens to run first — neither depends on the other's
    local state, only on this fixture having run once.
    """
    project_b = str(uuid.uuid4())
    conversation_id = str(uuid.uuid4())
    message_id = str(uuid.uuid4())
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await _seed_org_project(conn, ORG_B, project_b)
            await conn.execute(
                sa.text(
                    "INSERT INTO conversations (id, org_id, owner_user_id, title) "
                    "VALUES (:id, :org, :sub, :title)"
                ),
                {
                    "id": conversation_id,
                    "org": ORG_B,
                    "sub": OWNER_B,
                    "title": "org B's own thread",
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO conversation_messages "
                    "(id, org_id, owner_user_id, conversation_id, turn_index, question) "
                    "VALUES (:id, :org, :sub, :conv, 0, :q)"
                ),
                {
                    "id": message_id,
                    "org": ORG_B,
                    "sub": OWNER_B,
                    "conv": conversation_id,
                    "q": "org B's own question",
                },
            )
    finally:
        await engine.dispose()
    return {"conversation_id": conversation_id, "message_id": message_id}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_alembic(
    target: str, database_url: str, *, verb: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <upgrade|downgrade> <target>`` the way production does.

    A subprocess, not the Python API: ``env.py`` builds ``Settings()`` at import
    time, and this is the exact command an operator runs.

    ``verb`` defaults to the historical heuristic (``"head"`` -> upgrade,
    anything else -> downgrade), which is correct for every existing caller —
    they only ever moved DOWN from head. A caller that needs to move UP from a
    revision that is not "head" (identity-authz-and-areas' hard-delete-revision
    checkpoint, which sits BEHIND the S1a rename now at head) MUST pass
    ``verb="upgrade"`` explicitly instead of silently inferring the wrong
    direction from the heuristic.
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


#: consulta-multi-area-coleccion: ``a6b7c8d9e0f1`` drops ``conversations.collection_id``
#: and its downgrade brings the column back EMPTY (declared loss, design
#: "Migración / rollout"). The revision just below it is where the column exists again.
_PRE_SCOPE_SELECTION_REVISION = "f5a6b7c8d9e0"


async def _downgrade_through_the_collection_guard(
    target: str, database_url: str
) -> subprocess.CompletedProcess[str]:
    """Downgrade to ``target`` across ``a4b5c6d7e8f9``'s collection guard.

    The tests that call this were written when every seeded conversation
    carried a ``collection_id``, which is what lets ``a4b5c6d7e8f9.downgrade()``
    run instead of refusing. Since ``a6b7c8d9e0f1`` that column does not survive
    a round trip, so the seeds cannot carry it any more. This helper stops just
    below ``a6b7c8d9e0f1``, gives each conversation a collection of ITS OWN org
    — the legacy shape those tests seeded — and only then continues to
    ``target``. It does not weaken the guard: a row without a collection in its
    org would still make the second step refuse, loudly.
    """
    first = _run_alembic(_PRE_SCOPE_SELECTION_REVISION, database_url)
    if first.returncode != 0:
        return first
    engine = create_async_engine(database_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "UPDATE conversations c SET collection_id = ("
                    "  SELECT k.id FROM collections k WHERE k.org_id = c.org_id "
                    "  ORDER BY k.id LIMIT 1"
                    ") WHERE c.collection_id IS NULL"
                )
            )
    finally:
        await engine.dispose()
    return _run_alembic(target, database_url)


async def _set_gucs(conn: AsyncConnection, org_id: str, owner_user_id: str) -> None:
    """Set both isolation GUCs with ``SET LOCAL`` semantics (``set_config(..., true)``)."""
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )


async def _seed_org_project(conn: AsyncConnection, org_id: str, project_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
        {"id": org_id, "n": "Org A (conversations migration)"},
    )
    await conn.execute(
        sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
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
            for guc in ("app.current_org_id", "app.current_user_id"):
                assert guc in rendered, f"{policy} {label} must reference {guc}: {rendered}"
            # Two GUCs, so two NULLIFs — one per axis, not one shared wrapper.
            assert rendered.count("nullif") >= 2, (
                f"{policy} {label} must wrap EACH current_setting in NULLIF(..., ''): {rendered}"
            )


async def test_conversation_messages_policy_includes_owner_user_id_term(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: la política de la tabla hija incluye el término owner_user_id.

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
        assert "owner_user_id" in (expression or "").lower(), (
            f"the child policy's {label} must constrain owner_user_id, not just org_id: {expression}"
        )


async def test_conversations_activity_index_covers_org_owner_updated_at(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: el índice de actividad es por PERSONA, sin eje de contenido.

    Column ORDER is asserted, not just membership: it is the exact tuple of the
    listing query, and ``updated_at DESC`` is part of the assertion because the
    list is ordered by activity.

    WHY THE KEY LOST ``project_id`` (migration ``a4b5c6d7e8f9``)
    ------------------------------------------------------------
    It did not lose it to the rename — ``RENAME COLUMN`` would have rewritten
    the index in place with ``collection_id``. It lost it because the MVP1
    history is per PERSON: a user's conversation list spans every area and the
    General mode, so an index keyed on a content grouper cannot serve it. The
    per-project detail view is a DIFFERENT query and gets its own partial index
    (see the next test).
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
    assert normalized == ["org_id", "owner_user_id", "updated_at desc"], (
        f"{_ACTIVITY_INDEX} must cover (org_id, owner_user_id, updated_at DESC) in "
        f"that order; got {normalized!r} from {indexdef!r}"
    )


async def test_conversations_project_activity_index_is_partial_on_project_id(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: el índice del proyecto personal existe, parcial y en forma final.

    Created in PR1 rather than in PR4 deliberately: recreating an index twice
    over the same table is what the design's "forma final, una sola vez" rule
    exists to avoid. The ``WHERE project_id IS NOT NULL`` predicate is asserted
    because without it the index would cover every conversation ever written —
    today ALL of them, since no row carries a project until PR4.
    """
    row = (
        await owner_conn.execute(
            sa.text("SELECT indexdef FROM pg_indexes WHERE indexname = :i"),
            {"i": _PROJECT_ACTIVITY_INDEX},
        )
    ).first()
    assert row is not None, f"{_PROJECT_ACTIVITY_INDEX} not found"
    indexdef = " ".join(row[0].lower().split())
    columns = indexdef.split("(", 1)[1].split(")", 1)[0]
    normalized = [part.strip() for part in columns.split(",")]
    assert normalized == ["org_id", "owner_user_id", "project_id", "updated_at desc"], (
        f"{_PROJECT_ACTIVITY_INDEX} must cover (org_id, owner_user_id, project_id, "
        f"updated_at DESC) in that order; got {normalized!r} from {indexdef!r}"
    )
    assert "where (project_id is not null)" in indexdef, (
        f"{_PROJECT_ACTIVITY_INDEX} must be PARTIAL on project_id IS NOT NULL: {indexdef!r}"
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
    what makes the denormalized ``owner_user_id`` on the child impossible to get out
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
    assert list(cols) == ["conversation_id", "org_id", "owner_user_id"], (
        f"the FK columns must be exactly (conversation_id, org_id, owner_user_id), got {cols!r}"
    )
    assert list(refcols) == ["id", "org_id", "owner_user_id"], (
        f"the FK must reference conversations(id, org_id, owner_user_id), got {refcols!r}"
    )


async def test_conversations_unique_tuple_backs_the_composite_fk(
    owner_conn: AsyncConnection,
) -> None:
    """The parent's ``UNIQUE (id, org_id, owner_user_id)`` is what makes the child FK legal.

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
    assert sorted(["id", "org_id", "owner_user_id"]) in tuples, (
        f"conversations must declare UNIQUE (id, org_id, owner_user_id); found {tuples!r}"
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


async def test_conversation_delete_is_granted_and_filtered_by_rls(
    app_conn: AsyncConnection,
    owner_conn: AsyncConnection,
    org_b_seeded_conversation: dict[str, str],
) -> None:
    """``mobeats_app`` now holds DELETE — RLS, not a privilege denial, scopes it.

    Renamed from ``test_conversation_delete_is_denied_by_grants``. Spec:
    conversation-persistence §borrado-acotado-por-rls-en-los-dos-ejes-verificado-por-comportamiento
      §Scenario: otra organización borra cero filas y las filas sobreviven

    THE MINE THIS TEST DEFUSES. The pre-image ran ``DELETE FROM {table}`` with
    NO ``WHERE`` under the caller's OWN GUCs, harmless only because the
    privilege denial aborted the statement first. Once ``DELETE`` is granted,
    that exact statement destroys every row the caller's own GUC pair owns,
    and a policy-filtered DELETE that matches nothing still succeeds — so the
    test would keep passing while doing something catastrophic. This version
    keeps the statement BARE and UNFILTERED (proving RLS, not application
    code, is the only thing standing between an unfiltered ``DELETE`` and
    every row in the table) but runs it under org A's REAL but FOREIGN
    identity — never org B's own, and never its own seeded rows — so RLS's
    implicit ``WHERE`` is the only reason zero rows are affected.

    Ends in an explicit ROLLBACK: there is no exception left to abort the
    transaction, and per the delta this MUST NOT rely on one.
    """
    async with app_conn.begin() as txn:
        await _set_gucs(app_conn, ORG_A, OWNER_A)  # a REAL identity, FOREIGN to org B
        for table in _TABLES:
            result = await app_conn.execute(sa.text(f"DELETE FROM {table}"))  # noqa: S608
            assert result.rowcount == 0, (
                f"a bare DELETE FROM {table} under a foreign GUC pair affected "
                f"{result.rowcount} row(s); RLS must filter it to zero"
            )
        await txn.rollback()

    remaining = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM conversations WHERE id = :id"),
            {"id": org_b_seeded_conversation["conversation_id"]},
        )
    ).scalar_one()
    remaining_messages = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM conversation_messages WHERE id = :id"),
            {"id": org_b_seeded_conversation["message_id"]},
        )
    ).scalar_one()
    assert remaining == 1, "org B's conversation must survive the foreign-GUC probe"
    assert remaining_messages == 1, "org B's turn must survive the foreign-GUC probe"


async def test_inverted_delete_guard_rolls_back_and_leaves_seeded_rows_intact(
    owner_conn: AsyncConnection, org_b_seeded_conversation: dict[str, str]
) -> None:
    """Spec §Scenario: el guard invertido no destruye las filas que sembró.

    Independent of execution order relative to the guard-inversion test above:
    ``org_b_seeded_conversation`` is module-scoped, so these rows exist whether
    this test runs before or after it. This is what fails if a regression
    reintroduces a bare ``DELETE`` under the caller's OWN GUCs — exactly the
    mine ``GRANT DELETE`` activates.
    """
    remaining = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM conversations WHERE id = :id"),
            {"id": org_b_seeded_conversation["conversation_id"]},
        )
    ).scalar_one()
    remaining_messages = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM conversation_messages WHERE id = :id"),
            {"id": org_b_seeded_conversation["message_id"]},
        )
    ).scalar_one()
    assert remaining == 1, "org B's seeded conversation must still exist"
    assert remaining_messages == 1, "org B's seeded turn must still exist"


async def test_conversation_delete_privilege_is_granted_on_both_tables(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: el privilegio DELETE queda concedido en las dos tablas.

    Pinned to ``a8b9c0d1e2f3``'s OWN ADDED requirement, independent of the
    composed-grant positive control below (which asserts the current state of
    all four privileges together).
    """
    for table in _TABLES:
        row = (
            await owner_conn.execute(
                sa.text("SELECT has_table_privilege(:role, :t, 'DELETE')"),
                {"role": _APP_USER, "t": table},
            )
        ).first()
        assert row is not None and row[0] is True, f"{_APP_USER} must hold DELETE on {table}"


async def test_conversation_select_insert_update_are_granted(
    owner_conn: AsyncConnection,
) -> None:
    """The composed grant at head: four table privileges on the parent, three on the child.

    Name kept (pinned, extended never renamed). ``a8b9c0d1e2f3`` flipped DELETE
    to ``True`` on both tables; the answer-feedback migration
    (streaming-e-hilo-de-conversacion, design D6) REVOKES the table-level
    UPDATE of ``conversation_messages`` and grants UPDATE on exactly the three
    feedback columns, so a feedback bug cannot rewrite ``answer`` or
    ``source_collection_ids`` (a D8 bypass). Without this, revoking every
    privilege by accident — or granting one nobody asked for — would make the
    other tests in this module pass for the wrong reason.
    """
    expected_table = {
        "conversations": {"SELECT": True, "INSERT": True, "UPDATE": True, "DELETE": True},
        "conversation_messages": {
            "SELECT": True,
            "INSERT": True,
            "UPDATE": False,
            "DELETE": True,
        },
    }
    for table, privileges in expected_table.items():
        for privilege, expected in privileges.items():
            row = (
                await owner_conn.execute(
                    sa.text("SELECT has_table_privilege(:role, :t, :p)"),
                    {"role": _APP_USER, "t": table, "p": privilege},
                )
            ).first()
            assert row is not None and row[0] is expected, (
                f"{_APP_USER} {privilege} on {table} must be {expected} "
                f"(SELECT/INSERT/UPDATE from f7a8b9c0d1e2 + DELETE from a8b9c0d1e2f3, "
                f"child UPDATE narrowed to columns by the feedback migration)"
            )

    expected_columns = {
        "feedback_value": True,
        "feedback_comment": True,
        "feedback_updated_at": True,
        "answer": False,
        "question": False,
        "sources": False,
        "source_collection_ids": False,
        "turn_index": False,
        "owner_user_id": False,
    }
    for column, expected in expected_columns.items():
        row = (
            await owner_conn.execute(
                sa.text(
                    "SELECT has_column_privilege(:role, 'conversation_messages', :c, 'UPDATE')"
                ),
                {"role": _APP_USER, "c": column},
            )
        ).first()
        assert row is not None and row[0] is expected, (
            f"column UPDATE on conversation_messages.{column} must be {expected}"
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
    result = await _downgrade_through_the_collection_guard(_DOWN_REVISION, owner_engine_url)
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
            # And the stamped revision is THE CHAIN'S CURRENT HEAD, not an
            # arbitrary value: if `upgrade head` silently restored the schema
            # while landing on a DIFFERENT version_num than the graph's real
            # tip, the assertions above would all pass while testing the
            # wrong revision.
            #
            # FIX (conversation-hard-delete, U1): this used to hardcode
            # `_REVISION` (`f7a8b9c0d1e2`) here, which was correct only while
            # `f7a8b9c0d1e2` WAS head. `a8b9c0d1e2f3` lands directly on top of
            # it, so a literal `_REVISION` comparison would now fail this
            # pinned, spec-referenced test on every run — not because
            # anything is broken, but because the hardcoded expectation went
            # stale the moment a new migration existed. Resolving the head
            # dynamically (the same `ScriptDirectory` technique
            # `test_alembic_single_head.py` uses) fixes this permanently: it
            # is correct today AND the next time a migration lands on top.
            stamped = (
                await conn.execute(sa.text("SELECT version_num FROM alembic_version"))
            ).scalar()
            expected_head = ScriptDirectory(str(_SCRIPT_LOCATION)).get_current_head()
            assert stamped == expected_head, (
                f"after re-upgrade the stamped revision must be the chain's current head "
                f"({expected_head!r}), got {stamped!r} — this test targets a precise, known "
                f"revision, not whatever 'head' happens to mean without checking"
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
                    "INSERT INTO conversations (id, org_id, owner_user_id, title) "
                    "VALUES (:id, :org, :sub, :title)"
                ),
                {
                    "id": conversation_id,
                    "org": ORG_A,
                    "sub": OWNER_A,
                    "title": "Doomed by design",
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO conversation_messages "
                    "(id, org_id, owner_user_id, conversation_id, turn_index, question) "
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

    down = await _downgrade_through_the_collection_guard(_DOWN_REVISION, owner_engine_url)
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


# ---------------------------------------------------------------------------
# a8b9c0d1e2f3 — reversibility scoped to the grant alone
# ---------------------------------------------------------------------------


async def test_hard_delete_migration_is_reversible_and_downgrade_revokes_only_delete(
    owner_engine_url: str,
) -> None:
    """Spec §Scenario: la migración es reversible y el downgrade revoca sólo DELETE.

    Deliberately narrower than
    ``test_conversation_migration_downgrade_removes_everything_and_upgrade_restores``:
    THIS migration only grants/revokes one privilege, so its reversibility
    test downgrades ONE step, to ``_REVISION`` (``f7a8b9c0d1e2``), not all the
    way to ``_DOWN_REVISION`` — and must find the policy, FK and index
    completely undisturbed throughout, because none of them belongs to this
    migration. The byte-exact "qual/with_check unchanged" claim, and the
    project_id/soft-delete column claims, get their OWN dedicated tests below
    (RED batch B) so their non-vacuity can be proven independently via
    MUTATION M6.
    """
    down = await _downgrade_through_the_collection_guard(_REVISION, owner_engine_url)
    if down.returncode != 0:
        pytest.fail(
            f"alembic downgrade {_REVISION} failed:\nSTDOUT:\n{down.stdout}\nSTDERR:\n{down.stderr}"
        )

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            for table in _TABLES:
                for privilege, expected in (
                    ("SELECT", True),
                    ("INSERT", True),
                    ("UPDATE", True),
                    ("DELETE", False),
                ):
                    row = (
                        await conn.execute(
                            sa.text("SELECT has_table_privilege(:role, :t, :p)"),
                            {"role": _APP_USER, "t": table, "p": privilege},
                        )
                    ).first()
                    got = row[0] if row is not None else None
                    assert got is expected, (
                        f"after downgrade to {_REVISION}, {_APP_USER} {privilege} on {table} "
                        f"must be {expected}, got {got!r}"
                    )
            for table, policy in _POLICIES:
                pol_count = (
                    await conn.execute(
                        sa.text(
                            "SELECT count(*) FROM pg_policies "
                            "WHERE tablename = :t AND policyname = :p"
                        ),
                        {"t": table, "p": policy},
                    )
                ).scalar_one()
                assert pol_count == 1, (
                    f"downgrading {_HARD_DELETE_REVISION} must not touch the policy {policy} "
                    f"on {table}"
                )
            project_id_cols = (
                await conn.execute(
                    sa.text(
                        "SELECT count(*) FROM information_schema.columns "
                        "WHERE table_name = 'conversation_messages' AND column_name = 'project_id'"
                    )
                )
            ).scalar_one()
            assert project_id_cols == 0, (
                f"downgrading {_HARD_DELETE_REVISION} must not touch conversation_messages' columns"
            )
            idx_count = (
                await conn.execute(
                    sa.text("SELECT count(*) FROM pg_indexes WHERE indexname = :i"),
                    {"i": _ACTIVITY_INDEX},
                )
            ).scalar_one()
            assert idx_count == 1, (
                f"downgrading {_HARD_DELETE_REVISION} must not touch {_ACTIVITY_INDEX}"
            )
    finally:
        await engine.dispose()

    up = _run_alembic("head", owner_engine_url)
    if up.returncode != 0:
        pytest.fail(f"alembic upgrade head failed:\nSTDOUT:\n{up.stdout}\nSTDERR:\n{up.stderr}")

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            for table in _TABLES:
                for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    # The answer-feedback migration narrows the child's UPDATE to
                    # three columns, so at head the TABLE-level UPDATE is gone there.
                    expected = not (table == "conversation_messages" and privilege == "UPDATE")
                    row = (
                        await conn.execute(
                            sa.text("SELECT has_table_privilege(:role, :t, :p)"),
                            {"role": _APP_USER, "t": table, "p": privilege},
                        )
                    ).first()
                    assert row is not None and row[0] is expected, (
                        f"after re-upgrade to head, {_APP_USER} {privilege} on {table} "
                        f"must be {expected}"
                    )
            stamped = (
                await conn.execute(sa.text("SELECT version_num FROM alembic_version"))
            ).scalar()
            expected_head = ScriptDirectory(str(_SCRIPT_LOCATION)).get_current_head()
            assert stamped == expected_head, (
                f"after re-upgrade the stamped revision must be the chain's current head "
                f"({expected_head!r}), got {stamped!r}"
            )
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# a8b9c0d1e2f3 — RED batch B: pure guards, non-vacuous only via MUTATION M6
#
# Every assertion below is true BOTH before and after this migration exists,
# because a8b9c0d1e2f3 never touches a policy, a column, or the trigger. That
# is the point of the migration (privilege-only) and also why a first-run RED
# proves nothing here — see the mandatory mutation protocol in tasks.md (M6).
# ---------------------------------------------------------------------------


async def test_hard_delete_migration_adds_no_policy_and_leaves_qual_unchanged(
    owner_engine_url: str,
) -> None:
    """Spec §Scenario: la migración no agrega ni cambia ninguna política.

    Captures ``cmd``/``qual``/``with_check`` at ``_REVISION`` (one migration
    BEHIND ``a8b9c0d1e2f3``) and again at head, and compares them byte-for-
    byte. A plain "still exactly one policy" count would already catch
    MUTATION M6's "add a FOR DELETE policy" (a second row appears); the
    byte-for-byte qual/with_check comparison is what would ALSO catch a
    mutation that edited the EXISTING policy's predicate instead of adding a
    new one.
    """
    down = await _downgrade_through_the_collection_guard(_REVISION, owner_engine_url)
    if down.returncode != 0:
        pytest.fail(f"alembic downgrade {_REVISION} failed:\n{down.stdout}\n{down.stderr}")

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    before: dict[str, tuple[str, str, str]] = {}
    try:
        async with engine.connect() as conn:
            for table, _policy in _POLICIES:
                rows = (
                    await conn.execute(
                        sa.text(
                            "SELECT cmd, qual, with_check FROM pg_policies WHERE tablename = :t"
                        ),
                        {"t": table},
                    )
                ).fetchall()
                assert len(rows) == 1, (
                    f"{table} must carry exactly one policy at {_REVISION}, found {len(rows)}"
                )
                before[table] = tuple(rows[0])
    finally:
        await engine.dispose()

    # Compare against _HARD_DELETE_REVISION specifically, NOT "head". This
    # test's invariant is scoped to the hard-delete migration (M6: does it add
    # a FOR DELETE policy or edit the existing predicate while widening the
    # grant?) — a LATER migration (identity-authz-and-areas' S1a rename,
    # `b9c0d1e2f3a4`) legitimately changes this same qual/with_check on
    # purpose (D9: owner_sub -> owner_user_id). Comparing to "head" would make
    # this test fail for a reason that has nothing to do with M6.
    up = _run_alembic(_HARD_DELETE_REVISION, owner_engine_url, verb="upgrade")
    if up.returncode != 0:
        pytest.fail(f"alembic upgrade {_HARD_DELETE_REVISION} failed:\n{up.stdout}\n{up.stderr}")

    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            for table, policy in _POLICIES:
                rows = (
                    await conn.execute(
                        sa.text(
                            "SELECT cmd, qual, with_check FROM pg_policies WHERE tablename = :t"
                        ),
                        {"t": table},
                    )
                ).fetchall()
                assert len(rows) == 1, (
                    f"{table} must carry exactly one policy at {_HARD_DELETE_REVISION}, found "
                    f"{len(rows)} — a second policy is exactly what MUTATION M6 (a FOR DELETE "
                    f"policy) would add"
                )
                after = tuple(rows[0])
                assert after == before[table], (
                    f"{policy}'s (cmd, qual, with_check) changed between {_REVISION} and "
                    f"{_HARD_DELETE_REVISION}: before={before[table]!r} after={after!r}"
                )
                assert after[0] == "ALL", (
                    f"{policy} must stay FOR ALL (cmd='ALL'), got {after[0]!r}"
                )
    finally:
        await engine.dispose()

    # Restore head: the module-scoped container is shared with every other test
    # in this file, and they all assume the full migration chain is applied.
    restore = _run_alembic("head", owner_engine_url)
    if restore.returncode != 0:
        pytest.fail(f"alembic upgrade head (restore) failed:\n{restore.stdout}\n{restore.stderr}")


async def test_conversation_messages_still_has_no_project_id_column(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: la tabla hija sigue sin columna project_id.

    Non-vacuous only via MUTATION M6 (add a project_id column to the child).
    Also re-asserts the FK's three columns, independently of
    ``test_conversation_messages_composite_fk_has_three_columns`` above: that
    is a DIFFERENT pinned scenario (§el-eje-de-proyecto-no-lo-cubre-rls-...)
    and gets its own verification.
    """
    columns = (
        await owner_conn.execute(
            sa.text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'conversation_messages'"
            )
        )
    ).fetchall()
    names = {row[0] for row in columns}
    # BOTH names, since a4b5c6d7e8f9: `collection_id` is the content grouper the
    # child inherits through its parent, and `project_id` is the NEW personal
    # grouper. Asserting only one of them would leave the other free to appear.
    assert "project_id" not in names, (
        f"conversation_messages must NOT gain a project_id column; found columns: {sorted(names)!r}"
    )
    assert "collection_id" not in names, (
        f"conversation_messages must NOT gain a collection_id column either; it inherits the "
        f"collection through its parent. Found columns: {sorted(names)!r}"
    )

    fk_rows = (
        await owner_conn.execute(
            sa.text(
                """
                SELECT (SELECT array_agg(att.attname ORDER BY u.ord)
                          FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, ord)
                          JOIN pg_attribute att
                            ON att.attrelid = con.conrelid AND att.attnum = u.attnum)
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
    assert len(fk_rows) == 1, f"expected exactly one FK to conversations, got {fk_rows!r}"
    assert list(fk_rows[0][0]) == ["conversation_id", "org_id", "owner_user_id"], (
        f"the FK must stay exactly (conversation_id, org_id, owner_user_id), got {fk_rows[0][0]!r}"
    )


async def test_conversation_tables_have_no_soft_delete_column(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: el borrado es duro — no hay marca de visibilidad en ninguna de las dos tablas.

    Non-vacuous only via MUTATION M6. Compares against the EXACT column set
    these tables carry today (``_EXPECTED_COLUMNS``, whose provenance note
    lists every migration that shaped it), not merely the absence of a column
    literally named ``deleted_at`` — the delete is HARD by design (rejected
    soft-delete alternative), and this is a stricter reading of "MUST NOT add
    any column" than a name-based guess would be.

    Consequence, and it is intended: adding a column to either table fails this
    test until someone updates ``_EXPECTED_COLUMNS`` and states what the column
    is for. A soft-delete flag arriving quietly looks exactly like any other
    undeclared addition, which is why the assertion is an exact set rather than
    a name check.
    """
    for table, expected in _EXPECTED_COLUMNS.items():
        columns = (
            await owner_conn.execute(
                sa.text("SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
                {"t": table},
            )
        ).fetchall()
        names = {row[0] for row in columns}
        assert names == expected, (
            f"{table} must have EXACTLY {sorted(expected)!r}; got {sorted(names)!r}. The delete "
            f"is HARD, not soft — no deleted_at or any other visibility column may appear."
        )
