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
import contextlib
import json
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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())

# THE FOUR AREAS THIS SUITE NEEDS, AND WHY EACH ONE EXISTS (PR3c unidad 3.5)
# ---------------------------------------------------------------------------
# The authorization axis is the SCOPE now, so the interesting cases are no
# longer "row present / row absent" but "present in the resolved access map /
# absent from it", crossed with "is a real `areas` row / is not".
#
#   `_AREA_ID`         granted, real row, resolves to {_PROJECT_ID}. The happy
#                      path, and the only one that can reach the `conversations`
#                      INSERT — `area_id` carries a composite FK to
#                      `areas (id, org_id)`, so an area-scoped row REQUIRES a
#                      real area.
#   `_EMPTY_AREA_ID`   granted, real row, resolves to (). The control that an
#                      `if not` collapses: a granted area whose sensitivity
#                      classifies no folder is a LEGITIMATE scope that answers
#                      200 with 0 chunks, never 403.
#   `_FOREIGN_AREA_ID` a real `areas` row the subject has NO grant on. The
#                      "ajena" arm of the 403.
#   `_PHANTOM_AREA_ID` never inserted under any org. The "fantasma" arm.
#
# The last two MUST be indistinguishable from outside: a distinguishable answer
# would turn the endpoint into an existence oracle over areas.
_AREA_ID = str(uuid.uuid4())
_EMPTY_AREA_ID = str(uuid.uuid4())
_FOREIGN_AREA_ID = str(uuid.uuid4())
_PHANTOM_AREA_ID = str(uuid.uuid4())

# A collection the caller CANNOT read, used only to prove that a `project_id`
# smuggled into the body has no effect at all. It is never seeded and never
# granted: if the endpoint still read the field, the request would either widen
# or narrow, and both are observable.
_UNREACHABLE_COLLECTION_ID = str(uuid.uuid4())

# THE FOLDER CATALOG (consulta-multi-area-coleccion B3a). Three real areas whose
# folders are real collections classified by (area, sensitivity) -- the
# `collections_area_sensitivity_uq` bijection a selection is resolved through --
# each with ONE chunk whose `source_url` names its folder, so "which folders did
# the retrieval read" is observable in the response's `sources` and not only
# through a spy. The chunks share the fake embedding's vector, so every chunk in
# the authorized set is retrieved. Nothing outside these tests grants them.
_TEC = str(uuid.uuid4())  # Tecnologia: P, R, C
_MKT = str(uuid.uuid4())  # Marketing: C
_VEN = str(uuid.uuid4())  # Ventas: P
_P, _R, _C = "publico_interno", "restringido", "confidencial"
_FOLDER_COLLECTIONS: dict[tuple[str, str], str] = {
    (_TEC, _P): str(uuid.uuid4()),
    (_TEC, _R): str(uuid.uuid4()),
    (_TEC, _C): str(uuid.uuid4()),
    (_MKT, _C): str(uuid.uuid4()),
    (_VEN, _P): str(uuid.uuid4()),
}
_AREA_LABEL = {_TEC: "tecnologia", _MKT: "marketing", _VEN: "ventas"}


def _folder_url(area_id: str, level: str) -> str:
    return f"kb://{_AREA_LABEL[area_id]}/{level}"


def _unit_vector() -> list[float]:
    vector = [0.0] * 1024
    vector[0] = 1.0
    return vector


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
        raise AssertionError("generate() must not be called for an unreachable scope")

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        self._calls.append("generate_tool")
        raise AssertionError("generate_tool() must not be called for an unreachable scope")


class _FakeEmbedding:
    """Duck-typed ``EmbeddingPort`` — a fixed unit vector, the one the catalog's chunks carry.

    Only the folder catalog has chunks, and only the B3a tests grant it, so for
    every other test in this file the retrieval still returns zero chunks.
    """

    async def embed(self, text: str, model: str = "bge-m3") -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return Embedding(values=tuple(_unit_vector()), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Any]:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return [Embedding(values=tuple(_unit_vector()), model=model) for _ in texts]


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
    """One organization, one collection, and THREE real areas.

    NOT optional scaffolding, on both axes and for the same reason:
    ``conversations`` carries ``FOREIGN KEY (collection_id, org_id)`` AND, since
    the MVP1 access migration, ``FOREIGN KEY (area_id, org_id) REFERENCES
    areas (id, org_id)``. A conversation scoped to an area that is not a ROW
    fails the FK and takes the whole transaction down, so the resolved access
    map alone is not enough.

    ``_PHANTOM_AREA_ID`` is deliberately NOT seeded: it is the arm of the 403
    where the id is not a row at all, and seeding it would silently turn that
    test into a duplicate of the "ajena" one.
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
        for area_id, name in (
            (_AREA_ID, "Granted Area"),
            (_EMPTY_AREA_ID, "Granted But Empty Area"),
            (_FOREIGN_AREA_ID, "Real But Not Granted Area"),
        ):
            await conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": area_id, "org": _ORG_ID, "n": name},
            )
        for area_id, label in _AREA_LABEL.items():
            await conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": area_id, "org": _ORG_ID, "n": f"Catalog {label}"},
            )
        vector = "[" + ",".join(repr(v) for v in _unit_vector()) + "]"
        for (area_id, level), collection_id in _FOLDER_COLLECTIONS.items():
            source_id = str(uuid.uuid4())
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
                    "VALUES (:id, :org, :n, :area, :level)"
                ),
                {
                    "id": collection_id,
                    "org": _ORG_ID,
                    "n": f"{_AREA_LABEL[area_id]}/{level}",
                    "area": area_id,
                    "level": level,
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
                    "VALUES (:id, :org, :col, :n, 'manual')"
                ),
                {"id": source_id, "org": _ORG_ID, "col": collection_id, "n": f"src {level}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO chunks "
                    "(id, org_id, collection_id, source_id, text, source_type, source_url, "
                    "chunk_index, language, version, embedding) "
                    "VALUES (:id, :org, :col, :src, :text, 'manual', :url, 0, 'en', 1, "
                    "CAST(:emb AS vector))"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": _ORG_ID,
                    "col": collection_id,
                    "src": source_id,
                    "text": f"Content of {_folder_url(area_id, level)}",
                    "url": _folder_url(area_id, level),
                    "emb": vector,
                },
            )
    await engine.dispose()


# `_seed_foreign_org_project` LIVED HERE and is retired with the check it fed
# (PR3c unidad 3.5). It seeded a real collection under a DIFFERENT org so a
# forged `claims.project_ids` could reach step 4b's
# `SELECT 1 FROM collections WHERE id = :project_id AND org_id = :org_id` on its
# "row present under somebody else's org" branch.
#
# There is no such branch any more. The axis no longer comes from the token, so
# there is no token value left to verify: `AccessProfile` is resolved against
# the database on every request, and an area that is not in the resolved map is
# refused with 403 in the dependency, before the transaction opens. The
# "existe pero no es tuya" case is now `_FOREIGN_AREA_ID`, and
# `test_post_query_with_phantom_area_id_returns_403_and_writes_nothing`
# asserts it answers IDENTICALLY to the phantom one -- which is a stronger
# statement than the retired test made, because it pins the non-oracle
# property rather than just the status code.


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


def _access_profile(*, role: str, area_collection_ids: Any = None) -> Any:
    """The ``AccessProfile`` the database would have resolved for this subject.

    DECLARED EXPLICITLY (``kb_access``) RATHER THAN TRANSLATED FROM THE OLD ROLE.
    ``tests/conftest.py``'s ``_legacy_access_profile`` can only produce
    ``collection_ids`` -- it has no way to express ``area_collection_ids``, and
    that map is the whole input to ``authorize_scope``. ``kb_access`` wins over
    the translation by design (see its docstring): the translation exists so
    dozens of older tests keep working, not to beat a test that says which
    subject it means.

    The role still decides the PLATFORM permissions, because this suite also
    drives the conversation routes, and collapsing a read-only subject into a
    fully-permissioned one would turn the D3 regression test green for the
    wrong reason.

    Resolving the access profile itself is NOT what this file covers --
    ``test_mvp1_access_model.py`` and the identity-provisioning suite own that.
    What is exercised here for real is everything downstream of it: the
    dependency's 403, the FK on ``areas``, RLS, and the rows that land.
    """
    from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS
    from mobeats_kb.ports.identity_port import AccessProfile

    resolved = (
        area_collection_ids
        if area_collection_ids is not None
        else {_AREA_ID: (_PROJECT_ID,), _EMPTY_AREA_ID: ()}
    )
    return AccessProfile(
        is_admin=False,
        collection_ids=tuple(sorted({cid for ids in resolved.values() for cid in ids})),
        platform_permissions=() if role == "viewer" else PLATFORM_PERMISSION_KEYS,
        area_collection_ids=resolved,
    )


def _claims(
    *, sub: str = _OWNER_A, role: str = "analyst", area_collection_ids: Any = None
) -> Claims:
    """A verified identity PLUS the access profile the request will authorize on.

    ``project_ids``/``roles`` are still populated because ``Claims`` still
    carries them as a passthrough of the token, but nothing authorizes on them
    any more -- ``kb_access`` below is what ``require()`` and ``require_scope()``
    actually read.
    """
    claims = make_claims(_ORG_ID, (_PROJECT_ID,), roles={_PROJECT_ID: role}, sub=sub)
    object.__setattr__(
        claims, "kb_access", _access_profile(role=role, area_collection_ids=area_collection_ids)
    )
    return claims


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
            "INSERT INTO conversations (id, org_id, owner_user_id, title) "
            "VALUES (:id, :org, :sub, :title)"
        ),
        {
            "id": conversation_id,
            "org": _ORG_ID,
            "sub": owner_user_id,
            "title": "Seeded by the fixture",
        },
    )
    await conn.commit()
    return conversation_id


async def _seed_general_conversation(conn: AsyncConnection, *, owner_user_id: str) -> str:
    """Seed a GENERAL conversation: ``scope_kind = 'general'`` and no scope entries.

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
            "(id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :sub, :title, 'general')"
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


