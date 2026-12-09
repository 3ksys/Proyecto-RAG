"""Integration tests: the ``a4b5c6d7e8f9`` downgrade REFUSES instead of destroying history.

Migration under test:
  ``20260903_0001_a4b5c6d7e8f9_rename_projects_to_collections.py`` — ``downgrade()``.

WHAT CHANGED AND WHY THIS FILE EXISTS
--------------------------------------
That ``downgrade()`` used to run ``DELETE FROM conversations WHERE collection_id
IS NULL`` under a docstring that authorised it with *"hoy no puede haber ninguna
(nada las escribe hasta PR3)"*. **That premise expired inside this very change.**
Since PR3c ``api/routers/query.py`` builds every new conversation with
``collection_id=None`` UNCONDITIONALLY (the entity field itself was renamed
from ``project_id`` in ADR-040 rename-restante PR3a), and that value binds to the
``collection_id`` column, so ``collection_id IS NULL`` is now the state of every
conversation the product creates — not of none of them.

WHAT THE OLD DELETE ACTUALLY DID, MEASURED RATHER THAN ASSUMED
----------------------------------------------------------------
The obvious conclusion from the expired premise is "it now deletes the whole
history". **It did not, and saying so would be repeating the original mistake
in the opposite direction.** ``conversation_messages`` carries a composite FK to
``conversations`` with NO ``ON DELETE CASCADE`` (``20260820_0001:165-166``), and
``/query`` writes the first turn in the same transaction as the conversation, so
every General conversation has at least one turn. The DELETE therefore raised
``ForeignKeyViolationError`` on
``conversation_messages_conversation_id_org_id_owner_sub_fkey`` and aborted the
run. Data loss was zero.

What was broken was the RECOVERY PATH itself: the chain could not be downgraded
past ``a4b5c6d7e8f9`` at all, and the step whose stated purpose was to stop the
downgrade from "quedar a mitad de camino" was the step stopping it. The guard
replaces an incidental FK error with a refusal that says what is in the way, how
much of it there is, and what to do.

WHY REFUSING IS THE CORRECT BEHAVIOUR AND NOT MERELY THE CAUTIOUS ONE
-----------------------------------------------------------------------
A downgrade that refuses is recoverable — the operator can act and retry. A
downgrade that deletes is not. The full argument, including why a sentinel
collection is the "lying row" ``ADR-040`` rejected, lives in the migration's own
docstring; it is not duplicated here.

THE POSITIVE CONTROL IS THE POINT, NOT A FORMALITY
----------------------------------------------------
A guard that refuses ALWAYS would pass the refusal test and be worthless: it
would mean the chain has no recovery path at all. So
``test_downgrade_still_completes_when_every_conversation_has_a_collection``
runs the same downgrade over data that IS representable in the old schema and
requires it to SUCCEED. The two tests together pin the guard to the predicate
rather than to the verb.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_collections_rename_downgrade_guard.py

reporting ``N passed / 0 skipped``, or do not read it as a result at all.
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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"

_BACKEND_DIR = Path(__file__).resolve().parents[2]

#: Downgrading TO this revision is what runs ``a4b5c6d7e8f9.downgrade()`` — it
#: is the revision immediately BELOW the one under test. There is deliberately
#: no ``_REVISION = "a4b5c6d7e8f9"`` constant next to it: nothing would read it,
#: and an unread constant naming the subject of the test is exactly the kind of
#: label that drifts away from what the file actually does.
_DOWN_REVISION = "f3a4b5c6d7e8"

#: Created by the LAST migration in the chain (``e8f9a0b1c2d3``). Used as the
#: discriminating probe for run-level atomicity — see the docstring of
#: ``test_a_refused_downgrade_rolls_back_the_whole_run``.
_LAST_MIGRATION_TABLE = "personal_projects"

#: Where every test here SEEDS, below ``head`` on purpose (consulta-multi-area-
#: coleccion). ``a6b7c8d9e0f1`` drops ``conversations.collection_id`` and its
#: downgrade brings the column back EMPTY (declared loss), so a row seeded at
#: ``head`` can never reach this guard WITH a collection and the positive control
#: below would be unreachable. Seeding at the revision just below it puts the
#: rows in exactly the schema ``a4b5c6d7e8f9.downgrade()`` sees, which is what
#: these tests are about; ``a6b7c8d9e0f1``'s own downgrade guard has its tests
#: in ``test_conversation_scope_selection_migration.py``.
_SEED_REVISION = "f5a6b7c8d9e0"

#: The phrase the migration's refusal must contain. Kept in ONE place and
#: matched literally: the point of the marker is that it cannot be produced by
#: an incidental database error, and two copies of it would drift.
_REFUSAL_MARKER = "REFUSING TO DOWNGRADE"

#: More than one, so the count in the refusal message is a real assertion.
_SEEDED_GENERAL_CONVERSATIONS = 3

ORG_A = str(uuid.uuid4())
OWNER_A = "auth0|collections-downgrade-guard-a"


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


@pytest.fixture(autouse=True)
async def clean_slate(owner_engine_url: str) -> AsyncIterator[None]:
    """Every test owns the whole table set, and restores ``head`` afterwards.

    Both tests here run a real ``alembic downgrade``, one of which SUCCEEDS and
    leaves the database on ``f3a4b5c6d7e8``. Without the re-upgrade the next
    test would seed against the OLD schema and fail for a reason that has
    nothing to do with the guard.
    """
    await _truncate_everything(owner_engine_url)
    yield
    _require_alembic_ok(_run_alembic("head", owner_engine_url), "upgrade head (teardown)")
    await _truncate_everything(owner_engine_url)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_alembic(
    target: str, database_url: str, *, verb: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <upgrade|downgrade> <target>`` the way production does."""
    resolved_verb = verb if verb is not None else ("upgrade" if target == "head" else "downgrade")
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", resolved_verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=180,
    )


