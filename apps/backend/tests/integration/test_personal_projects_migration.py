"""Integration tests: migration ``e8f9a0b1c2d3`` — the ``personal_projects`` table.

Spec: personal-projects
  §el-proyecto-es-estrictamente-personal-y-no-compartible (database half)
  §quitar-o-eliminar-no-destruye-conversaciones (the ``ON DELETE SET NULL`` half)
  §fijar-proyecto-es-personal-y-observable (the ``pinned`` column)
  §el-orden-de-la-lista-viaja-en-la-respuesta (the ``updated_at`` trigger)

Precedent: ``test_conversations_migration.py`` — module-scoped container,
``alembic upgrade head``, downgrade to an EXPLICIT revision, re-upgrade so the
remaining tests see the full schema.

WHY A SEPARATE TABLE NAME (``personal_projects``, NOT ``projects``)
-------------------------------------------------------------------
``a4b5c6d7e8f9`` renamed ``projects`` to ``collections`` and its ``downgrade()``
renames it back. Re-using the freed name here would make the rollback chain
ambiguous: a downgrade past this revision and then past ``a4b5c6d7e8f9`` would
try to rename ``collections`` onto a name a live table already holds.

WHAT IS ASSERTED BY CATALOGUE AND WHAT IS ASSERTED BY BEHAVIOUR, AND WHY
-------------------------------------------------------------------------
Behaviour is preferred everywhere it can decide the question. ``FORCE ROW LEVEL
SECURITY`` is the one property that CANNOT be decided behaviourally here, and
the reason is worth writing down rather than silently settling for a weaker
test: FORCE only changes what the table's OWNER sees, the owner in this
container is ``postgres``, and a SUPERUSER bypasses RLS entirely regardless of
FORCE. So a "connect as the owner and see nothing" test would pass with FORCE
removed — a green test asserting a property it cannot observe, which is the
exact class this repo has already paid for three times. ``relforcerowsecurity``
is read straight off ``pg_class`` instead, and removing FORCE from the migration
turns THAT assertion red.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_personal_projects_migration.py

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

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]

#: The revision under test and the revision it is built on.
_REVISION = "e8f9a0b1c2d3"
_DOWN_REVISION = "d7e8f9a0b1c2"

_TABLE = "personal_projects"
_POLICY = "tenant_owner_isolation_personal_projects"
_TRIGGER = "personal_projects_set_updated_at"
_TRIGGER_FUNCTION = "personal_projects_touch_updated_at"
_ACTIVITY_INDEX = "ix_personal_projects_owner_activity"
_FK = "conversations_project_id_org_id_fkey"

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())
OWNER_A = "auth0|pp-owner-a"
OWNER_B = "auth0|pp-owner-b"
#: ONE person, TWO organizations, SAME identifier. ``owner_user_id`` is the IdP
#: subject, and that string does not change when the same person acts inside
#: another tenant - so it cannot tell the two apart and ``org_id`` is the only
#: axis left. Used by
#: ``test_the_same_person_in_two_organizations_cannot_see_their_other_orgs_project``.
OWNER_IN_BOTH_ORGS = "auth0|pp-owner-in-both-orgs"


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
async def seeded_orgs(owner_engine_url: str) -> None:
    """Two real organizations. Both exist so a cross-org attempt is a real
    attempt rather than a reference to a non-existent id."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        for org_id, name in ((ORG_A, "PP Org A"), (ORG_B, "PP Org B")):
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": name},
            )
    await engine.dispose()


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
        timeout=120,
    )


async def _set_gucs(conn: AsyncConnection, org_id: str, owner_user_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )


async def _insert_project(
    conn: AsyncConnection, *, org_id: str, owner_user_id: str, name: str = "P"
) -> str:
    project_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO personal_projects (id, org_id, owner_user_id, name) "
            "VALUES (:id, :org, :owner, :name)"
        ),
        {"id": project_id, "org": org_id, "owner": owner_user_id, "name": name},
    )
    return project_id


async def _insert_conversation(
    conn: AsyncConnection,
    *,
    org_id: str,
    owner_user_id: str,
    project_id: str | None,
    title: str = "C",
) -> str:
    conversation_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO conversations "
            "(id, org_id, collection_id, owner_user_id, title, project_id, scope_kind, area_id) "
            "VALUES (:id, :org, NULL, :owner, :title, :pid, 'general', NULL)"
        ),
        {
            "id": conversation_id,
            "org": org_id,
            "owner": owner_user_id,
            "title": title,
            "pid": project_id,
        },
    )
    return conversation_id


