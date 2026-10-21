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
import socket
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import patch

import httpx
import pytest
import sqlalchemy as sa
import uvicorn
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
from mobeats_kb.ports.llm_port import LLMDelta, LLMPort, LLMResult, LLMUnavailableError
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
    _VEN,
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


# ---------------------------------------------------------------------------
# POST /query/stream — harness
# ---------------------------------------------------------------------------

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_VEN_P = _FOLDER_COLLECTIONS[(_VEN, _P)]
_PIECES = ("Un acorde ", "suspendido ", "reemplaza la tercera.")


class _StreamingLLM(_FakeLLM):
    """``stream_with_usage`` with scripted deltas, an optional gate and an optional failure.

    ``hold_before`` blocks BEFORE emitting delta number ``hold_before`` until
    ``release`` is set; ``fail_before`` raises ``LLMUnavailableError`` there;
    ``hang`` never finishes after the last delta. Classification still goes
    through ``generate_tool`` (intent ``query``, or ``aggregate``).
    """

    def __init__(
        self,
        pieces: tuple[str, ...] = _PIECES,
        *,
        hold_before: int | None = None,
        fail_before: int | None = None,
        hang: bool = False,
        intent: str = "query",
    ) -> None:
        self.pieces = pieces
        self.hold_before = hold_before
        self.fail_before = fail_before
        self.hang = hang
        self.intent = intent
        self.held = asyncio.Event()
        self.release = asyncio.Event()
        self.prompts: list[str] = []

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        self.prompts.append(system + "\n" + json.dumps(messages, ensure_ascii=False))
        return {"intent": self.intent, "filters": {}}

    async def stream_with_usage(  # type: ignore[override]
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> AsyncIterator[LLMDelta | LLMResult]:
        self.prompts.append(system + "\n" + json.dumps(messages, ensure_ascii=False))
        for index, piece in enumerate(self.pieces):
            if index == self.hold_before:
                self.held.set()
                await self.release.wait()
            if index == self.fail_before:
                raise LLMUnavailableError("the provider dropped the stream")
            yield LLMDelta(piece)
        if self.hang:
            await asyncio.Event().wait()
        yield LLMResult(
            text="".join(self.pieces), model="fake-stream", input_tokens=7, output_tokens=3
        )


@dataclass
class _Frame:
    kind: str  # "ping" or the event name
    id: str | None = None
    data: Any = None


def _parse_sse(text: str) -> list[_Frame]:
    frames: list[_Frame] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        if block.startswith(":"):
            frames.append(_Frame(kind=block[1:].strip()))
            continue
        fields: dict[str, str] = {}
        for line in block.split("\n"):
            key, _, value = line.partition(": ")
            assert key not in fields, f"repeated field {key!r} in {block!r}"
            fields[key] = value
        assert {"id", "event", "data"} <= set(fields), f"not an SSE event frame: {block!r}"
        frames.append(
            _Frame(kind=fields["event"], id=fields["id"], data=json.loads(fields["data"]))
        )
    return frames


def _events(frames: list[_Frame]) -> list[_Frame]:
    return [f for f in frames if f.kind != "ping"]


class _Server(uvicorn.Server):
    """uvicorn in THIS loop, with a readiness event instead of a polling loop."""

    def __init__(self, config: uvicorn.Config) -> None:
        super().__init__(config)
        self.ready = asyncio.Event()

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        self.ready.set()


@contextlib.asynccontextmanager
async def _live_server() -> AsyncIterator[str]:
    """A REAL HTTP server for the app: bytes arrive as sent, and a client can leave early."""
    from mobeats_kb.api.main import app

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    # log_config=None: the default uvicorn LOGGING_CONFIG adds a StreamHandler to the
    # process-wide "uvicorn" logger and leaves it there, leaking into later tests
    # (test_configure_logging_does_not_touch_arq_or_uvicorn_namespaces failed in CI).
    server = _Server(uvicorn.Config(app, lifespan="off", log_level="warning", log_config=None))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        await asyncio.wait_for(server.ready.wait(), timeout=30)
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await task
        sock.close()


async def _until_held(llm: _StreamingLLM, request: asyncio.Task[Any]) -> None:
    """Wait for the LLM gate -- or fail with the response if the request ended first."""
    held = asyncio.create_task(llm.held.wait())
    await asyncio.wait({held, request}, timeout=30, return_when=asyncio.FIRST_COMPLETED)
    if not held.done():
        held.cancel()
        detail = (await request).text if request.done() else "still running"
        raise AssertionError(f"the generation gate was never reached: {detail}")


async def _drain_turns() -> None:
    from mobeats_kb.api.main import app

    await app.state.in_flight_turns.drain(30.0)


async def _stream(client: httpx.AsyncClient, body: dict[str, Any], **headers: str) -> Any:
    return await client.post("/query/stream", json=body, headers={**_BEARER, **headers})


async def _turns_of(client: httpx.AsyncClient, conversation_id: str) -> list[dict[str, Any]]:
    detail = await client.get(f"/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    return list(detail.json()["turns"])


@pytest.fixture(scope="module", autouse=True)
def _tabular_ventas(pg_container: PostgresEndpoint) -> None:
    """The Ventas/P folder holds an XLSX source: an aggregate question over it declines."""

    async def _mark() -> None:
        engine = _create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn.execute(
                sa.text(
                    "UPDATE sources SET config = jsonb_build_object('content_type', "
                    "CAST(:ct AS text)) WHERE collection_id = :col"
                ),
                {"ct": _XLSX, "col": _VEN_P},
            )
        await engine.dispose()

    asyncio.run(_mark())


# ---------------------------------------------------------------------------
# POST /query/stream — contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_stream_opens_with_200_event_stream_and_no_buffering_headers(
    turns: _Turns,
) -> None:
    owner = f"auth0|stream-viewer-{uuid.uuid4()}"
    claims = _claims(sub=owner, role="viewer", area_collection_ids={_TEC: _TEC_FOLDERS})

    async with turns.client(claims, _StreamingLLM()) as client:
        response = await _stream(client, _general())

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache, no-transform"
    assert response.headers["x-accel-buffering"] == "no"


@pytest.mark.asyncio
async def test_query_stream_emits_meta_sources_deltas_and_one_final(turns: _Turns) -> None:
    owner = f"auth0|stream-grammar-{uuid.uuid4()}"

    async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
        response = await _stream(client, _general())

    frames = _events(_parse_sse(response.text))
    assert [f.kind for f in frames] == ["meta", "sources", "delta", "delta", "delta", "final"]
    ids = [int(f.id or 0) for f in frames]
    assert ids == sorted(ids) and len(set(ids)) == len(ids), f"ids increase: {ids}"
    assert "".join(f.data["text"] for f in frames if f.kind == "delta") == "".join(_PIECES)
    assert frames[1].data["sources"], "the generator path cites the Tecnologia chunks"
    for citation in frames[1].data["sources"]:
        assert set(citation) == {"source_url", "chunk_index", "text"}
    meta = frames[0].data
    assert meta["protocol"] == 1
    assert meta["conversation_created"] is True
    assert meta["conversation_id"] == frames[-1].data["conversation_id"]


@pytest.mark.asyncio
async def test_query_stream_aggregate_decline_emits_meta_then_final(turns: _Turns) -> None:
    owner = f"auth0|stream-decline-{uuid.uuid4()}"
    claims = _claims(sub=owner, area_collection_ids={_VEN: (_VEN_P,)})

    async with turns.client(claims, _StreamingLLM(intent="aggregate")) as client:
        response = await _stream(client, _general(question="¿Cuántas filas tiene la planilla?"))

    frames = _events(_parse_sse(response.text))
    assert [f.kind for f in frames] == ["meta", "final"]
    assert frames[-1].data["sources"] == []


@pytest.mark.asyncio
async def test_stream_final_event_matches_the_json_query_response_shape(turns: _Turns) -> None:
    from mobeats_kb.api.schemas.query import QueryResponse

    owner = f"auth0|stream-shape-{uuid.uuid4()}"
    async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
        json_body = (await client.post("/query", json=_general(), headers=_BEARER)).json()
        final = _events(_parse_sse((await _stream(client, _general())).text))[-1]

    assert final.kind == "final"
    for body in (json_body, final.data):
        QueryResponse.model_validate(body)
    strip = {"conversation_id", "message_id"}
    assert {k: v for k, v in final.data.items() if k not in strip} == {
        k: v for k, v in json_body.items() if k not in strip
    }
    assert list(final.data) == list(json_body), "same keys, same order"


@pytest.mark.asyncio
async def test_stream_final_is_sent_after_the_turn_commit(turns: _Turns) -> None:
    owner = f"auth0|final-after-commit-{uuid.uuid4()}"
    llm = _StreamingLLM()
    turns.client(_tec_reader(owner), llm)  # installs the overrides on the shared app
    commits: list[float] = []

    def _commit(conn: Any) -> None:
        commits.append(asyncio.get_running_loop().time())

    sa_event.listen(turns.engine.sync_engine, "commit", _commit)
    try:
        async with _live_server() as base_url, httpx.AsyncClient(base_url=base_url) as http:
            async with http.stream("POST", "/query/stream", json=_general(), headers=_BEARER) as r:
                buffer = ""
                final_at = None
                async for chunk in r.aiter_text():
                    buffer += chunk
                    if "event: final" in buffer:
                        final_at = asyncio.get_running_loop().time()
                        commits_at_final = len(commits)
                        frames = _events(_parse_sse(buffer.rsplit("\n\n", 1)[0] + "\n\n"))
                        final = frames[-1].data
                        # Readable the moment `final` is received.
                        persisted = await _turns_of(http, final["conversation_id"])
                        break
    finally:
        sa_event.remove(turns.engine.sync_engine, "commit", _commit)

    assert final_at is not None
    assert commits_at_final >= 2, "T1 and T2 committed before `final` was received"
    assert commits[1] <= final_at
    assert [t["id"] for t in persisted] == [final["message_id"]]


@pytest.mark.asyncio
async def test_query_stream_foreign_conversation_is_http_404_before_any_event(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    other = f"auth0|stream-owner-b-{uuid.uuid4()}"
    foreign = await _seed_general_thread(app_conn, other, [("b answer", ())])
    owner = f"auth0|stream-owner-a-{uuid.uuid4()}"
    llm = _StreamingLLM()

    with _statements_by_transaction(turns.engine) as transactions:
        async with turns.client(_tec_reader(owner), llm) as client:
            response = await _stream(client, _general(conversation_id=foreign))

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert llm.prompts == [], "neither the analyzer nor the generator ran"
    statements = [s.lower() for txn in transactions for s in txn]
    assert not any(s.startswith(("insert", "update", "delete")) for s in statements)
    assert not any("from chunks" in s for s in statements), "no retrieval"


@pytest.mark.asyncio
async def test_query_stream_turn_conflict_after_200_is_an_in_band_error_event(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )
    from mobeats_kb.ports.conversation_repository_port import ConversationTurnConflictError

    owner = f"auth0|stream-409-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first", ())])

    async def _lost_the_race(self: Any, message: Any) -> Any:
        # What the adapter raises for SQLSTATE 23505 when the other submit committed first.
        raise ConversationTurnConflictError("turn_index taken")

    with patch.object(PostgresConversationRepository, "insert_message", _lost_the_race):
        async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
            json_409 = await client.post(
                "/query", json=_general(conversation_id=conversation_id), headers=_BEARER
            )
            streamed = await _stream(client, _general(conversation_id=conversation_id))

    assert json_409.status_code == 409
    assert streamed.status_code == 200
    terminal = _events(_parse_sse(streamed.text))[-1]
    assert terminal.kind == "error"
    assert terminal.data == {**json_409.json(), "instance": "/query/stream"}


