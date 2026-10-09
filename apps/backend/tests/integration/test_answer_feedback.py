"""Integration tests: the owner's vote on a turn — written, read back, and bounded.

Spec: answer-feedback (new capability of ``streaming-e-hilo-de-conversacion``)
Spec: conversation-endpoints §el-turno-visible-expone-su-feedback,
  §la-ruta-de-feedback-y-el-stream-siguen-las-reglas-de-las-rutas-propias
Spec: conversation-persistence §la-proyeccion-de-detalle-del-turno-incluye-el-feedback
Design: D6.

Real Postgres, real RLS: the API runs on a ``mobeats_app`` engine, and every
seed and post-hoc read here goes through ``mobeats_app`` with the owner's GUCs —
the superuser owner would bypass both the policy and the column GRANT this
change relies on. The reader's CURRENT readable set is declared per test through
``kb_access`` (``profile.collection_ids``), which is what D8 evaluates.

Run as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_answer_feedback.py

and read the result as ``N passed / 0 skipped`` or not at all.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.ports.auth_port import Claims
from tests.conftest import make_auth_override, make_claims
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

_ORG_ID = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer some.valid.token"}
_PROBLEM_CT = "application/problem+json"


async def _seed_org(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": _ORG_ID, "n": "Feedback Org"},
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


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Direct ``mobeats_app`` connection for seeding and post-hoc assertions."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
def client_factory(app_engine_url: str) -> Iterator[Any]:
    """A ``TestClient`` per claims, sharing one real ``mobeats_app`` engine."""
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    created: list[TestClient] = []

    def _build(claims: Claims | None) -> TestClient:
        from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

        app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
        app.dependency_overrides[get_rbac_service] = RbacService  # the REAL service
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        tc = TestClient(app, raise_server_exceptions=False)
        created.append(tc)
        return tc

    try:
        yield _build
    finally:
        app.dependency_overrides.clear()
        for tc in created:
            tc.close()
        asyncio.run(engine.dispose())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _reader(sub: str, readable: tuple[str, ...] = ()) -> Claims:
    """A Miembro whose CURRENT readable set is ``readable`` and who holds NO capability.

    Zero ``permission_key``: voting your own turn is not a capability
    (``answer-feedback §put-feedback-autoriza-por-propiedad...``), so every
    feedback test runs as the weakest legal subject.
    """
    from mobeats_kb.ports.identity_port import AccessProfile

    claims = make_claims(_ORG_ID, readable, roles=dict.fromkeys(readable, "viewer"), sub=sub)
    object.__setattr__(
        claims,
        "kb_access",
        AccessProfile(is_admin=False, collection_ids=readable, platform_permissions=()),
    )
    return claims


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
                "VALUES (:id, :org, :sub, 'feedback')"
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
    answer: str | None = "an answer",
    provenance: tuple[str, ...] | None = (),
) -> str:
    message_id = str(uuid.uuid4())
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
                "id": message_id,
                "org": _ORG_ID,
                "sub": owner,
                "cid": conversation_id,
                "idx": turn_index,
                "q": f"q{turn_index}",
                "a": answer,
                "prov": None if provenance is None else list(provenance),
            },
        )
    return message_id


async def _vote(
    conn: AsyncConnection, *, owner: str, message_id: str, value: str, comment: str | None
) -> None:
    """Seed a vote directly, as ``mobeats_app`` (the column GRANT allows exactly this)."""
    async with conn.begin():
        await _as(conn, owner)
        await conn.execute(
            sa.text(
                "UPDATE conversation_messages SET feedback_value = :v, feedback_comment = :c, "
                "feedback_updated_at = now() WHERE id = :id"
            ),
            {"v": value, "c": comment, "id": message_id},
        )


async def _stored_vote(
    conn: AsyncConnection, *, owner: str, message_id: str
) -> tuple[str | None, str | None]:
    async with conn.begin():
        await _as(conn, owner)
        row = (
            await conn.execute(
                sa.text(
                    "SELECT feedback_value, feedback_comment FROM conversation_messages "
                    "WHERE id = :id"
                ),
                {"id": message_id},
            )
        ).one()
    return row[0], row[1]


def _walk_keys(value: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(key)
            keys |= _walk_keys(item)
    elif isinstance(value, list):
        for item in value:
            keys |= _walk_keys(item)
    return keys


# ---------------------------------------------------------------------------
# Reading the vote back (unit 1.4)
# ---------------------------------------------------------------------------


async def test_detail_turns_expose_their_feedback(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-endpoints §Scenario: el detalle trae el voto de cada turno visible."""
    owner = f"auth0|detail-feedback-{uuid.uuid4()}"
    conversation_id = await _seed_conversation(app_conn, owner)
    up = await _seed_turn(app_conn, owner=owner, conversation_id=conversation_id, turn_index=0)
    down = await _seed_turn(app_conn, owner=owner, conversation_id=conversation_id, turn_index=1)
    await _seed_turn(app_conn, owner=owner, conversation_id=conversation_id, turn_index=2)
    await _vote(app_conn, owner=owner, message_id=up, value="up", comment=None)
    await _vote(app_conn, owner=owner, message_id=down, value="down", comment="faltó el paso 3")

    resp = client_factory(_reader(owner)).get(f"/conversations/{conversation_id}", headers=_BEARER)

    assert resp.status_code == 200, resp.text
    assert [turn.get("feedback", "<absent>") for turn in resp.json()["turns"]] == [
        {"value": "up", "comment": None},
        {"value": "down", "comment": "faltó el paso 3"},
        None,
    ]
    assert "feedback_updated_at" not in _walk_keys(resp.json()), "the date of a vote is not exposed"


