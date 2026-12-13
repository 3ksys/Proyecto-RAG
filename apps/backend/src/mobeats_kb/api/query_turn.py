"""The turn orchestrator shared by ``POST /query`` and ``POST /query/stream`` (design D4).

Spec: query-answering §router-composition-root-set-tenant-guc-antes-de-retrieval (MODIFIED)

ONE IMPLEMENTATION OF THE CHOKEPOINT
------------------------------------
Both handlers compose the turn through ``QueryTurn``; they differ only in what
they do with the events and the result. The turn runs in THREE SHORT
TRANSACTIONS, each one arming the RLS GUCs (``set_tenant_guc``) as its first
statements -- the GUC is ``set_config(..., true)`` (LOCAL) and dies at every
COMMIT, so each transaction re-arms it with the same ``claims`` of the same
verified JWT and no pooled connection ever inherits a tenant:

  T0  (``prepare``, before the 200)  follow-ups only: ``find_own`` (invisible ->
      404, nothing written) -> ``reauthorize_persisted_scope`` (nothing available
      -> ``ScopeRevokedError`` -> 403) -> ``list_history`` (D8-visible, answered
      turns only; skipped when ``history_turns == 0``) -> COMMIT. A new
      conversation has nothing to read, so it opens no T0 at all. Every
      exception here is an HTTP status, on both transports.
  T1  (``run``)  retrieval adapters on T1's connection -> the graph runs -> the
      moment the generator emits ``Sources`` the session is CLOSED
      (``AsyncExitStack.aclose()``) and the LLM generates holding NO pooled
      connection. An adapter used after that fails closed
      (``ResourceClosedError``); it can never borrow another request's
      connection. On the validator / aggregate-decline paths no ``Sources`` is
      emitted and T1 lasts until the graph ends.
  T2  (``run``)  INSERT the conversation (if new) -> INSERT the turn -> touch
      ``updated_at`` (if it existed) as the LAST statement -> COMMIT. Only then
      does the caller learn the canonical ``message_id``.

THE ONE RETRIEVAL SET, AND WHERE IT COMES FROM
----------------------------------------------
A new conversation retrieves from ``authorized.collection_ids`` VERBATIM -- the
set ``require_scope()`` authorized together with the decision, never re-derived
here. A follow-up retrieves from the set ``reauthorize_persisted_scope`` returns
in T0: the body's scope is not an input for a follow-up (P5), and using
``authorized.collection_ids`` there would widen a conversation created over one
folder to everything the caller can read. An EMPTY set means 0 chunks, never "no
filter" -- nothing here tests the set for truthiness.

The history is read with ``readable = authorized.profile.collection_ids`` (what
the reader can see), NOT with the retrieval set: D8 is about who reads the
thread, and a turn the reader cannot see MUST NOT reach the rewrite or the
generator prompt.

THE FAILED TURN
---------------
A hard failure of the LLM/embedding/search adapter during T1 (or the
``turn_max_duration_s`` ceiling, on both transports, treated as an LLM failure) is caught, the
turn is persisted in T2 with ``answer = NULL`` (the partial streamed text is
DISCARDED) and the failure is re-raised AFTER T2's COMMIT: ``/query`` answers
it as problem+json, ``/query/stream`` as an ``error`` event.
``sqlalchemy.exc.DBAPIError`` is excluded: a database error in T1 propagates and
no turn is written -- declared, not hidden, exactly as before T0/T1/T2.

SECURITY INVARIANTS
-------------------
``org_id`` ALWAYS from claims, ``owner_user_id`` ALWAYS from ``claims.sub`` --
never from the body. ``owner_user_id``, collection ids and the question text
never reach a span attribute: a span leaves the process.

HEXAGONAL BOUNDARY: ``api/`` is the composition root and MAY import
infrastructure adapters; ``rag/`` and ``application/`` MUST NOT.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.types import Receive, Scope, Send

from mobeats_kb.api.dependencies.rbac import AuthorizedScope
from mobeats_kb.api.error_handlers import problem_body, problem_for
from mobeats_kb.api.in_flight import StreamOutcome, TurnChannel
from mobeats_kb.api.schemas.query import QueryRequest, QueryResponse, ScopeNotice
from mobeats_kb.api.settings import get_settings
from mobeats_kb.api.sse import SseEncoder, sse_frames
from mobeats_kb.application.services.conversation_title import derive_title
from mobeats_kb.application.services.rbac import (
    RbacService,
    ScopeReauthorization,
    ScopeRevokedError,
)
from mobeats_kb.application.use_cases.query_knowledge import (
    Completed,
    Delta,
    QueryKnowledgeUseCase,
    Sources,
    TurnEvent,
)
from mobeats_kb.domain.entities.conversation import Conversation, ConversationMessage
from mobeats_kb.domain.value_objects.ids import (
    ConversationId,
    ConversationMessageId,
    OrgId,
)
from mobeats_kb.domain.value_objects.scope import ConversationScope
from mobeats_kb.infrastructure.persistence.postgres.client_inventory_reader import (
    PostgresClientInventoryReader,
)
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
    PgVectorRetrievalAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.source_format_reader import (
    PostgresSourceFormatReader,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.conversation_repository_port import (
    ConversationTurnConflictError,
    InsertedMessageRef,
)
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.llm_port import LLMPort, LLMUnavailableError
from mobeats_kb.ports.query_tuning_port import QueryTuning
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.rag.history import build_history, history_chars
from mobeats_kb.rag.state import HistoryTurn

logger = logging.getLogger("mobeats_kb.api.query_turn")

_PIPELINE_TRACER_NAME = "mobeats_kb.rag.pipeline"

# Deliberately generic and identical to the conversations router's message: a
# conversation that belongs to somebody else and one that never existed MUST be
# indistinguishable from outside.
_CONVERSATION_NOT_FOUND = "Conversation not found."

# A double submit, not a server fault: two requests computed the same
# turn_index and the UNIQUE constraint refused the second.
_TURN_CONFLICT = "This turn conflicts with one already stored for this conversation."

Transport = Literal["json", "stream"]

#: Where the events of T1 go: ``Sources`` and ``Delta`` (``Completed`` never).
EventSink = Callable[[TurnEvent], None]


def _discard(event: TurnEvent) -> None:
    """The JSON transport consumes the stream only for its ``Completed`` state."""


def _failed_generation_result() -> dict[str, Any]:
    """The result shape a HARD generation failure leaves behind (built fresh per call)."""
    return {
        "answer": None,
        "sources": [],
        "confidence": None,
        "usage": None,
        # A failed turn cites nothing: '{}', VISIBLE to every reader (design D5).
        "source_collection_ids": (),
    }


def _set_scope_attributes(
    span: Span,
    *,
    scope: ConversationScope,
    reauthorization: ScopeReauthorization | None,
) -> None:
    """The ``scope.*`` attributes of ``rag.pipeline`` (design D11).

    General emits neither ``scope.area_ids`` nor ``scope.entry_count`` -- the
    calls are not made at all, because OTel silently DROPS a ``None`` value and
    an attribute-level check could not tell the two apart.
    """
    span.set_attribute("scope.kind", scope.kind)
    span.set_attribute("scope.reauthorized", reauthorization is not None)
    if scope.is_general:
        return
    if reauthorization is None:
        available = scope.entries
    else:
        available = tuple(part.entry for part in reauthorization.entries if part.available)
    span.set_attribute("scope.area_ids", sorted({entry.area_id for entry in available}))
    span.set_attribute("scope.entry_count", len(scope.entries))
    if reauthorization is not None:
        unavailable = (
            reauthorization.unavailable_folder_count + reauthorization.unavailable_area_count
        )
        if unavailable > 0:
            span.set_attribute("scope.unavailable_count", unavailable)


def _scope_notice(reauthorization: ScopeReauthorization | None) -> ScopeNotice | None:
    """COUNTS only, and ``None`` unless a follow-up lost part of its scope (D10)."""
    if reauthorization is None or not reauthorization.is_degraded:
        return None
    return ScopeNotice(
        unavailable_folder_count=reauthorization.unavailable_folder_count,
        unavailable_area_count=reauthorization.unavailable_area_count,
    )


def _turn_provenance(result: dict[str, Any]) -> tuple[str, ...] | None:
    """The ``source_collection_ids`` the turn is written with (design D5). SERVER-ONLY.

    Citations WITH a provenance -> that provenance; citations WITHOUT one ->
    ``None`` (uncertain, HIDDEN for every reader). No citations -> the
    provenance the graph produced, which on a follow-up is the history's that
    reached the prompt (RISK-001), and ``()`` otherwise (a first question, a
    failed turn, an aggregate decline). Never ``'{}'`` for content that came
    from a folder: that would show it to readers who cannot read it.
    """
    provenance = result.get("source_collection_ids")
    if not result["sources"]:
        return tuple(provenance or ())
    if not provenance:
        return None
    return tuple(provenance)


@dataclass(frozen=True)
class TurnPlan:
    """What T0 decided: everything T1 and T2 need, read once."""

    question: str
    top_k: int
    conversation_id: str
    conversation_created: bool
    new_conversation: Conversation | None
    collection_ids: tuple[str, ...]
    reauthorization: ScopeReauthorization | None
    history: tuple[HistoryTurn, ...]

    @property
    def scope_notice(self) -> ScopeNotice | None:
        return _scope_notice(self.reauthorization)


class QueryTurn:
    """One turn of ``/query`` or ``/query/stream``: T0 (``prepare``), T1+T2 (``run``).

    Owns the ``rag.pipeline`` span from the authorization of the turn to the end
    of T2 or the terminal failure. The span is NOT the current span of the
    handler: it is re-entered (``use_span``) in T0 and in the producer task,
    and ended by ``finish`` -- which the producer calls even after a client
    disconnect.
    """

    def __init__(
        self,
        *,
        authorized: AuthorizedScope,
        rbac: RbacService,
        sm: async_sessionmaker[AsyncSession],
        llm: LLMPort,
        fast_llm: LLMPort,
        embedding: EmbeddingPort,
        search: SearchPort,
        tuning: QueryTuning,
        transport: Transport,
    ) -> None:
        self._authorized = authorized
        self._claims = authorized.claims
        self._rbac = rbac
        self._sm = sm
        self._llm = llm
        self._fast_llm = fast_llm
        self._embedding = embedding
        self._search = search
        self.tuning = tuning
        self.transport = transport
        self.span = trace.get_tracer(_PIPELINE_TRACER_NAME).start_span("rag.pipeline")
        self.opened_at = time.perf_counter()
        # NUNCA del body — invariante de seguridad.
        self.span.set_attribute("org.id", self._claims.org_id)
        # Separates TTFT and total time per endpoint (custom-spans-llm-rag, ADDED).
        self.span.set_attribute("query.transport", transport)
        self._ended = False

    # ------------------------------------------------------------------ T0 --

    async def prepare(self, body: QueryRequest) -> TurnPlan:
        """T0: resolve, re-authorize and read the history. Raises HTTP-mapped errors."""
        with trace.use_span(self.span, end_on_exit=False, record_exception=False):
            try:
                plan = await self._prepare(body)
            except BaseException as exc:
                self.finish(error=exc)
                raise
        # Sizes only, never text: turns that entered the prompt and their chars
        # AFTER truncation (the token cost is derived against llm.input_tokens).
        self.span.set_attribute("rag.history.turns", len(plan.history))
        self.span.set_attribute("rag.history.chars", history_chars(plan.history))
        return plan

    async def _prepare(self, body: QueryRequest) -> TurnPlan:
        authorized = self._authorized
        if body.conversation_id is None:
            # No `POST /conversations` exists by design (D2): a conversation is
            # born from its first question. Nothing to read -> no T0 transaction.
            now = datetime.now(UTC)
            conversation = Conversation(
                id=ConversationId.generate(),
                org_id=OrgId(self._claims.org_id),
                owner_user_id=self._claims.sub,
                title=derive_title(body.question),
                # DB-generated; the INSERT does not name them.
                created_at=now,
                updated_at=now,
                # THE SCOPE THAT AUTHORIZED THIS REQUEST, not a re-derivation.
                scope=authorized.scope,
            )
            _set_scope_attributes(self.span, scope=authorized.scope, reauthorization=None)
            return TurnPlan(
                question=body.question,
                top_k=body.top_k,
                conversation_id=str(conversation.id),
                conversation_created=True,
                new_conversation=conversation,
                # Authorized WHOLE by require_scope() (P3): nothing is re-checked.
                collection_ids=authorized.collection_ids,
                reauthorization=None,
                history=(),
            )

        async with self._sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, self._claims)  # RLS — BEFORE any conversation SQL
            conversations = PostgresConversationRepository(conn)
            existing = await conversations.find_own(body.conversation_id)
            if existing is None:
                # 404, NEVER 403: "does not exist" and "belongs to somebody else"
                # are indistinguishable through RLS. Nothing is written.
                raise HTTPException(404, detail=_CONVERSATION_NOT_FOUND)
            try:
                reauthorization = self._rbac.reauthorize_persisted_scope(
                    profile=authorized.profile, scope=existing.scope
                )
            except ScopeRevokedError:
                self.span.set_attribute("scope.kind", existing.scope.kind)
                self.span.set_attribute("scope.reauthorized", True)
                self.span.set_attribute("scope.entry_count", len(existing.scope.entries))
                self.span.set_attribute("scope.revoked", True)
                raise
            _set_scope_attributes(self.span, scope=existing.scope, reauthorization=reauthorization)
            history: tuple[HistoryTurn, ...] = ()
            if self.tuning.history_turns > 0:
                # `readable` is what the READER can see (D8), never the retrieval set.
                turns = await conversations.list_history(
                    existing.id,
                    self.tuning.history_turns,
                    readable=authorized.profile.collection_ids,
                )
                history = tuple(
                    build_history(turns, answer_max_chars=self.tuning.history_answer_max_chars)
                )
        return TurnPlan(
            question=body.question,
            top_k=body.top_k,
            # The canonical id read back from the row, not the caller's string.
            conversation_id=existing.id,
            conversation_created=False,
            new_conversation=None,
            collection_ids=reauthorization.collection_ids,
            reauthorization=reauthorization,
            history=history,
        )

    # ------------------------------------------------------------ T1 + T2 --

    async def run(self, plan: TurnPlan, emit: EventSink = _discard) -> QueryResponse:
        """T1 (retrieval + generation) then T2 (writes). Re-raises a failure after T2."""
        with trace.use_span(self.span, end_on_exit=False, record_exception=False):
            failure: BaseException | None = None
            started = time.perf_counter()
            try:
                async with asyncio.timeout(self.tuning.turn_max_duration_s):
                    result = await self._retrieve_and_generate(plan, emit)
            except DBAPIError:
                # EXCLUDED ON PURPOSE: a database error loses the turn (declared).
                raise
            except TimeoutError as exc:
                # The ceiling is an LLM failure (503), never a 500.
                failure = LLMUnavailableError("the turn exceeded turn_max_duration_s")
                failure.__cause__ = exc
                result = _failed_generation_result()
            except Exception as exc:  # noqa: BLE001 — persisted, then re-raised after T2
                failure = exc
                result = _failed_generation_result()
            self.span.set_attribute(
                "rag.retrieval_latency_ms", (time.perf_counter() - started) * 1000
            )

            conversation_id, inserted = await self._persist(plan, result)

            self.span.set_attribute("rag.chunks_retrieved", len(result.get("sources", [])))
            # Set AFTER the commit: the trace describes what was persisted.
            self.span.set_attribute("conversation.id", conversation_id)
            self.span.set_attribute("conversation.created", plan.conversation_created)
            self.span.set_attribute("conversation.turn_index", inserted.turn_index)
            if failure is not None:
                raise failure

        return QueryResponse(
            answer=result["answer"],
            sources=result["sources"],
            # tabular-aggregation-guard D4: both fields carry the SAME value.
            confidence=result["confidence"],
            retrieval_agreement=result["confidence"],
            usage=result.get("usage"),
            # NOT OPTIONAL: QueryResponse.status defaults to "not_implemented_until_b5".
            status="ok",
            conversation_id=conversation_id,
            message_id=inserted.id,
            scope_notice=plan.scope_notice,
        )

    async def _retrieve_and_generate(self, plan: TurnPlan, emit: EventSink) -> dict[str, Any]:
        """T1. The session is closed at ``Sources``, BEFORE the model writes a word."""
        async with AsyncExitStack() as t1:
            session = await t1.enter_async_context(self._sm())
            await t1.enter_async_context(session.begin())
            conn = await session.connection()
            await set_tenant_guc(conn, self._claims)  # RLS — BEFORE retrieval
            uc = QueryKnowledgeUseCase(
                embedding=self._embedding,
                search=self._search,
                llm=self._llm,
                retrieval=PgVectorRetrievalAdapter(conn),
                fast_llm=self._fast_llm,
                # tabular-aggregation-guard D2: built AFTER set_tenant_guc.
                source_format_reader=PostgresSourceFormatReader(conn),
                aggregate_guard_enabled=get_settings().aggregate_guard_enabled,
                # inventario-documentos-por-cliente: the reader runs on THIS connection,
                # built after the GUC like the adapters above; it opens no transaction.
                client_inventory_reader=PostgresClientInventoryReader(conn),
                inventory_enabled=self.tuning.inventory_enabled,
            )
            events = uc.stream(
                question=plan.question,
                collection_ids=plan.collection_ids,
                org_id=self._claims.org_id,
                top_k=plan.top_k,
                history=plan.history,
            )
            async with aclosing(events):
                async for event in events:
                    if isinstance(event, Completed):
                        return event.state
                    if isinstance(event, Sources):
                        # COMMIT T1 and give the connection back to the pool: the
                        # retrieval is done and generation needs no database.
                        await t1.aclose()
                    emit(event)
        raise RuntimeError("the turn stream ended without a Completed event")  # pragma: no cover

    async def _persist(
        self, plan: TurnPlan, result: dict[str, Any]
    ) -> tuple[str, InsertedMessageRef]:
        """T2: parent (if new) -> turn -> touch (if it existed, LAST) -> COMMIT."""
        claims = self._claims
        conversation_id = plan.conversation_id
        async with self._sm() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)  # RLS — BEFORE the writes
            conversations = PostgresConversationRepository(conn)
            if plan.new_conversation is not None:
                conversation_id = await conversations.insert_conversation(plan.new_conversation)
            try:
                inserted = await conversations.insert_message(
                    ConversationMessage(
                        id=ConversationMessageId.generate(),
                        org_id=OrgId(claims.org_id),  # from the JWT, never the body
                        owner_user_id=claims.sub,  # from the JWT, never the body
                        conversation_id=ConversationId(conversation_id),
                        question=plan.question,
                        created_at=datetime.now(UTC),  # DB-generated; not persisted from here
                        answer=result["answer"],
                        confidence=result["confidence"],
                        retrieval_agreement=result["confidence"],
                        sources=tuple(result["sources"]),
                        usage=result.get("usage"),
                        # SERVER-ONLY provenance (D5): never on the wire.
                        source_collection_ids=_turn_provenance(result),
                    )
                )
            except ConversationTurnConflictError as exc:
                # 409, not 500: a double submit. The block rolls back; a parked
                # generation failure is discarded -- the conflict is what happened.
                raise HTTPException(409, detail=_TURN_CONFLICT) from exc
            if not plan.conversation_created:
                # THE LAST STATEMENT: an INSERT into the child does not fire the
                # parent's BEFORE UPDATE trigger, so the activity list needs it.
                await conversations.touch(conversation_id)
        return conversation_id, inserted

    # ---------------------------------------------------------------- span --

    def abandon(self, error: BaseException) -> None:
        """The shutdown drain cancelled this turn before T2: it is LOST (RESILIENCE-002).

        The loss is declared, not silent: a WARNING log, and ``rag.pipeline`` ends
        with the error and, on the stream transport, ``rag.stream.outcome =
        shutdown`` (``rag.stream.*`` stays stream-only). Only the drain cancels a
        producer: the request owns neither transport's task.
        """
        logger.warning(
            "shutdown: a %s turn was abandoned before T2 and is not persisted", self.transport
        )
        self.finish(error=error, outcome="shutdown")

    def finish(
        self,
        *,
        error: BaseException | None = None,
        outcome: StreamOutcome | None = None,
        first_delta_at: float | None = None,
    ) -> None:
        """End ``rag.pipeline`` exactly once, recording a terminal failure.

        Mirrors what ``start_as_current_span`` did when the exception escaped
        the handler's ``with`` block: the exception event and an ERROR status.
        ``rag.stream.*`` are set ONLY by the stream transport, and
        ``rag.stream.ttft_ms`` only when a delta was actually handed over.
        """
        if self._ended:
            return
        self._ended = True
        if error is not None:
            self.span.record_exception(error)
            self.span.set_status(Status(StatusCode.ERROR, f"{type(error).__name__}: {error}"))
        if self.transport == "stream" and outcome is not None:
            if first_delta_at is not None:
                ttft_ms = (first_delta_at - self.opened_at) * 1000
                self.span.set_attribute("rag.stream.ttft_ms", ttft_ms)
            self.span.set_attribute("rag.stream.outcome", outcome)
        self.span.end()


# ---------------------------------------------------------------------------
# POST /query/stream: the producer and the response (design D1, D4)
# ---------------------------------------------------------------------------

#: No proxy may buffer or transform the body (D1); the ALB honours neither, the
#: ingress does, and a buffered stream is a JSON response with extra steps.
STREAM_HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}

PROTOCOL_VERSION = 1


def stream_meta(plan: TurnPlan, tuning: QueryTuning) -> dict[str, Any]:
    """The first event. ``heartbeat_interval_s`` is THE interval the server pings at.

    ``conversation_id`` lets a client whose stream is cut find the turn again; it
    is NOT the canonical identity of the turn -- ``final`` is.
    """
    notice = plan.scope_notice
    return {
        "protocol": PROTOCOL_VERSION,
        "conversation_id": plan.conversation_id,
        "conversation_created": plan.conversation_created,
        "scope_notice": notice.model_dump(mode="json") if notice is not None else None,
        "heartbeat_interval_s": tuning.heartbeat_interval_s,
    }


def _frame(event: TurnEvent) -> tuple[str, dict[str, Any]]:
    if isinstance(event, Sources):
        return "sources", {"sources": event.sources}
    if isinstance(event, Delta):
        return "delta", {"text": event.text}
    raise TypeError(f"not a streamable turn event: {event!r}")  # pragma: no cover


async def produce_stream(
    turn: QueryTurn, plan: TurnPlan, channel: TurnChannel, *, instance: str
) -> None:
    """The producer TASK of a streamed turn: T1+T2, then exactly one terminal.

    It does not belong to the response: a client that leaves only detaches the
    channel, and this keeps generating and persisting. ``final`` is enqueued
    only after T2's COMMIT (``run`` returns after it); a failure -- already
    persisted as a failed turn when it came from generation -- becomes the
    ``error`` event with the SAME ``ProblemDetail`` ``/query`` would answer.
    """
    error: BaseException | None = None
    try:
        response = await turn.run(plan, emit=lambda event: channel.put(*_frame(event)))
    except Exception as exc:  # noqa: BLE001 — every failure after the 200 travels in band
        error = exc
        logger.warning("query stream: turn failed after the 200: %s", type(exc).__name__)
        channel.put("error", problem_body(problem_for(exc, instance=instance)))
    except BaseException as exc:  # cancelled by the shutdown drain: the turn is lost
        channel.put("error", problem_body(problem_for(exc, instance=instance)))
        turn.abandon(exc)
        raise
    else:
        channel.put("final", response.model_dump(mode="json"))
    outcome = await channel.outcome(_CONSUMER_GRACE_HEARTBEATS * turn.tuning.heartbeat_interval_s)
    turn.finish(error=error, outcome=outcome, first_delta_at=channel.first_delta_sent_at)


#: How long the producer waits for the response to hand over the terminal before
#: calling the client gone: the client's own idle timeout (3 heartbeats, D1).
_CONSUMER_GRACE_HEARTBEATS = 3


async def stream_frames(
    channel: TurnChannel, meta: dict[str, Any], heartbeat_interval_s: float
) -> AsyncIterator[bytes]:
    """The response body: the SSE frames of the channel, heartbeats included."""
    async for name, frame in sse_frames(
        SseEncoder(), meta, channel.next_item, heartbeat_interval_s
    ):
        yield frame
        channel.frame_sent(name)


class TurnStreamResponse(StreamingResponse):
    """A ``text/event-stream`` response that tells the channel when it is over.

    However the response ends -- terminal sent, client gone (Starlette raises
    ``ClientDisconnect`` on the next send, or cancels on ``http.disconnect``) --
    the channel learns it HERE, deterministically, instead of whenever the
    abandoned body generator is garbage-collected.
    """

    def __init__(self, content: AsyncIterator[bytes], channel: TurnChannel) -> None:
        super().__init__(content, media_type="text/event-stream", headers=STREAM_HEADERS)
        self._channel = channel

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._channel.consumer_finished()