@pytest.mark.asyncio
async def test_query_stream_conversation_deleted_mid_generation_is_in_band_410(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|stream-410-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first", ())])
    llm = _StreamingLLM(hold_before=1)

    async with turns.client(_tec_reader(owner), llm) as client:
        streaming = asyncio.create_task(_stream(client, _general(conversation_id=conversation_id)))
        await _until_held(llm, streaming)
        deleted = await client.delete(f"/conversations/{conversation_id}", headers=_BEARER)
        assert deleted.status_code == 204, deleted.text
        llm.release.set()
        response = await streaming
        gone = await client.get(f"/conversations/{conversation_id}", headers=_BEARER)

    terminal = _events(_parse_sse(response.text))[-1]
    assert terminal.kind == "error"
    assert terminal.data["status"] == 410
    assert terminal.data["type"].endswith("/conversation-vanished")
    assert gone.status_code == 404, "no turn and no conversation remain"


@pytest.mark.asyncio
async def test_llm_failure_mid_stream_persists_failed_turn_without_partial_text(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|stream-llm-down-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first", ())])

    async with turns.client(_tec_reader(owner), _StreamingLLM(fail_before=2)) as client:
        response = await _stream(client, _general(conversation_id=conversation_id))
        persisted = await _turns_of(client, conversation_id)

    frames = _events(_parse_sse(response.text))
    assert [f.kind for f in frames] == ["meta", "sources", "delta", "delta", "error"]
    assert frames[-1].data["status"] == 503
    assert len(persisted) == 2
    assert persisted[-1]["answer"] is None, "the failed turn is persisted with answer NULL"
    assert _PIECES[0] not in json.dumps(persisted[-1]), "the partial text is discarded"


@pytest.mark.asyncio
async def test_streaming_disabled_returns_503_and_json_query_still_serves(turns: _Turns) -> None:
    owner = f"auth0|stream-off-{uuid.uuid4()}"
    turns.tuning.tuning = QueryTuning(streaming_enabled=False)

    async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
        refused = await _stream(client, _general())
        listed_after_refusal = (await client.get("/conversations", headers=_BEARER)).json()
        served = await client.post("/query", json=_general(), headers=_BEARER)

    assert refused.status_code == 503
    assert refused.headers["content-type"].startswith("application/problem+json")
    assert refused.json()["type"].endswith("/streaming-disabled")
    assert listed_after_refusal["conversations"] == [], "the refusal wrote nothing"
    assert served.status_code == 200, served.text
    assert served.json()["message_id"]


@pytest.mark.asyncio
async def test_last_event_id_does_not_resume_a_stream(turns: _Turns) -> None:
    owner = f"auth0|stream-no-resume-{uuid.uuid4()}"

    async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
        first = _events(_parse_sse((await _stream(client, _general())).text))
        resumed = await _stream(client, _general(), **{"Last-Event-ID": "3"})
        again = _events(_parse_sse(resumed.text))

    assert again[0].kind == "meta" and again[0].id == "1"
    assert again[-1].data["message_id"] != first[-1].data["message_id"], "a new turn"


@pytest.mark.asyncio
async def test_query_tuning_is_resolved_once_per_request_from_claims_org(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|tuning-once-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first", ())])

    async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
        response = await _stream(client, _general(conversation_id=conversation_id))

    assert _events(_parse_sse(response.text))[-1].kind == "final"
    assert turns.tuning.calls == [_ORG_ID]


@pytest.mark.asyncio
async def test_no_pooled_connection_is_held_during_stream_generation(turns: _Turns) -> None:
    owner = f"auth0|pool-stream-{uuid.uuid4()}"
    llm = _StreamingLLM(hold_before=1)

    async with turns.client(_tec_reader(owner), llm) as client:
        request = asyncio.create_task(_stream(client, _general()))
        await _until_held(llm, request)
        held = await _settled_checkouts(turns.engine)
        llm.release.set()
        response = await request

    assert _events(_parse_sse(response.text))[-1].kind == "final"
    assert held == 0, f"{held} pooled connection(s) held during /query/stream generation"


@pytest.mark.asyncio
async def test_a_d8_hidden_turn_never_reaches_a_prompt_through_query_stream(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|d8-stream-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(
        app_conn,
        owner,
        [
            ("visible-answer-zero", (_TEC_FOLDERS[0],)),
            (f"the {_SECRET} plan", (_MKT_C,)),
            ("visible-answer-two", ()),
        ],
    )
    llm = _StreamingLLM()

    async with turns.client(_tec_reader(owner), llm) as client:
        response = await _stream(client, _general(conversation_id=conversation_id))

    assert _events(_parse_sse(response.text))[-1].kind == "final"
    assert len(llm.prompts) == 2, "analyzer + generator"
    assert all(_SECRET not in p for p in llm.prompts)
    assert all("visible-answer-zero" in p and "visible-answer-two" in p for p in llm.prompts)


# ---------------------------------------------------------------------------
# Heartbeat interval, disconnect and the duration ceiling
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_meta_announces_the_server_heartbeat_interval(turns: _Turns) -> None:
    owner = f"auth0|meta-interval-{uuid.uuid4()}"

    async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
        default = _events(_parse_sse((await _stream(client, _general())).text))[0]
        turns.tuning.tuning = QueryTuning(heartbeat_interval_s=7.0)
        tuned = _events(_parse_sse((await _stream(client, _general())).text))[0]

    assert default.data["heartbeat_interval_s"] == 15
    assert tuned.data["heartbeat_interval_s"] == 7


@pytest.mark.asyncio
async def test_client_disconnect_mid_stream_still_persists_the_full_turn(turns: _Turns) -> None:
    owner = f"auth0|disconnect-{uuid.uuid4()}"
    llm = _StreamingLLM(hold_before=2)
    turns.client(_tec_reader(owner), llm)  # installs the overrides on the shared app

    async with _live_server() as base_url, httpx.AsyncClient(base_url=base_url) as http:
        seen: list[str] = []
        conversation_id = None
        async with http.stream("POST", "/query/stream", json=_general(), headers=_BEARER) as r:
            assert r.status_code == 200
            buffer = ""
            async for chunk in r.aiter_text():
                buffer += chunk
                frames = _events(_parse_sse(buffer.rsplit("\n\n", 1)[0] + "\n\n"))
                seen = [f.kind for f in frames]
                if frames and frames[0].kind == "meta":
                    conversation_id = frames[0].data["conversation_id"]
                if "delta" in seen:
                    break  # the client leaves after the first delta
        llm.release.set()
        await _drain_turns()
        persisted = await _turns_of(http, str(conversation_id))

    assert "delta" in seen and "final" not in seen
    assert len(persisted) == 1
    assert persisted[0]["answer"] == "".join(_PIECES), "the FULL answer, not the part sent"


@pytest.mark.asyncio
async def test_stream_max_duration_persists_a_failed_turn(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|ceiling-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first", ())])
    tuning = QueryTuning()
    # The real minimum is 30 s. The ceiling is a VALUE the producer reads, so the
    # test shrinks it past validation instead of waiting half a minute.
    object.__setattr__(tuning, "turn_max_duration_s", 0.5)
    turns.tuning.tuning = tuning

    async with turns.client(_tec_reader(owner), _StreamingLLM(hang=True)) as client:
        response = await _stream(client, _general(conversation_id=conversation_id))
        persisted = await _turns_of(client, conversation_id)

    terminal = _events(_parse_sse(response.text))[-1]
    assert terminal.kind == "error"
    assert terminal.data["status"] == 503
    assert persisted[-1]["answer"] is None


@pytest.mark.asyncio
async def test_json_query_past_the_turn_ceiling_is_503_and_persists_a_failed_turn(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    """RELIABILITY-003: ``/query`` shares the orchestrator, and with it the ceiling.

    Kept on purpose for both transports (a hung provider would otherwise pin a
    worker), and declared: past ``turn_max_duration_s`` the JSON answer is a
    503 problem+json and the turn is persisted as failed, exactly like the stream.
    """
    owner = f"auth0|json-ceiling-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first", ())])
    tuning = QueryTuning()
    # Shrunk past validation (minimum 30 s), as in the stream test above.
    object.__setattr__(tuning, "turn_max_duration_s", 0.5)
    turns.tuning.tuning = tuning

    async with turns.client(_tec_reader(owner), _StreamingLLM(hang=True)) as client:
        try:
            response = await asyncio.wait_for(
                client.post(
                    "/query", json=_general(conversation_id=conversation_id), headers=_BEARER
                ),
                timeout=20,
            )
        except TimeoutError:
            pytest.fail("POST /query was not bounded by turn_max_duration_s")
        persisted = await _turns_of(client, conversation_id)

    assert response.status_code == 503, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    assert [turn["answer"] for turn in persisted] == ["first", None]


# ---------------------------------------------------------------------------
# rag.pipeline: thread, streaming and outcome (custom-spans-llm-rag, ADDED)
# ---------------------------------------------------------------------------


@pytest.fixture
def pipeline_spans() -> Iterator[Any]:
    """An in-memory exporter behind the GLOBAL provider, reset around the test."""
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from tests.unit.observability.conftest import _reset_tracer_provider

    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    try:
        yield exporter
    finally:
        exporter.clear()
        _reset_tracer_provider()


def _pipeline_span(exporter: Any) -> Any:
    spans = [s for s in exporter.get_finished_spans() if s.name == "rag.pipeline"]
    assert len(spans) == 1, f"exactly one finished rag.pipeline; got {len(spans)}"
    return spans[0]


@pytest.mark.asyncio
async def test_stream_turn_span_reports_history_ttft_and_outcome(
    turns: _Turns, app_conn: AsyncConnection, pipeline_spans: Any
) -> None:
    owner = f"auth0|span-stream-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(
        app_conn, owner, [("answer zero", ()), ("answer one", ())]
    )

    async with turns.client(_tec_reader(owner), _StreamingLLM()) as client:
        response = await _stream(client, _general(conversation_id=conversation_id))
    assert _events(_parse_sse(response.text))[-1].kind == "final"
    await _drain_turns()

    span = _pipeline_span(pipeline_spans)
    assert span.attributes.get("query.transport") == "stream"
    assert span.attributes.get("rag.history.turns") == 2
    assert (span.attributes.get("rag.history.chars") or 0) > 0
    assert (span.attributes.get("rag.stream.ttft_ms") or -1) >= 0
    assert span.attributes.get("rag.stream.outcome") == "completed"


@pytest.mark.asyncio
async def test_stream_turn_span_reports_an_error_outcome(
    turns: _Turns, app_conn: AsyncConnection, pipeline_spans: Any
) -> None:
    owner = f"auth0|span-error-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first", ())])

    async with turns.client(_tec_reader(owner), _StreamingLLM(fail_before=0)) as client:
        response = await _stream(client, _general(conversation_id=conversation_id))
    assert _events(_parse_sse(response.text))[-1].kind == "error"
    await _drain_turns()

    span = _pipeline_span(pipeline_spans)
    assert span.attributes.get("rag.stream.outcome") == "error"
    assert "rag.stream.ttft_ms" not in span.attributes, "no delta was ever sent"


