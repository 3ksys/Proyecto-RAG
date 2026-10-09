"""Integration tests: the turn orchestrator shared by ``POST /query`` and ``POST /query/stream``.

Spec: query-answering §router-composition-root-set-tenant-guc-antes-de-retrieval (MODIFIED),
      §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos,
      §los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto
Design: D4 (T0/T1/T2, no pooled connection during generation), D5 (history), D7 (tuning)

THE HARNESS (unit 4.0)
----------------------
``httpx.ASGITransport`` BUFFERS the whole response body: it awaits the ASGI app to
completion and only then hands the client a response (httpx 0.28.1,
``_transports/asgi.py``; measured with a gated StreamingResponse: headers and both
chunks arrived together after the gate opened). It never delivers
``http.disconnect`` before the app finishes either. So:

* tests that only need a request IN FLIGHT (the pool test) or the WHOLE body
  (ordering, transactions, prompts) use ``ASGITransport`` in the test's own loop;
* tests whose meaning depends on bytes arriving incrementally or on the client
  leaving early (disconnect) run against a REAL uvicorn server started in-process
  on 127.0.0.1 and read with ``httpx.AsyncClient.stream``. A disconnect test over
  ``ASGITransport`` would be vacuous.

The engine here keeps SQLAlchemy's default ``QueuePool`` (the persist-turn suite
uses ``NullPool``): ``engine.pool.checkedout()`` is the instrument of
``test_no_pooled_connection_is_held_during_generation`` and ``NullPool`` does not
count. Everything runs in the test's event loop, so the pool is never shared
across loops.

Read the result only as ``N passed / 0 skipped`` under ``KB_REQUIRE_INTEGRATION=1``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from sqlalchemy import event as sa_event
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine as _create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_query_tuning,
    get_search_adapter,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.query_tuning_port import QueryTuning, QueryTuningPort
from tests.conftest import make_auth_override
from tests.integration.test_query_persists_turn import (
    _APP_PASSWORD,
    _APP_USER,
    _BEARER,
    _C,
    _DB_NAME,
    _FOLDER_COLLECTIONS,
    _MKT,
    _ORG_ID,
    _OWNER_PASSWORD,
    _OWNER_USER,
    _P,
    _PG_IMAGE,
    _QUESTION,
    _R,
    _TEC,
    _claims,
    _FakeEmbedding,
    _FakeLLM,
    _FakeSearch,
    _seed_tenancy,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_TEC_FOLDERS = tuple(_FOLDER_COLLECTIONS[(_TEC, level)] for level in (_P, _R, _C))
_MKT_C = _FOLDER_COLLECTIONS[(_MKT, _C)]
_SECRET = "SECRETO-MKT"


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class _CapturingLLM(_FakeLLM):
    """Records every prompt the analyzer (tool call) and the generator receive."""

    def __init__(self) -> None:
        self.tool_prompts: list[str] = []
        self.generation_prompts: list[str] = []

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        self.generation_prompts.append(system + "\n" + json.dumps(messages, ensure_ascii=False))
        return await super().generate(system, messages, max_tokens, temperature)

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        self.tool_prompts.append(system + "\n" + json.dumps(messages, ensure_ascii=False))
        return await super().generate_tool(system, messages, tools, tool_choice)


class _GatedLLM(_FakeLLM):
    """Blocks GENERATION (never classification) until the test opens the gate."""

    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        self.entered.set()
        await self.release.wait()
        return await super().generate(system, messages, max_tokens, temperature)


@dataclass
class _SpyTuning(QueryTuningPort):
    """A ``QueryTuningPort`` that returns a fixed value and records every call."""

    tuning: QueryTuning = field(default_factory=QueryTuning)
    calls: list[str] = field(default_factory=list)

    async def for_org(self, org_id: str) -> QueryTuning:
        self.calls.append(org_id)
        return self.tuning


# ---------------------------------------------------------------------------
# Container, app and seeds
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
        asyncio.run(_seed_tenancy(endpoint.owner_url()))
        yield endpoint


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = _create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@dataclass
class _Turns:
    """The app wired to a pooled engine in THIS loop; ``client`` builds an in-loop client."""

    engine: AsyncEngine
    tuning: _SpyTuning

    def client(self, claims: Claims, llm: LLMPort | None = None) -> httpx.AsyncClient:
        from mobeats_kb.api.main import app

        model = llm or _FakeLLM()
        app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
        app.dependency_overrides[get_rbac_service] = RbacService
        app.dependency_overrides[get_llm_adapter] = lambda: model
        app.dependency_overrides[get_fast_llm_adapter] = lambda: model
        app.dependency_overrides[get_embedding_adapter] = _FakeEmbedding
        app.dependency_overrides[get_search_adapter] = _FakeSearch
        app.dependency_overrides[get_query_tuning] = lambda: self.tuning
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://kb")


@pytest.fixture
async def turns(app_engine_url: str) -> AsyncIterator[_Turns]:
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

    engine = _create_async_engine(app_engine_url)  # QueuePool: checkedout() is observable
    sm = async_sessionmaker(engine, expire_on_commit=False)
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    try:
        yield _Turns(engine=engine, tuning=_SpyTuning())
    finally:
        in_flight = getattr(app.state, "in_flight_turns", None)
        if in_flight is not None:
            await in_flight.drain(10.0)
        app.dependency_overrides.clear()
        await engine.dispose()


async def _as_owner(conn: AsyncConnection, owner: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner})


async def _seed_general_thread(
    conn: AsyncConnection, owner: str, turns: list[tuple[str, tuple[str, ...] | None]]
) -> str:
    """A General conversation of ``owner`` with ``turns`` = [(answer, provenance), ...]."""
    conversation_id = str(uuid.uuid4())
    async with conn.begin():
        await _as_owner(conn, owner)
        await conn.execute(
            sa.text(
                "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
                "VALUES (:id, :org, :sub, 'thread', 'general')"
            ),
            {"id": conversation_id, "org": _ORG_ID, "sub": owner},
        )
        for index, (answer, provenance) in enumerate(turns):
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
                    "idx": index,
                    "q": f"previous question {index}",
                    "a": answer,
                    "prov": None if provenance is None else list(provenance),
                },
            )
    return conversation_id


def _tec_reader(owner: str) -> Claims:
    """A reader of every Tecnologia folder and of NOTHING in Marketing."""
    return _claims(sub=owner, area_collection_ids={_TEC: _TEC_FOLDERS})


def _general(**body: Any) -> dict[str, Any]:
    return {"question": _QUESTION, "scope_kind": "general", **body}


async def _settled_checkouts(engine: AsyncEngine, deadline_s: float = 5.0) -> int:
    """Pooled connections checked out once T1 had the chance to close, LLM still gated.

    The generator node emits ``sources`` and calls the model in the same
    breath, while the orchestrator closes T1 on another task when it reads that
    event -- a COMMIT round trip later. So "the gate was entered" is observed a
    few milliseconds BEFORE the release. The LLM stays blocked for the whole
    poll, so every observation is still "during generation"; a T1 that never
    closes keeps the count at 1 until the deadline and the test fails.
    """
    pool: Any = engine.pool
    loop = asyncio.get_running_loop()
    released = asyncio.Event()

    def _check() -> None:
        if pool.checkedout() == 0:
            released.set()

    def _on_checkin(dbapi_connection: Any, record: Any) -> None:
        # Fired BEFORE the pool decrements its count: re-check on the next tick.
        loop.call_soon(_check)

    sa_event.listen(engine.sync_engine.pool, "checkin", _on_checkin)
    try:
        _check()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(released.wait(), deadline_s)
    finally:
        sa_event.remove(engine.sync_engine.pool, "checkin", _on_checkin)
    return int(pool.checkedout())


@contextlib.contextmanager
def _statements_by_transaction(engine: AsyncEngine) -> Iterator[list[list[str]]]:
    """Every statement PostgreSQL received, grouped by the transaction that ran it."""
    transactions: list[list[str]] = []

    def _begin(conn: Any) -> None:
        transactions.append([])

    def _statement(
        conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, many: bool
    ) -> None:
        if not transactions:
            transactions.append([])
        transactions[-1].append(statement)

    sa_event.listen(engine.sync_engine, "begin", _begin)
    sa_event.listen(engine.sync_engine, "before_cursor_execute", _statement)
    try:
        yield transactions
    finally:
        sa_event.remove(engine.sync_engine, "begin", _begin)
        sa_event.remove(engine.sync_engine, "before_cursor_execute", _statement)


# ---------------------------------------------------------------------------
# T0 / T1 / T2 — every transaction arms the GUC, and none is held during generation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_each_turn_transaction_arms_the_tenant_guc_first(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|three-txn-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first answer", ())])

    with _statements_by_transaction(turns.engine) as transactions:
        async with turns.client(_tec_reader(owner)) as client:
            response = await client.post(
                "/query", json=_general(conversation_id=conversation_id), headers=_BEARER
            )
    assert response.status_code == 200, response.text

    assert len(transactions) == 3, (
        "a follow-up runs exactly three transactions (T0 read+authorize, T1 retrieval, "
        f"T2 writes); got {len(transactions)}:\n" + "\n---\n".join(map(str, transactions))
    )
    for index, statements in enumerate(transactions):
        head = statements[:2]
        assert all("set_config" in s for s in head), (
            f"T{index} MUST open with the two set_config calls; got {statements[:3]}"
        )
        assert "app.current_org_id" in head[0] + head[1]
        assert "app.current_user_id" in head[0] + head[1]
        assert all("set_config" not in s for s in statements[2:]), (
            f"exactly two set_config per transaction; T{index}: {statements}"
        )


@pytest.mark.asyncio
async def test_no_pooled_connection_is_held_during_generation(turns: _Turns) -> None:
    owner = f"auth0|pool-{uuid.uuid4()}"
    llm = _GatedLLM()

    async with turns.client(_tec_reader(owner), llm) as client:
        request = asyncio.create_task(client.post("/query", json=_general(), headers=_BEARER))
        await asyncio.wait_for(llm.entered.wait(), timeout=30)
        held = await _settled_checkouts(turns.engine)
        llm.release.set()
        response = await request

    assert response.status_code == 200, response.text
    assert held == 0, (
        f"{held} pooled connection(s) held while the LLM generates: T1 MUST be closed "
        "when the sources are known, before generation starts"
    )


# ---------------------------------------------------------------------------
# History: D8 on the way into the prompt, and history_turns = 0
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_d8_hidden_turn_never_reaches_the_rewrite_or_generator_prompt(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|d8-history-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(
        app_conn,
        owner,
        [
            ("visible-answer-zero", (_TEC_FOLDERS[0],)),
            (f"the {_SECRET} plan", (_MKT_C,)),  # the reader lost (Marketing, C)
            ("visible-answer-two", ()),
        ],
    )
    llm = _CapturingLLM()

    async with turns.client(_tec_reader(owner), llm) as client:
        response = await client.post(
            "/query", json=_general(conversation_id=conversation_id), headers=_BEARER
        )

    assert response.status_code == 200, response.text
    assert llm.tool_prompts and llm.generation_prompts, "both LLM calls ran"
    for prompt in llm.tool_prompts + llm.generation_prompts:
        assert _SECRET not in prompt, "a D8-hidden turn reached an LLM prompt"
    # Control: the two VISIBLE turns did reach both prompts, so the absence above is
    # the filter and not a history that was never wired.
    for visible in ("visible-answer-zero", "visible-answer-two"):
        assert any(visible in p for p in llm.tool_prompts), f"{visible} missing from rewrite"
        assert any(visible in p for p in llm.generation_prompts), f"{visible} missing from answer"


@pytest.mark.asyncio
async def test_zero_history_turns_disables_history_and_rewrite(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|zero-history-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(
        app_conn, owner, [("visible-answer-zero", (_TEC_FOLDERS[0],))]
    )

    # Control: with the default (3) the thread reaches the analyzer.
    control = _CapturingLLM()
    async with turns.client(_tec_reader(owner), control) as client:
        first = await client.post(
            "/query", json=_general(conversation_id=conversation_id), headers=_BEARER
        )
    assert first.status_code == 200, first.text
    assert any("visible-answer-zero" in p for p in control.tool_prompts)

    turns.tuning.tuning = QueryTuning(history_turns=0)
    llm = _CapturingLLM()
    with _statements_by_transaction(turns.engine) as transactions:
        async with turns.client(_tec_reader(owner), llm) as client:
            second = await client.post(
                "/query", json=_general(conversation_id=conversation_id), headers=_BEARER
            )

    assert second.status_code == 200, second.text
    statements = [s for txn in transactions for s in txn]
    assert not any("ORDER BY m.turn_index DESC" in s for s in statements), (
        "history_turns = 0 MUST NOT read the history at all"
    )
    for prompt in llm.tool_prompts + llm.generation_prompts:
        assert "visible-answer-zero" not in prompt
        assert "<conversation_history>" not in prompt