# ---------------------------------------------------------------------------
# 1 — catalogue: the table isolates on BOTH axes, and cannot be shared
# ---------------------------------------------------------------------------


async def test_personal_projects_policy_closes_both_axes_with_an_identical_with_check(
    owner_conn: AsyncConnection,
) -> None:
    """The policy names BOTH GUCs and its ``WITH CHECK`` is byte-identical to ``USING``.

    Spec §el-proyecto-es-estrictamente-personal-y-no-compartible: *"MUST NOT
    existir ningún camino —API, UI ni criterio de área o nivel— para
    compartirlo"*.

    ``USING`` alone would only hide a foreign row from a SELECT. What makes
    sharing IMPOSSIBLE rather than merely unlikely is ``WITH CHECK``: the
    DATABASE refuses to write a row whose owner is somebody else, so a handler
    bug cannot produce one. The two expressions are compared for equality rather
    than each matched against a pattern, because the failure that matters is
    that they DRIFT — a ``WITH CHECK`` that is laxer than ``USING`` is invisible
    to any test that only reads one of them.
    """
    row = (
        await owner_conn.execute(
            sa.text("SELECT qual, with_check FROM pg_policies WHERE policyname = :p"),
            {"p": _POLICY},
        )
    ).first()
    assert row is not None, f"policy {_POLICY} does not exist"
    qual, with_check = str(row[0]), str(row[1])

    assert "app.current_org_id" in qual, "the policy must close the ORGANIZATION axis"
    assert "app.current_user_id" in qual, "the policy must close the OWNER axis"
    assert with_check == qual, (
        "WITH CHECK must be IDENTICAL to USING: a laxer WITH CHECK lets the database "
        f"accept a row it would then hide.\nUSING:      {qual}\nWITH CHECK: {with_check}"
    )


async def test_personal_projects_has_row_level_security_enabled_and_forced(
    owner_conn: AsyncConnection,
) -> None:
    """``ENABLE`` **and** ``FORCE``. Read off ``pg_class``, and here is why.

    Without FORCE the table's OWNER is exempt from its own policies, so the
    policy keeps LOOKING present in a review while granting the owner a full
    view. This assertion is a catalogue assertion on purpose: see the module
    docstring — the owner in this container is a superuser, so no behavioural
    probe in this suite can distinguish FORCE from its absence.
    """
    row = (
        await owner_conn.execute(
            sa.text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"),
            {"t": _TABLE},
        )
    ).first()
    assert row is not None, f"{_TABLE} does not exist"
    assert row[0] is True, "ENABLE ROW LEVEL SECURITY is missing"
    assert row[1] is True, (
        "FORCE ROW LEVEL SECURITY is missing — without it the table owner is exempt "
        "and the policy is present without being in force"
    )