async def test_hidden_turn_projection_nulls_feedback_in_sql(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-persistence §Scenario: un turno oculto no expone su voto.

    The comment of a hidden turn MUST NOT appear in ANY column the statement
    returns: nulled in SQL, not filtered in Python. Asserted on the SQL rows
    themselves and on the HTTP body.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_TURNS_SQL,
    )

    owner = f"auth0|hidden-feedback-{uuid.uuid4()}"
    kept, revoked = str(uuid.uuid4()), str(uuid.uuid4())
    conversation_id = await _seed_conversation(app_conn, owner)
    visible = await _seed_turn(
        app_conn, owner=owner, conversation_id=conversation_id, turn_index=0, provenance=(kept,)
    )
    hidden = await _seed_turn(
        app_conn, owner=owner, conversation_id=conversation_id, turn_index=1, provenance=(revoked,)
    )
    await _vote(app_conn, owner=owner, message_id=visible, value="up", comment=None)
    await _vote(app_conn, owner=owner, message_id=hidden, value="down", comment="SECRETO-MKT")

    async with app_conn.begin():
        await _as(app_conn, owner)
        rows = (
            (
                await app_conn.execute(
                    _LIST_TURNS_SQL,
                    {
                        "conversation_id": conversation_id,
                        "limit": 10,
                        "before": None,
                        "readable": [kept],
                    },
                )
            )
            .mappings()
            .all()
        )
    by_index = {row["turn_index"]: dict(row) for row in rows}
    assert (by_index[1].get("feedback_value"), by_index[1].get("feedback_comment")) == (
        None,
        None,
    ), by_index[1]
    assert by_index[0].get("feedback_value") == "up", (
        "positive control: a visible vote is projected"
    )
    assert not any("SECRETO-MKT" in str(value) for row in rows for value in row.values()), rows

    body = (
        client_factory(_reader(owner, (kept,)))
        .get(f"/conversations/{conversation_id}", headers=_BEARER)
        .json()
    )
    hidden_turn = body["turns"][1]
    assert hidden_turn["hidden"] is True and hidden_turn.get("feedback", "<absent>") is None, (
        hidden_turn
    )
    assert "SECRETO-MKT" not in str(body)


async def test_conversation_list_does_not_expose_feedback(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-endpoints §Scenario: el listado no expone votos."""
    owner = f"auth0|list-feedback-{uuid.uuid4()}"
    conversation_id = await _seed_conversation(app_conn, owner)
    message_id = await _seed_turn(
        app_conn, owner=owner, conversation_id=conversation_id, turn_index=0
    )
    await _vote(app_conn, owner=owner, message_id=message_id, value="down", comment="nope")

    resp = client_factory(_reader(owner)).get("/conversations", headers=_BEARER)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [row["id"] for row in body["conversations"]] == [conversation_id], body
    keys = _walk_keys(body)
    assert not {key for key in keys if key.startswith("feedback")}, keys
    assert "nope" not in str(body)