async def _leave_after_first_delta(http: httpx.AsyncClient) -> list[str]:
    seen: list[str] = []
    async with http.stream("POST", "/query/stream", json=_general(), headers=_BEARER) as r:
        assert r.status_code == 200
        buffer = ""
        async for chunk in r.aiter_text():
            buffer += chunk
            seen = [f.kind for f in _events(_parse_sse(buffer.rsplit("\n\n", 1)[0] + "\n\n"))]
            if "delta" in seen:
                break
    return seen


@pytest.mark.asyncio
async def test_stream_turn_span_reports_a_disconnect(turns: _Turns, pipeline_spans: Any) -> None:
    owner = f"auth0|span-disconnect-{uuid.uuid4()}"
    llm = _StreamingLLM(hold_before=1)
    turns.client(_tec_reader(owner), llm)  # installs the overrides on the shared app

    async with _live_server() as base_url, httpx.AsyncClient(base_url=base_url) as http:
        seen = await _leave_after_first_delta(http)
        llm.release.set()
        await _drain_turns()

    assert "final" not in seen
    span = _pipeline_span(pipeline_spans)
    assert span.attributes.get("rag.stream.outcome") == "disconnected"


@pytest.mark.asyncio
async def test_rag_pipeline_span_closes_after_a_client_disconnect(
    turns: _Turns, pipeline_spans: Any
) -> None:
    owner = f"auth0|span-closes-{uuid.uuid4()}"
    llm = _StreamingLLM(hold_before=1)
    turns.client(_tec_reader(owner), llm)

    async with _live_server() as base_url, httpx.AsyncClient(base_url=base_url) as http:
        await _leave_after_first_delta(http)
        assert not [s for s in pipeline_spans.get_finished_spans() if s.name == "rag.pipeline"]
        llm.release.set()
        await _drain_turns()

    span = _pipeline_span(pipeline_spans)
    assert span.attributes.get("conversation.turn_index") == 0, "closed AFTER T2 persisted the turn"
    assert span.end_time is not None


