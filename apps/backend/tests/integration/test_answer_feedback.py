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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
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


# ---------------------------------------------------------------------------
# PUT .../messages/{mid}/feedback (units 1.3 and 1.5)
# ---------------------------------------------------------------------------


def _feedback_path(conversation_id: str, message_id: str) -> str:
    return f"/conversations/{conversation_id}/messages/{message_id}/feedback"


def _put(client: Any, conversation_id: str, message_id: str, body: dict[str, Any]) -> Any:
    return client.put(_feedback_path(conversation_id, message_id), json=body, headers=_BEARER)


def _discriminating(resp: Any) -> tuple[int, str, dict[str, Any]]:
    """Status, content type and the problem body WITHOUT ``instance`` (the request path)."""
    body = dict(resp.json())
    body.pop("instance", None)
    return resp.status_code, resp.headers.get("content-type", ""), body


async def _own_turn(app_conn: AsyncConnection, owner: str, **turn: Any) -> tuple[str, str]:
    conversation_id = await _seed_conversation(app_conn, owner)
    message_id = await _seed_turn(
        app_conn, owner=owner, conversation_id=conversation_id, turn_index=0, **turn
    )
    return conversation_id, message_id


def _activity_order(client: Any) -> list[str]:
    resp = client.get("/conversations", headers=_BEARER)
    assert resp.status_code == 200, resp.text
    return [row["id"] for row in resp.json()["conversations"]]