def _entry(area_id: str, *levels: str) -> dict[str, Any]:
    """One wire entry: no levels = the whole area (dynamic, P2)."""
    return {"area_id": area_id, "sensitivities": list(levels) if levels else None}


def _post_query(client: TestClient, *, area_id: str | None = _AREA_ID, **body: Any) -> Any:
    """POST a body that DECLARES ITS SCOPE in the selection contract (design D2).

    ``area_id`` is the shorthand most tests here need: a ONE-ENTRY selection of
    that whole area -- the richer of the two legal shapes, the one that writes a
    ``conversation_scope_entries`` row and therefore exercises its composite FK
    on ``areas``, and the one a degenerate handler that 403s every selection
    would break. ``area_id=None`` sends General. ``entries=[...]`` (or any other
    key) in ``body`` overrides the payload verbatim.

    ``area_id`` itself left the wire with this change: it is never sent at the
    top level, and ``project_id`` is GONE too.
    """
    payload: dict[str, Any] = {"question": _QUESTION}
    if area_id is None:
        payload["scope_kind"] = "general"
    else:
        payload["scope_kind"] = "selection"
        payload["entries"] = [_entry(area_id)]
    payload.update(body)
    return client.post("/query", json=payload, headers=_BEARER)


def _list_own(client: TestClient) -> Any:
    """The PERSON-scoped listing -- the only one that can see what ``/query`` writes.

    ``/query`` creates rows with ``collection_id IS NULL`` (an area spans N
    folders, so there is no honest single collection to name), and
    ``GET /projects/{id}/conversations`` filtered by that column, so asking the
    nested route for a conversation ``/query`` had just created returned an
    empty list. A3.4 finished the job: that route is RETIRED and the collection
    filter with it, because a predicate that can only ever match legacy rows is
    structure ageing towards zero. This helper is the only listing left.
    """
    resp = client.get("/conversations", headers=_BEARER)
    assert resp.status_code == 200, resp.text
    return resp.json()["conversations"]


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

    conversations = _list_own(client)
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

    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)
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

    assert [c["id"] for c in _list_own(client)] == [conversation_id]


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
        f"/conversations/{posted['conversation_id']}",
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

    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    derived_title = detail.json()["title"]
    assert derived_title.endswith("…"), (
        f"the fixture must actually exercise truncation, otherwise this test proves nothing about "
        f"the truncation branches; derived {derived_title!r}"
    )

    renamed = client.patch(
        f"/conversations/{conversation_id}",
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
async def test_post_query_with_phantom_area_id_returns_403_and_writes_nothing(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """An area absent from the resolved map: 403, nothing written, and NO ORACLE.

    Reapuntado desde ``..._with_phantom_project_id_...``. What that test pinned
    was never "a row of ``projects`` exists"; it was that an UNREACHABLE SCOPE is
    refused with 403 and leaves no trace written, and that property survives the
    change of axis intact.

    THE TWO ARMS ARE RUN IN THE SAME TEST AND COMPARED BYTE FOR BYTE, and that
    comparison is the load-bearing part. ``_PHANTOM_AREA_ID`` is not a row of
    ``areas`` at all; ``_FOREIGN_AREA_ID`` IS a real row the subject simply has
    no grant on. If the endpoint answered them differently -- a different status,
    a different body, any field that distinguishes them -- it would be an
    existence oracle over other organizations' areas. Asserting the two
    separately would let that difference exist unnoticed.

    Only the new-conversation branch is exercised, for the same reason as before:
    a conversation scoped to an area that is not a row could not have been
    created, since ``area_id`` carries a composite FK to ``areas``.
    """
    asker = f"auth0|phantom-write-{uuid.uuid4()}"
    conversations_before = await _count_rows(app_conn, "conversations", asker)
    turns_before = await _count_rows(app_conn, "conversation_messages", asker)

    client = client_factory(_claims(sub=asker))
    phantom = _post_query(client, area_id=_PHANTOM_AREA_ID)
    foreign = _post_query(client, area_id=_FOREIGN_AREA_ID)

    assert phantom.status_code == 403, f"Expected 403, got {phantom.status_code}: {phantom.text}"
    assert _PROBLEM_CT in phantom.headers.get("content-type", "")
    assert foreign.status_code == phantom.status_code, (
        "an area that IS a row but is not granted MUST be indistinguishable from one that is "
        f"not a row at all; got {foreign.status_code} vs {phantom.status_code}"
    )
    assert foreign.json() == phantom.json(), (
        "the two 403 bodies MUST be identical -- any field that tells them apart makes the "
        f"endpoint an existence oracle over areas; phantom={phantom.json()} foreign={foreign.json()}"
    )

    assert await _count_rows(app_conn, "conversations", asker) == conversations_before, (
        "the rejected requests MUST NOT have created a conversation"
    )
    assert await _count_rows(app_conn, "conversation_messages", asker) == turns_before, (
        "the rejected requests MUST NOT have written a turn"
    )


@pytest.mark.asyncio
async def test_query_on_unauthorized_area_is_forbidden(
    client_factory: Any,
) -> None:
    """spec ``general-query-scope`` §pedir un area sin acceso es 403, no un resultado vacio.

    THE DISTINCTION IS 403 VERSUS AN EMPTY 200, and it is not cosmetic. An empty
    result would tell the caller "that area has nothing for you", which is a
    statement about the AREA; 403 says "you cannot ask about that area", which is
    a statement about the CALLER. Answering empty would also make an area the
    subject has no grant on indistinguishable from a granted one that classifies
    no folder -- and ``general-query-scope`` declares those two distinct and
    forbids collapsing them (the granted-but-empty case has its own test, and it
    MUST be 200).

    ``_FOREIGN_AREA_ID`` is a REAL row of ``areas`` under the caller's own org,
    simply absent from the resolved access map. Using a nonexistent id would
    prove a weaker thing.

    "AND no se ejecuta ninguna busqueda" is asserted with the retrieval spy, not
    inferred from the status code.
    """
    retrieval_calls: list[str] = []

    async def _spy_semantic_search(
        self: Any, query_vector: Any, project_id: str, top_k: int = 10
    ) -> list:  # type: ignore[type-arg]
        retrieval_calls.append("semantic_search")
        return []

    client = client_factory(_claims(sub=f"auth0|unauthorized-area-{uuid.uuid4()}"))
    with patch(
        "mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter"
        ".PgVectorRetrievalAdapter.semantic_search",
        new=_spy_semantic_search,
    ):
        resp = _post_query(client, area_id=_FOREIGN_AREA_ID)

    assert resp.status_code == 403, (
        "an area with no granted sensitivity MUST be 403, never an empty 200 -- an empty "
        f"result would answer about the AREA instead of about the CALLER; got "
        f"{resp.status_code}: {resp.text}"
    )
    assert _PROBLEM_CT in resp.headers.get("content-type", "")
    assert retrieval_calls == [], (
        f"no search may run for an area the caller cannot reach; got {retrieval_calls}"
    )


@pytest.mark.asyncio
async def test_post_query_with_a_granted_existing_area_returns_200_and_writes_the_turn(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """The positive control the test above cannot supply for itself.

    Without this, a handler that answered 403 to EVERY area scope would satisfy
    the phantom scenario AND its "nothing was written" clause -- the negative
    passes on its own. This is what forces the 403 to DISCRIMINATE.
    """
    asker = f"auth0|granted-area-{uuid.uuid4()}"
    client = client_factory(_claims(sub=asker))

    resp = _post_query(client, area_id=_AREA_ID)

    assert resp.status_code == 200, f"a granted, existing area MUST answer 200: {resp.text}"
    uuid.UUID(resp.json()["conversation_id"])
    uuid.UUID(resp.json()["message_id"])
    assert await _count_rows(app_conn, "conversations", asker) == 1
    assert await _count_rows(app_conn, "conversation_messages", asker) == 1


@pytest.mark.asyncio
async def test_query_on_a_granted_area_with_an_empty_set_returns_200_with_zero_chunks(
    client_factory: Any,
) -> None:
    """A granted area whose resolved set is ``()`` is a LEGITIMATE scope: 200, not 403.

    This is the part an ``if not`` breaks, and it is the reason the phantom test
    above is not sufficient on its own: an implementation that refused every
    scope whose set is falsy would pass the phantom scenario and collapse
    ABSENT with EMPTY, which ``general-query-scope`` declares distinct and
    forbids collapsing.

    The status is the whole assertion. "0 chunks" is not discriminating in this
    file -- no chunks are seeded anywhere, so every request retrieves zero -- and
    saying so is the point: what separates a correct implementation from the
    broken one here is 200 versus 403, and the ``sources == []`` line below
    documents the shape rather than proving the branch.
    """
    client = client_factory(_claims(sub=f"auth0|empty-set-{uuid.uuid4()}"))

    resp = _post_query(client, area_id=_EMPTY_AREA_ID)

    assert resp.status_code == 200, (
        "a granted area that classifies no folder MUST answer 200 with zero chunks, never "
        f"403 -- absent and empty are different scopes; got {resp.status_code}: {resp.text}"
    )
    assert resp.json()["sources"] == []
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_general_with_empty_scope_returns_zero_chunks_not_500(
    client_factory: Any,
) -> None:
    """Spec: §Scenario usuario sin ningun acceso consulta en General.

    A Member with NO grant row at all — not one area, not one sensitivity —
    queries in General. The response MUST be successful with zero chunks, and
    MUST be neither 403 nor 500. UC-A5 declares General always available, so an
    empty derived set is a legal configuration, not a provisioning error.

    THE SIBLING ABOVE COVERS THE OTHER HALF OF THE SAME PROHIBITION.
    ``test_query_on_a_granted_area_with_an_empty_set_returns_200_with_zero_chunks``
    names an AREA whose resolved set is ``()``: present-with-empty. This one has
    NO key at all in the map: General over an empty map. The two failure modes
    are different code paths — that one is the ``in`` check of
    ``authorize_scope``, this one is the ``scope.is_general`` branch, which reads
    ``profile.collection_ids`` and never consults the map.

    THE STATUS IS THE WHOLE ASSERTION, exactly as the sibling says of itself.
    ``sources == []`` does not discriminate in this file — no chunks are seeded
    anywhere, so every request retrieves zero — and saying so is the point.
    What separates a correct implementation from a broken one here is 200 versus
    403 or 500; the ``sources`` line documents the shape rather than proving the
    branch. The chunk-level proof of a per-area derived set lives in
    ``tests/integration/test_pgvector_retrieval.py``.

    ``area_collection_ids={}`` IS the subject, and the empty dict is
    load-bearing. ``_access_profile`` selects it with ``is not None``, so ``{}``
    overrides the default map instead of falling back to it. Simplifying that
    check to ``or`` — the obvious tidy-up — would silently hand this test the
    fully-granted default profile and it would pass for the wrong reason,
    testing nothing.

    ``scope_kind="general"`` AND ``area_id=None`` are both passed explicitly:
    ``_post_query`` defaults to the AREA scope and ``payload.update(body)`` does
    not remove the default ``area_id``, so a General request that inherited it
    would be an illegal scope and answer 403.

    OVERLAP DECLARED: step 1 of
    ``test_owner_with_an_empty_authorized_set_completes_the_full_conversation_lifecycle``
    exercises this same request and asserts the same 200. This test is not new
    coverage of the production path; it is the spec-named, single-property
    regression guard for the scenario, and it adds the explicit "not 500"
    assertion that the lifecycle test does not make.
    """
    client = client_factory(
        _claims(sub=f"auth0|no-grant-general-{uuid.uuid4()}", area_collection_ids={})
    )

    resp = _post_query(
        client, scope_kind="general", area_id=None, question="Do I get an answer at all?"
    )

    assert resp.status_code != 403, (
        "a subject with no grants MUST still be able to invoke General — UC-A5 declares it "
        "always available, and an empty scope is not an unresolvable one. A 403 here "
        f"collapses EMPTY into ABSENT, which the requirement forbids: {resp.text}"
    )
    assert resp.status_code != 500, (
        "an empty authorized set MUST degrade to zero chunks, never to a crash. A 500 means "
        f"something downstream treated `()` as an impossible input: {resp.text}"
    )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["status"] == "ok"
    assert resp.json()["sources"] == []


@pytest.mark.asyncio
async def test_query_with_an_unresolvable_scope_is_403_not_422_or_500(
    client_factory: Any,
) -> None:
    """Every illegal scope shape is 403, and none of them spends a token.

    REWRITTEN for the selection contract (consulta-multi-area-coleccion 3.6). The
    old third case, ``{"scope_kind": "general", "area_id": X}``, is LEGAL now:
    ``area_id`` left the wire, so it is an ignored key on a General request. The
    four shapes below are the ones the spec names -- an unknown discriminator,
    the retired ``"area"``, an empty selection, and General declaring entries.

    403 and not 422: the authorization is what decides, and a 422 would leak the
    SHAPE of the scope before anything authorized it. 403 and not 500: an
    unresolvable discriminator is an input this system rejects on purpose, not a
    crash -- ``ConversationScope.from_wire`` raises and ``require_scope()``
    translates that into a negative authorization decision.
    """
    llm_calls: list[str] = []
    client = client_factory(
        _claims(sub=f"auth0|unresolvable-{uuid.uuid4()}"), llm=_NeverCalledLLM(llm_calls)
    )

    shapes = (
        {"scope_kind": "galaxy"},
        {"scope_kind": "area", "area_id": _AREA_ID},
        {"scope_kind": "selection", "entries": []},
        {"scope_kind": "general", "entries": [_entry(_AREA_ID)]},
    )
    for shape in shapes:
        resp = client.post("/query", json={"question": _QUESTION, **shape}, headers=_BEARER)
        assert resp.status_code == 403, (
            f"an unresolvable scope MUST be 403, never 422 nor 500; {shape} got "
            f"{resp.status_code}: {resp.text}"
        )
        assert _PROBLEM_CT in resp.headers.get("content-type", "")

    assert llm_calls == [], f"no unresolvable scope may reach the model; got {llm_calls}"


@pytest.mark.asyncio
async def test_post_query_ignores_a_project_id_in_the_body(
    client_factory: Any,
) -> None:
    """A smuggled ``project_id`` has NO effect -- not on authorization, not on retrieval.

    Without this, an implementation that KEPT accepting the field and used it to
    filter alongside the scope would pass every other scenario in this file: the
    old axis would still be alive and nobody would see it, which is precisely the
    defect this change exists to close.

    Asserted as byte equality against the same request without the field. A
    status-code comparison would not be enough -- a second live axis could narrow
    the retrieved set while leaving the status at 200.
    """
    client = client_factory(_claims(sub=f"auth0|smuggled-{uuid.uuid4()}"))

    without = _post_query(client, question="Does the smuggled field matter?")
    smuggled = _post_query(
        client,
        question="Does the smuggled field matter?",
        project_id=_UNREACHABLE_COLLECTION_ID,
    )

    assert without.status_code == 200, without.text
    assert smuggled.status_code == without.status_code, (
        "a project_id in the body MUST NOT change the authorization outcome; got "
        f"{smuggled.status_code} vs {without.status_code}: {smuggled.text}"
    )

    # The two server-assigned ids necessarily differ (two requests, two rows), so
    # they are dropped before comparing. Everything else -- answer, sources,
    # status, both confidence fields, usage -- MUST be identical.
    def _comparable(payload: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in payload.items() if k not in {"conversation_id", "message_id"}}

    assert _comparable(smuggled.json()) == _comparable(without.json()), (
        "the response MUST be the same with and without the field; "
        f"with={smuggled.json()} without={without.json()}"
    )
    assert _UNREACHABLE_COLLECTION_ID not in smuggled.text, (
        "the smuggled id MUST NOT be reflected anywhere in the response"
    )


@pytest.mark.asyncio
async def test_query_persists_the_scope_that_authorized_the_request(
    client_factory: Any,
    app_conn: AsyncConnection,
) -> None:
    """The ROW carries the scope the dependency authorized -- and no invented folder.

    The two halves are observable separately and nothing else compares them, so
    an implementation that authorized on one scope and persisted another would
    pass the whole suite. Both legal shapes are checked, because a handler that
    hard-coded either one would satisfy whichever single case was written.

    Since consulta-multi-area-coleccion the scope is ``scope_kind`` plus the
    ``conversation_scope_entries`` rows, read here by SQL -- a read independent
    of the request that wrote them. No row anywhere stores a collection id: an
    area spans N folders and picking one would be the "lying row" ADR-040
    rejected (the entries table has no such column, and its values are checked
    against every folder id of the catalog).
    """
    owner = f"auth0|persisted-scope-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_TEC, _R), (_TEC, _C), (_MKT, _C)))

    selection_resp = _post_query(
        client,
        entries=[_entry(_TEC), _entry(_MKT, _C)],
        question="A selection question",
    )
    assert selection_resp.status_code == 200, selection_resp.text
    kind, entries = await _persisted_scope(
        app_conn, owner, selection_resp.json()["conversation_id"]
    )
    assert kind == "selection"
    assert entries == [(0, _TEC, None), (1, _MKT, [_C])], (
        f"the row MUST carry exactly the scope the dependency authorized, in order; got {entries}"
    )
    stored = " ".join(str(value) for row in entries for value in row)
    for collection_id in _FOLDER_COLLECTIONS.values():
        assert collection_id not in stored, "/query MUST NOT store a collection id in the scope"

    general_resp = _post_query(client, area_id=None, question="A general question")
    assert general_resp.status_code == 200, general_resp.text
    general_kind, general_entries = await _persisted_scope(
        app_conn, owner, general_resp.json()["conversation_id"]
    )
    assert general_kind == "general"
    assert general_entries == [], "General MUST NOT claim an area"


@pytest.mark.asyncio
async def test_query_response_omits_org_id_and_collection_identifiers(
    client_factory: Any,
) -> None:
    """Neither mode leaks ``org_id`` nor any scalar collection identifier.

    Control positivo-por-ausencia: without it the prohibition is a MUST that
    lives only in prose. ``org_id`` comes from the JWT claim and belongs in
    neither the body nor the response; a collection identifier at the top level
    would be the lying row again.
    """
    client = client_factory(_claims(sub=f"auth0|no-leak-{uuid.uuid4()}"))

    area_body = _post_query(client, area_id=_AREA_ID).json()
    general_body = _post_query(client, scope_kind="general", area_id=None).json()

    for label, body in (("area", area_body), ("general", general_body)):
        assert "org_id" not in body, f"{label}: org_id MUST NOT travel in the response: {body}"
        for forbidden in ("project_id", "collection_id", "area_id", "scope_kind"):
            assert forbidden not in body, (
                f"{label}: {forbidden!r} MUST NOT appear at the top level of the response; "
                f"a scope of Area spans N folders and naming one would be a row that lies: {body}"
            )
        assert _ORG_ID not in str(body), (
            f"{label}: the org id MUST NOT leak under any key either: {body}"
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
async def test_phantom_area_id_rejected_before_retrieval_and_llm(
    client_factory: Any,
) -> None:
    """The 403 lands BEFORE the LLM AND before retrieval — neither fake fires.

    REAPUNTADO desde ``test_phantom_project_id_rejected_before_retrieval_and_llm``
    WITH THE SAME INSTRUMENT, deliberately: the LLM fake that explodes on either
    entry point plus the ``semantic_search`` spy. What this test verifies is not
    the existence of a row -- it is that AN UNREACHABLE SCOPE COSTS NEITHER A
    SEARCH NOR A TOKEN OF GENERATION, and that property survives the change of
    axis untouched. Deleting it along with its MUST would have been coverage
    LOST, not moved.

    The guard is even earlier than it used to be: ``require_scope()`` is a
    FastAPI dependency, so it refuses before the handler opens the session,
    whereas the retired ``SELECT 1`` ran inside ``session.begin()``.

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
    this ``AssertionError`` and lets execution continue, and
    ``_http_exception_handler`` flattens every 403 body to the same generic
    detail regardless.

    Run over BOTH unreachable arms (not a row at all, and a real row without a
    grant), as a selection, WITHOUT ``conversation_id``. The follow-up branch
    left this test with consulta-multi-area-coleccion: a follow-up ignores the
    body's scope (P5), so its cost guard is the re-authorization of the
    PERSISTED scope -- ``test_follow_up_with_no_available_part_costs_no_retrieval_or_llm``.
    """
    asker = f"auth0|phantom-order-{uuid.uuid4()}"
    claims = _claims(sub=asker)

    cases = [{"area_id": area} for area in (_PHANTOM_AREA_ID, _FOREIGN_AREA_ID)]
    for extra_body in cases:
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
            resp = _post_query(client, **extra_body)

        assert llm_calls == [], (
            f"the LLM MUST NOT be touched for an unreachable area scope; got {llm_calls} "
            f"(extra_body={extra_body}) — this is the earliest signal that "
            "uc.execute() ran at all, strictly before retrieval"
        )
        assert retrieval_calls == [], (
            f"retrieval MUST NOT run for an unreachable area scope; got {retrieval_calls} "
            f"(extra_body={extra_body})"
        )
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


# `test_post_query_with_project_id_from_a_different_org_returns_403_and_writes_nothing`
# LIVED HERE and is retired with the check it pinned (PR3c unidad 3.5).
#
# It was the RELI-001 test: a collection that REALLY EXISTS under a DIFFERENT
# org, reached through a forged `claims.project_ids`, had to be refused by step
# 4b's `SELECT 1 FROM collections WHERE id = :project_id AND org_id = :org_id`.
# Its own docstring already recorded that it could not isolate the `org_id`
# half -- RLS re-adds the same restriction whatever the SQL says -- so what it
# actually pinned was the existence probe as a whole.
#
# THERE IS NO PROBE LEFT TO PIN. The axis stopped coming from the token, so
# there is no token-supplied identifier whose row has to be verified:
# `AccessProfile` is resolved against the database on every request and an area
# outside the resolved map is refused in the dependency. The threat the test
# described -- a forged or stale claim reaching business SQL -- cannot be
# expressed any more, because `RbacService.authorize_scope` reads the resolved
# map and never the claim.
#
# NO SPEC CITES THIS TEST BY NAME (grepped across `openspec/` before removing
# it), so nothing is left dangling. The surviving coverage is strictly stronger:
# `test_post_query_with_phantom_area_id_returns_403_and_writes_nothing` asserts
# the "real row, no grant" and "not a row at all" arms are BYTE-IDENTICAL, which
# is the non-oracle property this retired test only gestured at.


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

    Body modified for T0/T1/T2 (streaming-e-hilo-de-conversacion D4): the
    assertion is PER TRANSACTION. The GUC is LOCAL and dies at each COMMIT, so a
    GUC armed in T0 says nothing about T2's writes.
    """
    engine = client_factory.engine
    statements: list[str] = []

    @sa_event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _spy(
        con: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        statements.append(statement)

    @sa_event.listens_for(engine.sync_engine, "begin")
    def _begin(con: Any) -> None:
        statements.append(_TXN_MARKER)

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
        sa_event.remove(engine.sync_engine, "begin", _begin)


#: Inserted by a ``begin`` listener: splits the captured statements per transaction.
_TXN_MARKER = "<begin>"


def _transactions(statements: list[str]) -> list[list[str]]:
    groups: list[list[str]] = []
    for statement in statements:
        if statement == _TXN_MARKER or not groups:
            groups.append([])
        if statement != _TXN_MARKER:
            groups[-1].append(statement)
    return groups


def _assert_guc_precedes_conversation_sql(statements: list[str]) -> None:
    """In EVERY transaction that touches a conversation table, the GUC comes first."""
    touching = [
        txn for txn in _transactions(statements) if any("conversation" in s.lower() for s in txn)
    ]
    assert touching, f"no conversation SQL ran at all: {statements}"
    for txn in touching:
        _assert_guc_precedes_conversation_sql_in(txn)


def _assert_guc_precedes_conversation_sql_in(statements: list[str]) -> None:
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
    conversations = _list_own(reader)
    assert len(conversations) == 1, (
        f"the failed turn's conversation MUST have been committed; got {conversations}"
    )
    assert conversations[0]["message_count"] == 1

    detail = reader.get(f"/conversations/{conversations[0]['id']}", headers=_BEARER)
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

    @sa_event.listens_for(engine.sync_engine, "begin")
    def _begin(con: Any) -> None:
        statements.append(_TXN_MARKER)

    try:
        second = _post_query(
            client, conversation_id=conversation_id, question="And an added ninth?"
        )
        assert second.status_code == 200, second.text
    finally:
        sa_event.remove(engine.sync_engine, "before_cursor_execute", _spy)
        sa_event.remove(engine.sync_engine, "begin", _begin)

    # Body modified for T0/T1/T2 (streaming-e-hilo-de-conversacion D4): the
    # recorder is scoped to T2, the WRITE transaction -- the one that INSERTs
    # the turn. Its last business statement is the touch.
    t2 = next(
        (
            txn
            for txn in reversed(_transactions(statements))
            if any("insert into conversation_messages" in s.lower() for s in txn)
        ),
        None,
    )
    assert t2 is not None, f"no transaction inserted the turn: {statements}"
    business = [s for s in t2 if _is_business_statement(s)]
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
        return [c["id"] for c in _list_own(client)]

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
    """The PERSISTENCE statement pair of a turn on a PRE-EXISTING conversation:
    ``find_own`` (no lock) then ``insert_message``, here in ONE transaction.

    Production no longer runs them together: ``api/query_turn.py`` reads
    ``find_own`` in T0 and writes ``insert_message`` in T2, two short
    transactions with the generation between them. The interleave scenarios
    still hold, because what they exercise is the INSERT's composite-FK check
    (its ``FOR KEY SHARE`` lock on the parent) against the delete's gate -- and
    that check runs at T2's INSERT either way. A delete that commits between T0
    and T2 is the wider window, covered end to end by
    ``test_query_stream_conversation_deleted_mid_generation_is_in_band_410``.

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
    """spec (conversation-endpoints) §compuerta-de-identidad-con-for-update...:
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


# ---------------------------------------------------------------------------
# Addendum 3 — el-titular-de-conjunto-vacio-alcanza-su-propio-historial
#
# THE END-TO-END SEQUENCE, AND IT LIVES HERE BECAUSE `POST /query` DOES.
# Every step of the cycle is covered on its own in
# `tests/integration/test_conversation_endpoints.py`. What was broken was the
# SEQUENCE: the subject could CREATE and LIST, and could not OPEN, RENAME or
# DELETE, so no single-step test could see it.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_owner_with_an_empty_authorized_set_completes_the_full_conversation_lifecycle(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el ciclo completo de una conversación con conjunto autorizado vacío (A3).

    THE SUBJECT IS FIRST-CLASS, NOT AN EDGE CASE.
    ``general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error``
    names a *"Miembro de área cuyo Nivel no tenga ninguna carpeta habilitada en
    ninguna área (§5.3)"*: correctly provisioned, with an Area and a Level, and
    an EMPTY authorized set anyway. So the defect could not be closed by
    provisioning — the configuration that produces it is legal and specified.

    ``area_collection_ids={}`` is that profile exactly: the map is empty, so
    ``collection_ids`` derives to ``()``. General always passes the membership
    gate (UC-A5 declares it always available) and ``authorize_scope`` returns the
    empty set, which is a LEGITIMATE scope and MUST NOT be collapsed with an
    unresolvable one.

    WHAT USED TO HAPPEN, and it is the CRITICAL this closes: step 1 succeeded and
    PERSISTED the conversation; step 2 listed it; and steps 3 to 5 went through
    ``/projects/{project_id}/conversations/...``, whose ``require()`` refuses
    every collection outside the resolved set. With an EMPTY set no value passes,
    and ``GET /collections`` returns none to put in the URL — a permanently
    undeletable row, which ``api/routers/conversations.py`` itself calls
    *"actively WRONG"*.

    The DELETE is asserted against the database and not only against its 204:
    a handler that answered 204 and destroyed nothing would satisfy the status
    code and leave the defect exactly where it was.
    """
    owner = f"auth0|empty-set-lifecycle-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner, area_collection_ids={}))

    # 1. CREATE. General with an empty set: 200, zero chunks, row persisted.
    created = _post_query(
        client, scope_kind="general", area_id=None, question="Can I even ask this?"
    )
    assert created.status_code == 200, (
        "an empty authorized set is a LEGAL configuration and MUST degrade to zero chunks, "
        f"never to a 403: {created.status_code} {created.text}"
    )
    conversation_id = created.json()["conversation_id"]
    assert created.json()["sources"] == [], (
        f"zero chunks is the point of the degradation; got {created.json()['sources']!r}"
    )

    # 2. LIST — this half already worked, and it is what made the row visible
    #    and unreachable at the same time.
    listed = _list_own(client)
    assert [c["id"] for c in listed] == [conversation_id], (
        f"the conversation MUST appear in its owner's history; got {listed!r}"
    )

    # 3. OPEN.
    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, (
        f"opening it MUST NOT require belonging to a collection — never 403: {detail.text}"
    )
    assert len(detail.json()["turns"]) == 1, (
        f"and the turn just written MUST be in it; got {detail.json()!r}"
    )

    # 4. RENAME.
    renamed = client.patch(
        f"/conversations/{conversation_id}", json={"title": "Mine"}, headers=_BEARER
    )
    assert renamed.status_code == 200, f"renaming MUST NOT 403 either: {renamed.text}"
    assert renamed.json()["title"] == "Mine"

    # 5. DELETE — the step the CRITICAL was really about.
    deleted = client.delete(f"/conversations/{conversation_id}", headers=_BEARER)
    assert deleted.status_code == 204, (
        "every state the system lets a subject CREATE, it MUST let them DESTROY. Got "
        f"{deleted.status_code}: {deleted.text}"
    )

    remaining_conversations = await _count_rows(app_conn, "conversations", owner)
    remaining_turns = await _count_rows(app_conn, "conversation_messages", owner)
    assert remaining_conversations == 0, (
        f"the row MUST be gone, not merely reported gone; found {remaining_conversations}"
    )
    assert remaining_turns == 0, f"and its turn with it; found {remaining_turns}"
    assert _list_own(client) == [], "and the history MUST be empty again"


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion B3a (3.1-3.4) — selections, provenance, and the
# step-4c re-authorization, against the folder catalog seeded above.
# ---------------------------------------------------------------------------

_SCOPE_REVOKED_TYPE = "https://mobeats.io/problems/scope-revoked"


def _grants(sub: str, *folders: tuple[str, str]) -> Claims:
    """A Miembro whose CURRENT grants are exactly ``folders`` ``(area_id, level)``.

    A folder outside the catalog is granted WITH NO collection (``()``), which
    is how "granted but classifies nothing" is expressed. The three views of the
    profile are derived from the one folder map, so they cannot disagree.
    """
    from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS, Sensitivity
    from mobeats_kb.ports.identity_port import AccessProfile

    folder_map: dict[tuple[str, Sensitivity], tuple[str, ...]] = {}
    for area_id, level in folders:
        collection = _FOLDER_COLLECTIONS.get((area_id, level))
        folder_map[(area_id, Sensitivity(level))] = (collection,) if collection else ()
    by_area: dict[str, set[str]] = {}
    for (area_id, _level), collections in folder_map.items():
        by_area.setdefault(area_id, set()).update(collections)
    readable = tuple(sorted({cid for cids in folder_map.values() for cid in cids}))
    claims = make_claims(_ORG_ID, (_PROJECT_ID,), roles={_PROJECT_ID: "analyst"}, sub=sub)
    object.__setattr__(
        claims,
        "kb_access",
        AccessProfile(
            is_admin=False,
            collection_ids=readable,
            platform_permissions=PLATFORM_PERMISSION_KEYS,
            area_collection_ids={a: tuple(sorted(c)) for a, c in by_area.items()},
            folder_collection_ids=folder_map,
        ),
    )
    return claims


async def _as_owner(conn: AsyncConnection, owner: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner})


async def _persisted_scope(
    conn: AsyncConnection, owner: str, conversation_id: str
) -> tuple[str, list[tuple[int, str, list[str] | None]]]:
    """``scope_kind`` and the entries, read by SQL as the owner (RLS cannot hide them)."""
    await _as_owner(conn, owner)
    kind = (
        await conn.execute(
            sa.text("SELECT scope_kind::text FROM conversations WHERE id = :id"),
            {"id": conversation_id},
        )
    ).scalar_one()
    rows = (
        await conn.execute(
            sa.text(
                "SELECT position, area_id::text, sensitivities "
                "FROM conversation_scope_entries WHERE conversation_id = :id ORDER BY position"
            ),
            {"id": conversation_id},
        )
    ).fetchall()
    await conn.commit()
    return kind, [(int(r[0]), str(r[1]), list(r[2]) if r[2] is not None else None) for r in rows]


async def _provenance(conn: AsyncConnection, owner: str, message_id: str) -> list[str] | None:
    await _as_owner(conn, owner)
    value = (
        await conn.execute(
            sa.text(
                "SELECT source_collection_ids::text[] FROM conversation_messages WHERE id = :id"
            ),
            {"id": message_id},
        )
    ).scalar_one()
    await conn.commit()
    return list(value) if value is not None else None


@contextlib.contextmanager
def _spy_retrieval() -> Iterator[list[tuple[str, ...]]]:
    """Record the set every ``semantic_search`` receives, and DELEGATE to the real one."""
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    seen: list[tuple[str, ...]] = []
    real = PgVectorRetrievalAdapter.semantic_search

    async def _spy(self: Any, query_vector: Any, collection_ids: Any, top_k: int = 10) -> Any:
        seen.append(tuple(sorted(collection_ids)))
        return await real(self, query_vector, collection_ids, top_k)

    with patch.object(PgVectorRetrievalAdapter, "semantic_search", _spy):
        yield seen


def _urls(resp: Any) -> set[str]:
    return {source["source_url"] for source in resp.json()["sources"]}


def _cols(*folders: tuple[str, str]) -> tuple[str, ...]:
    return tuple(sorted(_FOLDER_COLLECTIONS[folder] for folder in folders))


def _create(client: TestClient, *entries: dict[str, Any]) -> str:
    resp = _post_query(client, entries=list(entries), question="Opening question")
    assert resp.status_code == 200, resp.text
    return str(resp.json()["conversation_id"])


# --- 3.1 the selection is persisted -----------------------------------------


@pytest.mark.asyncio
async def test_a_selection_persists_its_entries_in_order(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|entries-order-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_MKT, _C), (_TEC, _P)))

    conversation_id = _create(client, _entry(_MKT, _C), _entry(_TEC))

    kind, entries = await _persisted_scope(app_conn, owner, conversation_id)
    assert kind == "selection"
    assert entries == [(0, _MKT, [_C]), (1, _TEC, None)], entries


@pytest.mark.asyncio
async def test_a_selection_keeps_its_entries_across_reads(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Written by one request, read back by ANOTHER (the detail) and by SQL: same scope."""
    owner = f"auth0|entries-reads-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))
    conversation_id = _create(client, _entry(_TEC), _entry(_MKT, _C))

    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    scope = detail.json()["scope"]
    assert scope["kind"] == "selection"
    assert [(e["area_id"], e["sensitivities"]) for e in scope["entries"]] == [
        (_TEC, None),
        (_MKT, [_C]),
    ]
    assert await _persisted_scope(app_conn, owner, conversation_id) == (
        "selection",
        [(0, _TEC, None), (1, _MKT, [_C])],
    )


@pytest.mark.asyncio
async def test_all_areas_selected_by_hand_persist_as_a_selection_not_general(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Naming every granted area is NOT General: a later grant does not widen it."""
    owner = f"auth0|all-by-hand-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))
    conversation_id = _create(client, _entry(_TEC), _entry(_MKT))

    kind, entries = await _persisted_scope(app_conn, owner, conversation_id)
    assert kind == "selection" and len(entries) == 2

    widened = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C), (_VEN, _P)))
    follow_up = _post_query(widened, conversation_id=conversation_id)
    assert follow_up.status_code == 200, follow_up.text
    assert _folder_url(_VEN, _P) not in _urls(follow_up), (
        "a hand-made selection of all areas MUST NOT follow a new grant on another area"
    )


