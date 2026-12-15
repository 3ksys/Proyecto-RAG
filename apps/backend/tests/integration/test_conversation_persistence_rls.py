"""Integration tests: two-axis RLS and the Postgres conversation adapter.

Spec: conversation-persistence
  §aislamiento-por-organizacion-y-por-persona-verificado-por-comportamiento
  §fk-compuesta-de-tres-columnas-cierra-los-dos-ejes
  §guc-app-current-user-id-aterriza-con-politica-que-lo-consume
  §updated-at-por-trigger-mas-touch-explicito-del-padre
  §turno-persistido-conserva-los-dos-campos-de-confianza-y-admite-respuesta-nula
  §puerto-de-conversacion-corre-dentro-de-transaccion-ajena (the RETURNING half)
Design: Decision 9 (eight statements, DESC page, correlated count), Decision 10
  (FOR ALL, NULLIF on both axes)

Precedents: ``test_chunks_persistence_rls.py`` (module container + app role),
``test_list_sources_rls.py`` (import the shipped SQL, never re-declare it),
``test_reconciler_role_policy.py`` (negative privilege assertions).

WHAT THIS FILE PROVES THAT THE CATALOGUE TESTS CANNOT
----------------------------------------------------
``test_conversations_migration.py`` reads the policy TEXT. Reading a policy and
observing what it does are different claims, and only the second one is worth
trusting. Everything here is behavioural: rows are seeded, the app role reads
them, and the assertion is about what came back.

THE ONE THAT MATTERS MOST IS THE SAME-ORGANIZATION NEGATIVE.
``test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`` uses owner
B's EXACT conversation and message ids — the "guess the id" case. Cross-ORG
isolation is already covered for every other table in this repo, so a policy that
only compared ``org_id`` would look correct in review and pass every existing
tenancy test while letting colleagues read each other's threads.

TWO ROLES, AND THE DIFFERENCE MATTERS
-------------------------------------
``app_conn`` is ``mobeats_app``: no BYPASSRLS, subject to every policy. It is
what production uses and what every isolation assertion runs on. ``owner_conn``
is the container's superuser, so RLS does NOT apply to it — which is precisely
why the two foreign-key tests use it: with the policies out of the way, the ONLY
thing left that can refuse the row is the three-column foreign key, so a pass
cannot be misread as "RLS caught it".

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
Every fixture skips when the Docker daemon is unreachable, and ``pytest`` then
exits 0 having exercised none of it. ``tests/support/integration_gate.py`` makes
that visible (an always-on summary line) and, with
``KB_REQUIRE_INTEGRATION=1``, fatal. Read the result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_conversation_persistence_rls.py

reporting ``N passed / 0 skipped``, or do not read it as a result at all.

ONE PATH IS DELIBERATELY NOT COVERED HERE, AND IT IS NAMED RATHER THAN HIDDEN
----------------------------------------------------------------------------
The CONCURRENT double submit — two transactions that both read the same
``MAX(turn_index)`` and both compute the same next index — cannot be produced
serially: pre-claiming index N simply makes MAX equal N, so MAX+1 is free again.
Reproducing it needs two connections, one blocking on the unique index while the
other commits, and a sleep to observe the block. What IS covered: the constraint
itself refuses a duplicate (below), and the adapter translates SQLSTATE 23505
into ``ConversationTurnConflictError`` (unit-tested, no container, in
``tests/unit/test_conversation_repository_port.py``). The gap is the RACE, not
the constraint or the translation.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy import exc as sa_exc
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.domain.entities.conversation import Conversation, ConversationMessage
from mobeats_kb.domain.value_objects.ids import (
    ConversationId,
    ConversationMessageId,
    OrgId,
)
from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    _LIST_CONVERSATIONS_SQL,
    PostgresConversationRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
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

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())
PROJECT_A1 = str(uuid.uuid4())
PROJECT_A2 = str(uuid.uuid4())
PROJECT_B1 = str(uuid.uuid4())

OWNER_A = "auth0|owner-a"
OWNER_B = "auth0|owner-b"
OWNER_ORG_B = "auth0|owner-in-org-b"
#: ONE person, TWO organizations, and the SAME identifier in both. When
#: ``owner_user_id`` is the IdP subject that is what actually happens: the
#: person's subject string does not change when they act inside another tenant,
#: so ``owner_user_id`` cannot tell the two apart and ``org_id`` is the only
#: axis left. Used by
#: ``test_the_same_person_in_two_organizations_is_isolated_by_org_id_alone``.
OWNER_IN_BOTH_ORGS = "auth0|owner-in-both-orgs"

#: A fixed stamp for the entities. Neither column is ever persisted from Python
#: (both are DB-generated), so the value is irrelevant and saying so here stops
#: a reader from looking for its effect.
_A_STAMP = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)

#: The index the listing query exists for; asserted by name in the plan test.
_ACTIVITY_INDEX = "ix_conversations_owner_activity"
#: The PARTIAL index (`WHERE project_id IS NOT NULL`) this change's project
#: filter exists to walk. Named here because `test_..._plan_scans_the_partial_
#: project_activity_index` is the only thing in the repo that can prove the
#: index is not inert structure.
_PROJECT_ACTIVITY_INDEX = "ix_conversations_project_activity"

#: Enough rows that the planner has a real choice. With three fixture rows every
#: plan is fast and the plan assertion would be vacuous.
_PLAN_SEED_ROWS = 240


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


@pytest.fixture(scope="module")
async def tenancy(owner_engine_url: str) -> dict[str, str]:
    """Seed two organizations and three projects once for the whole module.

    ``conversations`` has a composite foreign key to ``projects(id, org_id)``,
    so tenancy has to exist before any conversation can.
    """
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        for org_id, name in ((ORG_A, "Org A"), (ORG_B, "Org B")):
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": org_id, "n": name},
            )
        for project_id, org_id, name in (
            (PROJECT_A1, ORG_A, "Project A1"),
            (PROJECT_A2, ORG_A, "Project A2"),
            (PROJECT_B1, ORG_B, "Project B1"),
        ):
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": project_id, "org": org_id, "n": name},
            )
    await engine.dispose()
    return {"org_a": ORG_A, "org_b": ORG_B}


@pytest.fixture
async def app_conn(app_engine_url: str, tenancy: dict[str, str]) -> AsyncIterator[AsyncConnection]:
    """Connection as ``mobeats_app`` — no BYPASSRLS, subject to every policy."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def owner_conn(
    owner_engine_url: str, tenancy: dict[str, str]
) -> AsyncIterator[AsyncConnection]:
    """Superuser connection: seeds adversarial rows and reads ``pg_policies``.

    RLS does not apply to a superuser, which is exactly what the foreign-key
    tests need — see the module docstring.
    """
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _claims(org_id: str, owner_user_id: str, project_id: str) -> Claims:
    return Claims(
        sub=owner_user_id,
        org_id=org_id,
        project_ids=(project_id,),
        roles={project_id: "analyst"},
        jti=f"jti-{uuid.uuid4()}",
        exp=9999999999,
    )


async def _set_gucs(conn: AsyncConnection, org_id: str, owner_user_id: str | None) -> None:
    """Set the isolation GUCs directly, so a test can omit or blank the user axis."""
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})
    if owner_user_id is not None:
        await conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )


def _a_conversation(org_id: str, project_id: str, owner_user_id: str, title: str) -> Conversation:
    """A General conversation — the shape this suite needs, since it is about RLS.

    ``scope`` is a REQUIRED field of the entity (PR3c unidad 3.5) -- it has no
    default on purpose, because ``general-query-scope`` makes General a VALUE
    and never an absence.

    ``collection_id`` is ``None``: ``conversations.collection_id`` was dropped
    by ``a6b7c8d9e0f1`` (consulta-multi-area-coleccion), and the repository
    refuses an entity that still carries one instead of dropping it in
    silence. ``project_id`` is still taken for the claims built around it.
    """
    del project_id
    return Conversation(
        id=ConversationId.generate(),
        org_id=OrgId(org_id),
        owner_user_id=owner_user_id,
        title=title,
        created_at=_A_STAMP,
        updated_at=_A_STAMP,
        scope=ConversationScope.general(),
    )


def _a_message(
    org_id: str,
    owner_user_id: str,
    conversation_id: str,
    question: str = "what is a chord?",
    answer: str | None = "a set of notes",
    confidence: float | None = 0.78,
    retrieval_agreement: float | None = 0.78,
    sources: tuple[dict[str, object], ...] = (),
    usage: dict[str, object] | None = None,
    source_collection_ids: tuple[str, ...] | None = (),
) -> ConversationMessage:
    return ConversationMessage(
        id=ConversationMessageId.generate(),
        org_id=OrgId(org_id),
        owner_user_id=owner_user_id,
        conversation_id=ConversationId(conversation_id),
        question=question,
        created_at=_A_STAMP,
        answer=answer,
        confidence=confidence,
        retrieval_agreement=retrieval_agreement,
        sources=sources,
        usage=usage,
        source_collection_ids=source_collection_ids,
    )


async def _seed_conversation(
    conn: AsyncConnection, org_id: str, project_id: str, owner_user_id: str, title: str
) -> str:
    """Insert one conversation through the SHIPPED adapter and return its canonical id."""
    repo = PostgresConversationRepository(conn)
    return await repo.insert_conversation(_a_conversation(org_id, project_id, owner_user_id, title))


async def _raw_insert_turn(
    conn: AsyncConnection, org_id: str, owner_user_id: str, conversation_id: str, turn_index: int
) -> None:
    """Insert a turn at an EXPLICIT ``turn_index``, bypassing the adapter's aggregate."""
    await conn.execute(
        sa.text(
            "INSERT INTO conversation_messages "
            "(id, org_id, owner_user_id, conversation_id, turn_index, question) "
            "VALUES (:id, :org, :sub, :cid, :idx, 'raw seeded turn')"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": org_id,
            "sub": owner_user_id,
            "cid": conversation_id,
            "idx": turn_index,
        },
    )


# ---------------------------------------------------------------------------
# 4.4 — the mandatory negatives
# ---------------------------------------------------------------------------