def _require_alembic_ok(result: subprocess.CompletedProcess[str], label: str) -> None:
    if result.returncode != 0:
        pytest.fail(f"alembic {label} failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}")


async def _truncate_everything(url: str) -> None:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(
                "TRUNCATE conversation_messages, conversations, collections, orgs "
                "RESTART IDENTITY CASCADE"
            )
        )
    await engine.dispose()


async def _seed_org(conn: AsyncConnection) -> None:
    """Seed the org — at ``_SEED_REVISION``, never at ``head`` (see the constant)."""
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A})
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
        {"id": ORG_A, "n": "Downgrade guard org"},
    )


async def _seed_collection(conn: AsyncConnection) -> str:
    collection_id = str(uuid.uuid4())
    await conn.execute(
        sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": collection_id, "org": ORG_A, "n": "A real collection"},
    )
    return collection_id


async def _seed_conversation_with_a_turn(
    conn: AsyncConnection, *, collection_id: str | None, title: str
) -> tuple[str, str]:
    """Seed one conversation AND its first turn — the shape ``/query`` actually writes.

    The turn is not decoration. ``conversation_messages`` carries a composite FK
    to ``conversations`` with NO ``ON DELETE CASCADE`` (``20260820_0001:165-166``),
    so a conversation WITHOUT turns and one WITH turns take different paths
    through any DELETE-based downgrade. ``/query`` persists the first turn in the
    SAME transaction that creates the conversation, so "with a turn" is the real
    population and "without" is the artificial one.

    ``scope_kind`` is ``'general'`` for BOTH shapes because ``area_id`` is NULL
    in both and ``conversations_scope_shape`` (``b5c6d7e8f9a0``) ties those two
    together. It is independent of ``collection_id``, which is the axis under
    test — using ``'area'`` here only buys a CHECK violation in the fixture.
    """
    conversation_id = str(uuid.uuid4())
    message_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO conversations "
            "(id, org_id, collection_id, owner_user_id, title, scope_kind, area_id) "
            "VALUES (:id, :org, :cid, :owner, :title, 'general', NULL)"
        ),
        {
            "id": conversation_id,
            "org": ORG_A,
            "cid": collection_id,
            "owner": OWNER_A,
            "title": title,
        },
    )
    await conn.execute(
        sa.text(
            "INSERT INTO conversation_messages "
            "(id, org_id, owner_user_id, conversation_id, turn_index, question) "
            "VALUES (:id, :org, :owner, :conv, 0, :q)"
        ),
        {
            "id": message_id,
            "org": ORG_A,
            "owner": OWNER_A,
            "conv": conversation_id,
            "q": "does the rollback keep this?",
        },
    )
    return conversation_id, message_id