# --- 3.2 per-turn provenance -------------------------------------------------


@pytest.mark.asyncio
async def test_a_new_turn_records_the_collections_of_its_citations(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|provenance-cited-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))

    resp = _post_query(client, entries=[_entry(_TEC, _P), _entry(_MKT, _C)])

    assert resp.status_code == 200, resp.text
    assert _urls(resp) == {_folder_url(_TEC, _P), _folder_url(_MKT, _C)}
    assert await _provenance(app_conn, owner, resp.json()["message_id"]) == list(
        _cols((_TEC, _P), (_MKT, _C))
    )


@pytest.mark.asyncio
async def test_a_turn_without_citations_records_an_empty_provenance(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """No context -> ``'{}'`` (visible), NOT NULL (hidden for everybody)."""
    owner = f"auth0|provenance-empty-{uuid.uuid4()}"
    client = client_factory(_claims(sub=owner))

    resp = _post_query(client, area_id=_EMPTY_AREA_ID)

    assert resp.status_code == 200, resp.text
    assert resp.json()["sources"] == []
    assert await _provenance(app_conn, owner, resp.json()["message_id"]) == []


@pytest.mark.asyncio
async def test_turn_provenance_never_appears_in_an_api_response(client_factory: Any) -> None:
    owner = f"auth0|provenance-wire-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _C)))
    hidden_id = _FOLDER_COLLECTIONS[(_TEC, _C)]

    posted = _post_query(client, entries=[_entry(_TEC, _C)])
    assert posted.status_code == 200, posted.text
    assert _urls(posted) == {_folder_url(_TEC, _C)}, "precondition: the turn cites TEC/C"
    detail = client.get(f"/conversations/{posted.json()['conversation_id']}", headers=_BEARER)
    assert detail.status_code == 200, detail.text

    for label, text in (("POST /query", posted.text), ("detail", detail.text)):
        assert hidden_id not in text, f"{label} leaked the turn's provenance: {text}"
        assert "source_collection_ids" not in text, f"{label} exposes the provenance field"


@contextlib.contextmanager
def _retrieve_only(*folders: tuple[str, str]) -> Iterator[None]:
    """The REAL semantic search, narrowed to ``folders``: which chunks a question
    happens to match, pinned so the test decides what each turn cites."""
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    real = PgVectorRetrievalAdapter.semantic_search
    allowed = set(_cols(*folders))

    async def _narrowed(self: Any, query_vector: Any, collection_ids: Any, top_k: int = 10) -> Any:
        narrowed = tuple(c for c in collection_ids if c in allowed)
        return await real(self, query_vector, narrowed, top_k)

    with patch.object(PgVectorRetrievalAdapter, "semantic_search", _narrowed):
        yield


@pytest.mark.asyncio
async def test_a_follow_up_inherits_the_provenance_of_its_history_end_to_end(
    client_factory: Any, app_conn: AsyncConnection, pg_container: PostgresEndpoint
) -> None:
    """RISK-001: turn 1 cites X, the follow-up retrieves only Y -> the follow-up is {X, Y}.

    Turn 1's answer travels in the follow-up's prompt, so the follow-up can restate
    X content. Recorded as {Y} it would survive the revocation of X and a share
    copy to a reader without X. With the union it is hidden on both reads, and it
    never reaches a later prompt through ``list_history`` either.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    sharer, recipient = await _seed_share_pair(pg_container.owner_url())
    x, y = (_TEC, _C), (_MKT, _C)
    client = client_factory(_grants(sharer, x, y))

    with _retrieve_only(x):
        first = _post_query(client, entries=[_entry(*x), _entry(*y)])
    assert first.status_code == 200, first.text
    assert _urls(first) == {_folder_url(*x)}, "precondition: turn 1 cites X only"
    conversation_id = first.json()["conversation_id"]

    with _retrieve_only(y):
        follow_up = _post_query(client, conversation_id=conversation_id)
    assert follow_up.status_code == 200, follow_up.text
    assert _urls(follow_up) == {_folder_url(*y)}, "precondition: the follow-up cites Y only"
    follow_up_id = follow_up.json()["message_id"]
    assert await _provenance(app_conn, sharer, follow_up_id) == list(_cols(x, y))

    # X revoked for the reader: the follow-up is hidden on read...
    revoked = client_factory(_grants(sharer, y))
    detail = revoked.get(f"/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    by_id = {turn["id"]: turn for turn in detail.json()["turns"]}
    assert by_id[follow_up_id]["hidden"] is True, "the follow-up restates X: hidden without X"

    # ...and never reaches a later prompt.
    async with app_conn.begin():
        await _as_owner(app_conn, sharer)
        history = await PostgresConversationRepository(app_conn).list_history(
            conversation_id, 10, readable=_cols(y)
        )
    assert history == (), f"no turn of this thread is readable with Y alone: {history}"

    # A share copy to a recipient without X hides it as well.
    shared = client.post(
        f"/conversations/{conversation_id}/share",
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert shared.status_code == 201, shared.text
    copy = client_factory(_grants(recipient, y)).get(
        f"/conversations/{shared.json()['id']}", headers=_BEARER
    )
    assert copy.status_code == 200, copy.text
    assert [turn["hidden"] for turn in copy.json()["turns"]] == [True, True]


# --- 3.3 the initial selection -----------------------------------------------


@pytest.mark.asyncio
async def test_one_unauthorized_entry_rejects_the_whole_initial_selection(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|one-foreign-entry-{uuid.uuid4()}"
    llm_calls: list[str] = []
    client = client_factory(_grants(owner, (_TEC, _P)), llm=_NeverCalledLLM(llm_calls))

    with _spy_retrieval() as seen:
        resp = _post_query(client, entries=[_entry(_TEC), _entry(_MKT)])

    assert resp.status_code == 403, resp.text
    assert _PROBLEM_CT in resp.headers.get("content-type", "")
    assert _MKT not in resp.text and _TEC not in resp.text, "the 403 MUST NOT name the entry"
    assert llm_calls == [] and seen == []
    assert await _count_rows(app_conn, "conversations", owner) == 0
    assert await _count_rows(app_conn, "conversation_messages", owner) == 0


@pytest.mark.asyncio
async def test_an_ungranted_folder_inside_a_granted_area_rejects_the_whole_selection(
    client_factory: Any,
) -> None:
    """Never an answer from ``P`` alone: the selection is authorized WHOLE (P3)."""
    owner = f"auth0|ungranted-folder-{uuid.uuid4()}"
    llm_calls: list[str] = []
    client = client_factory(_grants(owner, (_TEC, _P)), llm=_NeverCalledLLM(llm_calls))

    with _spy_retrieval() as seen:
        resp = _post_query(client, entries=[_entry(_TEC, _P, _C)])

    assert resp.status_code == 403, resp.text
    assert llm_calls == [] and seen == []


@pytest.mark.asyncio
async def test_a_fully_authorized_initial_selection_returns_200_and_writes_the_turn(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|fully-authorized-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))

    resp = _post_query(client, entries=[_entry(_TEC, _P), _entry(_MKT, _C)])

    assert resp.status_code == 200, resp.text
    uuid.UUID(resp.json()["conversation_id"])
    uuid.UUID(resp.json()["message_id"])
    assert await _count_rows(app_conn, "conversations", owner) == 1
    assert await _count_rows(app_conn, "conversation_messages", owner) == 1


@pytest.mark.asyncio
async def test_phantom_and_foreign_areas_in_a_selection_are_indistinguishable(
    client_factory: Any,
) -> None:
    owner = f"auth0|phantom-vs-foreign-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P)))

    phantom = _post_query(client, entries=[_entry(_TEC), _entry(_PHANTOM_AREA_ID)])
    foreign = _post_query(client, entries=[_entry(_TEC), _entry(_FOREIGN_AREA_ID)])

    assert phantom.status_code == foreign.status_code == 403
    assert phantom.json() == foreign.json(), (phantom.json(), foreign.json())


@pytest.mark.asyncio
async def test_mixed_selection_retrieves_only_from_the_named_folders(
    client_factory: Any,
) -> None:
    owner = f"auth0|mixed-selection-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_TEC, _R), (_MKT, _C), (_VEN, _P)))

    with _spy_retrieval() as seen:
        resp = _post_query(client, entries=[_entry(_TEC), _entry(_MKT, _C)])

    assert resp.status_code == 200, resp.text
    assert seen == [_cols((_TEC, _P), (_TEC, _R), (_MKT, _C))], seen
    assert _urls(resp) == {
        _folder_url(_TEC, _P),
        _folder_url(_TEC, _R),
        _folder_url(_MKT, _C),
    }, "Ventas MUST NOT appear: it was granted but not selected"


@pytest.mark.asyncio
async def test_general_combined_with_entries_is_rejected_before_retrieval(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|general-with-entries-{uuid.uuid4()}"
    llm_calls: list[str] = []
    client = client_factory(_grants(owner, (_TEC, _P)), llm=_NeverCalledLLM(llm_calls))

    with _spy_retrieval() as seen:
        resp = _post_query(client, scope_kind="general", entries=[_entry(_TEC)])

    assert resp.status_code == 403, resp.text
    assert _PROBLEM_CT in resp.headers.get("content-type", "")
    assert llm_calls == [] and seen == []
    assert await _count_rows(app_conn, "conversations", owner) == 0


@pytest.mark.asyncio
async def test_the_legacy_area_scope_kind_is_no_longer_legal(client_factory: Any) -> None:
    """``"area"`` is not an alias of a one-entry selection: 403, before the model."""
    owner = f"auth0|legacy-area-kind-{uuid.uuid4()}"
    llm_calls: list[str] = []
    client = client_factory(_grants(owner, (_TEC, _P)), llm=_NeverCalledLLM(llm_calls))

    resp = client.post(
        "/query",
        json={"question": _QUESTION, "scope_kind": "area", "area_id": _TEC},
        headers=_BEARER,
    )

    assert resp.status_code == 403, resp.text
    assert llm_calls == []


@pytest.mark.asyncio
async def test_a_collection_id_in_the_query_body_has_no_effect(client_factory: Any) -> None:
    owner = f"auth0|collection-in-body-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P)))
    smuggled = _FOLDER_COLLECTIONS[(_MKT, _C)]

    without = _post_query(client, entries=[_entry(_TEC)], question="Same question")
    with_it = _post_query(
        client,
        entries=[_entry(_TEC)],
        collection_id=smuggled,
        collection_ids=[smuggled],
        question="Same question",
    )

    assert without.status_code == with_it.status_code == 200, with_it.text
    assert _urls(with_it) == _urls(without) == {_folder_url(_TEC, _P)}
    assert smuggled not in with_it.text


@pytest.mark.asyncio
async def test_whole_area_entry_and_general_follow_the_current_grants(
    client_factory: Any,
) -> None:
    """A whole-area entry and General are DYNAMIC (P2): a new grant shows up."""
    owner = f"auth0|dynamic-scopes-{uuid.uuid4()}"
    before = client_factory(_grants(owner, (_TEC, _P)))
    area_conversation = _create(before, _entry(_TEC))
    general = _post_query(before, area_id=None)
    assert general.status_code == 200, general.text
    assert _folder_url(_TEC, _C) not in _urls(general)

    after = client_factory(_grants(owner, (_TEC, _P), (_TEC, _C)))
    area_follow_up = _post_query(after, conversation_id=area_conversation)
    general_follow_up = _post_query(after, conversation_id=general.json()["conversation_id"])

    for label, resp in (("whole area", area_follow_up), ("general", general_follow_up)):
        assert resp.status_code == 200, resp.text
        assert _folder_url(_TEC, _C) in _urls(resp), f"{label}: the new grant MUST be followed"
        assert resp.json()["scope_notice"] is None


@pytest.mark.asyncio
async def test_a_repeated_sensitivity_in_a_query_is_persisted_and_retrieved_once(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """query-scope-selection §una-sensibilidad-repetida-se-deduplica-sin-rechazo, end to end.

    Named apart from the domain test
    ``test_a_repeated_sensitivity_is_deduplicated_not_rejected``
    (``tests/unit/test_conversation_scope.py``), which pins the constructor.
    """
    owner = f"auth0|repeated-level-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _C)))

    with _spy_retrieval() as seen:
        resp = _post_query(client, entries=[_entry(_TEC, _C, _C)])

    assert resp.status_code == 200, resp.text
    assert seen == [_cols((_TEC, _C))], seen
    _kind, entries = await _persisted_scope(app_conn, owner, resp.json()["conversation_id"])
    assert entries == [(0, _TEC, [_C])], entries


# --- 3.4 the follow-up -------------------------------------------------------


@pytest.mark.asyncio
async def test_follow_up_ignores_the_client_scope_and_uses_the_persisted_one(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|follow-up-ignores-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))
    conversation_id = _create(client, _entry(_TEC, _P))

    with _spy_retrieval() as seen:
        resp = _post_query(client, conversation_id=conversation_id, entries=[_entry(_MKT, _C)])

    assert resp.status_code == 200, resp.text
    assert seen == [_cols((_TEC, _P))], f"only the persisted folder may be read; got {seen}"
    assert _urls(resp) == {_folder_url(_TEC, _P)}
    assert await _persisted_scope(app_conn, owner, conversation_id) == (
        "selection",
        [(0, _TEC, [_P])],
    )


@pytest.mark.asyncio
async def test_an_unauthorized_scope_in_a_follow_up_body_does_not_reject_it(
    client_factory: Any,
) -> None:
    owner = f"auth0|follow-up-phantom-body-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P)))
    conversation_id = _create(client, _entry(_TEC, _P))

    resp = _post_query(client, conversation_id=conversation_id, area_id=_PHANTOM_AREA_ID)

    assert resp.status_code == 200, resp.text
    assert _urls(resp) == {_folder_url(_TEC, _P)}


@pytest.mark.asyncio
async def test_post_query_follow_up_with_a_foreign_area_in_the_body_is_not_403(
    client_factory: Any,
) -> None:
    owner = f"auth0|follow-up-foreign-body-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P)))
    conversation_id = _create(client, _entry(_TEC))

    resp = _post_query(client, conversation_id=conversation_id, area_id=_FOREIGN_AREA_ID)

    assert resp.status_code == 200, resp.text
    assert _urls(resp) == {_folder_url(_TEC, _P)}


@pytest.mark.asyncio
async def test_follow_up_reauthorization_runs_before_retrieval_and_llm(
    client_factory: Any,
) -> None:
    """Explicit-folder arm: ``[TEC:{C}]`` after losing ``(TEC, C)``."""
    owner = f"auth0|reauth-before-llm-{uuid.uuid4()}"
    conversation_id = _create(client_factory(_grants(owner, (_TEC, _C))), _entry(_TEC, _C))

    llm_calls: list[str] = []
    revoked = client_factory(_grants(owner, (_MKT, _C)), llm=_NeverCalledLLM(llm_calls))
    with _spy_retrieval() as seen:
        resp = _post_query(revoked, conversation_id=conversation_id)

    assert llm_calls == [], f"the model MUST NOT be touched; got {llm_calls}"
    assert seen == [], f"retrieval MUST NOT run; got {seen}"
    assert resp.status_code == 403, resp.text
    assert resp.json()["type"] == _SCOPE_REVOKED_TYPE


@pytest.mark.asyncio
async def test_follow_up_with_no_available_part_costs_no_retrieval_or_llm(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Whole-area arm: ``[TEC:toda]`` after losing every level of Tecnologia."""
    owner = f"auth0|revoked-costs-nothing-{uuid.uuid4()}"
    conversation_id = _create(client_factory(_grants(owner, (_TEC, _P))), _entry(_TEC))

    llm_calls: list[str] = []
    revoked = client_factory(_grants(owner, (_VEN, _P)), llm=_NeverCalledLLM(llm_calls))
    with _spy_retrieval() as seen:
        resp = _post_query(revoked, conversation_id=conversation_id)

    assert llm_calls == [] and seen == [], (llm_calls, seen)
    assert resp.status_code == 403, resp.text
    assert resp.json()["type"] == _SCOPE_REVOKED_TYPE
    assert await _count_rows(app_conn, "conversation_messages", owner) == 1, (
        "only the opening turn exists: the rejected follow-up wrote nothing"
    )


@pytest.mark.asyncio
async def test_no_available_part_rejects_the_follow_up_and_writes_nothing(
    client_factory: Any,
) -> None:
    owner = f"auth0|revoked-writes-nothing-{uuid.uuid4()}"
    original = client_factory(_grants(owner, (_TEC, _C)))
    conversation_id = _create(original, _entry(_TEC, _C))
    before = original.get(f"/conversations/{conversation_id}", headers=_BEARER).json()

    revoked = client_factory(_grants(owner, (_MKT, _C)))
    resp = _post_query(revoked, conversation_id=conversation_id)

    assert resp.status_code == 403, resp.text
    assert _PROBLEM_CT in resp.headers.get("content-type", "")
    assert resp.json()["type"] == _SCOPE_REVOKED_TYPE
    generic = _post_query(revoked, entries=[_entry(_PHANTOM_AREA_ID)])
    assert generic.status_code == 403
    assert generic.json().get("type") != _SCOPE_REVOKED_TYPE, "the type MUST be distinct"

    after = original.get(f"/conversations/{conversation_id}", headers=_BEARER).json()
    assert len(after["turns"]) == len(before["turns"]) == 1
    assert after["updated_at"] == before["updated_at"], "updated_at MUST NOT move"


@pytest.mark.asyncio
async def test_losing_an_explicit_folder_degrades_and_warns_with_the_count(
    client_factory: Any,
) -> None:
    owner = f"auth0|lost-folder-{uuid.uuid4()}"
    creator = client_factory(_grants(owner, (_TEC, _P), (_TEC, _C), (_MKT, _C)))
    conversation_id = _create(creator, _entry(_TEC, _P, _C), _entry(_MKT))

    degraded = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))
    with _spy_retrieval() as seen:
        resp = _post_query(degraded, conversation_id=conversation_id)

    assert resp.status_code == 200, resp.text
    assert seen == [_cols((_TEC, _P), (_MKT, _C))], seen
    assert resp.json()["scope_notice"] == {
        "unavailable_folder_count": 1,
        "unavailable_area_count": 0,
    }
    notice = str(resp.json()["scope_notice"])
    assert _TEC not in notice and _C not in notice, "the notice carries counts only"