async def test_put_feedback_down_with_comment_returns_the_persisted_state(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: votar down con comentario devuelve lo persistido.

    Exactly ``{message_id, value, comment}`` and nothing else, matching the
    row. Repeating the same body is idempotent: same response, same row.
    """
    owner = f"auth0|put-down-{uuid.uuid4()}"
    conversation_id, message_id = await _own_turn(app_conn, owner)
    client = client_factory(_reader(owner))

    first = _put(client, conversation_id, message_id, {"value": "down", "comment": "incompleta"})
    again = _put(client, conversation_id, message_id, {"value": "down", "comment": "incompleta"})

    expected = {"message_id": message_id, "value": "down", "comment": "incompleta"}
    assert first.status_code == 200, first.text
    assert first.json() == expected
    assert again.status_code == 200 and again.json() == expected, again.text
    assert await _stored_vote(app_conn, owner=owner, message_id=message_id) == (
        "down",
        "incompleta",
    )


async def test_a_subject_with_no_content_capability_can_vote_their_own_turn(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: un sujeto sin capacidades de contenido puede votar lo suyo.

    ``_reader`` has ZERO ``permission_key`` and an EMPTY readable set: voting
    your own visible turn is not a capability, so it is 200, never 403.
    """
    owner = f"auth0|no-capability-{uuid.uuid4()}"
    conversation_id, message_id = await _own_turn(app_conn, owner)

    resp = _put(client_factory(_reader(owner, ())), conversation_id, message_id, {"value": "up"})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message_id": message_id, "value": "up", "comment": None}


async def test_switching_to_up_clears_a_previous_down_comment(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: up después de down con comentario borra el comentario."""
    owner = f"auth0|switch-up-{uuid.uuid4()}"
    conversation_id, message_id = await _own_turn(app_conn, owner)
    await _vote(app_conn, owner=owner, message_id=message_id, value="down", comment="faltó")

    resp = _put(client_factory(_reader(owner)), conversation_id, message_id, {"value": "up"})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message_id": message_id, "value": "up", "comment": None}
    assert await _stored_vote(app_conn, owner=owner, message_id=message_id) == ("up", None)


async def test_null_value_clears_vote_and_comment(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: value null borra voto y comentario."""
    owner = f"auth0|clear-{uuid.uuid4()}"
    conversation_id, message_id = await _own_turn(app_conn, owner)
    await _vote(app_conn, owner=owner, message_id=message_id, value="down", comment="faltó")

    resp = _put(client_factory(_reader(owner)), conversation_id, message_id, {"value": None})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"message_id": message_id, "value": None, "comment": None}
    assert await _stored_vote(app_conn, owner=owner, message_id=message_id) == (None, None)
    async with app_conn.begin():
        await _as(app_conn, owner)
        stamped = (
            await app_conn.execute(
                sa.text("SELECT feedback_updated_at FROM conversation_messages WHERE id = :id"),
                {"id": message_id},
            )
        ).scalar_one()
    assert stamped is None, "a cleared vote has no date either"


async def test_invalid_feedback_bodies_are_422_and_write_nothing(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: un comentario con up es 422 y no escribe."""
    owner = f"auth0|invalid-{uuid.uuid4()}"
    conversation_id, message_id = await _own_turn(app_conn, owner)
    client = client_factory(_reader(owner))

    for body in (
        {"value": "up", "comment": "x"},
        {"value": None, "comment": "x"},
        {"value": "down", "comment": "x" * 1001},
        {"value": "down", "comment": ""},
        {"value": "meh"},
        {"comment": "x"},
    ):
        resp = _put(client, conversation_id, message_id, body)
        assert resp.status_code == 422, f"{body!r} -> {resp.status_code}: {resp.text}"
        assert _PROBLEM_CT in resp.headers.get("content-type", ""), body

    assert await _stored_vote(app_conn, owner=owner, message_id=message_id) == (None, None)
    control = _put(client, conversation_id, message_id, {"value": "down", "comment": "x" * 1000})
    assert control.status_code == 200, f"positive control: 1000 chars is legal: {control.text}"


async def test_feedback_on_a_d8_hidden_turn_is_404_and_writes_nothing(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: un turno oculto por D8 no acepta voto (fuga por feedback).

    Frontera de seguridad (mutation target: ``_visible_turn`` in the UPDATE).
    The same PUT answers 200 once the grant is back, so the 404 is the
    visibility predicate and not a missing route.
    """
    owner = f"auth0|d8-hidden-{uuid.uuid4()}"
    tec_c = str(uuid.uuid4())
    conversation_id, message_id = await _own_turn(app_conn, owner, provenance=(tec_c,))
    body = {"value": "down", "comment": "x"}

    hidden = _put(client_factory(_reader(owner, ())), conversation_id, message_id, body)

    assert hidden.status_code == 404, hidden.text
    assert _PROBLEM_CT in hidden.headers.get("content-type", "")
    assert "comment" not in hidden.json(), "a 404 MUST NOT echo any turn state"
    assert await _stored_vote(app_conn, owner=owner, message_id=message_id) == (None, None)

    regained = _put(client_factory(_reader(owner, (tec_c,))), conversation_id, message_id, body)
    assert regained.status_code == 200, (
        f"with the grant back the same PUT is legal: {regained.text}"
    )


async def test_feedback_on_another_users_message_is_404_via_rls(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: el turno de otro usuario es 404 por RLS."""
    owner_a = f"auth0|rls-a-{uuid.uuid4()}"
    owner_b = f"auth0|rls-b-{uuid.uuid4()}"
    conversation_b, message_b = await _own_turn(app_conn, owner_b)
    await _vote(app_conn, owner=owner_b, message_id=message_b, value="up", comment=None)

    resp = _put(client_factory(_reader(owner_a)), conversation_b, message_b, {"value": "down"})

    assert resp.status_code == 404, resp.text
    assert await _stored_vote(app_conn, owner=owner_b, message_id=message_b) == ("up", None)
    control = _put(client_factory(_reader(owner_b)), conversation_b, message_b, {"value": "down"})
    assert control.status_code == 200, f"positive control: B votes B's own turn: {control.text}"


async def test_feedback_on_a_failed_turn_is_404(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: un turno fallido no acepta voto.

    Mutation target: ``answer IS NOT NULL``. The failed turn cites nothing
    (``'{}'``), so it is VISIBLE under D8 — only the answer condition refuses
    it. The sibling answered turn of the same conversation is the control.
    """
    owner = f"auth0|failed-{uuid.uuid4()}"
    conversation_id = await _seed_conversation(app_conn, owner)
    answered = await _seed_turn(
        app_conn, owner=owner, conversation_id=conversation_id, turn_index=0
    )
    failed = await _seed_turn(
        app_conn, owner=owner, conversation_id=conversation_id, turn_index=1, answer=None
    )
    client = client_factory(_reader(owner))

    resp = _put(client, conversation_id, failed, {"value": "up"})

    assert resp.status_code == 404, resp.text
    assert await _stored_vote(app_conn, owner=owner, message_id=failed) == (None, None)
    assert _put(client, conversation_id, answered, {"value": "up"}).status_code == 200


async def test_feedback_with_a_message_of_another_conversation_is_404(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: un message_id de otra conversación propia es 404.

    Mutation target: ``conversation_id`` in the UPDATE's WHERE — with ``id``
    alone this PUT would vote C2's turn through C1's path.
    """
    owner = f"auth0|cross-conversation-{uuid.uuid4()}"
    c1, _m1 = await _own_turn(app_conn, owner)
    c2, m2 = await _own_turn(app_conn, owner)
    client = client_factory(_reader(owner))

    resp = _put(client, c1, m2, {"value": "up"})

    assert resp.status_code == 404, resp.text
    assert await _stored_vote(app_conn, owner=owner, message_id=m2) == (None, None)
    assert _put(client, c2, m2, {"value": "up"}).status_code == 200, "control: the right path"


async def test_unvotable_turn_cases_are_indistinguishable_404s(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: oculto, ajeno, inexistente y fallido son indistinguibles.

    Same status, same content type and the same problem body except
    ``instance`` (the request path, non-discriminating). A malformed id joins
    the same 404, so the path never becomes a shape oracle.
    """
    owner = f"auth0|indistinguishable-{uuid.uuid4()}"
    other = f"auth0|indistinguishable-other-{uuid.uuid4()}"
    hidden_c, hidden_m = await _own_turn(app_conn, owner, provenance=(str(uuid.uuid4()),))
    failed_c, failed_m = await _own_turn(app_conn, owner, answer=None)
    foreign_c, foreign_m = await _own_turn(app_conn, other)
    c1, c1_m = await _own_turn(app_conn, owner)
    _c2, misplaced_m = await _own_turn(app_conn, owner)
    client = client_factory(_reader(owner))

    cases = {
        "hidden": (hidden_c, hidden_m),
        "failed": (failed_c, failed_m),
        "foreign": (foreign_c, foreign_m),
        "unknown": (c1, str(uuid.uuid4())),
        "misplaced": (c1, misplaced_m),
        "unknown conversation": (str(uuid.uuid4()), str(uuid.uuid4())),
        "malformed message id": (c1, "not-a-uuid"),
        "malformed conversation id": ("not-a-uuid", misplaced_m),
    }
    shapes = {
        name: _discriminating(_put(client, cid, mid, {"value": "up"}))
        for name, (cid, mid) in cases.items()
    }

    reference = shapes["hidden"]
    assert reference[0] == 404 and _PROBLEM_CT in reference[1], reference
    different = {name: shape for name, shape in shapes.items() if shape != reference}
    assert not different, f"every unvotable case MUST look the same; these differ: {different!r}"
    control = _put(client, c1, c1_m, {"value": "up"})
    assert control.status_code == 200, f"positive control: an own visible turn: {control.text}"


async def test_voting_does_not_touch_conversation_updated_at(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: updated_at queda intacto tras votar.

    Vote, change the vote and clear it: ``conversations.updated_at`` is the
    same value and the activity order of ``GET /conversations`` does not move.
    """
    owner = f"auth0|no-touch-{uuid.uuid4()}"
    older, older_m = await _own_turn(app_conn, owner)
    newer, _ = await _own_turn(app_conn, owner)
    client = client_factory(_reader(owner))

    async def _updated_at() -> Any:
        async with app_conn.begin():
            await _as(app_conn, owner)
            return (
                await app_conn.execute(
                    sa.text("SELECT updated_at FROM conversations WHERE id = :id"), {"id": older}
                )
            ).scalar_one()

    before = await _updated_at()
    order_before = _activity_order(client)
    for body in ({"value": "down", "comment": "x"}, {"value": "up"}, {"value": None}):
        assert _put(client, older, older_m, body).status_code == 200, body

    assert await _updated_at() == before, "voting is not activity: updated_at MUST NOT move"
    order_after = _activity_order(client)
    assert order_before == order_after == [newer, older], (order_before, order_after)


async def test_feedback_is_read_back_in_the_conversation_detail(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: el voto sobrevive a releer la conversación."""
    owner = f"auth0|read-back-{uuid.uuid4()}"
    conversation_id, message_id = await _own_turn(app_conn, owner)
    client = client_factory(_reader(owner))

    put = _put(client, conversation_id, message_id, {"value": "down", "comment": "faltó"})
    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)

    assert put.status_code == 200, put.text
    assert detail.json()["turns"][0]["feedback"] == {"value": "down", "comment": "faltó"}
