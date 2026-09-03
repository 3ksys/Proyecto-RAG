"""Integration tests: ``POST /query`` persists its turn, over real Postgres and real RLS.

Spec: api-endpoints §post-query (MODIFIED)
      query-answering §router-composition-root-set-tenant-guc-antes-de-retrieval (MODIFIED)
Design: Decision 1 (statement order), Decision 2 (the failed turn),
        Decision 3 (the write block), Decision 4 (persistence lives in the router)
Tasks: 6.6, 6.7

Precedents: ``test_conversation_endpoints.py`` (module container + real
``RbacService`` + mocked ``AuthPort`` + a real ``mobeats_app`` sessionmaker) and
``test_query_endpoint.py`` (the fake LLM/embedding/search adapters that let the
real RAG graph run with no model provider and no OpenSearch).

WHY A MOCKED ``AuthPort`` AND THE REAL ``RbacService``
-----------------------------------------------------
The claims are exactly what a verified token would produce, so no JWT machinery
is needed — and this suite needs to VARY ``claims.sub`` between two owners in the
same organization, which is the whole point of the person axis. Authorization
itself stays real: mocking ``RbacService`` too would make the viewer scenario
assert its own mock.

NO CHUNKS ARE SEEDED, ON PURPOSE
--------------------------------
Retrieval quality is not what this file is about — ``test_query_endpoint.py``
already covers it end to end. Here the graph runs the no-context path, which is
the CHEAPEST way to get a real, complete ``uc.execute`` result to persist. The
consequence to keep in mind when reading a failure: ``confidence`` is 0.0 on
this path, and 0.0 is a legitimate value, not a sentinel.

WHAT THIS FILE PROVES THAT THE UNIT FILE CANNOT
-----------------------------------------------
That PostgreSQL accepts the three write statements at all; that the turn is
readable back through the detail endpoint (a real ``jsonb`` round trip); that
RLS actually hides another owner's conversation so the 404 is enforced by the
database rather than by a branch; that the ``turn_index`` aggregate really
numbers 0 then 1; and the ORDER OF SQL STATEMENTS ON THE WIRE, which is
``test_updated_at_touch_is_the_last_statement_of_the_query_transaction``.

``tests/unit/test_query_router_conversation.py`` covers, without Docker: the
``status="ok"`` contract, both confidence fields, the port-call order, the
failed-turn commit-versus-rollback mechanic, the ``DBAPIError`` exclusion, and
the identity fields. Those are decidable without a container and therefore
cannot skip themselves away.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
``tests/support/integration_gate.py`` prints an always-on summary line when
integration tests skip and, with ``KB_REQUIRE_INTEGRATION=1``, turns the skip
into a failure that names every node id. Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_query_persists_turn.py

reporting ``N passed / 0 skipped``, or do not read it as a result at all.

WHAT IS DECLARED UNCOVERED HERE
-------------------------------
The ``turn_index`` RACE. Two concurrent transactions reading the same ``MAX``
is the only way to produce SQLSTATE 23505 on ``UNIQUE (conversation_id,
turn_index)``, and it is NOT reproducible in series: claiming index N makes
``MAX`` equal N, so ``MAX + 1`` is free again. The constraint itself and the
translation to ``ConversationTurnConflictError`` are covered in
``test_conversation_persistence_rls.py`` and in the adapter's unit tests; the
race is left uncovered and said so, rather than faked with two connections and
a ``sleep``.

Also uncovered: that the transaction holds NO real XID during generation. Only
the statement ORDER is asserted (the test named above), which is the observable
proxy. The lock-duration claim itself is an argument about PostgreSQL's
behaviour, not something this suite measures.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy import event as sa_event
from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_search_adapter,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.entities.conversation import ConversationMessage
from mobeats_kb.domain.value_objects.ids import ConversationId, ConversationMessageId, OrgId
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.llm_port import LLMPort
from tests.conftest import make_auth_override, make_claims
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())

# W8: a project_id that is a MEMBER of the token's claims.project_ids (so RBAC
# authorizes it) but is NEVER inserted by `_seed_tenancy` — the row-existence
# gap the fix closes. Deliberately module-level and fixed, same shape as
# `_PROJECT_ID`: only the ROW's absence matters, not per-test uniqueness.
_PHANTOM_PROJECT_ID = str(uuid.uuid4())

# RELI-001: a project that IS a real row in `projects`, but under a
# DIFFERENT org than the caller's. `_PHANTOM_PROJECT_ID` above never exists
# under ANY org, so it can only ever drive the "row absent entirely" branch
# of step 4b's `WHERE id = :project_id AND org_id = :org_id`; this pair
# exists to drive the OTHER branch — "row present under someone else's org".
_FOREIGN_ORG_ID = str(uuid.uuid4())
_FOREIGN_ORG_PROJECT_ID = str(uuid.uuid4())

_OWNER_A = "auth0|query-owner-a"
_OWNER_B = "auth0|query-owner-b"

_BEARER = {"Authorization": "Bearer some.valid.token"}
_PROBLEM_CT = "application/problem+json"

_QUESTION = "What is a suspended chord?"


# ---------------------------------------------------------------------------
# Fake ports — the real RAG graph, no model provider, no OpenSearch
# ---------------------------------------------------------------------------


class _FakeLLM(LLMPort):
    """Answers the intent classification and the generation, both deterministically."""

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return "A suspended chord replaces the third with a second or a fourth."

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        return {"intent": "query", "filters": {}}

    async def stream(self, system: str, messages: list[dict[str, str]], **kwargs: Any):
        yield "A suspended chord replaces the third with a second or a fourth."


class _ExplodingLLM(_FakeLLM):
    """Classifies fine and then FAILS TO GENERATE — the hard-failure path.

    ``generate_tool`` still works, so the query analyzer succeeds and the graph
    reaches the generator; ``generate_with_usage`` inherits the port's default,
    which delegates to ``generate``, so raising here surfaces out of
    ``uc.execute`` as a real exception rather than as ``answer: None``.

    The distinction matters: an ``answer: None`` from the graph is a SOFT
    failure and an ordinary 200. This class produces the HARD one.
    """

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        raise RuntimeError("the model provider is unreachable")


class _NeverCalledLLM(_FakeLLM):
    """Records into ``calls`` and THEN fails on EITHER LLM entry point.

    Unlike ``_ExplodingLLM`` (which classifies fine and fails only at
    generation), this fake asserts on either ``generate_tool`` (intent
    classification) or ``generate`` (final answer), because which one the
    graph reaches first is not established here. Reuses ``_AggregateFakeLLM``'s
    raise idiom (``test_query_endpoint.py:266-289``).

    ``QueryKnowledgeUseCase``'s own docstring places ``query_analyzer`` (an
    LLM tool call) as the graph's FIRST node, strictly BEFORE ``retriever`` —
    so once ``uc.execute()`` runs at all, an ``AssertionError`` raised from
    ``generate_tool`` fires BEFORE retrieval is ever reached, and a spy on
    retrieval alone would see nothing regardless of where a project-existence
    check is placed relative to ``uc.execute()``. The router's own
    ``except Exception`` also parks and reshapes this ``AssertionError`` into
    whatever response the code that runs next produces, so the exception's
    mere existence is not observable from outside the process either.
    Recording the call into ``calls`` BEFORE raising fixes that: it is the
    earliest and only reliable proof that ``uc.execute()`` started running.
    """

    def __init__(self, calls: list[str]) -> None:
        self._calls = calls

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        self._calls.append("generate")
        raise AssertionError("generate() must not be called for a phantom project_id")

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        self._calls.append("generate_tool")
        raise AssertionError("generate_tool() must not be called for a phantom project_id")


class _FakeEmbedding:
    """Duck-typed ``EmbeddingPort`` — a fixed 1024-dim vector, matches no chunk."""

    async def embed(self, text: str, model: str = "bge-m3") -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return Embedding(values=tuple([0.0] * 1024), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Any]:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return [Embedding(values=tuple([0.0] * 1024), model=model) for _ in texts]


class _FakeSearch:
    """Duck-typed ``SearchPort`` — empty lexical results."""

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        pass

    async def delete(self, index_name: str, doc_id: str) -> None:
        pass

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        return 0

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []


# ---------------------------------------------------------------------------
# Container + tenancy
# ---------------------------------------------------------------------------


async def _seed_tenancy(owner_url: str) -> None:
    """One organization and one project.

    NOT optional scaffolding: ``conversations`` carries
    ``FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)``, so a
    ``POST /query`` for a project that does not exist as a ROW fails the FK and
    takes the whole transaction down. The claims alone are not enough.
    """
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": _ORG_ID, "n": "Query Persistence Org"},
        )
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": _PROJECT_ID, "org": _ORG_ID, "n": "Query Persistence Project"},
        )
    await engine.dispose()


async def _seed_foreign_org_project(owner_url: str) -> None:
    """RELI-001 fixture: a second org, with ONE real project row under it alone.

    Same idiom as ``_seed_tenancy`` above: ``orgs``/``projects`` are FORCE ROW
    LEVEL SECURITY, so even the OWNER connection needs
    ``app.current_org_id`` set to the org being written before its own INSERT
    is visible to it. Org and project land in the SAME transaction, both
    under ``_FOREIGN_ORG_ID`` — never under ``_ORG_ID``. A caller's JWT can
    later claim ``_FOREIGN_ORG_PROJECT_ID`` while authenticated for
    ``_ORG_ID``: ``RbacService.authorize`` only checks claim membership,
    never the row's actual org, so that claim alone reaches step 4b's SQL.
    """
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"),
            {"o": _FOREIGN_ORG_ID},
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": _FOREIGN_ORG_ID, "n": "RELI-001 Foreign Org"},
        )
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
            {
                "id": _FOREIGN_ORG_PROJECT_ID,
                "org": _FOREIGN_ORG_ID,
                "n": "RELI-001 Foreign Org Project",
            },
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
        asyncio.run(_seed_tenancy(endpoint.owner_url()))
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
async def two_conns(app_engine_url: str) -> AsyncIterator[tuple[AsyncConnection, AsyncConnection]]:
    """Two INDEPENDENT real connections — genuine cross-connection lock blocking.

    Same fixture ``test_ingest_delete_race.py`` uses for its own two-connection
    interleaves — not reinvented here.
    """
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as c1, engine.connect() as c2:
        yield c1, c2
    await engine.dispose()


def _claims(*, sub: str = _OWNER_A, role: str = "analyst") -> Claims:
    return make_claims(_ORG_ID, (_PROJECT_ID,), roles={_PROJECT_ID: role}, sub=sub)


@pytest.fixture
def client_factory(app_engine_url: str) -> Iterator[Any]:
    """Build a ``TestClient`` for arbitrary claims and an arbitrary LLM fake.

    One real engine per test, disposed in teardown, so a leaked ``SET LOCAL``
    from one test cannot influence the next. The engine is also handed back so
    the statement-order test can attach its listener to the very engine the
    request will run on.
    """
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    created: list[TestClient] = []

    def _build(claims: Claims | None, llm: LLMPort | None = None) -> TestClient:
        model = llm or _FakeLLM()
        app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
        app.dependency_overrides[get_rbac_service] = RbacService  # the REAL service
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        app.dependency_overrides[get_llm_adapter] = lambda: model
        app.dependency_overrides[get_fast_llm_adapter] = lambda: model
        app.dependency_overrides[get_embedding_adapter] = _FakeEmbedding
        app.dependency_overrides[get_search_adapter] = _FakeSearch
        tc = TestClient(app, raise_server_exceptions=False)
        created.append(tc)
        return tc

    _build.engine = engine  # type: ignore[attr-defined]
    try:
        yield _build
    finally:
        app.dependency_overrides.clear()
        for tc in created:
            tc.close()
        asyncio.run(engine.dispose())


# ---------------------------------------------------------------------------
# Seed helpers (raw SQL: an explicit owner is exactly what the adapter forbids)
# ---------------------------------------------------------------------------


async def _seed_conversation(conn: AsyncConnection, *, owner_user_id: str) -> str:
    conversation_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await conn.execute(
        sa.text(
            "INSERT INTO conversations (id, org_id, collection_id, owner_user_id, title) "
            "VALUES (:id, :org, :proj, :sub, :title)"
        ),
        {
            "id": conversation_id,
            "org": _ORG_ID,
            "proj": _PROJECT_ID,
            "sub": owner_user_id,
            "title": "Seeded by the fixture",
        },
    )
    await conn.commit()
    return conversation_id


async def _seed_general_conversation(conn: AsyncConnection, *, owner_user_id: str) -> str:
    """Seed a GENERAL conversation: ``collection_id IS NULL``, ``scope_kind = 'general'``.

    Unit 3.5 is what will make the product create these rows; until then this
    fixture is the only writer, on purpose. The identity-axis move has to be
    verifiable BEFORE the feature that depends on it exists, or it ships blind —
    and measured, that is exactly what nearly happened: six of the seven
    identity predicates had zero coverage of the collection axis.
    """
    conversation_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await conn.execute(
        sa.text(
            "INSERT INTO conversations "
            "(id, org_id, collection_id, owner_user_id, title, scope_kind, area_id) "
            "VALUES (:id, :org, NULL, :sub, :title, 'general', NULL)"
        ),
        {"id": conversation_id, "org": _ORG_ID, "sub": owner_user_id, "title": "General, seeded"},
    )
    await conn.commit()
    return conversation_id


async def _count_rows(conn: AsyncConnection, table: str, owner_user_id: str) -> int:
    """Count a given owner's rows, read as the OWNER so RLS cannot hide the answer.

    Deliberate: a "nothing was written" assertion made under the SAME policy that
    would hide a wrongly-written row proves nothing. The GUCs are set to the owner
    whose rows are being counted, so a row that exists is a row this query sees.
    """
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    result = await conn.execute(
        sa.text(f"SELECT count(*) FROM {table} WHERE owner_user_id = :sub"),  # noqa: S608
        {"sub": owner_user_id},
    )
    row = result.fetchone()
    return int(row[0]) if row is not None else 0


def _post_query(client: TestClient, **body: Any) -> Any:
    payload: dict[str, Any] = {"project_id": _PROJECT_ID, "question": _QUESTION}
    payload.update(body)
    return client.post("/query", json=payload, headers=_BEARER)


# ---------------------------------------------------------------------------
# The 200 contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_post_query_returns_200_with_conversation_and_message_ids(
    client_factory: Any,
) -> None:
    """The extended contract: 200, ``status="ok"``, and two UUID-shaped ids."""
    # A fresh owner per writing test: the container is MODULE scoped, so rows
    # persist across tests and a shared subject would make any later count
    # depend on execution order (which is randomized in this suite).
    client = client_factory(_claims(sub=f"auth0|contract-{uuid.uuid4()}"))

    resp = _post_query(client)

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["status"] == "ok"
    assert "answer" in body
    assert isinstance(body["sources"], list)
    # Parsed rather than regex-matched: the ids MUST be real UUIDs, because the
    # columns they came from are `uuid`.
    uuid.UUID(body["conversation_id"])
    uuid.UUID(body["message_id"])


@pytest.mark.asyncio
async def test_post_query_without_conversation_id_creates_one_and_returns_ids(
    client_factory: Any,
) -> None:
    """No id in -> a conversation is born from this question, listed with one turn.

    There is no ``POST /conversations`` by design (D2), so this is the ONLY way a
    conversation comes into existence — which is also why a conversation can
    never exist with zero turns.
    """
    from mobeats_kb.application.services.conversation_title import derive_title

    owner = f"auth0|creates-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    resp = _post_query(client)
    assert resp.status_code == 200, resp.text
    conversation_id = resp.json()["conversation_id"]

    listed = client.get(f"/projects/{_PROJECT_ID}/conversations", headers=_BEARER)
    assert listed.status_code == 200, listed.text
    conversations = listed.json()["conversations"]
    assert len(conversations) == 1, f"expected exactly one conversation, got {conversations}"
    assert conversations[0]["id"] == conversation_id
    assert conversations[0]["message_count"] == 1
    assert conversations[0]["title"] == derive_title(_QUESTION)


@pytest.mark.asyncio
async def test_post_query_with_conversation_id_appends_turn_to_same_conversation(
    client_factory: Any,
) -> None:
    """A second POST with the same id appends: same conversation, turn_index 0 then 1.

    The indexes are what prove the aggregate works: ``COALESCE(MAX + 1, 0)`` has
    to produce 0 for the first turn and 1 for the second. A dropped aggregate
    would make the second INSERT a silent no-op instead.
    """
    owner = f"auth0|appends-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    first = _post_query(client)
    assert first.status_code == 200, first.text
    conversation_id = first.json()["conversation_id"]
    first_message_id = first.json()["message_id"]

    second = _post_query(client, conversation_id=conversation_id, question="And a seventh chord?")
    assert second.status_code == 200, second.text
    assert second.json()["conversation_id"] == conversation_id
    assert second.json()["message_id"] != first_message_id

    detail = client.get(f"/projects/{_PROJECT_ID}/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    turns = detail.json()["turns"]
    assert [t["turn_index"] for t in turns] == [0, 1], (
        f"turn_index must be server-assigned base 0 then 1; got {turns}"
    )


@pytest.mark.asyncio
async def test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids(
    client_factory: Any,
) -> None:
    """Adding two fields to the response MUST NOT drop either confidence field.

    ``confidence`` is deprecated and still cannot stop being emitted:
    ``api/schemas/query.py`` documents the exact chain by which its absence
    crashes an already-open browser tab, and a frontend test pins it. Both keys
    must be PRESENT and carry the identical value.
    """
    client = client_factory(_claims(sub=f"auth0|confidence-{uuid.uuid4()}"))

    body = _post_query(client).json()

    assert "confidence" in body, f"the deprecated field MUST still be emitted: {body}"
    assert "retrieval_agreement" in body
    assert body["confidence"] == body["retrieval_agreement"], (
        "both fields carry the IDENTICAL value — additive, not a rename"
    )
    assert body["conversation_id"] is not None
    assert body["message_id"] is not None


@pytest.mark.asyncio
async def test_post_query_with_viewer_role_persists_its_own_turn(
    client_factory: Any,
) -> None:
    """A ``viewer`` gets 200 and owns the conversation it just created (D3).

    This is the regression D3 exists to prevent: promoting ``/query`` to a write
    action because it now writes would leave a viewer unable to query at all.
    The row written is the viewer's OWN turn.
    """
    owner = f"auth0|viewer-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner, role="viewer"))

    resp = _post_query(client)

    assert resp.status_code == 200, f"a viewer MUST be able to query: {resp.text}"
    conversation_id = resp.json()["conversation_id"]

    listed = client.get(f"/projects/{_PROJECT_ID}/conversations", headers=_BEARER)
    assert [c["id"] for c in listed.json()["conversations"]] == [conversation_id]


@pytest.mark.asyncio
async def test_post_query_persists_turn_readable_through_detail_endpoint(
    client_factory: Any,
) -> None:
    """The turn is durable and readable back — a real ``jsonb`` round trip.

    Written by ``/query`` with ``json.dumps`` into a ``jsonb`` column, read back
    by the detail endpoint through a different statement. Nothing about that
    round trip is exercised by a mock.
    """
    owner = f"auth0|readback-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    posted = _post_query(client).json()

    detail = client.get(
        f"/projects/{_PROJECT_ID}/conversations/{posted['conversation_id']}",
        headers=_BEARER,
    )
    assert detail.status_code == 200, detail.text
    turns = detail.json()["turns"]
    assert len(turns) == 1
    turn = turns[0]
    assert turn["id"] == posted["message_id"]
    assert turn["question"] == _QUESTION
    assert turn["answer"] == posted["answer"]
    assert turn["confidence"] == posted["confidence"]
    assert turn["retrieval_agreement"] == posted["retrieval_agreement"]
    assert isinstance(turn["sources"], list)


@pytest.mark.asyncio
async def test_derived_title_is_accepted_verbatim_by_the_rename_endpoint(
    client_factory: Any,
) -> None:
    """C2 end to end: the title ``POST /query`` derives is a title ``PATCH`` accepts.

    A 200-character question with no space anywhere is the worst case — the hard
    character cut — and it is a realistic one: a pasted URL. The derived title
    used to come back at ``CONVERSATION_TITLE_MAX_LEN + 1`` characters, so this
    exact round trip answered 422 on a value the server itself had persisted. The
    round trip is not hypothetical either: reading the title and sending it back
    unchanged is what a prefilled rename form does when the user submits without
    shortening.

    Asserted as a ROUND TRIP rather than as a length. The invariant is that the
    two write paths agree about what a valid title is, and no length comparison in
    the unit suite can observe the endpoint's answer.
    """
    owner = f"auth0|derived-title-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    posted = _post_query(client, question="a" * 200)
    assert posted.status_code == 200, posted.text
    conversation_id = posted.json()["conversation_id"]

    detail = client.get(f"/projects/{_PROJECT_ID}/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    derived_title = detail.json()["title"]
    assert derived_title.endswith("…"), (
        f"the fixture must actually exercise truncation, otherwise this test proves nothing about "
        f"the truncation branches; derived {derived_title!r}"
    )

    renamed = client.patch(
        f"/projects/{_PROJECT_ID}/conversations/{conversation_id}",
        json={"title": derived_title},
        headers=_BEARER,
    )
    assert renamed.status_code == 200, (
        f"the server derived a title its own rename endpoint refuses: got "
        f"{renamed.status_code} for {derived_title!r} ({len(derived_title)} characters). "
        f"Body: {renamed.text}"
    )
    assert renamed.json()["title"] == derived_title, (
        f"the round trip changed the title: {derived_title!r} -> {renamed.json()['title']!r}"
    )


# ---------------------------------------------------------------------------
# The invisible conversation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """Owner A posting into B's conversation: 404, and NOTHING is written anywhere.

    Not 403: a 403 would confirm the row exists and turn ``/query`` into an
    existence oracle over other people's conversations. Both owners are in the
    SAME organization, so only the person axis of the policy can produce this
    answer — the org axis alone would let it through.
    """
    b_conversation = await _seed_conversation(app_conn, owner_user_id=_OWNER_B)
    b_turns_before = await _count_rows(app_conn, "conversation_messages", _OWNER_B)
    a_conversations_before = await _count_rows(app_conn, "conversations", _OWNER_A)

    client = client_factory(_claims(sub=_OWNER_A))
    resp = _post_query(client, conversation_id=b_conversation)

    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"
    assert _PROBLEM_CT in resp.headers.get("content-type", "")

    assert await _count_rows(app_conn, "conversations", _OWNER_A) == a_conversations_before, (
        "the rejected request MUST NOT have created a conversation for A"
    )
    assert await _count_rows(app_conn, "conversation_messages", _OWNER_B) == b_turns_before, (
        "B's conversation MUST NOT have gained a turn"
    )


@pytest.mark.asyncio
async def test_post_query_with_phantom_project_id_returns_403_and_writes_nothing(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """A project_id claimed by the token but ABSENT from `projects`: 403, nothing written.

    ``claims.project_ids`` only proves token-time membership (RBAC passes);
    this asserts the row itself must also exist. Only the new-conversation
    branch is exercised: a conversation tied to a phantom project could never
    have been created in the first place, since it would have failed the same
    composite FK at INSERT time — there is no existing-conversation branch to
    test here. Uses the default ``_FakeLLM``: this test is about the
    write-nothing guarantee, not about retrieval/generation ordering
    (``test_phantom_project_id_rejected_before_retrieval_and_llm`` covers that).
    """
    asker = f"auth0|phantom-write-{uuid.uuid4()}"
    claims = make_claims(
        _ORG_ID, (_PHANTOM_PROJECT_ID,), roles={_PHANTOM_PROJECT_ID: "analyst"}, sub=asker
    )
    conversations_before = await _count_rows(app_conn, "conversations", asker)
    turns_before = await _count_rows(app_conn, "conversation_messages", asker)

    client = client_factory(claims)
    resp = _post_query(client, project_id=_PHANTOM_PROJECT_ID)

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert _PROBLEM_CT in resp.headers.get("content-type", "")

    assert await _count_rows(app_conn, "conversations", asker) == conversations_before, (
        "the rejected request MUST NOT have created a conversation"
    )
    assert await _count_rows(app_conn, "conversation_messages", asker) == turns_before, (
        "the rejected request MUST NOT have written a turn"
    )


@pytest.mark.asyncio
async def test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """The 404 lands BEFORE retrieval is paid for — the spy is never invoked.

    This is the load-bearing half of Decision 1's step 4c: resolving the
    conversation early is what makes the rejection cheap. If ``find_own`` moved
    after ``uc.execute``, the answer would still be 404 and the user would still
    have waited for a full generation.
    """
    asker = f"auth0|cheap-404-{uuid.uuid4()}"
    b_conversation = await _seed_conversation(app_conn, owner_user_id=_OWNER_B)
    calls: list[str] = []

    async def _spy_semantic_search(
        self: Any, query_vector: Any, project_id: str, top_k: int = 10
    ) -> list:  # type: ignore[type-arg]
        calls.append("semantic_search")
        return []

    client = client_factory(_claims(sub=asker))
    with patch(
        "mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter"
        ".PgVectorRetrievalAdapter.semantic_search",
        new=_spy_semantic_search,
    ):
        resp = _post_query(client, conversation_id=b_conversation)

    assert resp.status_code == 404, resp.text
    assert calls == [], (
        f"retrieval MUST NOT run for a conversation the caller cannot see; got {calls}"
    )
    assert await _count_rows(app_conn, "conversations", asker) == 0


@pytest.mark.asyncio
async def test_phantom_project_id_rejected_before_retrieval_and_llm(
    client_factory: Any,
) -> None:
    """The 403 lands BEFORE the LLM AND before retrieval — neither fake fires.

    Claims come from ``make_claims`` (not ``_claims()``): the phantom
    project_id must be a MEMBER of ``claims.project_ids`` so RBAC authorizes
    it and only the new row-existence check can produce the 403.

    THE LOAD-BEARING ASSERTION IS ``llm_calls``, checked BEFORE the status
    code and BEFORE the retrieval spy. ``query_analyzer`` (an LLM tool call)
    is the RAG graph's FIRST node, strictly before ``retriever``
    (``QueryKnowledgeUseCase``'s own docstring) — so once ``uc.execute()``
    runs AT ALL, ``_NeverCalledLLM`` raises before retrieval is ever reached,
    which means a ``semantic_search`` spy would read empty EITHER WAY and
    cannot, by itself, tell "the check ran first" apart from "``uc.execute()``
    ran and died at its own first step". ``_NeverCalledLLM`` therefore
    self-reports into ``llm_calls`` BEFORE raising: that is the earliest
    observable proof that the pipeline started at all. The status code
    cannot discriminate either: the router's own ``except Exception`` parks
    this ``AssertionError`` and lets execution continue to the (possibly
    misplaced) project check, which still answers 403 on its own, and
    ``_http_exception_handler`` flattens every 403 body to the same generic
    detail regardless.

    Exercised with AND without ``conversation_id`` (a freshly generated,
    never-seeded UUID for the "with" case — a conversation actually tied to a
    phantom project cannot exist, so there is no real existing-conversation
    row to test against): the check sits before conversation resolution
    entirely, so it MUST gate both branches identically.
    """
    asker = f"auth0|phantom-order-{uuid.uuid4()}"
    claims = make_claims(
        _ORG_ID, (_PHANTOM_PROJECT_ID,), roles={_PHANTOM_PROJECT_ID: "analyst"}, sub=asker
    )

    for extra_body in ({}, {"conversation_id": str(uuid.uuid4())}):
        llm_calls: list[str] = []
        retrieval_calls: list[str] = []
        client = client_factory(claims, llm=_NeverCalledLLM(llm_calls))

        async def _spy_semantic_search(
            self: Any, query_vector: Any, project_id: str, top_k: int = 10
        ) -> list:  # type: ignore[type-arg]
            retrieval_calls.append("semantic_search")
            return []

        with patch(
            "mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter"
            ".PgVectorRetrievalAdapter.semantic_search",
            new=_spy_semantic_search,
        ):
            resp = _post_query(client, project_id=_PHANTOM_PROJECT_ID, **extra_body)

        assert llm_calls == [], (
            f"the LLM MUST NOT be touched for a phantom project_id; got {llm_calls} "
            f"(extra_body={extra_body}) — this is the earliest signal that "
            "uc.execute() ran at all, strictly before retrieval"
        )
        assert retrieval_calls == [], (
            f"retrieval MUST NOT run for a phantom project_id; got {retrieval_calls} "
            f"(extra_body={extra_body})"
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


@pytest.mark.asyncio
async def test_post_query_with_project_id_from_a_different_org_returns_403_and_writes_nothing(
    client_factory: Any,
    app_conn: AsyncConnection,
    pg_container: PostgresEndpoint,
) -> None:
    """RELI-001: a project that REALLY EXISTS, but under a DIFFERENT org, is still 403.

    ``_PHANTOM_PROJECT_ID`` (the two tests above) is NEVER inserted under ANY
    org, so both of them only drive the "row absent entirely" branch of step
    4b's predicate — ``SELECT 1 FROM collections WHERE id = :project_id AND
    org_id = :org_id``. This test is the only one where the row GENUINELY
    EXISTS and is still refused.

    HONEST LIMIT, measured rather than assumed: this test does NOT isolate the
    ``AND org_id = :org_id`` half, and NO black-box test can. ``projects`` runs
    under FORCE ROW LEVEL SECURITY with a policy on
    ``current_setting('app.current_org_id')``, the ``mobeats_app`` role is
    NOBYPASSRLS, and ``set_tenant_guc`` (step 3) has already set that GUC by
    the time step 4b runs — so Postgres re-adds the same restriction whatever
    the SQL text says. Probed directly: the UNQUALIFIED query returns zero rows
    as the caller's org and one row as the owning org, for the same row.
    Dropping the clause therefore leaves this test GREEN and every HTTP
    response byte-identical.

    What this test DOES pin is step 4b as a whole: disabling the check turns it
    red with ``Expected 403, got 500`` — a composite FK violation at the final
    INSERT, which is the exact W8 failure mode the check exists to prevent. Do
    not read its green as evidence that the ``org_id`` clause is unnecessary;
    it is defense in depth, redundant only for as long as the RLS policy on
    ``projects`` stays exactly as it is today.

    The scenario is a forged or stale ``project_ids`` claim: a token for
    ``_ORG_ID`` naming ``_FOREIGN_ORG_PROJECT_ID``, a project seeded (by
    ``_seed_foreign_org_project``) under ``_FOREIGN_ORG_ID`` instead.
    ``RbacService.authorize`` only checks that the id is a MEMBER of
    ``claims.project_ids`` — it never inspects which org the row actually
    belongs to — so this claim alone clears RBAC and reaches step 4b, which
    is exactly the threat the SQL predicate has to catch on its own.

    Uses ``_NeverCalledLLM`` so the write-nothing and llm-never-called
    guarantees are asserted from the SAME request, for the same reason
    ``test_phantom_project_id_rejected_before_retrieval_and_llm`` gives:
    ``query_analyzer`` is the RAG graph's FIRST node, strictly before
    retrieval (``QueryKnowledgeUseCase``'s own docstring), so a
    ``semantic_search`` spy would read empty EITHER WAY and cannot, by
    itself, prove the org check ran before generation — only the LLM fake,
    which self-reports into ``calls`` before raising, is load-bearing here.
    """
    await _seed_foreign_org_project(pg_container.owner_url())
    asker = f"auth0|cross-org-{uuid.uuid4()}"
    claims = make_claims(
        _ORG_ID,
        (_FOREIGN_ORG_PROJECT_ID,),
        roles={_FOREIGN_ORG_PROJECT_ID: "analyst"},
        sub=asker,
    )
    conversations_before = await _count_rows(app_conn, "conversations", asker)
    turns_before = await _count_rows(app_conn, "conversation_messages", asker)
    llm_calls: list[str] = []

    client = client_factory(claims, llm=_NeverCalledLLM(llm_calls))
    resp = _post_query(client, project_id=_FOREIGN_ORG_PROJECT_ID)

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
    assert _PROBLEM_CT in resp.headers.get("content-type", "")
    assert llm_calls == [], (
        f"the LLM MUST NOT be touched for a project id from a different org; got {llm_calls}"
    )
    assert await _count_rows(app_conn, "conversations", asker) == conversations_before, (
        "the rejected request MUST NOT have created a conversation"
    )
    assert await _count_rows(app_conn, "conversation_messages", asker) == turns_before, (
        "the rejected request MUST NOT have written a turn"
    )


@pytest.mark.asyncio
async def test_post_query_with_malformed_conversation_id_returns_422(
    client_factory: Any,
) -> None:
    """A non-UUID ``conversation_id`` is refused at the EDGE, with 422.

    Without the schema validator the value reaches ``WHERE id = :conversation_id``
    against a ``uuid`` column, asyncpg fails to coerce it, and the caller gets a
    500 with a traceback instead of a 422.
    """
    client = client_factory(_claims())

    resp = _post_query(client, conversation_id="not-a-uuid")

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert _PROBLEM_CT in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# The GUC, before any conversation SQL
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_set_tenant_guc_called_before_any_conversation_sql(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """On BOTH paths, the GUCs are armed before the first conversation statement.

    Asserted at the STATEMENT level rather than with a spy on the helper: what
    matters is that PostgreSQL saw ``set_config`` for ``app.current_user_id``
    before it saw any statement naming a conversation table. A read of
    ``conversations`` with the GUCs unset is a read with no person axis at all.
    """
    engine = client_factory.engine
    statements: list[str] = []

    @sa_event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _spy(
        con: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        statements.append(statement)

    try:
        owner = f"auth0|guc-order-{uuid.uuid4()}"
        client = client_factory(_claims(sub=owner))

        # Path 1: no conversation_id (the write block is the first conversation SQL).
        first = _post_query(client)
        assert first.status_code == 200, first.text
        _assert_guc_precedes_conversation_sql(statements)

        # Path 2: with a conversation_id (the resolve is the first conversation SQL).
        statements.clear()
        second = _post_query(client, conversation_id=first.json()["conversation_id"])
        assert second.status_code == 200, second.text
        _assert_guc_precedes_conversation_sql(statements)
    finally:
        sa_event.remove(engine.sync_engine, "before_cursor_execute", _spy)


def _assert_guc_precedes_conversation_sql(statements: list[str]) -> None:
    guc_index = next(
        (i for i, s in enumerate(statements) if "app.current_user_id" in s),
        None,
    )
    assert guc_index is not None, (
        f"app.current_user_id was never set — the person axis was never armed: {statements}"
    )
    first_conversation_sql = next(
        (i for i, s in enumerate(statements) if "conversation" in s.lower()),
        None,
    )
    assert first_conversation_sql is not None, f"no conversation SQL ran at all: {statements}"
    assert guc_index < first_conversation_sql, (
        f"the GUC MUST be set before the first conversation statement; got {statements}"
    )


# ---------------------------------------------------------------------------
# Decision 2 — the failed turn, against a real transaction
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json(
    client_factory: Any,
) -> None:
    """A hard generation failure: the turn SURVIVES with ``answer: null``, response is an error.

    This is the requirement the whole catch-write-exit-reraise dance exists for.
    Re-raising inside ``session.begin()`` would ROLLBACK and the row would
    vanish silently — the exact failure mode that happens today, and the reason
    a visibly failed turn is preferable.

    The turn is read back with a SECOND request, after the first transaction
    committed, so the assertion is about durability rather than about anything
    held in memory.
    """
    owner = f"auth0|failed-turn-{uuid.uuid4()}"
    exploding = client_factory(_claims(sub=owner), _ExplodingLLM())

    failed = _post_query(exploding)

    assert failed.status_code >= 400, (
        f"a failed pipeline MUST NOT answer with a success shape; got "
        f"{failed.status_code}: {failed.text}"
    )
    assert _PROBLEM_CT in failed.headers.get("content-type", ""), (
        "the error MUST be application/problem+json"
    )

    reader = client_factory(_claims(sub=owner))
    listed = reader.get(f"/projects/{_PROJECT_ID}/conversations", headers=_BEARER)
    assert listed.status_code == 200, listed.text
    conversations = listed.json()["conversations"]
    assert len(conversations) == 1, (
        f"the failed turn's conversation MUST have been committed; got {conversations}"
    )
    assert conversations[0]["message_count"] == 1

    detail = reader.get(
        f"/projects/{_PROJECT_ID}/conversations/{conversations[0]['id']}", headers=_BEARER
    )
    turns = detail.json()["turns"]
    assert len(turns) == 1
    assert turns[0]["answer"] is None, (
        f"the failed turn MUST be persisted with answer = NULL; got {turns[0]}"
    )
    assert turns[0]["question"] == _QUESTION, (
        "the question is what makes the failed turn retriable — it must survive"
    )
    assert turns[0]["turn_index"] == 0


@pytest.mark.asyncio
async def test_turn_persistence_failure_is_not_reported_as_saved(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """If the turn cannot be persisted, there is no 200 with ids and no row at all.

    The failure is injected at the repository, which is exactly how the scenario
    is written ("un repositorio de conversación cuya escritura del turno falla").
    What the real database contributes here is the ROLLBACK: the parent INSERT
    that already ran in the same transaction must not survive either.
    """
    owner = f"auth0|write-fails-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    async def _explode(self: Any, message: Any) -> Any:
        raise RuntimeError("the turn could not be written")

    with patch(
        "mobeats_kb.infrastructure.persistence.postgres.conversation_repository"
        ".PostgresConversationRepository.insert_message",
        new=_explode,
    ):
        resp = _post_query(client)

    assert resp.status_code != 200, (
        f"a failed write MUST NOT be reported as saved; got 200: {resp.text}"
    )
    assert await _count_rows(app_conn, "conversations", owner) == 0, (
        "the parent INSERT ran in the same transaction and MUST have rolled back"
    )
    assert await _count_rows(app_conn, "conversation_messages", owner) == 0


# ---------------------------------------------------------------------------
# Task 6.7 — the statement ORDER on the wire
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_updated_at_touch_is_the_last_statement_of_the_query_transaction(
    client_factory: Any,
) -> None:
    """The parent touch is the LAST business statement of the transaction.

    What the touch PRODUCES — a conversation lifted above another — is asserted by
    ``test_a_new_turn_lifts_its_conversation_above_another_in_the_activity_order``
    below. It used to be a coda here, and that coda could not fail (S1/S4): this
    test has one owner with ONE conversation, so ``conversations[0]["id"]`` matched
    under any ordering whatsoever. The claim moved to a test with two
    conversations; this one keeps the assertion it can actually make.

    THE ONLY PLACE THE REAL STATEMENT ORDER IS OBSERVED. The unit suite asserts
    the order of PORT CALLS, which a repository could satisfy while emitting SQL
    in another order; this listener sees what PostgreSQL actually received.

    Why last: the ``UPDATE`` is the only statement here that locks a row other
    sessions can see, so putting it immediately before the COMMIT is what keeps
    that lock window to milliseconds instead of to the whole generation.

    ``BEGIN``/``COMMIT``/``ROLLBACK`` and the three ``set_config`` calls are
    filtered out — they are transaction and session plumbing, not business
    statements, and ``set_config`` in particular runs first by construction.
    """
    owner = f"auth0|touch-last-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    first = _post_query(client)
    assert first.status_code == 200, first.text
    conversation_id = first.json()["conversation_id"]

    engine = client_factory.engine
    statements: list[str] = []

    @sa_event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _spy(
        con: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        statements.append(statement)

    try:
        second = _post_query(
            client, conversation_id=conversation_id, question="And an added ninth?"
        )
        assert second.status_code == 200, second.text
    finally:
        sa_event.remove(engine.sync_engine, "before_cursor_execute", _spy)

    business = [s for s in statements if _is_business_statement(s)]
    assert business, f"no business statement was captured at all: {statements}"
    last = business[-1]
    assert "update conversations" in last.lower(), (
        f"the LAST business statement MUST be the parent touch; it was:\n{last}\n"
        f"full sequence:\n" + "\n".join(business)
    )
    assert "updated_at" in last.lower()


@pytest.mark.asyncio
async def test_a_new_turn_lifts_its_conversation_above_another_in_the_activity_order(
    client_factory: Any,
) -> None:
    """S1/S4 — the PRODUCT effect of the parent touch, with two conversations.

    The touch had no test of what it produces. The coda that looked like one could
    not fail: one owner with a single conversation means index ``[0]`` matches
    under any order. And the only two-conversation re-ordering test in the suite
    (``test_conversation_endpoints.py::test_rename_lifts_conversation_to_top_of_activity_order``)
    covers the RENAME, which moves ``updated_at`` through the trigger on a direct
    UPDATE — a different write path from an INSERT into the child table.

    Two conversations for the same owner, created in order, so the SECOND is on
    top. That starting order is asserted BEFORE the third request: without it the
    final assertion would pass on a list that never moved, which is the exact
    defect this test exists to replace. Then a new turn on the OLDER one must lift
    it above the newer one.

    An INSERT into ``conversation_messages`` does not fire the parent's
    ``BEFORE UPDATE`` trigger, so with the touch removed the parent's
    ``updated_at`` never moves and the order stays as it was.
    """
    owner = f"auth0|touch-reorder-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    def _listed_ids() -> list[str]:
        resp = client.get(f"/projects/{_PROJECT_ID}/conversations", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        return [c["id"] for c in resp.json()["conversations"]]

    older = _post_query(client, question="The older conversation")
    assert older.status_code == 200, older.text
    conversation_a = older.json()["conversation_id"]

    newer = _post_query(client, question="The newer conversation")
    assert newer.status_code == 200, newer.text
    conversation_b = newer.json()["conversation_id"]
    assert conversation_b != conversation_a, (
        "the two requests MUST have created two DIFFERENT conversations, otherwise there is "
        "nothing to re-order"
    )

    assert _listed_ids() == [conversation_b, conversation_a], (
        f"the newer conversation MUST start on top; got {_listed_ids()!r}. Without this the "
        f"assertion below would pass over a list that never moved"
    )

    appended = _post_query(
        client, conversation_id=conversation_a, question="A second turn on the older one"
    )
    assert appended.status_code == 200, appended.text
    assert appended.json()["conversation_id"] == conversation_a

    final_order = _listed_ids()
    assert final_order == [conversation_a, conversation_b], (
        f"a new turn on {conversation_a} MUST lift it above {conversation_b} in the "
        f"activity-ordered list; got {final_order!r}. An unchanged order means the parent touch "
        f"did not move updated_at, and the sidebar would keep showing a stale order forever"
    )


def _is_business_statement(statement: str) -> bool:
    """Filter transaction and session plumbing out of the captured sequence."""
    normalized = statement.strip().lower()
    if not normalized:
        return False
    if normalized.startswith(("begin", "commit", "rollback", "savepoint", "release")):
        return False
    return "set_config" not in normalized


# ---------------------------------------------------------------------------
# conversation-hard-delete, U4 — the /query <-> DELETE race (design D3)
#
# Both interleaves below call the REAL production repository methods
# directly (``find_own``, ``insert_message``, ``delete_own``) over two
# genuinely independent connections, rather than driving the full HTTP
# router: this is the SAME split ``test_ingest_delete_race.py`` already
# draws for its own lock-contention scenarios (repository/use-case level for
# the mechanism, router-level unit tests for the exception-to-status
# mapping — see ``test_query_conflict_and_gone_are_distinguishable`` in
# ``tests/unit/test_query_router_conversation.py`` and
# ``test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409``
# in ``tests/unit/test_rfc7807_handlers.py``). Generation is skipped
# entirely in both helpers below — this pair is about the PERSISTENCE race,
# not the RAG pipeline.
# ---------------------------------------------------------------------------


async def _run_delete_own(
    conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> Any:
    """Mirrors ``api/routers/conversations.py``'s DELETE handler's own call
    to ``delete_own`` — one transaction, the real production adapter."""
    async with conn.begin():
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        repo = PostgresConversationRepository(conn)
        return await repo.delete_own(conversation_id)


async def _run_query_turn(
    conn: AsyncConnection,
    *,
    owner_user_id: str,
    conversation_id: str,
    question: str,
    after_insert: Callable[[], Awaitable[None]] | None = None,
) -> Any:
    """Mirrors ``api/routers/query.py``'s PERSISTENCE slice for a
    PRE-EXISTING conversation: ``find_own`` (no lock) then
    ``insert_message``, in the SAME transaction — the exact statement pair
    the design's interleave scenarios are about.

    ``after_insert``, when given, runs INSIDE the still-open transaction
    right after ``insert_message`` returns — the hook the reverse interleave
    test uses to hold the FK's ``FOR KEY SHARE`` lock open on purpose.
    """
    async with conn.begin():
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        repo = PostgresConversationRepository(conn)
        existing = await repo.find_own(conversation_id)
        assert existing is not None, "setup: the conversation must be visible to its own owner"
        inserted = await repo.insert_message(
            ConversationMessage(
                id=ConversationMessageId.generate(),
                org_id=OrgId(_ORG_ID),
                owner_user_id=owner_user_id,
                conversation_id=ConversationId(conversation_id),
                question=question,
                created_at=datetime.now(UTC),
                answer="a canned answer",
                confidence=0.5,
                retrieval_agreement=0.5,
                sources=(),
                usage=None,
            )
        )
        if after_insert is not None:
            await after_insert()
    return inserted


@pytest.mark.asyncio
async def test_query_persistence_raises_conversation_vanished_when_deleted_during_generation(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    app_conn: AsyncConnection,
) -> None:
    """spec (conversation-endpoints) §Scenario: una conversación borrada durante
    la generación responde 410.

    Two REAL connections, sequential and deterministic — NOT event-based,
    because no lock is at stake here: ``find_own`` never takes one. This
    mirrors ``test_ingest_delete_race.py``'s no-contention scenarios (a)/(b):
    A's probe resolves the conversation, B's delete then runs to COMPLETION
    and commits on a genuinely separate connection, and only THEN does A
    attempt ``insert_message`` — which must violate the composite FK for
    REAL, not merely in a mock.

    The HTTP-level 410 mapping is unit-tested elsewhere (see the module note
    above); this test proves the database mechanism that mapping depends on.
    """
    from mobeats_kb.ports.conversation_repository_port import ConversationVanishedError

    conn_a, conn_b = two_conns
    owner = f"auth0|forward-race-{uuid.uuid4()}"
    conversation_id = await _seed_conversation(app_conn, owner_user_id=owner)

    with pytest.raises(ConversationVanishedError):
        async with conn_a.begin():
            await conn_a.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn_a.execute(
                sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
            )
            repo_a = PostgresConversationRepository(conn_a)

            existing = await repo_a.find_own(conversation_id)
            assert existing is not None, (
                "setup: the probe must see the conversation before the race"
            )

            # B's delete wins the race and FULLY commits, strictly between A's
            # probe and A's insert — on a genuinely separate connection.
            deleted = await _run_delete_own(
                conn_b, owner_user_id=owner, conversation_id=conversation_id
            )
            assert deleted is not None, (
                "setup: B's delete must actually match and remove the conversation"
            )

            await repo_a.insert_message(
                ConversationMessage(
                    id=ConversationMessageId.generate(),
                    org_id=OrgId(_ORG_ID),
                    owner_user_id=owner,
                    conversation_id=ConversationId(conversation_id),
                    question="does the FK really fire?",
                    created_at=datetime.now(UTC),
                    answer="a canned answer",
                    confidence=0.5,
                    retrieval_agreement=0.5,
                    sources=(),
                    usage=None,
                )
            )
    # `pytest.raises` wraps the WHOLE `async with conn_a.begin():` block, so
    # the exception propagated OUT of it — a real ROLLBACK, not a swallowed
    # failure inside a clean commit.

    remaining_turns = await _count_rows(app_conn, "conversation_messages", owner)
    assert remaining_turns == 0, (
        f"no row may survive in either table once the parent vanished mid-generation; "
        f"found {remaining_turns} turns"
    )


@pytest.mark.asyncio
async def test_delete_blocks_until_inflight_query_turn_commits_then_returns_204(
    two_conns: tuple[AsyncConnection, AsyncConnection],
    app_conn: AsyncConnection,
) -> None:
    """spec (conversation-endpoints) §compuerta-de-tres-ejes-con-for-update...:
    the REVERSE interleave from the test above, and the ONE reliable
    executioner for mutation M2 (dropping ``FOR UPDATE`` from the gate).

    An in-flight turn INSERT holds a ``FOR KEY SHARE`` lock on the parent
    (via the composite FK check) while its transaction is still open, and the
    delete's gate MUST genuinely BLOCK on it — real cross-connection lock
    contention, proven the same way ``test_ingest_delete_race.py``'s
    scenarios (c)/(d) prove theirs: an ``asyncio.Event`` fired at the exact
    moment the lock-holding statement has run, a concurrent task that must
    NOT complete within a short timeout, then release and observe the
    correct final ordering.

    WHY THIS TEST, AND NOT THE ONE ABOVE, IS M2's EXECUTIONER: dropping
    ``FOR UPDATE`` does not stop the PARENT delete statement from still
    blocking on the FK lock (a WRITE always respects it) — so the race above
    would still plausibly end in the SAME outcome either way. Here, by the
    time the parent delete unblocks, the CHILD delete has ALREADY run and
    missed the concurrently-committing turn, so the parent delete's own FK
    check then fails (a live child re-appeared) and the caller would get
    409, not 204.
    """
    conn_a, conn_b = two_conns  # a = the in-flight query turn, b = the delete
    owner = f"auth0|reverse-race-{uuid.uuid4()}"
    conversation_id = await _seed_conversation(app_conn, owner_user_id=owner)

    turn_committed_lock_held = asyncio.Event()
    proceed_commit = asyncio.Event()

    async def _hold_lock_after_insert() -> None:
        # Hold conn_a's txn (and the FK's FOR KEY SHARE lock it just took)
        # open until the test has confirmed the delete genuinely blocks.
        turn_committed_lock_held.set()
        await proceed_commit.wait()

    query_task = asyncio.create_task(
        _run_query_turn(
            conn_a,
            owner_user_id=owner,
            conversation_id=conversation_id,
            question="does the gate hold?",
            after_insert=_hold_lock_after_insert,
        )
    )
    delete_task: asyncio.Task[Any] | None = None
    try:
        await asyncio.wait_for(turn_committed_lock_held.wait(), timeout=5)

        delete_task = asyncio.create_task(
            _run_delete_own(conn_b, owner_user_id=owner, conversation_id=conversation_id)
        )
        try:
            # The gate's SELECT ... FOR UPDATE must genuinely BLOCK on the
            # in-flight turn's uncommitted FK lock.
            await asyncio.wait_for(asyncio.shield(delete_task), timeout=0.5)
        except TimeoutError:
            pass
        else:
            pytest.fail(
                "the delete's gate completed WITHOUT waiting for the in-flight "
                "query turn's row lock — FOR UPDATE is not actually blocking on it"
            )

        proceed_commit.set()
        inserted = await asyncio.wait_for(query_task, timeout=5)
        delete_ref = await asyncio.wait_for(delete_task, timeout=5)
    finally:
        proceed_commit.set()
        for t in (query_task, delete_task):
            if t is not None and not t.done():
                t.cancel()

    assert inserted is not None, "the in-flight turn must have committed successfully"
    assert delete_ref is not None, (
        "the delete must have matched and removed the conversation, once unblocked"
    )
    assert delete_ref.turns_deleted == 1, (
        f"the gate must have BLOCKED until the in-flight turn committed, then the "
        f"child delete must have SEEN and removed it — expected 1 turn deleted, got "
        f"{delete_ref.turns_deleted}"
    )

    remaining_turns = await _count_rows(app_conn, "conversation_messages", owner)
    assert remaining_turns == 0, (
        f"the delete must leave zero turns once it finally proceeds; found {remaining_turns}"
    )


@pytest.mark.asyncio
async def test_post_query_appends_a_turn_to_a_general_conversation_with_null_collection(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """A General conversation stays continuable: ``find_own`` and ``touch`` match on ``id`` alone.

    These are two of the SIX identity predicates measured to have ZERO coverage
    of the collection axis, and they are the two ``/query`` owns. Under the
    ``(id, collection_id)`` pair neither could ever match a row whose
    ``collection_id`` is NULL — ``collection_id = :cid`` against NULL is NULL,
    never true — so a General conversation answered 404 to its own owner on the
    very next question, after having been created successfully.

    The ``updated_at`` assertion is not decoration: ``touch`` is a SEPARATE
    statement with its own copy of the predicate, and an INSERT into the child
    does not fire the parent's trigger. Without it, a ``touch`` that silently
    matched nothing would leave this test green while the activity ordering
    quietly stopped working for every General conversation.
    """
    owner = f"auth0|general-continue-{uuid.uuid4()}"
    conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)

    async def _updated_at() -> Any:
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
        )
        return (
            await app_conn.execute(
                sa.text("SELECT updated_at FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).scalar_one()

    before = await _updated_at()

    client = client_factory(_claims(sub=owner))
    resp = _post_query(client, conversation_id=conversation_id)

    assert resp.status_code == 200, (
        "a General conversation MUST stay continuable by its own owner; "
        f"got {resp.status_code}: {resp.text}"
    )
    assert resp.json()["conversation_id"] == conversation_id, (
        "the turn MUST land on the SAME conversation, not on a freshly created one"
    )

    turns = await _count_rows(app_conn, "conversation_messages", owner)
    assert turns == 1, f"exactly one turn MUST have been stored; found {turns}"

    after = await _updated_at()
    assert after > before, (
        "the activity touch MUST have matched the General row too — an INSERT into the "
        f"child does not fire the parent trigger; before={before} after={after}"
    )