@pytest.mark.asyncio
async def test_losing_a_whole_area_entry_degrades_and_warns_with_the_count(
    client_factory: Any,
) -> None:
    owner = f"auth0|lost-area-{uuid.uuid4()}"
    creator = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))
    conversation_id = _create(creator, _entry(_TEC), _entry(_MKT, _C))

    degraded = client_factory(_grants(owner, (_MKT, _C)))
    resp = _post_query(degraded, conversation_id=conversation_id)

    assert resp.status_code == 200, resp.text
    assert _urls(resp) == {_folder_url(_MKT, _C)}
    assert resp.json()["scope_notice"] == {
        "unavailable_folder_count": 0,
        "unavailable_area_count": 1,
    }


@pytest.mark.asyncio
async def test_a_reduction_inside_a_whole_area_entry_does_not_warn(
    client_factory: Any,
) -> None:
    owner = f"auth0|reduced-area-{uuid.uuid4()}"
    creator = client_factory(_grants(owner, (_TEC, _P), (_TEC, _C)))
    conversation_id = _create(creator, _entry(_TEC))

    reduced = client_factory(_grants(owner, (_TEC, _P)))
    with _spy_retrieval() as seen:
        resp = _post_query(reduced, conversation_id=conversation_id)

    assert resp.status_code == 200, resp.text
    assert resp.json()["scope_notice"] is None
    assert seen == [_cols((_TEC, _P))], f"TEC/C MUST NOT be read any more; got {seen}"