async def test_personal_projects_carries_no_column_that_could_express_sharing(
    owner_conn: AsyncConnection,
) -> None:
    """The strongest half of "not shareable": there is no VALUE to write.

    Spec §el-proyecto-es-estrictamente-personal-y-no-compartible. The policy
    stops a foreign owner; this stops the idea one level earlier — no area, no
    level, no recipient, no second owner. The assertion is on the EXACT column
    set rather than on the absence of a few guessed names, so a column added
    later has to be declared here on purpose.
    """
    rows = (
        await owner_conn.execute(
            sa.text("SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
            {"t": _TABLE},
        )
    ).fetchall()
    assert {str(r[0]) for r in rows} == {
        "id",
        "org_id",
        "owner_user_id",
        "name",
        "pinned",
        "created_at",
        "updated_at",
    }


async def test_pinned_is_a_boolean_because_a_timestamp_would_smuggle_in_an_order(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §fijar-proyecto-es-personal-y-observable, §7.4.

    The spec declares the *"criterio de orden entre fijados"* OUT OF SCOPE and
    says it ``MUST NOT`` be invented in apply. A ``pinned_at timestamptz`` would
    do exactly that — it expresses a total order over the pinned set whether or
    not anybody meant it to. A boolean cannot express that order even by
    accident, and this test is what keeps a well-meaning "improvement" from
    shipping the ordering rule the spec refuses to decide.
    """
    row = (
        await owner_conn.execute(
            sa.text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = 'pinned'"
            ),
            {"t": _TABLE},
        )
    ).first()
    assert row is not None, "personal_projects.pinned does not exist"
    assert str(row[0]) == "boolean", (
        "pinned MUST stay boolean: any timestamp/integer variant expresses an order "
        "between pinned projects, which spec §7.4 declares out of scope for this change"
    )


async def test_the_conversations_fk_is_composite_and_nulls_only_the_project_column(
    owner_conn: AsyncConnection,
) -> None:
    """The FK closes BOTH axes and its ``SET NULL`` names exactly one column.

    Two properties, and each one is load-bearing on its own:

    1. **Two columns** (``project_id, org_id``) referencing
       ``personal_projects(id, org_id)``. Foreign-key validation is NOT subject
       to RLS — the mechanism ``20260820_0001`` documents — so a single-column
       FK would let a ``DELETE`` in one organization null a conversation in
       ANOTHER through the one path that legitimately bypasses the policy.
    2. **``SET NULL (project_id)`` and not a bare ``SET NULL``.** A bare one
       nulls EVERY referencing column, ``org_id`` included, and ``org_id`` is
       ``NOT NULL`` — so deleting a project would abort. ``confdelsetcols`` is
       where Postgres records the column list, and it must name ``project_id``
       alone.
    """
    row = (
        await owner_conn.execute(
            sa.text(
                """
                -- `::text` is not cosmetic: asyncpg hands Postgres' "char"
                -- type back as BYTES, so a bare `confdeltype` compared against
                -- the string "n" fails while the constraint is perfectly
                -- correct. Measured — this assertion failed that way first.
                SELECT c.confdeltype::text,
                       (SELECT array_agg(a.attname ORDER BY a.attname)
                          FROM unnest(c.conkey) AS k(attnum)
                          JOIN pg_attribute a
                            ON a.attrelid = c.conrelid AND a.attnum = k.attnum) AS cols,
                       (SELECT array_agg(a.attname ORDER BY a.attname)
                          FROM unnest(c.confdelsetcols) AS k(attnum)
                          JOIN pg_attribute a
                            ON a.attrelid = c.conrelid AND a.attnum = k.attnum) AS setnull_cols
                  FROM pg_constraint c
                 WHERE c.conname = :n
                """
            ),
            {"n": _FK},
        )
    ).first()
    assert row is not None, f"constraint {_FK} does not exist on conversations"
    assert str(row[0]) == "n", "ON DELETE must be SET NULL"
    assert sorted(str(x) for x in row[1]) == ["org_id", "project_id"], (
        "the FK must be COMPOSITE — a single-column FK on project_id lets a delete in "
        "one org null another org's conversation through the RI path, which bypasses RLS"
    )
    assert [str(x) for x in (row[2] or [])] == ["project_id"], (
        "SET NULL must name project_id ALONE; a bare SET NULL also nulls org_id, which "
        "is NOT NULL, so the DELETE would abort"
    )


# ---------------------------------------------------------------------------
# 2 — behaviour: what actually happens when a project is deleted
# ---------------------------------------------------------------------------


async def test_deleting_project_preserves_its_conversations(
    app_conn: AsyncConnection, seeded_orgs: None
) -> None:
    """Spec §Scenario: eliminar el proyecto no borra ninguna conversación.

    UC-P4: deleting a project deletes only the GROUPING. Verified through the
    ``mobeats_app`` role, under both GUCs — i.e. through exactly the connection
    the API uses, policies and all.
    """
    del seeded_orgs
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        project_id = await _insert_project(
            app_conn, org_id=ORG_A, owner_user_id=OWNER_A, name="To delete"
        )
        conversation_ids = [
            await _insert_conversation(
                app_conn, org_id=ORG_A, owner_user_id=OWNER_A, project_id=project_id, title=f"C{i}"
            )
            for i in range(3)
        ]

        await app_conn.execute(
            sa.text("DELETE FROM personal_projects WHERE id = :id"), {"id": project_id}
        )

        gone = (
            await app_conn.execute(
                sa.text("SELECT 1 FROM personal_projects WHERE id = :id"), {"id": project_id}
            )
        ).fetchall()
        assert not gone, "the project must be gone"

        rows = (
            await app_conn.execute(
                sa.text(
                    "SELECT id, project_id FROM conversations WHERE id = ANY(:ids) ORDER BY title"
                ),
                {"ids": conversation_ids},
            )
        ).fetchall()
        assert len(rows) == 3, "all three conversations must survive the project's deletion"
        assert all(r[1] is None for r in rows), (
            "each conversation must return to the general history with no project attached"
        )


async def test_deleting_a_project_does_not_reorder_the_owners_history(
    app_conn: AsyncConnection, seeded_orgs: None
) -> None:
    """The ``SET NULL`` cascade MUST NOT touch ``updated_at``.

    ``conversations_set_updated_at`` carries ``WHEN (pg_trigger_depth() = 0)``
    (``20260820_0001``), and a referential action runs at depth > 0. The
    conclusion — that deleting a project leaves the history's order untouched —
    is an inference about the semantics of Postgres' internal RI triggers, NOT a
    fact, so it is MEASURED here instead of reasoned about.

    Why it matters as product behaviour: the history is ordered by "last
    activity" and the list order is a thing the user reads. Deleting a project
    is not activity on its conversations, and if it silently reordered the
    history, every conversation that had been in the project would jump to the
    top.

    THE SEED AND THE DELETE MUST BE IN SEPARATE TRANSACTIONS, AND THE FIRST
    VERSION OF THIS TEST GOT THAT WRONG
    -----------------------------------------------------------------------
    ``now()`` is the TRANSACTION timestamp: it returns the same value for every
    statement in one transaction. With the seed and the ``DELETE`` sharing a
    transaction, a cascade that DID fire the trigger would write back the very
    value the row already had, and ``after == before`` would hold whether or not
    the depth guard existed. The test would be VACUOUS on the only axis it
    exists to check — passing, and asserting that it proved something.

    Not hypothetical: the mutation that removes ``WHEN (pg_trigger_depth() = 0)``
    from ``20260820_0001`` SURVIVED the first version of this test, which is the
    only reason the flaw was found. A ``pg_sleep`` inside the transaction did not
    help and could not have: it moves the wall clock, not ``now()``.
    """
    del seeded_orgs
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        project_id = await _insert_project(
            app_conn, org_id=ORG_A, owner_user_id=OWNER_A, name="Order probe"
        )
        conversation_id = await _insert_conversation(
            app_conn,
            org_id=ORG_A,
            owner_user_id=OWNER_A,
            project_id=project_id,
            title="Order probe conversation",
        )
        before = (
            await app_conn.execute(
                sa.text("SELECT updated_at FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).scalar_one()

    # A NEW transaction — see the docstring. Its `now()` is strictly later.
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        await app_conn.execute(
            sa.text("DELETE FROM personal_projects WHERE id = :id"), {"id": project_id}
        )

    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        after_row = (
            await app_conn.execute(
                sa.text("SELECT updated_at, project_id FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).first()
        assert after_row is not None
        assert after_row[1] is None, "the cascade must have detached the conversation"
        assert after_row[0] == before, (
            "deleting a project MUST NOT bump the conversation's updated_at: the history "
            "would silently reorder. The guard is WHEN (pg_trigger_depth() = 0) on "
            "conversations_set_updated_at — measured: without it, this cascade DOES bump it"
        )


async def test_a_conversation_cannot_be_attached_to_another_orgs_project(
    app_conn: AsyncConnection, seeded_orgs: None
) -> None:
    """The composite FK is what makes the RI bypass of RLS safe.

    Positive AND negative control, differing in ONE field. Referential-integrity
    checks are not subject to RLS, so a single-column FK on ``project_id`` would
    make "delete my project" able to null a row belonging to another
    organization. Carrying ``org_id`` in the FK is what removes that path — the
    cross-org association can never be written in the first place.

    The positive control is not ceremony: without it, a rejection could be
    caused by the row's SHAPE rather than by the org axis, and this repo has
    already measured five tests that passed for a reason other than their name.
    """
    del seeded_orgs
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_B, OWNER_B)
        foreign_project = await _insert_project(
            app_conn, org_id=ORG_B, owner_user_id=OWNER_B, name="Org B project"
        )

    # POSITIVE control: the identical row, with a project of the SAME org.
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        own_project = await _insert_project(
            app_conn, org_id=ORG_A, owner_user_id=OWNER_A, name="Org A project"
        )
        await _insert_conversation(
            app_conn, org_id=ORG_A, owner_user_id=OWNER_A, project_id=own_project, title="ok"
        )

    # NEGATIVE: one field different — the project belongs to org B.
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 - asserted on the constraint below
        async with app_conn.begin():
            await _set_gucs(app_conn, ORG_A, OWNER_A)
            await _insert_conversation(
                app_conn,
                org_id=ORG_A,
                owner_user_id=OWNER_A,
                project_id=foreign_project,
                title="cross-org",
            )

    assert _FK in str(excinfo.value), (
        "the rejection must come from the COMPOSITE foreign key and not from some other "
        f"constraint that happens to fire. Got: {excinfo.value}"
    )


async def test_another_user_in_the_same_org_cannot_read_or_write_a_foreign_project(
    app_conn: AsyncConnection, seeded_orgs: None
) -> None:
    """Spec §Scenario: otro usuario no ve el proyecto ni por API directa (DB half).

    Same organization, different person — which is the case a tenant-only
    policy would let through. Three probes:

    * the OWNER sees the row (positive control: the row exists and is readable,
      so the two negatives below are about the person and not about the row);
    * user B's ``SELECT`` returns nothing;
    * user B cannot INSERT a project owned by A — that is ``WITH CHECK``, and it
      is what makes sharing impossible at the DATABASE rather than by handler
      convention.
    """
    del seeded_orgs
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        project_id = await _insert_project(
            app_conn, org_id=ORG_A, owner_user_id=OWNER_A, name="A's private project"
        )

    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        mine = (
            await app_conn.execute(
                sa.text("SELECT 1 FROM personal_projects WHERE id = :id"), {"id": project_id}
            )
        ).fetchall()
        assert mine, "positive control: the owner MUST see their own project"

    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_B)
        theirs = (
            await app_conn.execute(
                sa.text("SELECT 1 FROM personal_projects WHERE id = :id"), {"id": project_id}
            )
        ).fetchall()
        assert not theirs, "a colleague in the SAME org must not see another person's project"

    with pytest.raises(Exception) as excinfo:  # noqa: PT011 - asserted on the message below
        async with app_conn.begin():
            await _set_gucs(app_conn, ORG_A, OWNER_B)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO personal_projects (id, org_id, owner_user_id, name) "
                    "VALUES (:id, :org, :owner, 'smuggled')"
                ),
                {"id": str(uuid.uuid4()), "org": ORG_A, "owner": OWNER_A},
            )
    assert "row-level security" in str(excinfo.value).lower(), (
        "WITH CHECK must reject a row owned by somebody else — that is what makes "
        f"sharing impossible rather than merely unlikely. Got: {excinfo.value}"
    )


async def test_the_same_person_in_two_organizations_cannot_see_their_other_orgs_project(
    app_conn: AsyncConnection, seeded_orgs: None
) -> None:
    """The ORG axis of the policy, varied ALONE - the half this file was missing.

    ``test_another_user_in_the_same_org_cannot_read_or_write_a_foreign_project``
    already varies the PERSON axis alone (same ``ORG_A``, two owners), so that
    term is covered behaviourally. The organization term was not: the only other
    place ``ORG_B`` appears is
    ``test_a_conversation_cannot_be_attached_to_another_orgs_project``, and what
    refuses the row there is the COMPOSITE FOREIGN KEY, which is not subject to
    RLS at all. Drop the ``org_id`` term from
    ``tenant_owner_isolation_personal_projects`` and nothing in this file
    observed it - only the CATALOGUE assertion in
    ``test_personal_projects_policy_closes_both_axes_with_an_identical_with_check``
    reads the policy TEXT, and reading a policy is a different claim from
    watching it refuse a row.

    The reader here is the SAME ``owner_user_id`` on both passes, so the person
    term cannot explain the zero, and the positive control first proves the row
    is reachable at all - otherwise any accidental zero would read as isolation.
    """
    del seeded_orgs
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_IN_BOTH_ORGS)
        project_id = await _insert_project(
            app_conn, org_id=ORG_A, owner_user_id=OWNER_IN_BOTH_ORGS, name="same person, org A"
        )

    # POSITIVE control: the same person, the SAME organization, sees the row.
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_IN_BOTH_ORGS)
        own = (
            await app_conn.execute(
                sa.text("SELECT 1 FROM personal_projects WHERE id = :id"), {"id": project_id}
            )
        ).fetchall()
    assert own, (
        "positive control: the owner MUST see their own project inside their own organization. "
        "Without it the zero below would prove nothing."
    )

    # NEGATIVE: one axis different - the SAME person, scoped to organization B.
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_B, OWNER_IN_BOTH_ORGS)
        foreign = (
            await app_conn.execute(
                sa.text("SELECT 1 FROM personal_projects WHERE id = :id"), {"id": project_id}
            )
        ).fetchall()
    assert not foreign, (
        "the same person, scoped to organization B, read their organization A project. "
        "The personal_projects policy lost its org_id term."
    )


async def test_updated_at_moves_on_a_direct_update_so_the_list_order_is_real(
    app_conn: AsyncConnection, seeded_orgs: None
) -> None:
    """Spec §el-orden-de-la-lista-viaja-en-la-respuesta — the writer half.

    The API promises a list ordered by last update. That promise is only worth
    anything if ``updated_at`` actually moves when the row changes, and it is
    the trigger that makes it move rather than every writer remembering to.
    ``clock_timestamp()`` is used implicitly by the trigger's ``now()`` being
    the TRANSACTION timestamp, so the two statements are run in SEPARATE
    transactions — inside one, ``now()`` would return the same value twice and
    this test would pass without observing anything.
    """
    del seeded_orgs
    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        project_id = await _insert_project(
            app_conn, org_id=ORG_A, owner_user_id=OWNER_A, name="Touch me"
        )
        before = (
            await app_conn.execute(
                sa.text("SELECT updated_at FROM personal_projects WHERE id = :id"),
                {"id": project_id},
            )
        ).scalar_one()

    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, OWNER_A)
        # The writer does NOT set updated_at — the trigger does.
        await app_conn.execute(
            sa.text("UPDATE personal_projects SET pinned = true WHERE id = :id"),
            {"id": project_id},
        )
        after = (
            await app_conn.execute(
                sa.text("SELECT updated_at FROM personal_projects WHERE id = :id"),
                {"id": project_id},
            )
        ).scalar_one()

    assert after > before, (
        "personal_projects_set_updated_at must bump updated_at on every UPDATE; "
        "without it the list order the API promises is frozen at creation time"
    )


async def test_the_app_role_holds_exactly_the_four_privileges_it_needs(
    owner_conn: AsyncConnection,
) -> None:
    """``SELECT/INSERT/UPDATE/DELETE`` for ``mobeats_app``.

    ``DELETE`` is granted here — unlike ``20260820_0001``, which deliberately
    withheld it from ``conversations`` while deletion was an open product
    decision. UC-P4 makes deleting a project a specified capability, so the
    grant widens in THE migration that creates the table.
    """
    for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        row = (
            await owner_conn.execute(
                sa.text("SELECT has_table_privilege(:role, :t, :p)"),
                {"role": _APP_USER, "t": _TABLE, "p": privilege},
            )
        ).first()
        assert row is not None and row[0] is True, f"{_APP_USER} must hold {privilege} on {_TABLE}"


# ---------------------------------------------------------------------------
# 3 — reversibility, to an EXPLICIT revision
# ---------------------------------------------------------------------------


async def test_downgrade_removes_everything_and_upgrade_restores(
    owner_engine_url: str,
) -> None:
    """Downgrade to the EXPLICIT predecessor, never ``-1``.

    ``-1`` means "revert whatever head happens to be", so the first unrelated
    migration landing on top makes this test revert THAT one and fail while
    pointing at nothing broken. It has already happened twice in this repo.

    The residue this checks for is specific: the trigger FUNCTION and the index
    do not vanish with the table, and the FK on ``conversations`` belongs to a
    table this migration does not own — a downgrade that only drops
    ``personal_projects`` would leave a dangling constraint and make the next
    upgrade fail on a duplicate name.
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
            for query, param, label in (
                ("SELECT 1 FROM information_schema.tables WHERE table_name = :v", _TABLE, "table"),
                ("SELECT 1 FROM pg_proc WHERE proname = :v", _TRIGGER_FUNCTION, "function"),
                ("SELECT 1 FROM pg_indexes WHERE indexname = :v", _ACTIVITY_INDEX, "index"),
                ("SELECT 1 FROM pg_trigger WHERE tgname = :v", _TRIGGER, "trigger"),
                ("SELECT 1 FROM pg_constraint WHERE conname = :v", _FK, "constraint"),
            ):
                rows = (await conn.execute(sa.text(query), {"v": param})).fetchall()
                assert not rows, f"{label} {param} survived the downgrade to {_DOWN_REVISION}"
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
            rows = (
                await conn.execute(
                    sa.text("SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
                    {"t": _TABLE},
                )
            ).fetchall()
            assert rows, f"{_TABLE} did not come back after re-upgrading to head"
            fk = (
                await conn.execute(
                    sa.text("SELECT 1 FROM pg_constraint WHERE conname = :n"), {"n": _FK}
                )
            ).fetchall()
            assert fk, f"{_FK} did not come back after re-upgrading to head"
            version = (await conn.execute(sa.text("SELECT version_num FROM alembic_version"))).all()
            assert [str(r[0]) for r in version] != [_DOWN_REVISION], (
                "the re-upgrade must have moved past the downgrade target"
            )
    finally:
        await engine.dispose()