# ---------------------------------------------------------------------------
# evaluacion-de-respuestas: retrieval_question is server-only
# (query-answering §el-resultado-del-use-case-expone-retrieval-question-solo-del-lado-del-servidor)
#
# api/query_turn.py builds every response and stored row field by field, so these
# are expected GREEN from the start; mutation 3.1 is what proves they can fail.
# Each test first asserts that the server-side result DID carry the sentinel, so
# its absence from the wire is the whitelist and not a rewrite that never ran.
# ---------------------------------------------------------------------------

_REWRITE_SENTINEL = "REESCRITURA-CENTINELA"


class _RewritingLLM(_StreamingLLM):
    """A follow-up's analyzer rewrites the question to the sentinel; nothing else says it."""

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        result = await super().generate_tool(system, messages, tools, tool_choice)
        return {**result, "standalone_question": _REWRITE_SENTINEL}


@contextlib.contextmanager
def _shaped_results() -> Iterator[list[dict[str, Any]]]:
    """Every use-case result the turn produced, read where the server still holds it."""
    from mobeats_kb.application.use_cases import query_knowledge

    shaped: list[dict[str, Any]] = []
    original = query_knowledge._shape_result

    def _recording(result: dict[str, Any]) -> dict[str, Any]:
        out = original(result)
        shaped.append(out)
        return out

    with patch.object(query_knowledge, "_shape_result", _recording):
        yield shaped