@pytest.mark.asyncio
async def test_general_follow_up_never_carries_a_degradation_warning(
    client_factory: Any,
) -> None:
    owner = f"auth0|general-never-degrades-{uuid.uuid4()}"
    creator = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))
    general = _post_query(creator, area_id=None)
    assert general.status_code == 200, general.text

    reduced = client_factory(_grants(owner, (_MKT, _C)))
    resp = _post_query(reduced, conversation_id=general.json()["conversation_id"])

    assert resp.status_code == 200, resp.text
    assert resp.json()["scope_notice"] is None


# --- query-scope-selection §la-seleccion-viaja-como-pares-area-sensibilidad-y-nunca-como-colecciones


_COLLECTION_KEYS = frozenset({"collection_id", "collection_ids", "source_collection_ids"})


def _walk_json(value: Any, path: str = "$") -> Iterator[tuple[str, str | None, Any]]:
    """Yield ``(path, key, value)`` for every node of a decoded JSON document."""
    if isinstance(value, dict):
        for key, child in value.items():
            yield f"{path}.{key}", key, child
            yield from _walk_json(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield f"{path}[{index}]", None, child
            yield from _walk_json(child, f"{path}[{index}]")


async def _org_collection_ids(owner_url: str) -> set[str]:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    sa.text("SELECT id::text FROM collections WHERE org_id = :o"), {"o": _ORG_ID}
                )
            ).fetchall()
    finally:
        await engine.dispose()
    return {str(r[0]) for r in rows}


