"""The evaluation runner: every dataset turn through the real query pipeline.

Spec: rag-evaluation §el-runner-compone-el-use-case-igual-que-t1-y-no-persiste,
      §los-turnos-de-un-caso-se-encadenan-en-vivo,
      §metricas-deterministicas-de-retrieval-citas-y-latencia (TTFT and latency).

COMPOSED LIKE T1, WITHOUT TOUCHING IT
-------------------------------------
Each turn runs ``QueryKnowledgeUseCase.stream(...)`` built the way T1 of
``api/query_turn.py`` (``QueryTurn._retrieve_and_generate``) builds it: own session
and transaction -> ``set_tenant_guc`` BEFORE any SQL -> ``PgVectorRetrievalAdapter``
``PostgresSourceFormatReader`` and ``PostgresClientInventoryReader`` on that
connection -> the use case with the API's ``embedding``/``search``/``llm``/``fast_llm``,
``aggregate_guard_enabled`` from settings and ``inventory_enabled`` from the resolved
``QueryTuning``. ``query_turn.py`` is the request chokepoint, so the ~15 lines are
DUPLICATED rather than extracted; the drift risk is pinned by
``test_evaluate_answers_builds_the_use_case_like_the_query_turn``, which compares
the constructor kwargs of both. Change one, and that test tells you to change the
other.

The subject is synthetic (``sub="eval-runner"``, like the worker's ``"worker"``):
the org GUC is the operator's ``--org-id`` and the retrieval scope is the explicit
``--collection-id`` set -- an empty set means 0 chunks, never "no filter".

NEVER WRITES
------------
No T0 and no T2: no conversation, no turn, no row of any kind. The only statements
are the GUC ``set_config`` calls and the retrieval reads, and each turn's
transaction is ROLLED BACK (T1 commits; here nothing may survive even by mistake).
Like T1, the session is released at ``Sources``: generation needs no database.

HISTORY, LIVE
-------------
Within a case, the GENERATED answer of turn N enters the history of turn N+1 through
``rag.history.build_history`` (the same prompt builder as T0), keeping the last
``tuning.history_turns`` answered turns; 0 disables it. A failed or unanswered turn
never enters it (T0 only reads answered turns). Every run starts every case from
scratch. The tunables are resolved ONCE per execution with ``QueryTuningPort.for_org``.

THE TURN CEILING
----------------
Each turn runs under ``asyncio.timeout(tuning.turn_max_duration_s)``, the same tunable
T1 honors (``api/query_turn.py``): a hung provider would otherwise hang the tool. A
turn past it is recorded as ``TimeoutError`` on that turn, and the case goes on.

Metrics are NOT computed here: the runner returns raw outcomes (answer, sources,
``retrieval_question``, usage, timings, error) and the report derives the metrics.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Sequence
from contextlib import AsyncExitStack, aclosing
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import (
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_query_tuning,
    get_search_adapter,
)
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.use_cases.query_knowledge import (
    Completed,
    Delta,
    QueryKnowledgeUseCase,
    Sources,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.dataset import (
    EvalCase,
    EvalDataset,
    EvalTurn,
)
from mobeats_kb.infrastructure.persistence.postgres.client_inventory_reader import (
    PostgresClientInventoryReader,
)
from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
    PgVectorRetrievalAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.source_format_reader import (
    PostgresSourceFormatReader,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.conversation_repository_port import ConversationHistoryTurn
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.query_tuning_port import QueryTuning, QueryTuningPort
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.rag.history import build_history
from mobeats_kb.rag.state import HistoryTurn

#: The synthetic subject of every GUC this tool arms (``app.current_user_id``).
EVAL_RUNNER_SUB = "eval-runner"

_MS_PER_S = 1000.0


@dataclass(frozen=True)
class RunnerPorts:
    """Everything a turn needs from outside, injected (tests pass fakes)."""

    sessionmaker: async_sessionmaker[AsyncSession]
    embedding: EmbeddingPort
    search: SearchPort
    llm: LLMPort
    fast_llm: LLMPort
    tuning: QueryTuningPort

    @classmethod
    def from_api_factories(cls) -> RunnerPorts:
        """The SAME factories the API composes its turns from (provider per settings:
        in dev, Bedrock by IRSA -- no API key assumed)."""
        return cls(
            sessionmaker=get_sessionmaker(),
            embedding=get_embedding_adapter(),
            search=get_search_adapter(),
            llm=get_llm_adapter(),
            fast_llm=get_fast_llm_adapter(),
            tuning=get_query_tuning(),
        )


@dataclass(frozen=True)
class TurnOutcome:
    """One turn as it ran: what the report needs, raw. ``error`` set => the turn failed."""

    turn: EvalTurn
    answer: str | None = None
    sources: tuple[dict[str, Any], ...] = ()
    retrieval_question: str | None = None
    confidence: float | None = None
    usage: dict[str, Any] | None = None
    ttft_ms: float | None = None
    total_latency_ms: float | None = None
    error: str | None = None
    #: The turn's server-side provenance, fed to the next turn's history exactly as
    #: T0 feeds the persisted one. Collection ids: not for the report.
    source_collection_ids: tuple[str, ...] | None = None


@dataclass(frozen=True)
class CaseOutcome:
    case_id: str
    turns: tuple[TurnOutcome, ...]


@dataclass(frozen=True)
class RunOutcome:
    run_index: int
    cases: tuple[CaseOutcome, ...]


@dataclass(frozen=True)
class EvaluationResult:
    """Every run, plus the tunables resolved once for all of them."""

    tuning: QueryTuning
    runs: tuple[RunOutcome, ...]


class EvaluationRunner:
    """Runs a validated dataset ``runs`` times through the composed use case."""

    def __init__(
        self,
        *,
        ports: RunnerPorts,
        org_id: str,
        collection_ids: Sequence[str],
        top_k: int,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._ports = ports
        self._org_id = org_id
        self._collection_ids = tuple(collection_ids)
        self._top_k = top_k
        self._clock = clock
        self._claims = Claims(
            sub=EVAL_RUNNER_SUB,
            org_id=org_id,
            project_ids=(),
            roles={},
            jti=EVAL_RUNNER_SUB,
            exp=0,
        )

    async def run(self, dataset: EvalDataset, *, runs: int) -> EvaluationResult:
        tuning = await self._ports.tuning.for_org(self._org_id)
        outcomes = []
        for run_index in range(runs):
            cases = [await self._run_case(case, tuning) for case in dataset.cases]
            outcomes.append(RunOutcome(run_index=run_index, cases=tuple(cases)))
        return EvaluationResult(tuning=tuning, runs=tuple(outcomes))

    async def _run_case(self, case: EvalCase, tuning: QueryTuning) -> CaseOutcome:
        answered: list[ConversationHistoryTurn] = []
        outcomes: list[TurnOutcome] = []
        for index, turn in enumerate(case.turns):
            # ``answered[-0:]`` is the WHOLE list: 0 has to be its own branch.
            window = answered[-tuning.history_turns :] if tuning.history_turns > 0 else []
            history = build_history(window, answer_max_chars=tuning.history_answer_max_chars)
            outcome = await self._run_turn(turn, history, tuning)
            outcomes.append(outcome)
            if outcome.error is None and outcome.answer:
                answered.append(
                    ConversationHistoryTurn(
                        turn_index=index,
                        question=turn.question,
                        answer=outcome.answer,
                        source_collection_ids=outcome.source_collection_ids or (),
                    )
                )
        return CaseOutcome(case_id=case.id, turns=tuple(outcomes))

    async def _run_turn(
        self, turn: EvalTurn, history: Sequence[HistoryTurn], tuning: QueryTuning
    ) -> TurnOutcome:
        ceiling_s = tuning.turn_max_duration_s
        ceiling = asyncio.timeout(ceiling_s)
        try:
            async with ceiling:
                return await self._stream_turn(turn, history, tuning.inventory_enabled)
        except Exception as exc:  # noqa: BLE001 — recorded on the turn; the run goes on
            if isinstance(exc, TimeoutError) and ceiling.expired():
                message = f"the turn exceeded turn_max_duration_s ({ceiling_s:g} s)"
                return TurnOutcome(turn=turn, error=f"TimeoutError: {message}")
            return TurnOutcome(turn=turn, error=f"{type(exc).__name__}: {exc}")

    async def _stream_turn(
        self, turn: EvalTurn, history: Sequence[HistoryTurn], inventory_enabled: bool
    ) -> TurnOutcome:
        first_delta_at: float | None = None
        async with AsyncExitStack() as t1:
            session = await t1.enter_async_context(self._ports.sessionmaker())
            # Rolled back, never committed: this tool writes nothing (runs LIFO,
            # so before the session closes).
            t1.push_async_callback(session.rollback)
            conn = await session.connection()
            await set_tenant_guc(conn, self._claims)  # RLS — BEFORE retrieval
            uc = QueryKnowledgeUseCase(
                embedding=self._ports.embedding,
                search=self._ports.search,
                llm=self._ports.llm,
                retrieval=PgVectorRetrievalAdapter(conn),
                fast_llm=self._ports.fast_llm,
                source_format_reader=PostgresSourceFormatReader(conn),
                aggregate_guard_enabled=get_settings().aggregate_guard_enabled,
                client_inventory_reader=PostgresClientInventoryReader(conn),
                inventory_enabled=inventory_enabled,
            )
            # Timings run from the stream's invocation (not from the session):
            # NOT comparable with rag.stream.ttft_ms, timed from the HTTP turn.
            started = self._clock()
            events = uc.stream(
                question=turn.question,
                collection_ids=self._collection_ids,
                org_id=self._org_id,
                top_k=self._top_k,
                history=history,
            )
            async with aclosing(events):
                async for event in events:
                    now = self._clock()
                    if isinstance(event, Sources):
                        # Like T1: the retrieval is done, release the connection.
                        await t1.aclose()
                    elif isinstance(event, Delta) and first_delta_at is None:
                        first_delta_at = now
                    elif isinstance(event, Completed):
                        return _completed(turn, event.state, started, first_delta_at, now)
        raise RuntimeError("the turn stream ended without a Completed event")


def _completed(
    turn: EvalTurn,
    state: dict[str, Any],
    started: float,
    first_delta_at: float | None,
    completed_at: float,
) -> TurnOutcome:
    return TurnOutcome(
        turn=turn,
        answer=state.get("answer"),
        sources=tuple(state.get("sources") or ()),
        retrieval_question=state.get("retrieval_question"),
        confidence=state.get("confidence"),
        usage=state.get("usage"),
        ttft_ms=None if first_delta_at is None else (first_delta_at - started) * _MS_PER_S,
        total_latency_ms=(completed_at - started) * _MS_PER_S,
        source_collection_ids=state.get("source_collection_ids"),
    )