async def _stored_turns_text(conn: AsyncConnection, owner: str, conversation_id: str) -> str:
    async with conn.begin():
        await _as_owner(conn, owner)
        rows = await conn.execute(
            sa.text(
                "SELECT row_to_json(m)::text FROM conversation_messages m "
                "WHERE m.conversation_id = :cid ORDER BY m.turn_index"
            ),
            {"cid": conversation_id},
        )
        return "\n".join(row[0] for row in rows)


@pytest.mark.asyncio
async def test_query_response_never_carries_the_retrieval_question(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|rq-json-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first answer", ())])

    with _shaped_results() as shaped:
        async with turns.client(_tec_reader(owner), _RewritingLLM()) as client:
            response = await client.post(
                "/query", json=_general(conversation_id=conversation_id), headers=_BEARER
            )

    assert response.status_code == 200, response.text
    assert [r["retrieval_question"] for r in shaped] == [_REWRITE_SENTINEL], (
        "control: the server-side result carried the rewrite"
    )
    assert "retrieval_question" not in response.text
    assert _REWRITE_SENTINEL not in response.text


@pytest.mark.asyncio
async def test_query_stream_events_never_carry_the_retrieval_question(
    turns: _Turns, app_conn: AsyncConnection
) -> None:
    owner = f"auth0|rq-stream-{uuid.uuid4()}"
    conversation_id = await _seed_general_thread(app_conn, owner, [("first answer", ())])

    with _shaped_results() as shaped:
        async with turns.client(_tec_reader(owner), _RewritingLLM()) as client:
            response = await _stream(client, _general(conversation_id=conversation_id))
        await _drain_turns()

    assert response.status_code == 200, response.text
    assert [r["retrieval_question"] for r in shaped] == [_REWRITE_SENTINEL], (
        "control: the server-side result carried the rewrite"
    )
    frames = _events(_parse_sse(response.text))
    assert [f.kind for f in frames][-1] == "final", "the stream ran to its final event"
    for frame in frames:
        raw = json.dumps(frame.data, ensure_ascii=False)
        assert "retrieval_question" not in raw, f"{frame.kind} carries the key"
        assert _REWRITE_SENTINEL not in raw, f"{frame.kind} carries the rewrite"
    assert "retrieval_question" not in response.text
    assert _REWRITE_SENTINEL not in response.text

    stored = await _stored_turns_text(app_conn, owner, conversation_id)
    assert "first answer" in stored and "previous question 0" in stored, "control: rows read"
    assert len(stored.splitlines()) == 2, "the new turn was persisted next to the seeded one"
    assert _REWRITE_SENTINEL not in stored