async def _seed_share_pair(owner_url: str) -> tuple[str, str]:
    """Two REAL ``users`` on the same Nivel of ``_TEC`` -- the only legal share (Area+Nivel)."""
    level_id = str(uuid.uuid4())
    sharer, recipient = str(uuid.uuid4()), str(uuid.uuid4())
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO area_levels (id, org_id, area_id, level_number) "
                    "VALUES (:id, :org, :a, 1) ON CONFLICT DO NOTHING"
                ),
                {"id": level_id, "org": _ORG_ID, "a": _TEC},
            )
            level_id = (
                await conn.execute(
                    sa.text(
                        "SELECT id::text FROM area_levels WHERE area_id = :a AND level_number = 1"
                    ),
                    {"a": _TEC},
                )
            ).scalar_one()
            for user_id in (sharer, recipient):
                await conn.execute(
                    sa.text(
                        "INSERT INTO users (id, org_id, email, display_name, status, level_id, "
                        "idp_subject) VALUES (:id, :org, :email, 'Wire', 'active', :lvl, :sub)"
                    ),
                    {
                        "id": user_id,
                        "org": _ORG_ID,
                        "email": f"{user_id}@wire.invalid",
                        "lvl": level_id,
                        "sub": f"sub-{user_id}",
                    },
                )
    finally:
        await engine.dispose()
    return sharer, recipient