async def test_conversations_rls_isolates_orgs(app_conn: AsyncConnection) -> None:
    """spec §Scenario: aislamiento por organización.

    Org A seeds a conversation; a transaction scoped to org B on the same role
    reads zero. The count for A is asserted FIRST so the zero for B cannot be
    the emptiness of the table.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        seeded_id = await _seed_conversation(app_conn, ORG_A, PROJECT_A1, OWNER_A, "org A thread")
        visible_to_a = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversations WHERE id = CAST(:c AS uuid)"),
                {"c": seeded_id},
            )
        ).scalar_one()
    assert visible_to_a >= 1, "org A must see the row it just inserted"

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_B, OWNER_ORG_B, PROJECT_B1))
        visible_to_b = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversations WHERE id = CAST(:c AS uuid)"),
                {"c": seeded_id},
            )
        ).scalar_one()
    assert visible_to_b == 0, "org B read a conversation belonging to org A"


async def test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org(
    app_conn: AsyncConnection,
) -> None:
    """spec §Scenario: dueño A no lee la conversación de dueño B en la MISMA organización.

    THE negative of this change. Owner A is handed owner B's EXACT conversation
    id and message id — the "guess the id" case, not a browsing case — inside the
    SAME organization and the SAME project, so ``org_id`` agrees and only
    ``owner_user_id`` can refuse. Drop the ``owner_user_id`` term from either policy and
    this test returns a row.

    The CHILD is asserted separately from the parent on purpose: the parent can
    stay hidden while the child leaks the whole transcript, and that asymmetry is
    the reason ``owner_user_id`` is denormalized onto every turn.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_B, PROJECT_A1))
        repo_b = PostgresConversationRepository(app_conn)
        conversation_id = await repo_b.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_B, "B's private thread")
        )
        inserted = await repo_b.insert_message(_a_message(ORG_A, OWNER_B, conversation_id))
        message_id = inserted.id

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        parent_rows = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).fetchall()
        child_rows = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversation_messages WHERE id = :mid"),
                {"mid": message_id},
            )
        ).fetchall()
        via_adapter = await PostgresConversationRepository(app_conn).get_own_detail(
            conversation_id, 50, None, readable=()
        )

    assert parent_rows == [], (
        f"owner A read owner B's conversation row inside the same organization: {parent_rows!r}. "
        "The conversations policy lost its owner_user_id term."
    )
    assert child_rows == [], (
        f"owner A read owner B's TURN inside the same organization: {child_rows!r}. The "
        "conversation_messages policy lost its owner_user_id term."
    )
    assert via_adapter is None, (
        "the adapter must report the foreign conversation as absent, so the router answers 404 "
        "instead of confirming it exists"
    )


async def test_the_same_person_in_two_organizations_is_isolated_by_org_id_alone(
    app_conn: AsyncConnection,
) -> None:
    """spec §Scenario: aislamiento por organizacion - the ORG axis, varied ALONE.

    ``test_conversations_rls_isolates_orgs`` above cannot prove this, and that is
    a MEASUREMENT and not a suspicion: delete the ``org_id`` term from
    ``tenant_owner_isolation_conversations`` and that test still passes. It seeds
    as ``(ORG_A, OWNER_A)`` and reads as ``(ORG_B, OWNER_ORG_B)``, so BOTH axes
    move at once and the surviving ``owner_user_id`` term explains the zero by
    itself. The organization axis is never exercised there.

    Here exactly ONE axis moves. The reader is the SAME ``owner_user_id`` string
    on both passes, which is not a contrivance: a person who belongs to two
    organizations carries the same IdP subject into both, and in that case
    ``org_id`` is the ONLY thing between the two tenants.

    The POSITIVE control is the half that stops the mirror defect. A test that
    returns zero for any reason - a mis-seeded row, a rolled-back transaction, a
    typo in the id - reads exactly like isolation. Asserting first that the same
    person in the SAME organization DOES see the row is what makes the zero below
    attributable to the policy.

    Parent and child are asserted separately for the same reason
    ``test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`` does
    it: ``conversation_messages`` carries its own ``org_id`` and its own copy of
    the policy, so the parent can stay hidden while the child leaks the whole
    transcript.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_IN_BOTH_ORGS, PROJECT_A1))
        repo = PostgresConversationRepository(app_conn)
        conversation_id = await repo.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_IN_BOTH_ORGS, "same person, org A")
        )
        inserted = await repo.insert_message(_a_message(ORG_A, OWNER_IN_BOTH_ORGS, conversation_id))
        message_id = inserted.id

    # POSITIVE CONTROL - same person, SAME organization. Both rows are reachable.
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_IN_BOTH_ORGS, PROJECT_A1))
        own_parent = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).fetchall()
        own_child = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversation_messages WHERE id = :mid"),
                {"mid": message_id},
            )
        ).fetchall()
        own_detail = await PostgresConversationRepository(app_conn).get_own_detail(
            conversation_id, 50, None, readable=()
        )

    assert own_parent, (
        "positive control: the owner MUST see their own conversation inside their own "
        "organization. Without this the zero asserted below would prove nothing."
    )
    assert own_child, "positive control: the owner MUST see their own turn"
    assert own_detail is not None, "positive control: the adapter MUST find the owner's own row"

    # NEGATIVE - the SAME owner_user_id, a DIFFERENT organization. One axis moved.
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_B, OWNER_IN_BOTH_ORGS, PROJECT_B1))
        foreign_parent = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).fetchall()
        foreign_child = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversation_messages WHERE id = :mid"),
                {"mid": message_id},
            )
        ).fetchall()
        foreign_detail = await PostgresConversationRepository(app_conn).get_own_detail(
            conversation_id, 50, None, readable=()
        )

    assert foreign_parent == [], (
        "the same person, scoped to organization B, read their organization A conversation: "
        f"{foreign_parent!r}. The conversations policy lost its org_id term."
    )
    assert foreign_child == [], (
        "the same person, scoped to organization B, read their organization A TURN: "
        f"{foreign_child!r}. The conversation_messages policy lost its org_id term."
    )
    assert foreign_detail is None, (
        "the adapter must report the other organization's conversation as absent, so the "
        "router answers 404 instead of confirming it exists"
    )


# ---------------------------------------------------------------------------
# conversation-hard-delete (U1) — the DELETE analogues of the negatives above
# ---------------------------------------------------------------------------


async def test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org(
    app_conn: AsyncConnection,
) -> None:
    """spec §Scenario: otro dueño de la misma organización borra cero filas adivinando el id.

    Mirrors ``test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org``'s
    fixture shape: owner B's EXACT conversation and message ids, inside the
    SAME organization and the SAME project, so only ``owner_user_id`` can refuse
    the ``DELETE``. Drop the ``owner_user_id`` term from either policy
    (MUTATION M4) and this test destroys B's row instead of leaving it
    untouched.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_B, PROJECT_A1))
        repo_b = PostgresConversationRepository(app_conn)
        conversation_id = await repo_b.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_B, "B's thread, targeted for deletion by A")
        )
        inserted = await repo_b.insert_message(_a_message(ORG_A, OWNER_B, conversation_id))
        message_id = inserted.id

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        parent_result = await app_conn.execute(
            sa.text("DELETE FROM conversations WHERE id = :cid"), {"cid": conversation_id}
        )
        child_result = await app_conn.execute(
            sa.text("DELETE FROM conversation_messages WHERE id = :mid"), {"mid": message_id}
        )

    assert parent_result.rowcount == 0, (
        f"owner A deleted owner B's conversation inside the same organization "
        f"({parent_result.rowcount} row(s) affected). The conversations policy lost its "
        f"owner_user_id term."
    )
    assert child_result.rowcount == 0, (
        f"owner A deleted owner B's TURN inside the same organization "
        f"({child_result.rowcount} row(s) affected). The conversation_messages policy lost "
        f"its owner_user_id term."
    )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_B, PROJECT_A1))
        surviving = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).fetchall()
        surviving_message = (
            await app_conn.execute(
                sa.text("SELECT id::text FROM conversation_messages WHERE id = :mid"),
                {"mid": message_id},
            )
        ).fetchall()
    assert surviving != [], "B's conversation must still exist after A's delete affected 0 rows"
    assert surviving_message != [], "B's turn must still exist after A's delete affected 0 rows"


async def test_own_delete_removes_exactly_the_owned_rows(app_conn: AsyncConnection) -> None:
    """spec §Scenario: control positivo — con los GUC propios el borrado afecta exactamente lo propio.

    Without this positive control, "cero filas" everywhere else in this module
    could pass because nothing was ever seeded, not because RLS is doing its
    job. Two sibling conversations, two turns each; only one is deleted.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        repo = PostgresConversationRepository(app_conn)
        doomed_id = await repo.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_A, "doomed thread")
        )
        sibling_id = await repo.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_A, "sibling thread")
        )
        for conversation_id in (doomed_id, sibling_id):
            await repo.insert_message(
                _a_message(ORG_A, OWNER_A, conversation_id, question="turn 0")
            )
            await repo.insert_message(
                _a_message(ORG_A, OWNER_A, conversation_id, question="turn 1")
            )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        child_result = await app_conn.execute(
            sa.text("DELETE FROM conversation_messages WHERE conversation_id = :cid"),
            {"cid": doomed_id},
        )
        parent_result = await app_conn.execute(
            sa.text("DELETE FROM conversations WHERE id = :cid"), {"cid": doomed_id}
        )

    assert child_result.rowcount == 2, (
        f"deleting the doomed conversation's turns must affect exactly 2 rows, got "
        f"{child_result.rowcount}"
    )
    assert parent_result.rowcount == 1, (
        f"deleting the doomed conversation itself must affect exactly 1 row, got "
        f"{parent_result.rowcount}"
    )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        sibling_turns = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversation_messages WHERE conversation_id = :cid"),
                {"cid": sibling_id},
            )
        ).scalar_one()
        sibling_exists = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversations WHERE id = :cid"), {"cid": sibling_id}
            )
        ).scalar_one()
    assert sibling_exists == 1, "the sibling conversation must survive the doomed one's deletion"
    assert sibling_turns == 2, "the sibling's two turns must survive the doomed one's deletion"


async def test_child_delete_by_conversation_id_is_not_project_scoped(
    app_conn: AsyncConnection,
) -> None:
    """spec §Scenario: un borrado de turnos por conversation_id no está acotado por proyecto.

    CHARACTERIZATION, not endorsement: this fixes the danger in a test rather
    than leaving it to be rediscovered. It is the reason the three-axis
    ``SELECT ... FOR UPDATE`` gate (U2) is mandatory, and why "simplify to two
    statements" would be a data-loss regression, not a refactor. Explicit
    ROLLBACK: this test must never commit the destruction it demonstrates.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        repo = PostgresConversationRepository(app_conn)
        conversation_id = await repo.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_A, "own thread in proj-1")
        )
        for index in range(3):
            await repo.insert_message(
                _a_message(ORG_A, OWNER_A, conversation_id, question=f"turn {index}")
            )

    async with app_conn.begin() as txn:
        # Same owner, but the claims/GUC context now names a DIFFERENT project
        # (proj-2) — deliberately not consulted by this raw statement, because
        # conversation_messages HAS no project_id column to filter on. RLS
        # only closes org_id + owner_user_id, so the "wrong project" intent
        # changes nothing about what the DELETE matches.
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A2))
        result = await app_conn.execute(
            sa.text("DELETE FROM conversation_messages WHERE conversation_id = :cid"),
            {"cid": conversation_id},
        )
        assert result.rowcount == 3, (
            f"a conversation_id-only DELETE must still affect all 3 turns regardless of the "
            f"caller's intended project — conversation_messages has no project_id column for "
            f"RLS to filter on. Got {result.rowcount}. If this now returns 0, a project_id "
            f"column may have been added to the child table (MUTATION M6), which would make "
            f"this characterization obsolete rather than fixed."
        )
        await txn.rollback()

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        surviving = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversation_messages WHERE conversation_id = :cid"),
                {"cid": conversation_id},
            )
        ).scalar_one()
    assert surviving == 3, "the ROLLBACK must have prevented any of this from committing"


