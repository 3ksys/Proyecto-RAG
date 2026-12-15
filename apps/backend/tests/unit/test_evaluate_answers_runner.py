"""Tests for the evaluation runner (``evaluate_answers.runner``).

Spec: rag-evaluation §el-runner-compone-el-use-case-igual-que-t1-y-no-persiste,
      §los-turnos-de-un-caso-se-encadenan-en-vivo,
      §metricas-deterministicas-de-retrieval-citas-y-latencia (TTFT and latency).

The runner composes ``QueryKnowledgeUseCase`` like T1 of ``api/query_turn.py`` does,
WITHOUT touching that module: the duplication is pinned by comparing the kwargs both
pass to the constructor. No database here: a recording fake connection stands in for
the session, and the real graph runs on fake ports.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mobeats_kb.application.use_cases.query_knowledge import (
    Completed,
    Delta,
    QueryKnowledgeUseCase,
    Sources,
)
from mobeats_kb.infrastructure.ops.evaluate_answers import runner as runner_module
from mobeats_kb.infrastructure.ops.evaluate_answers.dataset import (
    EvalCase,
    EvalDataset,
    EvalTurn,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.runner import (
    EVAL_RUNNER_SUB,
    EvaluationRunner,
    RunnerPorts,
)
from mobeats_kb.ports.query_tuning_port import QueryTuning, QueryTuningPort
from tests.support.llm_stream import scripted_stream

_ORG = str(uuid.uuid4())
_COLLECTION = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Fakes: a recording connection/session, the real graph's ports, a tuning port
# ---------------------------------------------------------------------------


class _Result:
    def __init__(self, rows: Sequence[tuple[Any, ...]]) -> None:
        self._rows = list(rows)

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


@dataclass
class _RecordingConn:
    """Records every statement; the semantic search answers one chunk row."""

    statements: list[str] = field(default_factory=list)

    async def execute(self, statement: Any, params: Any = None) -> _Result:
        sql = str(statement)
        self.statements.append(sql)
        if "FROM chunks" in sql:
            return _Result(
                [("c1", "Synthetic fragment.", "synthetic-a.md", 0, "s1", 0.9, _COLLECTION)]
            )
        return _Result([])


@dataclass
class _FakeSession:
    conn: _RecordingConn
    events: list[str]

    async def __aenter__(self) -> _FakeSession:
        self.events.append("open")
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.events.append("close")

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[None]:
        self.events.append("begin")
        yield
        self.events.append("commit")

    async def connection(self) -> _RecordingConn:
        return self.conn

    async def commit(self) -> None:
        self.events.append("commit")

    async def rollback(self) -> None:
        self.events.append("rollback")


@dataclass
class _FakeSessionmaker:
    conn: _RecordingConn = field(default_factory=_RecordingConn)
    events: list[str] = field(default_factory=list)

    def __call__(self) -> _FakeSession:
        return _FakeSession(self.conn, self.events)


@dataclass
class _Tuning(QueryTuningPort):
    tuning: QueryTuning = field(default_factory=QueryTuning)
    calls: list[str] = field(default_factory=list)

    async def for_org(self, org_id: str) -> QueryTuning:
        self.calls.append(org_id)
        return self.tuning


def _graph_ports(answer: str = "Synthetic answer [source: synthetic-a.md].") -> dict[str, Any]:
    from mobeats_kb.domain.value_objects.embedding import Embedding
    from mobeats_kb.ports.llm_port import LLMResult

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=Embedding(values=(0.1,) * 8))
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])
    llm = AsyncMock()
    llm.generate_tool = AsyncMock(return_value={"intent": "query", "filters": {}})
    llm.stream_with_usage = scripted_stream(
        LLMResult(text=answer, model="fake-model", input_tokens=5, output_tokens=3)
    )
    return {"embedding": embedding, "search": search, "llm": llm}


def _ports(
    sm: _FakeSessionmaker | None = None,
    tuning: QueryTuning | None = None,
    graph: dict[str, Any] | None = None,
) -> RunnerPorts:
    g = graph or _graph_ports()
    return RunnerPorts(
        sessionmaker=sm or _FakeSessionmaker(),
        embedding=g["embedding"],
        search=g["search"],
        llm=g["llm"],
        fast_llm=g["llm"],
        tuning=_Tuning(tuning or QueryTuning()),
    )


def _runner(ports: RunnerPorts, **kwargs: Any) -> EvaluationRunner:
    return EvaluationRunner(
        ports=ports, org_id=_ORG, collection_ids=(_COLLECTION,), top_k=5, **kwargs
    )


def _dataset(*cases: tuple[str, int]) -> EvalDataset:
    """``cases`` = (id, number of turns); questions are ``{id}-q{n}``."""
    return EvalDataset(
        format_version=1,
        cases=tuple(
            EvalCase(
                id=cid,
                turns=tuple(
                    EvalTurn(question=f"{cid}-q{n}", expected_sources=("synthetic-a.md",))
                    for n in range(1, count + 1)
                ),
            )
            for cid, count in cases
        ),
        sha256="0" * 64,
    )


def _settings(aggregate_guard_enabled: bool) -> SimpleNamespace:
    return SimpleNamespace(aggregate_guard_enabled=aggregate_guard_enabled)


@dataclass
class _ScriptedUseCase:
    """Stands in for ``QueryKnowledgeUseCase``: records its constructor kwargs
    (``constructions``), the history of each turn and the scope it streamed with
    (``streamed``), and answers ``answer_for(question)``; ``fail_on`` raises for that
    question."""

    answers: dict[str, str | None] = field(default_factory=dict)
    fail_on: frozenset[str] = frozenset()
    histories: list[tuple[str, list[dict[str, Any]]]] = field(default_factory=list)
    streamed: list[dict[str, Any]] = field(default_factory=list)
    constructions: list[dict[str, Any]] = field(default_factory=list)

    def factory(self, **kwargs: Any) -> _ScriptedUseCase:
        self.constructions.append(kwargs)
        return self

    async def stream(
        self,
        *,
        question: str,
        collection_ids: Sequence[str],
        org_id: str,
        top_k: int = 10,
        history: Sequence[Any] = (),
    ) -> AsyncIterator[Any]:
        self.streamed.append(
            {
                "question": question,
                "collection_ids": collection_ids,
                "org_id": org_id,
                "top_k": top_k,
            }
        )
        self.histories.append((question, [dict(t) for t in history]))
        if question in self.fail_on:
            raise RuntimeError(f"boom on {question}")
        answer = self.answers.get(question, f"answer to {question}")
        yield Sources(sources=[{"source_url": "synthetic-a.md", "chunk_index": 0, "text": "t"}])
        if answer:
            yield Delta(text=answer)
        yield Completed(
            {
                "answer": answer,
                "sources": [{"source_url": "synthetic-a.md", "chunk_index": 0, "text": "t"}],
                "source_collection_ids": (_COLLECTION,),
                "confidence": 0.5,
                "usage": None,
                "retrieval_question": question,
            }
        )


# ---------------------------------------------------------------------------
# Composition: like T1, GUC first, no writes
# ---------------------------------------------------------------------------


def _kwargs_shape(kwargs: dict[str, Any]) -> dict[str, type]:
    return {name: type(value) for name, value in kwargs.items()}


@pytest.mark.asyncio
async def test_evaluate_answers_builds_the_use_case_like_the_query_turn() -> None:
    from mobeats_kb.api.query_turn import QueryTurn, TurnPlan
    from mobeats_kb.ports.auth_port import Claims

    graph = _graph_ports()
    constructions: list[dict[str, Any]] = []
    original_init = QueryKnowledgeUseCase.__init__

    def _spy_init(self: QueryKnowledgeUseCase, **kwargs: Any) -> None:
        constructions.append(kwargs)
        original_init(self, **kwargs)

    # A NON-default value, so a hard-coded ``True`` in either composition shows up.
    guard_off = _settings(aggregate_guard_enabled=False)
    with (
        patch.object(QueryKnowledgeUseCase, "__init__", _spy_init),
        patch("mobeats_kb.api.query_turn.get_settings", return_value=guard_off),
        patch.object(runner_module, "get_settings", return_value=guard_off),
    ):
        # T1, exactly as the API runs it, on fake dependencies.
        claims = Claims(
            sub="auth0|u", org_id=_ORG, project_ids=(), roles={}, jti="j", exp=0, raw={}
        )
        turn = QueryTurn(
            authorized=MagicMock(claims=claims),
            rbac=MagicMock(),
            sm=_FakeSessionmaker(),  # type: ignore[arg-type]
            llm=graph["llm"],
            fast_llm=graph["llm"],
            embedding=graph["embedding"],
            search=graph["search"],
            # NON-default, so a hard-coded ``True`` in either composition shows up.
            tuning=QueryTuning(inventory_enabled=False),
            transport="json",
        )
        plan = TurnPlan(
            question="q",
            top_k=5,
            conversation_id="c",
            conversation_created=False,
            new_conversation=None,
            collection_ids=(_COLLECTION,),
            reauthorization=None,
            history=(),
        )
        t1_state = await turn._retrieve_and_generate(plan, lambda _e: None)
        turn.finish()
        # The tool, on the same fakes.
        result = await _runner(
            _ports(tuning=QueryTuning(inventory_enabled=False), graph=graph)
        ).run(_dataset(("one", 1)), runs=1)

    assert t1_state["answer"], "control: T1 really ran the turn"
    assert result.runs[0].cases[0].turns[0].error is None, "control: the tool ran the turn"
    t1, tool = constructions
    assert sorted(tool) == sorted(t1), "same kwarg names"
    assert _kwargs_shape(tool) == _kwargs_shape(t1), "same type per kwarg"
    assert tool["aggregate_guard_enabled"] is t1["aggregate_guard_enabled"] is False
    assert tool["inventory_enabled"] is t1["inventory_enabled"] is False


@pytest.mark.asyncio
async def test_evaluate_answers_arms_the_tenant_guc_before_retrieval() -> None:
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    order: list[tuple[str, Any]] = []
    real_guc = runner_module.set_tenant_guc
    real_search = PgVectorRetrievalAdapter.semantic_search

    async def _guc(conn: Any, claims: Any) -> None:
        order.append(("guc", claims))
        await real_guc(conn, claims)

    async def _search(self: Any, *args: Any, **kwargs: Any) -> Any:
        order.append(("search", None))
        return await real_search(self, *args, **kwargs)

    with (
        patch.object(runner_module, "set_tenant_guc", _guc),
        patch.object(PgVectorRetrievalAdapter, "semantic_search", _search),
    ):
        await _runner(_ports()).run(_dataset(("one", 2)), runs=1)

    assert [kind for kind, _ in order] == ["guc", "search", "guc", "search"], order
    for kind, claims in order:
        if kind == "guc":
            assert claims.org_id == _ORG
            assert claims.sub == EVAL_RUNNER_SUB == "eval-runner"


@pytest.mark.asyncio
async def test_evaluate_answers_never_writes_to_the_database() -> None:
    from mobeats_kb.infrastructure.persistence.postgres import conversation_repository

    sm = _FakeSessionmaker()
    built: list[Any] = []
    original_init = conversation_repository.PostgresConversationRepository.__init__

    def _spy(self: Any, *args: Any, **kwargs: Any) -> None:
        built.append(args)
        original_init(self, *args, **kwargs)

    with patch.object(conversation_repository.PostgresConversationRepository, "__init__", _spy):
        result = await _runner(_ports(sm)).run(_dataset(("a", 2), ("b", 3)), runs=1)

    assert all(t.error is None for c in result.runs[0].cases for t in c.turns)
    statements = [s.strip().upper() for s in sm.conn.statements]
    assert any("FROM CHUNKS" in s for s in statements), "control: retrieval read the database"
    for verb in ("INSERT", "UPDATE", "DELETE"):
        # Word boundaries: ``deleted_at`` is a column every read filters on.
        hits = [s for s in statements if re.search(rf"\b{verb}\b", s)]
        assert not hits, f"{verb} reached the database: {hits}"
    assert all(s.startswith("SELECT") for s in statements), statements
    assert built == [], "the conversation repository was instantiated"
    # Each turn's transaction is rolled back, never committed: a write could not survive.
    assert "commit" not in sm.events
    assert sm.events.count("rollback") == 5


@pytest.mark.asyncio
async def test_evaluate_answers_streams_with_the_operator_org_collections_and_top_k() -> None:
    # Values that differ from every default (``stream``'s top_k=10, ``_runner``'s 5,
    # a single collection), so a hard-coded or swapped argument shows up.
    other_collection = str(uuid.uuid4())
    fake = _ScriptedUseCase()
    runner = EvaluationRunner(
        ports=_ports(), org_id=_ORG, collection_ids=(_COLLECTION, other_collection), top_k=7
    )

    with patch.object(runner_module, "QueryKnowledgeUseCase", fake.factory):
        await runner.run(_dataset(("a", 2)), runs=1)

    assert [call["question"] for call in fake.streamed] == ["a-q1", "a-q2"], "control"
    for call in fake.streamed:
        assert call["top_k"] == 7, "the operator's --top-k reaches retrieval"
        assert call["org_id"] == _ORG
        assert tuple(call["collection_ids"]) == (_COLLECTION, other_collection)


@pytest.mark.asyncio
async def test_evaluate_answers_generates_on_the_fast_llm_not_on_the_judge_model() -> None:
    # Two DISTINCT objects: with the same one in both slots (as the other fixtures
    # pass), a swap of ``llm``/``fast_llm`` is invisible, and the report would still
    # say ``judge_is_generator_model: false``.
    primary, fast = AsyncMock(name="primary-llm"), AsyncMock(name="fast-llm")
    base = _ports()
    ports = RunnerPorts(**{**base.__dict__, "llm": primary, "fast_llm": fast})
    fake = _ScriptedUseCase()

    with patch.object(runner_module, "QueryKnowledgeUseCase", fake.factory):
        await _runner(ports).run(_dataset(("a", 2)), runs=1)

    assert len(fake.constructions) == 2, "control: one use case per turn"
    for kwargs in fake.constructions:
        assert kwargs["llm"] is primary, "the primary model stays in the llm slot"
        assert kwargs["fast_llm"] is fast, "the fast model stays in the fast_llm slot"
        assert kwargs["embedding"] is base.embedding
        assert kwargs["search"] is base.search


# ---------------------------------------------------------------------------
# History: chained live, honoring the tunables
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_evaluate_answers_feeds_the_generated_answer_as_history_of_the_next_turn() -> None:
    fake = _ScriptedUseCase(answers={"a-q1": "generated one"})
    tuning = _Tuning()
    ports = _ports()
    ports = RunnerPorts(**{**ports.__dict__, "tuning": tuning})

    with patch.object(runner_module, "QueryKnowledgeUseCase", fake.factory):
        await _runner(ports).run(_dataset(("a", 2)), runs=2)

    assert [q for q, _ in fake.histories] == ["a-q1", "a-q2", "a-q1", "a-q2"]
    first, second, rerun_first, rerun_second = (h for _, h in fake.histories)
    assert first == []
    assert [(t["question"], t["answer"]) for t in second] == [("a-q1", "generated one")]
    # Every run starts every case from scratch.
    assert rerun_first == []
    assert [(t["question"], t["answer"]) for t in rerun_second] == [("a-q1", "generated one")]
    # The tunables are resolved once per execution, with the tool's org.
    assert tuning.calls == [_ORG]


@pytest.mark.asyncio
async def test_a_failed_or_unanswered_turn_never_enters_the_history() -> None:
    fake = _ScriptedUseCase(answers={"a-q2": None}, fail_on=frozenset({"a-q1"}))

    with patch.object(runner_module, "QueryKnowledgeUseCase", fake.factory):
        result = await _runner(_ports()).run(_dataset(("a", 3)), runs=1)

    turns = result.runs[0].cases[0].turns
    assert turns[0].error is not None and "boom on a-q1" in turns[0].error
    assert turns[1].error is None and turns[1].answer is None
    assert [h for _, h in fake.histories] == [[], [], []], (
        "neither the failed turn nor the unanswered one reached a later prompt"
    )


@pytest.mark.asyncio
async def test_evaluate_answers_honors_history_turns_and_answer_max_chars() -> None:
    long = {f"a-q{n}": f"{n}" * 500 for n in range(1, 5)}

    fake = _ScriptedUseCase(answers=long)
    tuning = QueryTuning(history_turns=2, history_answer_max_chars=200)
    with patch.object(runner_module, "QueryKnowledgeUseCase", fake.factory):
        await _runner(_ports(tuning=tuning)).run(_dataset(("a", 4)), runs=1)

    fourth = fake.histories[3][1]
    assert [t["question"] for t in fourth] == ["a-q2", "a-q3"]
    assert [t["answer"] for t in fourth] == ["2" * 200, "3" * 200]

    disabled = _ScriptedUseCase(answers=long)
    with patch.object(runner_module, "QueryKnowledgeUseCase", disabled.factory):
        await _runner(_ports(tuning=QueryTuning(history_turns=0))).run(_dataset(("a", 4)), runs=1)
    assert [h for _, h in disabled.histories] == [[], [], [], []]


# ---------------------------------------------------------------------------
# TTFT and total latency, from the stream, with an injectable clock
# ---------------------------------------------------------------------------


@dataclass
class _Clock:
    now: float = 0.0

    def __call__(self) -> float:
        return self.now


@dataclass
class _TimedUseCase:
    clock: _Clock
    with_deltas: bool = True

    def factory(self, **_kwargs: Any) -> _TimedUseCase:
        return self

    async def stream(self, **_kwargs: Any) -> AsyncIterator[Any]:
        # Offsets from the clock at the stream's invocation: the time already spent
        # opening the session and arming the GUC is NOT part of the turn's timings.
        invoked = self.clock.now
        sources = [{"source_url": "synthetic-a.md", "chunk_index": 0, "text": "t"}]
        self.clock.now = invoked + 0.100
        yield Sources(sources=sources)
        if self.with_deltas:
            self.clock.now = invoked + 0.300
            yield Delta(text="uno ")
            self.clock.now = invoked + 0.500
            yield Delta(text="dos")
        self.clock.now = invoked + 0.900
        yield Completed(
            {
                "answer": "uno dos" if self.with_deltas else None,
                "sources": sources,
                "source_collection_ids": None,
                "confidence": None,
                "usage": None,
                "retrieval_question": "q",
            }
        )


@dataclass
class _SlowSessionmaker(_FakeSessionmaker):
    """Opening a session takes 2 s on ``clock``."""

    clock: _Clock = field(default_factory=_Clock)

    def __call__(self) -> _FakeSession:
        self.clock.now += 2.0
        return super().__call__()


async def _timed_turn(with_deltas: bool) -> Any:
    """One turn whose session open (2 s) and GUC (3 s) advance the clock BEFORE the
    stream is invoked, so a timer started any earlier than ``stream()`` inflates
    both numbers."""
    clock = _Clock()
    timed = _TimedUseCase(clock, with_deltas=with_deltas)
    real_guc = runner_module.set_tenant_guc
    guc_at: list[float] = []

    async def _slow_guc(conn: Any, claims: Any) -> None:
        guc_at.append(clock.now)
        clock.now += 3.0
        await real_guc(conn, claims)

    with (
        patch.object(runner_module, "QueryKnowledgeUseCase", timed.factory),
        patch.object(runner_module, "set_tenant_guc", _slow_guc),
    ):
        ports = _ports(sm=_SlowSessionmaker(clock=clock))
        result = await _runner(ports, clock=clock).run(_dataset(("a", 1)), runs=1)
    assert guc_at == [2.0], "control: the session opened (2 s) before the GUC (3 s)"
    return result.runs[0].cases[0].turns[0]


@pytest.mark.asyncio
async def test_ttft_and_total_latency_are_measured_from_the_stream() -> None:
    turn = await _timed_turn(with_deltas=True)
    assert turn.error is None, turn.error
    assert turn.ttft_ms == pytest.approx(300)
    assert turn.total_latency_ms == pytest.approx(900)

    silent = await _timed_turn(with_deltas=False)
    assert silent.error is None, silent.error
    assert silent.ttft_ms is None
    assert silent.total_latency_ms == pytest.approx(900)


# ---------------------------------------------------------------------------
# What a turn outcome carries for the report (B2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_turn_outcome_carries_what_the_report_needs() -> None:
    result = await _runner(_ports()).run(_dataset(("a", 1)), runs=1)

    turn = result.runs[0].cases[0].turns[0]
    assert turn.turn.question == "a-q1"
    assert turn.answer == "Synthetic answer [source: synthetic-a.md]."
    assert [s["source_url"] for s in turn.sources] == ["synthetic-a.md"]
    assert turn.retrieval_question == "a-q1"
    assert turn.usage is not None and turn.usage["model"] == "fake-model"
    assert result.tuning == QueryTuning()
    assert result.runs[0].cases[0].case_id == "a"


def test_runner_ports_come_from_the_api_factories() -> None:
    sentinels = {name: object() for name in ("sm", "emb", "search", "llm", "fast", "tuning")}
    with (
        patch.object(runner_module, "get_sessionmaker", return_value=sentinels["sm"]),
        patch.object(runner_module, "get_embedding_adapter", return_value=sentinels["emb"]),
        patch.object(runner_module, "get_search_adapter", return_value=sentinels["search"]),
        patch.object(runner_module, "get_llm_adapter", return_value=sentinels["llm"]),
        patch.object(runner_module, "get_fast_llm_adapter", return_value=sentinels["fast"]),
        patch.object(runner_module, "get_query_tuning", return_value=sentinels["tuning"]),
    ):
        ports = RunnerPorts.from_api_factories()

    assert ports.sessionmaker is sentinels["sm"]
    assert ports.embedding is sentinels["emb"]
    assert ports.search is sentinels["search"]
    assert ports.llm is sentinels["llm"]
    assert ports.fast_llm is sentinels["fast"]
    assert ports.tuning is sentinels["tuning"]


# ---------------------------------------------------------------------------
# The per-turn ceiling: the same tunable T1 honors
# ---------------------------------------------------------------------------


@dataclass
class _HangingUseCase:
    """Hangs on ``hang_on`` (well past the ceiling); answers every other question."""

    hang_on: str

    def factory(self, **_kwargs: Any) -> _HangingUseCase:
        return self

    async def stream(self, *, question: str, **_kwargs: Any) -> AsyncIterator[Any]:
        import asyncio

        sources = [{"source_url": "synthetic-a.md", "chunk_index": 0, "text": "t"}]
        yield Sources(sources=sources)
        if question == self.hang_on:
            await asyncio.sleep(5)
        yield Completed(
            {
                "answer": f"answer to {question}",
                "sources": sources,
                "source_collection_ids": None,
                "confidence": None,
                "usage": None,
                "retrieval_question": question,
            }
        )


@pytest.mark.asyncio
async def test_a_turn_that_exceeds_the_turn_ceiling_is_recorded_as_an_error() -> None:
    import time

    # ``QueryTuning`` validates the ceiling to 30-120 s: a plain object carries a tiny one.
    tuning = SimpleNamespace(
        history_turns=3,
        history_answer_max_chars=2000,
        turn_max_duration_s=0.05,
        inventory_enabled=True,
    )
    hanging = _HangingUseCase(hang_on="a-q1")
    ports = RunnerPorts(**{**_ports().__dict__, "tuning": _Tuning(tuning)})  # type: ignore[arg-type]

    started = time.perf_counter()
    with patch.object(runner_module, "QueryKnowledgeUseCase", hanging.factory):
        result = await _runner(ports).run(_dataset(("a", 2)), runs=1)
    elapsed = time.perf_counter() - started

    first, second = result.runs[0].cases[0].turns
    assert first.error is not None and first.error.startswith("TimeoutError: ")
    assert "turn_max_duration_s" in first.error
    assert first.answer is None
    # The case went on, and the timed-out turn never entered the history.
    assert second.error is None and second.answer == "answer to a-q2"
    assert elapsed < 2, f"the ceiling cut the hang ({elapsed:.2f}s)"


@dataclass
class _ProviderTimeoutUseCase:
    def factory(self, **_kwargs: Any) -> _ProviderTimeoutUseCase:
        return self

    async def stream(self, **_kwargs: Any) -> AsyncIterator[Any]:
        raise TimeoutError("provider read timeout")
        yield  # pragma: no cover — makes this an async generator


@pytest.mark.asyncio
async def test_a_provider_timeout_is_not_reported_as_the_turn_ceiling() -> None:
    fake = _ProviderTimeoutUseCase()
    with patch.object(runner_module, "QueryKnowledgeUseCase", fake.factory):
        result = await _runner(_ports()).run(_dataset(("a", 1)), runs=1)

    (turn,) = result.runs[0].cases[0].turns
    assert turn.error == "TimeoutError: provider read timeout"