async def _current_revision(conn: AsyncConnection) -> str:
    return str(
        (await conn.execute(sa.text("SELECT version_num FROM alembic_version"))).scalar_one()
    )


# ---------------------------------------------------------------------------
# 1 — the guard: a General conversation makes the downgrade REFUSE
# ---------------------------------------------------------------------------


async def test_downgrade_refuses_when_a_conversation_has_no_collection(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """A conversation with ``collection_id IS NULL`` makes ``downgrade()`` FAIL, not delete.

    This is the whole finding: ``/query`` writes ``collection_id = NULL`` on
    every conversation it creates (``query.py`` builds ``Conversation(...,
    collection_id=None, ...)`` with no condition, and that field binds to the
    ``collection_id`` column), so the population this predicate matches is
    "all of them", not "none of them".

    The assertion is deliberately on BOTH halves — the process failed AND the
    row is still there. Asserting only the non-zero exit would pass against a
    downgrade that deleted the rows and then failed for an unrelated reason.

    IT IS ALSO WHY THE MESSAGE IS MATCHED ON A MARKER AND NOT ON THE PREDICATE.
    Matching ``"collection_id IS NULL"`` looked like the natural assertion and
    was MEASURED to be vacuous: the pre-guard code failed here too — on a
    foreign-key violation from ``conversation_messages`` — and Alembic echoes
    the offending ``DELETE FROM conversations WHERE collection_id IS NULL`` into
    the traceback, so the substring was present in a run that had no guard at
    all. The marker below appears only in a message this migration authored.
    """
    _require_alembic_ok(_run_alembic(_SEED_REVISION, owner_engine_url), "downgrade to seed")
    await _seed_org(owner_conn)
    # THREE, not one. The count is asserted verbatim in the message, and "1"
    # is a substring of half the uuids and timestamps in an Alembic traceback —
    # a count assertion that cannot fail is the failure mode this repo has paid
    # for three times.
    seeded = [
        await _seed_conversation_with_a_turn(
            owner_conn, collection_id=None, title=f"General {i} — must survive a refused rollback"
        )
        for i in range(_SEEDED_GENERAL_CONVERSATIONS)
    ]
    await owner_conn.commit()

    result = _run_alembic(_DOWN_REVISION, owner_engine_url)

    assert result.returncode != 0, (
        "the downgrade MUST refuse while a conversation has no collection; it exited 0, "
        f"which means it completed.\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    combined = f"{result.stdout}\n{result.stderr}"
    assert _REFUSAL_MARKER in combined, (
        f"the refusal MUST be a message this migration authored (marker {_REFUSAL_MARKER!r}), "
        "not an incidental database error the operator has to reverse-engineer."
        f"\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert f"{_SEEDED_GENERAL_CONVERSATIONS} conversation" in combined, (
        "the refusal MUST report HOW MANY rows are in the way — an operator deciding whether "
        "to act needs the size of what it is protecting."
        f"\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )

    conversation_ids = [c for c, _ in seeded]
    message_ids = [m for _, m in seeded]
    surviving = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM conversations WHERE id = ANY(CAST(:ids AS uuid[]))"),
            {"ids": conversation_ids},
        )
    ).scalar_one()
    assert surviving == _SEEDED_GENERAL_CONVERSATIONS, (
        "the refused downgrade destroyed the very rows it refused to represent"
    )

    surviving_turns = (
        await owner_conn.execute(
            sa.text(
                "SELECT count(*) FROM conversation_messages WHERE id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"ids": message_ids},
        )
    ).scalar_one()
    assert surviving_turns == _SEEDED_GENERAL_CONVERSATIONS, (
        "the refused downgrade destroyed the conversations' turns"
    )


async def test_a_refused_downgrade_rolls_back_the_whole_run(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """The refusal leaves the schema on ``head``, not part-way down the chain.

    This is the assertion that VERIFIES BY EXECUTION the property the guard's
    safety argument rests on: this repo's ``env.py`` wraps ``run_migrations()``
    in ONE ``context.begin_transaction()`` and never sets
    ``transaction_per_migration``, so a raise anywhere in the run rolls back
    the ENTIRE run — not just the failing revision.

    ``personal_projects`` is the discriminating probe. It is created by
    ``e8f9a0b1c2d3``, the LAST migration in the chain, whose ``downgrade()``
    runs BEFORE ``a4b5c6d7e8f9``'s and drops it. If the run were transactional
    per-migration, that drop would have committed and the table would be gone
    by the time our guard raised. It surviving is what proves the whole run is
    one transaction, and it is the only assertion here that can tell the two
    designs apart.
    """
    _require_alembic_ok(_run_alembic(_SEED_REVISION, owner_engine_url), "downgrade to seed")
    await _seed_org(owner_conn)
    await _seed_conversation_with_a_turn(
        owner_conn, collection_id=None, title="General — blocks the run"
    )
    await owner_conn.commit()

    result = _run_alembic(_DOWN_REVISION, owner_engine_url)
    assert result.returncode != 0, "precondition: the downgrade was expected to refuse"

    assert await _current_revision(owner_conn) != _DOWN_REVISION, (
        "the schema moved to the downgrade target even though the run failed"
    )

    last_migration_table_exists = (
        await owner_conn.execute(
            sa.text("SELECT to_regclass(:t) IS NOT NULL"), {"t": _LAST_MIGRATION_TABLE}
        )
    ).scalar_one()
    assert last_migration_table_exists, (
        f"`{_LAST_MIGRATION_TABLE}` was dropped by a LATER migration's downgrade and not "
        "restored, so the failed run committed part of its work: the run is NOT atomic and "
        "the guard's safety argument does not hold"
    )


# ---------------------------------------------------------------------------
# 2 — the positive control: representable data still rolls back
# ---------------------------------------------------------------------------


async def test_downgrade_still_completes_when_every_conversation_has_a_collection(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """Data that IS representable in the old schema downgrades exactly as before.

    Without this test the guard could refuse unconditionally and still look
    correct. What is asserted is not only the exit code but that the row came
    out the other side under the OLD column name (``project_id``), which is
    what "the downgrade actually ran" means for this migration.
    """
    _require_alembic_ok(_run_alembic(_SEED_REVISION, owner_engine_url), "downgrade to seed")
    await _seed_org(owner_conn)
    collection_id = await _seed_collection(owner_conn)
    conversation_id, message_id = await _seed_conversation_with_a_turn(
        owner_conn, collection_id=collection_id, title="Collection-bound — must round-trip"
    )
    await owner_conn.commit()

    result = _run_alembic(_DOWN_REVISION, owner_engine_url)
    _require_alembic_ok(result, f"downgrade {_DOWN_REVISION}")

    assert await _current_revision(owner_conn) == _DOWN_REVISION

    # The OLD spelling of the content axis is back, and it still carries the
    # collection: `SELECT project_id` would raise UndefinedColumn if the
    # rename half of the downgrade had not run.
    round_tripped = (
        await owner_conn.execute(
            sa.text("SELECT project_id::text FROM conversations WHERE id = :id"),
            {"id": conversation_id},
        )
    ).scalar_one()
    assert round_tripped == collection_id

    surviving_turn = (
        await owner_conn.execute(
            sa.text("SELECT count(*) FROM conversation_messages WHERE id = :id"), {"id": message_id}
        )
    ).scalar_one()
    assert surviving_turn == 1, "the successful downgrade dropped a turn it had no reason to touch"