async def test_insert_with_foreign_owner_user_id_rejected_by_with_check(
    app_conn: AsyncConnection,
) -> None:
    """spec §Scenario: INSERT con owner_user_id ajeno rechazado por WITH CHECK.

    The GUCs say owner A; the row claims owner B. PostgreSQL refuses it. This is
    what makes ``owner_user_id`` unforgeable from the application side: even a router
    bug that took the owner from a request body could not write a row for
    somebody else.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        repo = PostgresConversationRepository(app_conn)
        with pytest.raises(sa_exc.DBAPIError) as excinfo:
            await repo.insert_conversation(
                _a_conversation(ORG_A, PROJECT_A1, OWNER_B, "forged owner")
            )
    assert "row-level security" in str(excinfo.value).lower(), (
        f"expected a row-level-security violation on WITH CHECK, got: {excinfo.value}"
    )


async def test_conversations_without_user_sub_guc_returns_zero_rows_not_error(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """spec §Scenario: GUC de usuario ausente ⇒ 0 filas y NINGÚN 500.

    Both halves matter. Zero rows is the fail-closed behaviour. NO ERROR is the
    other half: on a pooled connection a reset ``SET LOCAL`` reads back as the
    EMPTY STRING, not NULL, and an unguarded ``''::uuid`` raises — which is why
    both axes are wrapped in ``NULLIF(..., '')`` and why an exception here would
    be a real defect rather than an inconvenience.
    """
    async with owner_conn.begin():
        await _set_gucs(owner_conn, ORG_A, OWNER_A)
        conversation_id = await _seed_conversation(
            owner_conn, ORG_A, PROJECT_A1, OWNER_A, "seeded for missing-GUC test"
        )
        await _raw_insert_turn(owner_conn, ORG_A, OWNER_A, conversation_id, 0)

    async with app_conn.begin():
        # org GUC set, user GUC deliberately NOT set
        await _set_gucs(app_conn, ORG_A, None)
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM conversations"))).scalar_one()
        child_count = (
            await app_conn.execute(sa.text("SELECT count(*) FROM conversation_messages"))
        ).scalar_one()

    assert count == 0, f"a query with no user GUC returned {count} conversations; expected 0"
    assert child_count == 0, f"a query with no user GUC returned {child_count} turns; expected 0"


async def test_conversations_with_empty_user_sub_guc_returns_zero_rows(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """spec §Scenario: GUC de usuario VACÍO ⇒ 0 filas.

    Distinct from the missing case, and the reason ``NULLIF`` guards the
    ``owner_user_id`` axis too even though ``text`` has no cast to blow up:
    ``owner_user_id = ''`` would MATCH a row whose owner really was the empty string,
    while ``owner_user_id = NULL`` is false for every row. The column's
    ``CHECK (owner_user_id <> '')`` shuts the same door from the other side.
    """
    async with owner_conn.begin():
        await _set_gucs(owner_conn, ORG_A, OWNER_A)
        await _seed_conversation(owner_conn, ORG_A, PROJECT_A1, OWNER_A, "seeded for empty GUC")

    async with app_conn.begin():
        await _set_gucs(app_conn, ORG_A, "")
        count = (await app_conn.execute(sa.text("SELECT count(*) FROM conversations"))).scalar_one()

    assert count == 0, f"an EMPTY user GUC returned {count} conversations; expected 0"


# ---------------------------------------------------------------------------
# 4.5 — composite foreign key, uniqueness, and the GUC's consumer
# ---------------------------------------------------------------------------


async def test_composite_fk_prevents_message_with_foreign_owner_user_id(
    owner_conn: AsyncConnection,
) -> None:
    """spec §fk-compuesta-de-tres-columnas-cierra-los-dos-ejes (person axis).

    Run as the SUPERUSER, so RLS is out of the picture and the ONLY thing that
    can refuse this row is the three-column foreign key. That separation is the
    point: foreign-key validation is NOT subject to RLS, so one constraint closes
    both axes even on a path where no policy would be consulted.
    """
    async with owner_conn.begin():
        conversation_id = await _seed_conversation(
            owner_conn, ORG_A, PROJECT_A1, OWNER_A, "parent for person-axis fk test"
        )

    async with owner_conn.begin():
        with pytest.raises(sa_exc.DBAPIError) as excinfo:
            await _raw_insert_turn(owner_conn, ORG_A, OWNER_B, conversation_id, 0)

    assert "foreign key" in str(excinfo.value).lower(), (
        f"the composite FK must refuse a turn whose owner_user_id differs from its parent's — RLS is "
        f"bypassed for this role, so nothing else could have caught it. Got: {excinfo.value}"
    )


async def test_composite_fk_prevents_cross_tenant_message(owner_conn: AsyncConnection) -> None:
    """spec §fk-compuesta-de-tres-columnas-cierra-los-dos-ejes (org axis).

    Same shape, different column: the turn claims org B while its parent lives in
    org A. ``(conversation_id, org_id, owner_user_id)`` must match the parent tuple
    exactly, so a turn cannot be re-homed into another tenant.
    """
    async with owner_conn.begin():
        conversation_id = await _seed_conversation(
            owner_conn, ORG_A, PROJECT_A1, OWNER_A, "parent for org-axis fk test"
        )

    async with owner_conn.begin():
        with pytest.raises(sa_exc.DBAPIError) as excinfo:
            await _raw_insert_turn(owner_conn, ORG_B, OWNER_A, conversation_id, 0)

    assert "foreign key" in str(excinfo.value).lower(), (
        f"the composite FK must refuse a cross-tenant turn. Got: {excinfo.value}"
    )


async def test_duplicate_turn_index_rejected_by_unique_constraint(
    app_conn: AsyncConnection,
) -> None:
    """``UNIQUE (conversation_id, turn_index)`` refuses a second turn at the same index.

    Deterministic and serial: both inserts name the index explicitly, so no
    aggregate is involved and the constraint is the only thing under test. The
    CONCURRENT double submit that produces this in production is documented as
    uncovered in the module docstring; the adapter's translation of SQLSTATE
    23505 into ``ConversationTurnConflictError`` is unit-tested without a
    container.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        conversation_id = await _seed_conversation(
            app_conn, ORG_A, PROJECT_A1, OWNER_A, "unique constraint thread"
        )
        await _raw_insert_turn(app_conn, ORG_A, OWNER_A, conversation_id, 0)

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        with pytest.raises(sa_exc.IntegrityError) as excinfo:
            await _raw_insert_turn(app_conn, ORG_A, OWNER_A, conversation_id, 0)

    assert getattr(excinfo.value.orig, "sqlstate", None) == "23505", (
        f"a duplicate (conversation_id, turn_index) must raise SQLSTATE 23505 (unique_violation), "
        f"which is what the adapter translates into a 409. Got: "
        f"{getattr(excinfo.value.orig, 'sqlstate', None)!r} / {excinfo.value}"
    )


async def test_current_user_id_guc_is_consumed_by_at_least_one_policy(
    owner_conn: AsyncConnection,
) -> None:
    """spec §Scenario: el GUC nuevo no queda decorativo (design D7).

    Asked from the GUC's side, over the WHOLE policy catalogue rather than over
    the two conversation policies: does ANY policy anywhere read
    ``app.current_user_id``? The precedent this guards against is
    ``app.current_project_ids``, which WAS set on every single request and which
    NO policy ever consumed — a GUC nobody reads looks like isolation and is
    decoration. Past tense on purpose: PR2b (2b.4) retired it precisely because
    of this rule, so the precedent is now a CLOSED case rather than a live one.
    Two unit guards keep it retired (``tests/unit/test_require_dependency.py``,
    ``tests/unit/test_conversations_endpoint.py``); this test is the other half,
    asking the same question of the GUC that replaced it.
    """
    rows = (
        await owner_conn.execute(
            sa.text(
                "SELECT tablename, policyname FROM pg_policies "
                "WHERE coalesce(qual, '') LIKE '%app.current_user_id%' "
                "   OR coalesce(with_check, '') LIKE '%app.current_user_id%'"
            )
        )
    ).fetchall()

    tables = {row[0] for row in rows}
    assert rows, (
        "NO policy consumes app.current_user_id. The GUC is decorative, exactly like "
        "app.current_project_ids, and per-person isolation is not actually enforced."
    )
    assert {"conversations", "conversation_messages"} <= tables, (
        f"the user GUC must be consumed by policies on BOTH conversation tables; found: {tables!r}"
    )