@pytest.mark.asyncio
async def test_no_response_that_exposes_a_selection_carries_a_collection_id(
    client_factory: Any, pg_container: PostgresEndpoint
) -> None:
    """spec §Scenario: ninguna respuesta que expone una selección lleva un collection id.

    Every response that exposes a selection -- ``POST /query``, the list, the
    detail, the rename, the share and the recipient's read of the copy -- is
    walked RECURSIVELY, and two things are asserted on every node: no key is a
    collection-id field (``collection_id``, ``collection_ids``,
    ``source_collection_ids``), and no VALUE equals the id of any collection of
    the organization. The key check alone would miss a collection id under a
    new name; the value check is what makes a rename useless as an escape.

    The selection is ``[TEC:{C}, MKT:toda]`` against the folder catalog, so the
    turn really cites collections (the answer has sources) and their ids are
    the ones a leak would carry. The precondition asserts that, or a response
    with nothing to leak would pass vacuously.
    """
    sharer, recipient = await _seed_share_pair(pg_container.owner_url())
    collection_ids = await _org_collection_ids(pg_container.owner_url())
    assert _FOLDER_COLLECTIONS[(_TEC, _C)] in collection_ids, "precondition: catalog seeded"

    client = client_factory(_grants(sharer, (_TEC, _C), (_MKT, _C)))
    posted = _post_query(client, entries=[_entry(_TEC, _C), _entry(_MKT)])
    assert posted.status_code == 200, posted.text
    assert posted.json()["sources"], "precondition: the turn MUST cite something to leak"
    conversation_id = posted.json()["conversation_id"]

    listing = client.get("/conversations", headers=_BEARER)
    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)
    renamed = client.patch(
        f"/conversations/{conversation_id}", json={"title": "Renamed on the wire"}, headers=_BEARER
    )
    shared = client.post(
        f"/conversations/{conversation_id}/share",
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert shared.status_code == 201, shared.text
    copy_detail = client_factory(_grants(recipient, (_TEC, _C), (_MKT, _C))).get(
        f"/conversations/{shared.json()['id']}", headers=_BEARER
    )

    responses = {
        "POST /query": posted,
        "GET /conversations": listing,
        "GET /conversations/{id}": detail,
        "PATCH /conversations/{id}": renamed,
        "POST /conversations/{id}/share": shared,
        "GET /conversations/{copy}": copy_detail,
    }
    for label, resp in responses.items():
        assert resp.status_code in (200, 201), f"{label}: {resp.status_code} {resp.text}"
        for path, key, value in _walk_json(resp.json()):
            assert key not in _COLLECTION_KEYS, f"{label} exposes {path}: {value!r}"
            assert not (isinstance(value, str) and value in collection_ids), (
                f"{label} carries a collection id at {path}: {value!r}"
            )


# ---------------------------------------------------------------------------
# fragmentos-en-panel-de-fuentes: each citation carries the text the model saw
# (query-answering §las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual)
# ---------------------------------------------------------------------------

_MULTILINE_ACCENTED = [
    "Acorde suspendido: la tercera se reemplaza\npor una segunda o una cuarta.   \n\n  Tensión: sí.",
    "  Ejemplo práctico — Dsus4: Re, Sol, La\t\n",
    # A realistic ~1,500-character chunk: every other fixture is short enough
    # that a ``c.text[:200]`` preview cut anywhere on the path would pass.
    (
        "  Sección 4.2 — Acordes suspendidos y su resolución\n\n"
        "Un acorde suspendido reemplaza la tercera por una segunda (sus2) o por una cuarta "
        "(sus4). Al no tener tercera, el acorde no es mayor ni menor: queda en suspenso hasta "
        "que la voz suspendida resuelve, normalmente por grado conjunto descendente, sobre la "
        "tercera del mismo acorde.   \n"
        "En la práctica tonal, el Dsus4 (Re, Sol, La) resuelve sobre Re mayor (Re, Fa#, La): "
        "el Sol baja a Fa# y el resto de las voces se mantiene. En el jazz modal, en cambio, "
        "el acorde suspendido suele sostenerse sin resolver y funciona como color.\n\n"
        "Ejercicio 1: escribí la progresión I–IVsus4–IV–V7sus4–V7–I en Do mayor y señalá en "
        "cada compás qué nota es la suspensión, cuál es la preparación y cuál la resolución.\n"
        "Ejercicio 2: tocá la misma progresión transportada a Sol mayor y a Mi bemol mayor, "
        "manteniendo la conducción de voces más cercana posible entre acordes consecutivos.\n"
        "Ejercicio 3: analizá los primeros ocho compases del tema propuesto e identificá "
        "todas las suspensiones, incluidas las de la melodía y no solo las del acompañamiento.\n\n"
        "Nota del docente: la cuarta suspendida no debe confundirse con el acorde de onceava, "
        "que sí conserva la tercera; tampoco con el cuarto grado agregado (add11), que la "
        "superpone sin reemplazarla. Revisá la tabla 4.3 antes de la próxima clase.\t\n  "
    ),
]


@contextlib.contextmanager
def _retrieval_returning(chunks: list[Any]) -> Iterator[None]:
    """Make the real graph retrieve exactly ``chunks``; everything after it stays real."""
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    async def _fixed(self: Any, query_vector: Any, collection_ids: Any, top_k: int = 10) -> Any:
        return list(chunks)

    with patch.object(PgVectorRetrievalAdapter, "semantic_search", _fixed):
        yield


@pytest.mark.asyncio
async def test_turn_sources_persist_fragment_text_verbatim(client_factory: Any) -> None:
    """Multiline, accented text goes model -> response -> jsonb -> detail without a byte changed."""
    from mobeats_kb.ports.retrieval_port import RetrievedChunk

    owner = f"auth0|fragment-text-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P)))
    collection = _FOLDER_COLLECTIONS[(_TEC, _P)]
    chunks = [
        RetrievedChunk(
            chunk_id=str(uuid.uuid4()),
            text=text,
            source_url=f"acordes-{i}.pdf",
            chunk_index=i,
            score=0.9 - i / 10,
            source_id=str(uuid.uuid4()),
            collection_id=collection,
        )
        for i, text in enumerate(_MULTILINE_ACCENTED)
    ]

    with _retrieval_returning(chunks):
        posted = _post_query(client, entries=[_entry(_TEC, _P)])

    assert max(len(t) for t in _MULTILINE_ACCENTED) > 1_000, "needs the long fixture"
    assert posted.status_code == 200, posted.text
    sources = posted.json()["sources"]
    assert sorted(s["text"] for s in sources) == sorted(_MULTILINE_ACCENTED), sources
    for source in sources:
        chunk = next(c for c in chunks if c.source_url == source["source_url"])
        assert source == {
            "source_url": chunk.source_url,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
        }

    detail = client.get(f"/conversations/{posted.json()['conversation_id']}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    turns = detail.json()["turns"]
    assert len(turns) == 1
    assert turns[0]["sources"] == sources, "the persisted turn MUST read back identical"


@pytest.mark.asyncio
async def test_persisted_sources_carry_no_internal_ids(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Real retrieval over the catalog: three keys per citation, and no chunk/source/collection id."""
    owner = f"auth0|fragment-no-ids-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P), (_MKT, _C)))

    posted = _post_query(client, entries=[_entry(_TEC, _P), _entry(_MKT, _C)])
    assert posted.status_code == 200, posted.text
    cited_urls = sorted(_urls(posted))
    assert cited_urls == sorted([_folder_url(_TEC, _P), _folder_url(_MKT, _C)]), (
        "precondition: the turn cites two catalog chunks"
    )

    await _as_owner(app_conn, owner)
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT id::text, source_id::text, collection_id::text "
                "FROM chunks WHERE source_url = ANY(:urls)"
            ),
            {"urls": cited_urls},
        )
    ).fetchall()
    await app_conn.commit()
    internal_ids = {value for row in rows for value in row}
    assert len(rows) == 2 and len(internal_ids) == 6, f"precondition: ids are known: {rows}"

    detail = client.get(f"/conversations/{posted.json()['conversation_id']}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    for label, sources in (
        ("POST /query", posted.json()["sources"]),
        ("detail", detail.json()["turns"][0]["sources"]),
    ):
        assert len(sources) == 2, f"{label}: {sources}"
        for source in sources:
            assert set(source) == {"source_url", "chunk_index", "text"}, f"{label}: {source}"
            for value in source.values():
                assert not any(internal in str(value) for internal in internal_ids), (
                    f"{label} carries an internal id inside a citation: {source}"
                )


@pytest.mark.asyncio
async def test_a_legacy_turn_without_fragment_text_reads_back_unchanged(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """A turn persisted before ``text`` existed reads back as-is: no backfill, no error."""
    owner = f"auth0|fragment-legacy-{uuid.uuid4()}"
    client = client_factory(_grants(owner, (_TEC, _P)))
    conversation_id = await _seed_conversation(app_conn, owner_user_id=owner)
    legacy_sources = [{"source_url": "a.pdf", "chunk_index": 1}]

    await _as_owner(app_conn, owner)
    await app_conn.execute(
        sa.text(
            "INSERT INTO conversation_messages "
            "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
            "confidence, retrieval_agreement, sources, source_collection_ids) "
            "VALUES (:id, :org, :sub, :cid, 0, :q, :a, 0.5, 0.5, CAST(:src AS jsonb), "
            "CAST(:prov AS uuid[]))"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": _ORG_ID,
            "sub": owner,
            "cid": conversation_id,
            "q": "legacy question",
            "a": "legacy answer",
            "src": json.dumps(legacy_sources),
            "prov": [_FOLDER_COLLECTIONS[(_TEC, _P)]],
        },
    )
    await app_conn.commit()

    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)

    assert detail.status_code == 200, detail.text
    turns = detail.json()["turns"]
    assert len(turns) == 1
    assert turns[0]["sources"] == legacy_sources
    assert "text" not in turns[0]["sources"][0]
