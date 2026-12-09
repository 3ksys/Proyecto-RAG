"""Integration tests: ``list_history`` — the thread a follow-up is allowed to see.

Spec: query-answering §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos
Spec: conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector
  ("Un turno oculto MUST NOT alimentar ninguna repregunta")
Design: D5 (filter BEFORE the LIMIT, inverted to ASC; ``readable`` is
``authorized.profile.collection_ids``, never the retrieval set).

Every read here runs as ``mobeats_app`` with both tenant GUCs armed, through the
real adapter: RLS is the owner boundary and the shared ``_visible_turn``
predicate is the D8 boundary, and the superuser owner would bypass the first.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_history.py

and read the result as ``N passed / 0 skipped`` or not at all.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
)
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

_ORG_ID = str(uuid.uuid4())
_OWNER_A = "auth0|history-owner-a"
_OWNER_B = "auth0|history-owner-b"


async def _seed_org(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": _ORG_ID, "n": "History Org"},
        )
    await engine.dispose()


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        asyncio.run(_seed_org(endpoint.owner_url()))
        yield endpoint


@pytest.fixture
async def app_conn(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncConnection]:
    """A ``mobeats_app`` connection — subject to RLS and to the API's grants."""
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _as(conn: AsyncConnection, owner: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner})


async def _seed_conversation(conn: AsyncConnection, owner: str) -> str:
    conversation_id = str(uuid.uuid4())
    async with conn.begin():
        await _as(conn, owner)
        await conn.execute(
            sa.text(
                "INSERT INTO conversations (id, org_id, owner_user_id, title) "
                "VALUES (:id, :org, :sub, 'history')"
            ),
            {"id": conversation_id, "org": _ORG_ID, "sub": owner},
        )
    return conversation_id


async def _seed_turn(
    conn: AsyncConnection,
    *,
    owner: str,
    conversation_id: str,
    turn_index: int,
    answer: str | None = "default answer",
    provenance: tuple[str, ...] | None = (),
) -> None:
    async with conn.begin():
        await _as(conn, owner)
        await conn.execute(
            sa.text(
                "INSERT INTO conversation_messages "
                "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
                "source_collection_ids) "
                "VALUES (:id, :org, :sub, :cid, :idx, :q, :a, CAST(:prov AS uuid[]))"
            ),
            {
                "id": str(uuid.uuid4()),
                "org": _ORG_ID,
                "sub": owner,
                "cid": conversation_id,
                "idx": turn_index,
                "q": f"q{turn_index}",
                "a": answer,
                "prov": None if provenance is None else list(provenance),
            },
        )


async def _history(
    conn: AsyncConnection,
    *,
    owner: str,
    conversation_id: str,
    limit: int,
    readable: tuple[str, ...],
) -> list[tuple[int, str, str]]:
    async with conn.begin():
        await _as(conn, owner)
        turns = await PostgresConversationRepository(conn).list_history(
            conversation_id, limit, readable=readable
        )
    return [(turn.turn_index, turn.question, turn.answer) for turn in turns]


async def test_history_limit_applies_after_the_visibility_filter(
    app_conn: AsyncConnection,
) -> None:
    """Spec §Scenario: los últimos N son los últimos visibles, no los últimos filtrados.

    Five turns 0..4; 3 and 4 cite a collection the reader lost (revoked). With
    ``limit = 2`` the history is turns 1 and 2, in that order. Filtering AFTER
    the LIMIT would return nothing at all (the two newest are hidden), and not
    inverting the DESC page would return them as ``[2, 1]``.
    """
    kept = str(uuid.uuid4())
    revoked = str(uuid.uuid4())
    conversation_id = await _seed_conversation(app_conn, _OWNER_A)
    for index, cited in enumerate(((), (kept,), (kept,), (revoked,), (kept, revoked))):
        await _seed_turn(
            app_conn,
            owner=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=index,
            answer=f"a{index}",
            provenance=cited,
        )

    history = await _history(
        app_conn, owner=_OWNER_A, conversation_id=conversation_id, limit=2, readable=(kept,)
    )

    assert history == [(1, "q1", "a1"), (2, "q2", "a2")], history

    regained = await _history(
        app_conn,
        owner=_OWNER_A,
        conversation_id=conversation_id,
        limit=2,
        readable=(kept, revoked),
    )
    assert regained == [(3, "q3", "a3"), (4, "q4", "a4")], (
        f"hiding is not deleting: with the grant back the newest two are visible: {regained!r}"
    )


async def test_history_skips_failed_and_null_provenance_turns(app_conn: AsyncConnection) -> None:
    """Spec §Scenario: un turno fallido y una procedencia NULL no entran al historial.

    The failed turn (``answer NULL``) has provenance ``'{}'`` — VISIBLE under
    D8 — so only ``answer IS NOT NULL`` keeps it out. The NULL provenance turn
    has an answer, so only the visibility predicate keeps it out.
    """
    conversation_id = await _seed_conversation(app_conn, _OWNER_A)
    await _seed_turn(app_conn, owner=_OWNER_A, conversation_id=conversation_id, turn_index=0)
    await _seed_turn(
        app_conn, owner=_OWNER_A, conversation_id=conversation_id, turn_index=1, answer=None
    )
    await _seed_turn(
        app_conn, owner=_OWNER_A, conversation_id=conversation_id, turn_index=2, provenance=None
    )
    await _seed_turn(app_conn, owner=_OWNER_A, conversation_id=conversation_id, turn_index=3)

    history = await _history(
        app_conn, owner=_OWNER_A, conversation_id=conversation_id, limit=10, readable=()
    )

    assert [index for index, _q, _a in history] == [0, 3], history


async def test_history_is_scoped_to_the_conversation_and_owner(app_conn: AsyncConnection) -> None:
    """Spec §Scenario: el historial de otra conversación nunca se lee.

    Two own conversations and one of owner B, all with visible turns. As A,
    the history of C1 carries only C1's turns; as A, B's conversation id yields
    nothing at all (RLS), even though every one of its turns is visible under D8.
    """
    c1 = await _seed_conversation(app_conn, _OWNER_A)
    c2 = await _seed_conversation(app_conn, _OWNER_A)
    foreign = await _seed_conversation(app_conn, _OWNER_B)
    for conversation_id, owner, answer in (
        (c1, _OWNER_A, "from c1"),
        (c2, _OWNER_A, "from c2"),
        (foreign, _OWNER_B, "from B"),
    ):
        for index in (0, 1):
            await _seed_turn(
                app_conn,
                owner=owner,
                conversation_id=conversation_id,
                turn_index=index,
                answer=answer,
            )

    own = await _history(app_conn, owner=_OWNER_A, conversation_id=c1, limit=10, readable=())
    assert [answer for _i, _q, answer in own] == ["from c1", "from c1"], own

    stolen = await _history(
        app_conn, owner=_OWNER_A, conversation_id=foreign, limit=10, readable=()
    )
    assert stolen == [], f"another owner's thread MUST NOT be readable: {stolen!r}"

    control = await _history(
        app_conn, owner=_OWNER_B, conversation_id=foreign, limit=10, readable=()
    )
    assert len(control) == 2, "positive control: B reads B's own history"