# ---------------------------------------------------------------------------
# 4.6 — activity ordering and persisted content
# ---------------------------------------------------------------------------


async def test_conversation_update_advances_updated_at_via_trigger(
    app_conn: AsyncConnection,
) -> None:
    """spec §updated-at-por-trigger-mas-touch-explicito-del-padre.

    The writer never mentions ``updated_at`` on a rename; the trigger does. Two
    separate transactions, because ``now()`` is the TRANSACTION timestamp and a
    single transaction would compare a value to itself.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        conversation_id = await _seed_conversation(
            app_conn, ORG_A, PROJECT_A1, OWNER_A, "before rename"
        )
        before = (
            await app_conn.execute(
                sa.text("SELECT updated_at FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).scalar_one()

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        summary = await PostgresConversationRepository(app_conn).rename(
            conversation_id, "after rename", readable=()
        )

    assert summary is not None
    assert summary.title == "after rename"
    assert summary.updated_at > before, (
        f"the BEFORE UPDATE trigger must advance updated_at without the writer naming it, and "
        f"RETURNING must report the post-trigger value: {summary.updated_at} is not later than "
        f"{before}"
    )


async def test_message_insert_alone_does_not_advance_parent_updated_at(
    app_conn: AsyncConnection,
) -> None:
    """The gotcha that makes ``touch()`` exist (design D9).

    An INSERT into the CHILD table does not fire the parent's ``BEFORE UPDATE``
    trigger. Without an explicit touch, a brand-new turn produces no trigger
    event and the activity list never re-orders — it would silently order by
    "last renamed" instead of by "last used". This pins the absence, so the
    explicit UPDATE is documented as necessary rather than as belt and braces.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        conversation_id = await _seed_conversation(
            app_conn, ORG_A, PROJECT_A1, OWNER_A, "turn without touch"
        )
        before = (
            await app_conn.execute(
                sa.text("SELECT updated_at FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).scalar_one()

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        await PostgresConversationRepository(app_conn).insert_message(
            _a_message(ORG_A, OWNER_A, conversation_id)
        )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        after = (
            await app_conn.execute(
                sa.text("SELECT updated_at FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).scalar_one()

    assert after == before, (
        f"a child INSERT must NOT move the parent's updated_at (that is why touch() exists); it "
        f"went from {before} to {after}"
    )


async def test_list_orders_by_activity_after_new_turn_on_older_conversation(
    app_conn: AsyncConnection,
) -> None:
    """spec §listado ordenado por actividad — through the SHIPPED listing query.

    Two conversations: B is created second, so it starts on top. A gets a new
    turn plus the explicit touch and MUST move to the top. This is the test that
    fails if a writer ever drops the touch: without it the order never changes
    and the assertion reads ``[B, A]``.

    A FRESH OWNER PER RUN, and A3 is why. Isolation used to come from
    ``PROJECT_A2`` — the listing was filtered by collection, so no other test's
    rows could reorder this one. A3.4 retires that filter, so the listing is the
    whole PERSON history and the OWNER is the only axis that still isolates.
    """
    project = PROJECT_A2
    owner = f"{OWNER_A}-activity-order-{uuid.uuid4()}"
    claims = _claims(ORG_A, owner, project)

    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        conv_a = await _seed_conversation(app_conn, ORG_A, project, owner, "A (older)")

    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        conv_b = await _seed_conversation(app_conn, ORG_A, project, owner, "B (newer)")

    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        initial = await PostgresConversationRepository(app_conn).list_own(
            project_id=None, limit=20, readable=()
        )
    assert [s.id for s in initial] == [conv_b, conv_a], (
        f"before any activity the newest conversation is on top; got {[s.id for s in initial]!r}"
    )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        repo = PostgresConversationRepository(app_conn)
        await repo.insert_message(_a_message(ORG_A, owner, conv_a))
        touched = await repo.touch(conv_a)
    assert touched is True, "touch() must have matched the parent row"

    async with app_conn.begin():
        await set_tenant_guc(app_conn, claims)
        reordered = await PostgresConversationRepository(app_conn).list_own(
            project_id=None, limit=20, readable=()
        )

    assert [s.id for s in reordered] == [conv_a, conv_b], (
        f"a new turn plus the explicit touch must lift A to the top; got "
        f"{[s.id for s in reordered]!r}"
    )
    counts = {s.id: s.message_count for s in reordered}
    assert counts[conv_a] == 1, f"A has exactly one turn; message_count said {counts[conv_a]}"
    assert counts[conv_b] == 0, (
        f"B has no turns and MUST still appear with message_count 0 rather than be dropped; "
        f"message_count said {counts[conv_b]}"
    )


async def test_persisted_turn_keeps_confidence_and_retrieval_agreement(
    app_conn: AsyncConnection,
) -> None:
    """spec §turno-persistido-conserva-los-dos-campos-de-confianza.

    ``confidence`` is deprecated and cannot be dropped: an already-open tab
    receives an absent field as ``undefined``, the ``confidence !== null`` guard
    is then true, and ``confidence.toFixed(2)`` throws. Both fields carry the
    SAME value and the detail projection re-emits both.

    ``sources``/``usage`` round-trip through ``jsonb`` here too: they are written
    with ``json.dumps`` + ``CAST(... AS jsonb)`` and read back as Python objects
    by the dialect's connection-wide jsonb codec, so this also pins that the
    codec is in play for raw ``sa.text`` statements.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        repo = PostgresConversationRepository(app_conn)
        conversation_id = await repo.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_A, "confidence thread")
        )
        await repo.insert_message(
            _a_message(
                ORG_A,
                OWNER_A,
                conversation_id,
                confidence=0.78,
                retrieval_agreement=0.78,
                sources=({"id": "chunk-1", "text": "..."},),
                usage={"total_tokens": 42},
                # A cited turn carries its provenance (consulta-multi-area-coleccion
                # D5) and is read by an owner who can read that folder.
                source_collection_ids=(PROJECT_A1,),
            )
        )
        detail = await repo.get_own_detail(conversation_id, 50, None, readable=(PROJECT_A1,))

    assert detail is not None
    assert len(detail.turns) == 1
    turn = detail.turns[0]
    assert turn.confidence == pytest.approx(0.78)
    assert turn.retrieval_agreement == pytest.approx(0.78)
    assert turn.sources == [{"id": "chunk-1", "text": "..."}], (
        f"sources must be re-emitted exactly as persisted; got {turn.sources!r}"
    )
    assert turn.usage == {"total_tokens": 42}, f"usage round-trip failed: {turn.usage!r}"


async def test_persist_turn_with_null_answer_succeeds_and_is_readable(
    app_conn: AsyncConnection,
) -> None:
    """spec §Scenario: un turno fallido se persiste con answer nulo (Q4).

    Nullable by DESIGN, not defensively: a turn whose generation failed is still
    written, in the same transaction, and stays visible and retryable instead of
    disappearing the way it does today.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        repo = PostgresConversationRepository(app_conn)
        conversation_id = await repo.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_A, "failed turn thread")
        )
        inserted = await repo.insert_message(
            _a_message(
                ORG_A,
                OWNER_A,
                conversation_id,
                question="a question whose generation failed",
                answer=None,
                confidence=None,
                retrieval_agreement=None,
            )
        )
        detail = await repo.get_own_detail(conversation_id, 50, None, readable=())

    assert inserted.turn_index == 0
    assert detail is not None
    assert len(detail.turns) == 1, "a failed turn must be present, not omitted"
    turn = detail.turns[0]
    assert turn.answer is None
    assert turn.confidence is None
    assert turn.retrieval_agreement is None
    assert turn.question == "a question whose generation failed"
    assert turn.turn_index == 0, "the failed turn keeps its place in the sequence"


async def test_insert_conversation_returns_id_from_returning_clause(
    app_conn: AsyncConnection,
) -> None:
    """spec §puerto §Scenario: el insert devuelve el id LEÍDO de la fila (RISK-001).

    The entity's id is written in a NON-CANONICAL spelling — upper case, hyphens
    removed. asyncpg normalizes it client-side so the row is stored under the
    canonical uuid, and the adapter MUST hand back that canonical form rather
    than echoing the caller's string: everything derived downstream from the echo
    would be built from a spelling that exists nowhere in the database.
    """
    canonical = str(uuid.uuid4())
    non_canonical = canonical.replace("-", "").upper()
    entity = Conversation(
        id=ConversationId(non_canonical),
        org_id=OrgId(ORG_A),
        owner_user_id=OWNER_A,
        title="returning clause",
        created_at=_A_STAMP,
        updated_at=_A_STAMP,
        scope=ConversationScope.general(),
    )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        returned = await PostgresConversationRepository(app_conn).insert_conversation(entity)

    assert returned == canonical, (
        f"the id MUST come from RETURNING id::text (canonical {canonical!r}), not be echoed from "
        f"the caller's {non_canonical!r}; got {returned!r}"
    )


# ---------------------------------------------------------------------------
# 4.7 — trap 3: the aggregate is what makes the INSERT ... SELECT insert
# ---------------------------------------------------------------------------


async def test_insert_message_into_brand_new_conversation_persists_turn_zero(
    app_conn: AsyncConnection,
) -> None:
    """Task 4.7 — the worst failure mode in this change, observed against real Postgres.

    A conversation with NO turns yet. The source SELECT of the
    ``INSERT ... SELECT`` matches nothing, and the ONLY reason it still yields a
    row is that ``COALESCE(MAX(m.turn_index) + 1, 0)`` is an aggregate with no
    GROUP BY. Remove it and the INSERT stores nothing while the statement
    succeeds: HTTP 200, empty message id, no turn.

    MANDATED MUTATION (task 4.7): replace the aggregate with a literal 0 and
    confirm this test fails because ``insert_message`` RAISED on the empty
    RETURNING — not because of some other error — then restore. That raise is the
    adapter's, and it has its own container-free unit test
    (``test_insert_message_raises_when_returning_yields_no_row``).

    The second insert asserting index 1 is what rules out a hardcoded 0.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        repo = PostgresConversationRepository(app_conn)
        conversation_id = await repo.insert_conversation(
            _a_conversation(ORG_A, PROJECT_A1, OWNER_A, "brand new")
        )

        inserted = await repo.insert_message(
            _a_message(ORG_A, OWNER_A, conversation_id, question="first ever question")
        )

        stored = (
            await app_conn.execute(
                sa.text(
                    "SELECT id::text, turn_index, question FROM conversation_messages "
                    "WHERE conversation_id = :cid"
                ),
                {"cid": conversation_id},
            )
        ).fetchall()

    assert inserted.turn_index == 0, (
        f"the first turn of a brand-new conversation is index 0, got {inserted.turn_index}"
    )
    assert len(stored) == 1, (
        f"exactly ONE turn must have been stored; found {len(stored)}. Zero here IS the silent "
        "no-op: the aggregate is missing from the INSERT ... SELECT."
    )
    assert stored[0][0] == inserted.id, "the reported id must be the stored row's id"
    assert stored[0][1] == 0
    assert stored[0][2] == "first ever question"

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        second = await PostgresConversationRepository(app_conn).insert_message(
            _a_message(ORG_A, OWNER_A, conversation_id, question="second question")
        )
    assert second.turn_index == 1, (
        f"the second turn must be index 1 — proving MAX+1 rather than a hardcoded 0; got "
        f"{second.turn_index}"
    )


# ---------------------------------------------------------------------------
# 4.9b — trap 2: the only assertion that can see the PLAN
# ---------------------------------------------------------------------------


def _outer_chain(node: dict[str, Any]) -> list[dict[str, Any]]:
    """Walk a JSON plan down its OUTER children only.

    A correlated subquery hangs off its parent with ``Parent Relationship:
    SubPlan``, so the aggregate IT needs is not on this chain. That distinction
    is why the walk is written by hand instead of scanning the plan text for the
    word "Aggregate", which would match the subquery's own ``count(*)`` and make
    the assertion impossible to satisfy.
    """
    chain = [node]
    current = node
    while True:
        children = [
            child
            for child in current.get("Plans", [])
            if child.get("Parent Relationship") in (None, "Outer")
        ]
        if not children:
            return chain
        current = children[0]
        chain.append(current)


async def test_list_conversations_plan_scans_activity_index_without_aggregate_node(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """Task 4.9b — trap 2's only plan-level assertion, with both fixture conditions.

    Both conditions are load-bearing and the test is vacuous without them:

    * ``_PLAN_SEED_ROWS`` rows plus ``ANALYZE``. On three rows every plan is a
      sequential scan and the planner never has a reason to prefer the index.
    * ``SET LOCAL enable_seqscan = off``. Even with rows the planner may still
      pick a seq scan on a smallish table; disabling it asks the specific
      question "CAN this query be answered by walking the activity index in
      order?", which is exactly what the design claims.

    What it asserts: the plan's OUTER chain is Limit → ... → an index scan on
    ``ix_conversations_owner_activity``, with NO aggregation node in between. A
    ``LEFT JOIN ... GROUP BY`` formulation puts an Aggregate/HashAggregate above
    the scan and below the Limit, and fails here.

    This is still NOT a performance proof — it is an assertion about plan SHAPE.
    """
    project = str(uuid.uuid4())
    owner = f"auth0|plan-probe-{uuid.uuid4()}"

    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Plan project')"
            ),
            {"id": project, "org": ORG_A},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations (id, org_id, owner_user_id, title, updated_at) "
                "SELECT gen_random_uuid(), :org, :sub, 'plan row ' || g, "
                "now() - (g || ' minutes')::interval "
                "FROM generate_series(1, :n) AS g"
            ),
            {"org": ORG_A, "sub": owner, "n": _PLAN_SEED_ROWS},
        )
        await owner_conn.execute(sa.text("ANALYZE conversations"))
        await owner_conn.execute(sa.text("ANALYZE conversation_messages"))

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, owner, project))
        await app_conn.execute(sa.text("SET LOCAL enable_seqscan = off"))
        seeded = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversations WHERE owner_user_id = :s"),
                {"s": owner},
            )
        ).scalar_one()
        raw_plan = (
            await app_conn.execute(
                sa.text("EXPLAIN (FORMAT JSON) " + str(_LIST_CONVERSATIONS_SQL)),
                {"project_id": None, "limit": 20, "readable": []},
            )
        ).scalar_one()

    assert seeded == _PLAN_SEED_ROWS, (
        f"the plan assertion needs {_PLAN_SEED_ROWS} visible rows to be meaningful; the caller "
        f"could only see {seeded}"
    )

    plan = raw_plan[0]["Plan"] if isinstance(raw_plan, list) else raw_plan["Plan"]
    chain = _outer_chain(plan)
    node_types = [node.get("Node Type") for node in chain]

    assert node_types[0] == "Limit", (
        f"the top of the plan must be the LIMIT — the listing is a bounded page. Chain: "
        f"{node_types!r}"
    )
    aggregates = [t for t in node_types if t in ("Aggregate", "GroupAggregate", "HashAggregate")]
    assert aggregates == [], (
        f"there must be NO aggregation node between the LIMIT and the scan: grouping forces every "
        f"conversation of this owner to be aggregated before the page can be cut. Chain: "
        f"{node_types!r}"
    )
    index_nodes = [
        node
        for node in chain
        if node.get("Node Type") in ("Index Scan", "Index Only Scan")
        and node.get("Index Name") == _ACTIVITY_INDEX
    ]
    assert index_nodes, (
        f"the page must be readable by walking {_ACTIVITY_INDEX} in order; the plan chain was "
        f"{node_types!r} with index names "
        f"{[n.get('Index Name') for n in chain if 'Index Name' in n]!r}"
    )


# ---------------------------------------------------------------------------
# identity-authz-and-areas — S1a rename (D9): owner_user_id -> owner_user_id,
# app.current_user_id -> app.current_user_id. RED before the rename migration
# lands: `owner_user_id` still exists and `owner_user_id` does not, so the first
# assertion fails against the CURRENT schema.
# ---------------------------------------------------------------------------


async def test_conversation_tables_expose_owner_user_id_column(
    owner_conn: AsyncConnection,
) -> None:
    """`conversations`/`conversation_messages` MUST expose `owner_user_id`.

    Renamed from `..._is_owner_user_id_not_owner_user_id`, which was a blind
    `owner_sub`->`owner_user_id` sweep overwriting the OLD name inside its own
    negative clause: the name and docstring both ended up reading "X, not X".
    The assertions were always correct — they would still fail against the
    pre-rename schema — but the name lied about what it checked, and in this
    repo the test name is the thing people read when deciding what is covered.
    Not cited by any spec, so renaming it leaves no dangling MUST behind.

    The migration is a column RENAME, not a drop+add: same data, new name.
    Reading `information_schema.columns` rather than the policy text is what
    makes this a behavioural assertion about the shipped schema instead of a
    reading of the migration source.
    """
    rows = (
        await owner_conn.execute(
            sa.text(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_name IN ('conversations', 'conversation_messages') "
                "AND column_name IN ('owner_user_id', 'owner_user_id')"
            )
        )
    ).all()
    columns_by_table: dict[str, set[str]] = {}
    for table_name, column_name in rows:
        columns_by_table.setdefault(table_name, set()).add(column_name)

    for table in ("conversations", "conversation_messages"):
        assert columns_by_table.get(table) == {"owner_user_id"}, (
            f"{table} MUST have exactly `owner_user_id`, not `owner_user_id` — got "
            f"{columns_by_table.get(table)!r}"
        )


async def test_set_tenant_guc_sets_current_user_id_as_set_local(
    app_conn: AsyncConnection,
) -> None:
    """`set_tenant_guc` MUST set `app.current_user_id`, and as SET LOCAL.

    Two claims in one, and the SET LOCAL half is the one worth stating: a
    session-scoped `set_config` would survive the transaction and leak the
    previous caller's identity into the next request on a pooled connection.

    The name stays as-is deliberately — `conversation-persistence` cites it
    normatively in both the live spec and this change's delta, so renaming it
    would strand two MUSTs. Only the docstring changed: the D9 sweep
    (`app.current_user_sub` -> `app.current_user_id`) had overwritten the OLD
    name inside this text too, leaving it reading "X, not X" and still claiming
    the test fails against the current adapter, which stopped being true the
    moment the rename shipped.
    """
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
        value = (
            await app_conn.execute(sa.text("SELECT current_setting('app.current_user_id', true)"))
        ).scalar_one()
    assert value == OWNER_A


# ---------------------------------------------------------------------------
# conversation-endpoints §Scenario: el listado filtrado por proyecto camina el
# indice parcial. Without this the change ADDS a filter whose only stated
# justification -- that `ix_conversations_project_activity` becomes walkable --
# is unverified, and the index stays what the repo calls inert structure (R1).
# ---------------------------------------------------------------------------


async def test_project_filtered_list_plan_scans_the_partial_project_activity_index(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """The project-filtered listing MUST be answerable by walking the PARTIAL index.

    Both fixture conditions are load-bearing, exactly as in the collection-axis
    plan test above, and this one has a THIRD requirement of its own:

    * ``_PLAN_SEED_ROWS`` rows plus ``ANALYZE``. On a handful of rows every plan
      is a sequential scan and the planner never has a reason to prefer an index.
    * ``SET LOCAL enable_seqscan = off``. The question being asked is "CAN this
      query be answered by walking the index in order?", not "does the planner
      happen to today".
    * The index is PARTIAL on ``project_id IS NOT NULL``, so the planner may only
      use it if the query's predicate IMPLIES that. It does -- with a non-null
      bound parameter the ``CAST(:project_id AS uuid) IS NULL`` arm folds to
      false during planning and the OR collapses to the equality -- but that is
      a claim about parameter folding, which is precisely the kind of claim this
      repo does not accept without executing it. If the assertion below fails,
      the NULL-tolerant single-statement form is what has to change, not this
      test.

    NOT a performance proof, and it does not claim to be: it is an assertion
    about plan SHAPE. What makes it non-vacuous is the ``Aggregate`` exclusion
    plus the index NAME -- walking the non-partial ``ix_conversations_owner_activity``
    and filtering ``project_id`` afterwards would also be an "Index Scan", and
    would leave the partial index inert.
    """
    project = str(uuid.uuid4())
    personal_project = str(uuid.uuid4())
    owner = f"auth0|project-plan-probe-{uuid.uuid4()}"
    grouped_rows = _PLAN_SEED_ROWS // 2

    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Plan collection')"
            ),
            {"id": project, "org": ORG_A},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO personal_projects (id, org_id, owner_user_id, name) "
                "VALUES (:id, :org, :sub, 'Plan personal project')"
            ),
            {"id": personal_project, "org": ORG_A, "sub": owner},
        )
        # HALF grouped, half loose. A fully-grouped table would make the partial
        # index cover every row, and "the planner used the index" would then say
        # nothing about the predicate having narrowed anything.
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, project_id, owner_user_id, title, updated_at) "
                "SELECT gen_random_uuid(), :org, "
                "       CASE WHEN g <= :grouped THEN CAST(:pp AS uuid) ELSE NULL END, "
                "       :sub, 'plan row ' || g, now() - (g || ' minutes')::interval "
                "FROM generate_series(1, :n) AS g"
            ),
            {
                "org": ORG_A,
                "pp": personal_project,
                "sub": owner,
                "grouped": grouped_rows,
                "n": _PLAN_SEED_ROWS,
            },
        )
        await owner_conn.execute(sa.text("ANALYZE conversations"))
        await owner_conn.execute(sa.text("ANALYZE conversation_messages"))

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, owner, project))
        await app_conn.execute(sa.text("SET LOCAL enable_seqscan = off"))
        seeded = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversations WHERE project_id = :p"),
                {"p": personal_project},
            )
        ).scalar_one()
        raw_plan = (
            await app_conn.execute(
                sa.text("EXPLAIN (FORMAT JSON) " + str(_LIST_CONVERSATIONS_SQL)),
                {"project_id": personal_project, "limit": 20, "readable": []},
            )
        ).scalar_one()

    assert seeded == grouped_rows, (
        f"the plan assertion needs {grouped_rows} visible GROUPED rows to be meaningful; the "
        f"caller could only see {seeded}"
    )

    plan = raw_plan[0]["Plan"] if isinstance(raw_plan, list) else raw_plan["Plan"]
    chain = _outer_chain(plan)
    node_types = [node.get("Node Type") for node in chain]
    index_names = [n.get("Index Name") for n in chain if "Index Name" in n]

    assert node_types[0] == "Limit", (
        f"the top of the plan must be the LIMIT — the listing is a bounded page. Chain: "
        f"{node_types!r}"
    )
    aggregates = [t for t in node_types if t in ("Aggregate", "GroupAggregate", "HashAggregate")]
    assert aggregates == [], (
        f"there must be NO aggregation node between the LIMIT and the scan. Chain: {node_types!r}"
    )
    index_nodes = [
        node
        for node in chain
        if node.get("Node Type") in ("Index Scan", "Index Only Scan")
        and node.get("Index Name") == _PROJECT_ACTIVITY_INDEX
    ]
    assert index_nodes, (
        f"the project-filtered page MUST be readable by walking {_PROJECT_ACTIVITY_INDEX} in "
        f"order — that index is ADDED by this change and this filter is the only query that can "
        f"walk it. The plan chain was {node_types!r} with index names {index_names!r}"
    )


# ---------------------------------------------------------------------------
# conversation-persistence
# §proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion —
# §Scenario: project_id es nullable y refleja la fila, no un default.
#
# The PORT-level control of the field-enumeration test. That one counts fields;
# a field declared but always NULL — or always populated — passes it exactly
# like the correct implementation. This one reads TWO projections that differ
# only in whether the conversation is grouped, so the only implementation that
# satisfies it is one that reads the column.
# ---------------------------------------------------------------------------


async def test_list_projection_project_id_is_null_when_ungrouped_and_set_when_grouped(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """Read through the PORT, not the HTTP route, and that is the point.

    ``test_list_rows_carry_project_id_null_when_ungrouped_and_set_when_grouped``
    (in ``test_conversation_endpoints.py``) asserts the same property over the
    RESPONSE. This one asserts it over the ``ConversationSummary`` the adapter
    builds, which is where a hardcoded ``project_id=None`` would live. The two
    are not redundant: a router that dropped the field on the way out would pass
    this one, and an adapter that never read the column would pass neither —
    which is how a failure here localises the defect instead of merely reporting
    it.

    A fresh owner per run: the container is module scoped and this listing is
    keyed by PERSON, so a shared subject would make the result depend on which
    other tests already ran.
    """
    collection = str(uuid.uuid4())
    personal_project = str(uuid.uuid4())
    owner = f"auth0|projection-{uuid.uuid4()}"
    grouped = str(uuid.uuid4())
    loose = str(uuid.uuid4())

    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
        )
        await owner_conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Projection')"),
            {"id": collection, "org": ORG_A},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO personal_projects (id, org_id, owner_user_id, name) "
                "VALUES (:id, :org, :sub, 'Projection project')"
            ),
            {"id": personal_project, "org": ORG_A, "sub": owner},
        )
        # The GROUPED one is newer, so the assertion below can be written
        # against the activity order the port promises rather than against a
        # dict lookup that would hide an ordering regression.
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, project_id, owner_user_id, title, updated_at) "
                "VALUES (:id, :org, :pp, :sub, 'grouped', now())"
            ),
            {
                "id": grouped,
                "org": ORG_A,
                "pp": personal_project,
                "sub": owner,
            },
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, project_id, owner_user_id, title, updated_at) "
                "VALUES (:id, :org, NULL, :sub, 'ungrouped', now() - interval '1 hour')"
            ),
            {"id": loose, "org": ORG_A, "sub": owner},
        )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, owner, collection))
        rows = await PostgresConversationRepository(app_conn).list_own(
            project_id=None, limit=20, readable=()
        )

    by_id = {row.id: row for row in rows}
    assert set(by_id) == {grouped, loose}, (
        f"both of this owner's conversations MUST be visible in the unfiltered listing; got "
        f"{sorted(by_id)!r}"
    )
    assert by_id[grouped].project_id == personal_project, (
        f"the grouped projection MUST carry the project of its row, not a default; got "
        f"{by_id[grouped].project_id!r}"
    )
    assert by_id[loose].project_id is None, (
        f"the ungrouped projection MUST carry None — the field is NULLABLE and reflects the row; "
        f"got {by_id[loose].project_id!r}"
    )


async def test_list_projection_keeps_general_conversations_with_no_entries(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """spec §Scenario: una conversación General aparece en el listado, sin entradas.

    Re-pointed from ``test_list_projection_keeps_general_conversations_with_a_null_area_name``
    (consulta-multi-area-coleccion 2.10). Control of the omission: it is the
    only scenario a read that DEMANDS an entry cannot pass, and its failure mode
    is that the General row is MISSING — not that it is present with a wrong
    value. A key-enumeration assertion alone cannot see a row that never
    arrived, so this test counts rows.
    """
    area = str(uuid.uuid4())
    owner = f"auth0|areaproj-{uuid.uuid4()}"
    area_scoped = str(uuid.uuid4())
    general = str(uuid.uuid4())

    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
        )
        await owner_conn.execute(
            sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :name)"),
            {"id": area, "org": ORG_A, "name": f"Area {area[:8]}"},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, owner_user_id, title, scope_kind, updated_at) "
                "VALUES (:id, :org, :sub, 'area scoped', 'selection', now())"
            ),
            {"id": area_scoped, "org": ORG_A, "sub": owner},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversation_scope_entries "
                "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
                "VALUES (CAST(:c AS uuid), CAST(:org AS uuid), :sub, 0, CAST(:area AS uuid), NULL)"
            ),
            {"c": area_scoped, "org": ORG_A, "sub": owner, "area": area},
        )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, owner_user_id, title, scope_kind, updated_at) "
                "VALUES (:id, :org, :sub, 'general', 'general', "
                "now() - interval '1 hour')"
            ),
            {"id": general, "org": ORG_A, "sub": owner},
        )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, owner, PROJECT_A1))
        rows = await PostgresConversationRepository(app_conn).list_own(
            project_id=None, limit=20, readable=()
        )

    by_id = {row.id: row for row in rows}
    assert set(by_id) == {area_scoped, general}, (
        f"an INNER JOIN would silently drop the General row instead of merely leaving its label "
        f"unset; both rows MUST be present. Got {sorted(by_id)!r}"
    )
    assert by_id[area_scoped].scope_kind == "selection"
    (entry,) = by_id[area_scoped].scope_entries
    assert (entry.area_id, entry.sensitivities) == (area, None), entry
    assert entry.area_name == f"Area {area[:8]}", (
        f"the entry MUST resolve the real area name via the join; got {entry.area_name!r}"
    )
    assert by_id[general].scope_kind == "general"
    assert by_id[general].scope_entries == (), (
        f"the General row MUST carry NO entry, not a fabricated one; got "
        f"{by_id[general].scope_entries!r}"
    )


async def test_list_projection_area_name_follows_the_area_rename_without_backfill(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """spec §Scenario: renombrar un área se ve en la lectura siguiente, sin backfill.

    Positive control that each entry's name is resolved by the JOIN rather than
    copied onto the conversation at write time: an implementation that copies
    the name at creation would pass the previous scenario identically and only
    fail here, after the rename. Two entries (consulta-multi-area-coleccion
    2.10): the renamed one changes, the other keeps ``Marketing``, and neither
    the conversation row nor its entries were written (``updated_at`` and the
    entry rows are byte-identical before and after).
    """
    tec, mkt = str(uuid.uuid4()), str(uuid.uuid4())
    owner = f"auth0|arearename-{uuid.uuid4()}"
    conversation_id = str(uuid.uuid4())

    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
        )
        for area_id, name in ((tec, "Tecnología"), (mkt, "Marketing")):
            await owner_conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": area_id, "org": ORG_A, "n": name},
            )
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, owner_user_id, title, scope_kind) "
                "VALUES (:id, :org, :sub, 'renamed area probe', 'selection')"
            ),
            {"id": conversation_id, "org": ORG_A, "sub": owner},
        )
        for position, area_id, sensitivities in ((0, tec, None), (1, mkt, ["confidencial"])):
            await owner_conn.execute(
                sa.text(
                    "INSERT INTO conversation_scope_entries "
                    "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
                    "VALUES (CAST(:c AS uuid), CAST(:org AS uuid), :sub, :pos, "
                    "CAST(:area AS uuid), CAST(:sens AS text[]))"
                ),
                {
                    "c": conversation_id,
                    "org": ORG_A,
                    "sub": owner,
                    "pos": position,
                    "area": area_id,
                    "sens": sensitivities,
                },
            )

    async def _row_state() -> tuple[object, ...]:
        async with owner_conn.begin():
            stamp = (
                await owner_conn.execute(
                    sa.text("SELECT updated_at FROM conversations WHERE id = CAST(:c AS uuid)"),
                    {"c": conversation_id},
                )
            ).scalar_one()
            entries = (
                await owner_conn.execute(
                    sa.text(
                        "SELECT position, area_id::text, sensitivities "
                        "FROM conversation_scope_entries WHERE conversation_id = CAST(:c AS uuid) "
                        "ORDER BY position"
                    ),
                    {"c": conversation_id},
                )
            ).fetchall()
        return (stamp, tuple(tuple(row) for row in entries))

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, owner, PROJECT_A1))
        before = await PostgresConversationRepository(app_conn).list_own(
            project_id=None, limit=20, readable=()
        )
    names_before = [e.area_name for e in {r.id: r for r in before}[conversation_id].scope_entries]
    assert names_before == ["Tecnología", "Marketing"], names_before
    state_before = await _row_state()

    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await owner_conn.execute(
            sa.text("UPDATE areas SET name = 'Tecnología y Datos' WHERE id = CAST(:id AS uuid)"),
            {"id": tec},
        )

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, owner, PROJECT_A1))
        after = await PostgresConversationRepository(app_conn).list_own(
            project_id=None, limit=20, readable=()
        )

    names_after = [e.area_name for e in {r.id: r for r in after}[conversation_id].scope_entries]
    assert names_after == ["Tecnología y Datos", "Marketing"], (
        "the SAME row MUST reflect the rename on the very next read — resolved via the "
        f"join, never backfilled onto conversations; got {names_after!r}"
    )
    assert await _row_state() == state_before, (
        "renaming an area MUST NOT write the conversation nor its entries"
    )


async def test_list_projection_resolves_entry_names_and_access_state_in_one_statement(
    app_conn: AsyncConnection, owner_conn: AsyncConnection
) -> None:
    """spec §Scenario: el listado resuelve nombres y estado sin una consulta por fila.

    Twenty conversations with selections of up to three entries, read through
    the PORT with a statement recorder on the connection: exactly ONE statement
    runs, whatever the number of rows or entries (T6, design D9). The rows are
    also checked to carry their resolved entries and an ``access_state``, so a
    single statement that dropped them would not pass either.
    """
    from sqlalchemy import event as sa_event

    owner = f"auth0|one-statement-{uuid.uuid4()}"
    areas = [str(uuid.uuid4()) for _ in range(3)]
    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        for index, area_id in enumerate(areas):
            await owner_conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": area_id, "org": ORG_A, "n": f"One statement {index}"},
            )
        for row in range(20):
            conversation_id = str(uuid.uuid4())
            await owner_conn.execute(
                sa.text(
                    "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
                    "VALUES (:id, :org, :sub, :t, 'selection')"
                ),
                {"id": conversation_id, "org": ORG_A, "sub": owner, "t": f"row {row}"},
            )
            for position in range(row % 3 + 1):
                await owner_conn.execute(
                    sa.text(
                        "INSERT INTO conversation_scope_entries "
                        "(conversation_id, org_id, owner_user_id, position, area_id) "
                        "VALUES (CAST(:c AS uuid), CAST(:org AS uuid), :sub, :pos, "
                        "CAST(:area AS uuid))"
                    ),
                    {
                        "c": conversation_id,
                        "org": ORG_A,
                        "sub": owner,
                        "pos": position,
                        "area": areas[position],
                    },
                )

    statements: list[str] = []

    def _record(*args: Any) -> None:
        statements.append(str(args[2]))

    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(ORG_A, owner, PROJECT_A1))
        sync_engine = app_conn.sync_engine
        sa_event.listen(sync_engine, "before_cursor_execute", _record)
        try:
            rows = await PostgresConversationRepository(app_conn).list_own(
                project_id=None, limit=20, readable=()
            )
        finally:
            sa_event.remove(sync_engine, "before_cursor_execute", _record)

    assert len(rows) == 20, f"all twenty rows MUST come back; got {len(rows)}"
    assert len(statements) == 1, (
        f"the listing MUST be ONE statement however many rows and entries it resolves; "
        f"executed {len(statements)}: {statements!r}"
    )
    assert sorted({len(r.scope_entries) for r in rows}) == [1, 2, 3], rows
    assert all(e.area_name.startswith("One statement") for r in rows for e in r.scope_entries)
    assert {r.access_state for r in rows} == {"ok"}, "no turn at all hides nothing"


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion 2.2 — `conversation_scope_entries` (design D7)
# ---------------------------------------------------------------------------
#
# Spec: rls-multitenancy §rls-en-las-tablas-nuevas-de-la-seleccion-de-consulta and
# conversation-persistence §la-seleccion-se-persiste-con-integridad-referencial-al-area.
# The entries are written through the SHIPPED ``insert_conversation`` wherever
# the test is about what the app role may do, and by raw SQL as the superuser
# wherever the test is about what the CONSTRAINTS refuse — with the policies out
# of the way, a refusal there cannot be misread as "RLS caught it".

_ENTRIES_TABLE = "conversation_scope_entries"
_ENTRIES_POLICY = "tenant_owner_isolation_conversation_scope_entries"
_ENTRIES_AREA_FK = "conversation_scope_entries_area_id_org_id_fkey"


@pytest.fixture(scope="module")
async def scope_areas(owner_engine_url: str, tenancy: dict[str, str]) -> dict[str, str]:
    """Two areas in org A and one in org B, seeded once for the entry tests."""
    areas = {"a_tec": str(uuid.uuid4()), "a_mkt": str(uuid.uuid4()), "b_tec": str(uuid.uuid4())}
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        for key, org_id, name in (
            ("a_tec", ORG_A, "Tecnología (entries)"),
            ("a_mkt", ORG_A, "Marketing (entries)"),
            ("b_tec", ORG_B, "Tecnología (entries)"),
        ):
            await conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": areas[key], "org": org_id, "n": name},
            )
    await engine.dispose()
    return areas


def _a_selection_conversation(
    org_id: str, owner_user_id: str, title: str, entries: tuple[ScopeEntry, ...]
) -> Conversation:
    return Conversation(
        id=ConversationId.generate(),
        org_id=OrgId(org_id),
        owner_user_id=owner_user_id,
        title=title,
        created_at=_A_STAMP,
        updated_at=_A_STAMP,
        scope=ConversationScope.selection(entries),
    )


async def _insert_selection_as(
    app_conn: AsyncConnection,
    org_id: str,
    owner_user_id: str,
    title: str,
    entries: tuple[ScopeEntry, ...],
) -> str:
    async with app_conn.begin():
        await set_tenant_guc(app_conn, _claims(org_id, owner_user_id, PROJECT_A1))
        return await PostgresConversationRepository(app_conn).insert_conversation(
            _a_selection_conversation(org_id, owner_user_id, title, entries)
        )


async def test_query_scope_selection_tables_have_rls_enabled_and_forced(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: la tabla de selección tiene RLS habilitada y forzada.

    Also pins the policy by NAME and by the two GUCs it reads through
    ``NULLIF``: the behavioural tests below prove what it does, this one that it
    is the two-axis owner policy the spec names and not some other policy that
    happens to filter.
    """
    row = (
        await owner_conn.execute(
            sa.text(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                "WHERE relname = :t AND relkind = 'r'"
            ),
            {"t": _ENTRIES_TABLE},
        )
    ).one()
    assert (row[0], row[1]) == (True, True), f"{_ENTRIES_TABLE} RLS enabled/forced = {row!r}"

    policy = (
        await owner_conn.execute(
            sa.text(
                "SELECT cmd, qual, with_check FROM pg_policies "
                "WHERE tablename = :t AND policyname = :p"
            ),
            {"t": _ENTRIES_TABLE, "p": _ENTRIES_POLICY},
        )
    ).one()
    assert policy[0] == "ALL", f"the policy MUST be FOR ALL; got {policy[0]!r}"
    for clause in (policy[1], policy[2]):
        assert "app.current_org_id" in clause and "app.current_user_id" in clause, clause
        assert clause.count("NULLIF") == 2, f"both axes MUST be NULLIF-guarded: {clause}"
        assert "owner_user_id" in clause, f"the policy lost its owner axis: {clause}"


async def test_selection_entries_are_isolated_by_owner_within_an_org(
    app_conn: AsyncConnection, scope_areas: dict[str, str]
) -> None:
    """Spec §Scenario: otro dueño de la misma organización no ve las entradas.

    SAME org, two owners, each writing a selection through the shipped adapter.
    Each one then reads the table WITHOUT any WHERE and, separately, by the
    other's EXACT conversation id. Drop the ``owner_user_id`` term of the
    policy and both reads return the colleague's entries.
    """
    entries = (ScopeEntry(area_id=scope_areas["a_tec"], sensitivities=None),)
    conv_a = await _insert_selection_as(app_conn, ORG_A, OWNER_A, "A's selection", entries)
    conv_b = await _insert_selection_as(app_conn, ORG_A, OWNER_B, "B's selection", entries)

    for me, mine, theirs in ((OWNER_A, conv_a, conv_b), (OWNER_B, conv_b, conv_a)):
        async with app_conn.begin():
            await set_tenant_guc(app_conn, _claims(ORG_A, me, PROJECT_A1))
            visible = {
                str(r[0])
                for r in (
                    await app_conn.execute(
                        sa.text(f"SELECT conversation_id FROM {_ENTRIES_TABLE}")  # noqa: S608
                    )
                ).fetchall()
            }
            guessed = (
                await app_conn.execute(
                    sa.text(
                        f"SELECT count(*) FROM {_ENTRIES_TABLE} "  # noqa: S608
                        "WHERE conversation_id = CAST(:c AS uuid)"
                    ),
                    {"c": theirs},
                )
            ).scalar_one()
        assert mine in visible, f"{me} cannot see the entries of their own conversation"
        assert theirs not in visible, f"{me} read a colleague's selection entries: {visible!r}"
        assert guessed == 0, f"{me} read a colleague's entries by guessing the conversation id"


async def test_selection_entry_insert_with_a_foreign_owner_is_rejected(
    app_conn: AsyncConnection, scope_areas: dict[str, str]
) -> None:
    """Spec §Scenario: un INSERT con un dueño ajeno es rechazado por el WITH CHECK.

    The GUCs say owner A and the row claims owner B. ``WITH CHECK`` runs before
    the foreign-key check, so the refusal MUST be the row-level-security one —
    asserting only "it failed" would also pass on the FK.
    """
    conv_a = await _insert_selection_as(
        app_conn,
        ORG_A,
        OWNER_A,
        "A's own selection",
        (ScopeEntry(area_id=scope_areas["a_tec"], sensitivities=None),),
    )
    with pytest.raises(sa_exc.DBAPIError) as excinfo:
        async with app_conn.begin():
            await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
            await app_conn.execute(
                sa.text(
                    f"INSERT INTO {_ENTRIES_TABLE} "  # noqa: S608
                    "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
                    "VALUES (CAST(:c AS uuid), CAST(:o AS uuid), :u, 1, CAST(:a AS uuid), NULL)"
                ),
                {"c": conv_a, "o": ORG_A, "u": OWNER_B, "a": scope_areas["a_mkt"]},
            )
    assert "row-level security" in str(excinfo.value).lower(), (
        f"expected the WITH CHECK refusal, got: {excinfo.value}"
    )


async def test_app_role_grant_on_scope_entries_has_no_update(owner_conn: AsyncConnection) -> None:
    """Spec §Scenario: el rol de app no tiene UPDATE sobre la tabla de selección (P5)."""
    privileges = {
        privilege: (
            await owner_conn.execute(
                sa.text("SELECT has_table_privilege(:role, :t, :p)"),
                {"role": "mobeats_app", "t": _ENTRIES_TABLE, "p": privilege},
            )
        ).scalar_one()
        for privilege in ("SELECT", "INSERT", "DELETE", "UPDATE")
    }
    assert privileges == {"SELECT": True, "INSERT": True, "DELETE": True, "UPDATE": False}, (
        f"the entries are immutable: SELECT/INSERT/DELETE and NO UPDATE; got {privileges!r}"
    )


async def test_the_app_role_cannot_update_a_scope_entry(
    app_conn: AsyncConnection, owner_conn: AsyncConnection, scope_areas: dict[str, str]
) -> None:
    """Spec §Scenario: el rol de app no puede modificar una entrada.

    Behavioural twin of the catalogue test above, run as the OWNER of the row
    under their own GUCs — so the only thing that can refuse is the missing
    privilege, and the row is re-read afterwards to prove nothing changed.
    """
    conv = await _insert_selection_as(
        app_conn,
        ORG_A,
        OWNER_A,
        "immutable selection",
        (ScopeEntry(area_id=scope_areas["a_tec"], sensitivities=None),),
    )
    with pytest.raises(sa_exc.DBAPIError) as excinfo:
        async with app_conn.begin():
            await set_tenant_guc(app_conn, _claims(ORG_A, OWNER_A, PROJECT_A1))
            await app_conn.execute(
                sa.text(
                    f"UPDATE {_ENTRIES_TABLE} "  # noqa: S608
                    "SET sensitivities = ARRAY['confidencial'] "
                    "WHERE conversation_id = CAST(:c AS uuid)"
                ),
                {"c": conv},
            )
    assert "permission denied" in str(excinfo.value).lower(), (
        f"expected a missing-privilege refusal, got: {excinfo.value}"
    )
    after = (
        await owner_conn.execute(
            sa.text(
                f"SELECT position, sensitivities FROM {_ENTRIES_TABLE} "  # noqa: S608
                "WHERE conversation_id = CAST(:c AS uuid)"
            ),
            {"c": conv},
        )
    ).fetchall()
    assert [(r[0], r[1]) for r in after] == [(0, None)], f"the entry changed: {after!r}"


async def test_query_scope_selection_tables_fail_closed_without_guc(
    app_conn: AsyncConnection, scope_areas: dict[str, str]
) -> None:
    """Spec §Scenario: sin GUC, las tablas nuevas devuelven 0 filas.

    Twice: with neither GUC set, then with both as the EMPTY string a pooled
    connection reads back after COMMIT. Zero rows both times and NO exception —
    an unguarded ``''::uuid`` would fail open toward a 500.
    """
    await _insert_selection_as(
        app_conn,
        ORG_A,
        OWNER_A,
        "seeded for the missing-GUC probe",
        (ScopeEntry(area_id=scope_areas["a_tec"], sensitivities=None),),
    )
    count_sql = sa.text(f"SELECT count(*) FROM {_ENTRIES_TABLE}")  # noqa: S608
    async with app_conn.begin():
        missing = (await app_conn.execute(count_sql)).scalar_one()
    async with app_conn.begin():
        await app_conn.execute(sa.text("SELECT set_config('app.current_org_id', '', true)"))
        await app_conn.execute(sa.text("SELECT set_config('app.current_user_id', '', true)"))
        empty = (await app_conn.execute(count_sql)).scalar_one()
    assert (missing, empty) == (0, 0), f"no-GUC={missing}, empty-GUC={empty}; expected 0 and 0"


async def test_query_scope_selection_foreign_keys_are_composite_with_org_id(
    owner_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: ninguna FK nueva hacia una tabla de tenant es simple.

    Every FK of the entry table to ``conversations``, ``areas`` or
    ``collections`` carries ``org_id`` on BOTH sides, and both are ``NO ACTION``
    (``confdeltype = 'a'``), never ``CASCADE``: a parent delete that skipped the
    child must fail with 23503, and an area named by a selection must not be
    deletable. The area FK is also pinned by NAME, because
    ``area_deletion._CONVERSATION_FOREIGN_KEYS`` maps that exact name to
    ``en_uso: conversaciones``.
    """
    rows = (
        await owner_conn.execute(
            sa.text(
                """
                SELECT con.conname, ref.relname, con.confdeltype::text,
                       (SELECT array_agg(a.attname ORDER BY u.ord)
                          FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, ord)
                          JOIN pg_attribute a
                            ON a.attrelid = con.conrelid AND a.attnum = u.attnum),
                       (SELECT array_agg(a.attname ORDER BY u.ord)
                          FROM unnest(con.confkey) WITH ORDINALITY AS u(attnum, ord)
                          JOIN pg_attribute a
                            ON a.attrelid = con.confrelid AND a.attnum = u.attnum)
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                JOIN pg_class ref ON ref.oid = con.confrelid
                WHERE con.contype = 'f' AND rel.relname = :t
                """
            ),
            {"t": _ENTRIES_TABLE},
        )
    ).fetchall()
    by_target = {str(r[1]): r for r in rows}
    assert set(by_target) == {"conversations", "areas"}, f"unexpected FK targets: {rows!r}"
    for name, _target, deltype, local, remote in rows:
        assert "org_id" in local and "org_id" in remote, (
            f"{name} is not composite: {local} -> {remote}"
        )
        assert deltype == "a", f"{name} MUST be NO ACTION, got confdeltype={deltype!r}"
    assert list(by_target["conversations"][3]) == ["conversation_id", "org_id", "owner_user_id"]
    assert by_target["areas"][0] == _ENTRIES_AREA_FK, (
        f"the area FK MUST be named {_ENTRIES_AREA_FK}; got {by_target['areas'][0]!r}"
    )
    assert list(by_target["areas"][3]) == ["area_id", "org_id"]


async def test_selection_entries_reject_a_repeated_area_and_an_illegal_sensitivity_array(
    owner_conn: AsyncConnection, scope_areas: dict[str, str]
) -> None:
    """Spec §Scenario: la base rechaza la misma área dos veces y un arreglo vacío o desconocido.

    As the superuser, so only the constraints are left to refuse. Each attempt
    runs in its own transaction and its SQLSTATE is asserted: ``23505`` for the
    repeated area (``PRIMARY KEY (conversation_id, area_id)``), ``23514`` for
    ``'{}'`` and for ``'{secreto}'`` (the shape CHECK). A bare "it raised"
    would also pass on an unrelated FK error.
    """
    conversation_id = str(uuid.uuid4())
    async with owner_conn.begin():
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
                "VALUES (:id, :org, :u, 'constraint probe', 'selection')"
            ),
            {"id": conversation_id, "org": ORG_A, "u": OWNER_A},
        )
        await owner_conn.execute(
            sa.text(
                f"INSERT INTO {_ENTRIES_TABLE} "  # noqa: S608
                "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
                "VALUES (:c, :o, :u, 0, :a, NULL)"
            ),
            {"c": conversation_id, "o": ORG_A, "u": OWNER_A, "a": scope_areas["a_tec"]},
        )

    attempts = (
        ("repeated area", scope_areas["a_tec"], None, "23505"),
        ("empty array", scope_areas["a_mkt"], [], "23514"),
        ("unknown literal", scope_areas["a_mkt"], ["secreto"], "23514"),
    )
    for label, area_id, sensitivities, sqlstate in attempts:
        with pytest.raises(sa_exc.DBAPIError) as excinfo:
            async with owner_conn.begin():
                await owner_conn.execute(
                    sa.text(
                        f"INSERT INTO {_ENTRIES_TABLE} "  # noqa: S608
                        "(conversation_id, org_id, owner_user_id, position, area_id, "
                        "sensitivities) VALUES (:c, :o, :u, 1, :a, CAST(:s AS text[]))"
                    ),
                    {
                        "c": conversation_id,
                        "o": ORG_A,
                        "u": OWNER_A,
                        "a": area_id,
                        "s": sensitivities,
                    },
                )
        assert getattr(excinfo.value.orig, "sqlstate", None) == sqlstate, (
            f"{label}: expected SQLSTATE {sqlstate}, got {excinfo.value}"
        )
