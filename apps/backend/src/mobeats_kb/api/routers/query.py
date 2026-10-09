"""Routers for ``POST /query`` (JSON) and ``POST /query/stream`` (SSE).

Both handlers are THIN: the turn -- T0 read+authorize, T1 retrieval and
generation, T2 writes, each arming the tenant GUC first -- is composed by ONE
orchestrator, ``api/query_turn.py`` (design D4 of streaming-e-hilo-de-conversacion).
Read that module for the statement order and the reasons behind it.

What lives here is only what differs per transport:

* the tunables are resolved ONCE per request, from ``claims.org_id``
  (``QueryTuningPort.for_org``), and passed down as a value;
* T1+T2 run in a PRODUCER TASK the request does not own (``InFlightTurns``).
  ``/query`` awaits it through ``asyncio.shield``: a client that disconnects
  cancels the handler, never the turn, so the turn is still persisted.

NO NAMED PERMISSION IS DEMANDED, even though the endpoint writes (design D3): the
row written is the asker's OWN turn and the write boundary is RLS on
``owner_user_id``. ``require_scope()`` with no permission keeps a read-only
subject able to query.

HEXAGONAL BOUNDARY: the router (api/) MAY import infrastructure adapters -- it is
the composition root. rag/ and application/ MUST NOT import infrastructure.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import (
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_in_flight_turns,
    get_llm_adapter,
    get_query_tuning,
    get_search_adapter,
)
from mobeats_kb.api.dependencies.rbac import AuthorizedScope, get_rbac_service, require_scope
from mobeats_kb.api.in_flight import InFlightTurns, TurnChannel
from mobeats_kb.api.query_turn import (
    QueryTurn,
    TurnPlan,
    TurnStreamResponse,
    produce_stream,
    stream_frames,
    stream_meta,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.query import QueryRequest, QueryResponse
from mobeats_kb.api.sse import StreamingDisabledError
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.query_tuning_port import QueryTuningPort
from mobeats_kb.ports.search_port import SearchPort

router = APIRouter()


async def _run_to_response(turn: QueryTurn, plan: TurnPlan) -> QueryResponse:
    """The JSON producer: T1+T2, then end the span -- also after a disconnect."""
    try:
        response = await turn.run(plan)
    except asyncio.CancelledError as exc:
        # Shielded from the request: only the shutdown drain cancels it (RESILIENCE-002).
        turn.abandon(exc)
        raise
    except BaseException as exc:
        turn.finish(error=exc)
        raise
    turn.finish()
    return response


@router.post(
    "/query",
    status_code=200,
    response_model=QueryResponse,
    summary="Query the project knowledge base and persist the turn",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": (
                "Forbidden — empty subject claim, an illegal scope shape, a new "
                "selection with any entry not granted, or (with the problem type "
                "`https://mobeats.io/problems/scope-revoked`) a follow-up whose "
                "persisted scope kept no available part"
            ),
        },
        404: {
            "model": ProblemDetail,
            "description": (
                "No such conversation for this caller — deliberately indistinguishable "
                "from a conversation that belongs to somebody else"
            ),
        },
        409: {
            "model": ProblemDetail,
            "description": "A concurrent submit already stored this turn index",
        },
        410: {
            "model": ProblemDetail,
            "description": (
                "The conversation was deleted while this answer was being generated — "
                "terminal, do not retry"
            ),
        },
        422: {"model": ProblemDetail, "description": "Invalid request body"},
    },
)
async def query_knowledge_base(
    body: QueryRequest,
    authorized: AuthorizedScope = Depends(require_scope()),
    rbac: RbacService = Depends(get_rbac_service),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    llm: LLMPort = Depends(get_llm_adapter),
    fast_llm: LLMPort = Depends(get_fast_llm_adapter),
    embedding: EmbeddingPort = Depends(get_embedding_adapter),
    search: SearchPort = Depends(get_search_adapter),
    tuning_port: QueryTuningPort = Depends(get_query_tuning),
    in_flight: InFlightTurns = Depends(get_in_flight_turns),
) -> QueryResponse:
    """Answer a question through the real RAG pipeline and persist the turn.

    T0 runs here, before any response: its 404/403 are HTTP statuses. T1+T2 run
    in a producer task; a generation failure is persisted as a failed turn and
    then re-raised, so the client gets problem+json and never a 200 shaped like
    a success.
    """
    tuning = await tuning_port.for_org(authorized.claims.org_id)
    turn = QueryTurn(
        authorized=authorized,
        rbac=rbac,
        sm=sm,
        llm=llm,
        fast_llm=fast_llm,
        embedding=embedding,
        search=search,
        tuning=tuning,
        transport="json",
    )
    plan = await turn.prepare(body)
    return await asyncio.shield(in_flight.spawn(_run_to_response(turn, plan)))


@router.post(
    "/query/stream",
    status_code=200,
    response_class=TurnStreamResponse,
    response_model=None,
    summary="Query the knowledge base and stream the answer as Server-Sent Events",
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": (
                "SSE stream: `meta (sources)? delta* (final | error)` plus `: ping` "
                "comments. `final` carries the same body as `POST /query`; `error` the "
                "same ProblemDetail (409, 410, 503, 500 after the 200)."
            ),
        },
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — same cases as `POST /query`, decided before the 200",
        },
        404: {
            "model": ProblemDetail,
            "description": "No such conversation for this caller (before the 200)",
        },
        422: {"model": ProblemDetail, "description": "Invalid request body"},
        503: {
            "model": ProblemDetail,
            "description": (
                "Streaming is switched off (`type` ending in `/streaming-disabled`): "
                "fall back to `POST /query`"
            ),
        },
    },
)
async def query_knowledge_base_stream(
    request: Request,
    body: QueryRequest,
    authorized: AuthorizedScope = Depends(require_scope()),
    rbac: RbacService = Depends(get_rbac_service),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    llm: LLMPort = Depends(get_llm_adapter),
    fast_llm: LLMPort = Depends(get_fast_llm_adapter),
    embedding: EmbeddingPort = Depends(get_embedding_adapter),
    search: SearchPort = Depends(get_search_adapter),
    tuning_port: QueryTuningPort = Depends(get_query_tuning),
    in_flight: InFlightTurns = Depends(get_in_flight_turns),
) -> TurnStreamResponse:
    """The same turn as ``POST /query``, its answer streamed (design D1, D4).

    BEFORE the 200 (HTTP statuses, nothing written): the dependencies'
    401/403/422, the switch (503 ``streaming-disabled``, checked before reading
    anything) and T0's 404/403. AFTER it, everything travels in band. The
    producer is spawned into ``InFlightTurns`` -- never a child of this
    response -- so a client that leaves does not cancel the turn.
    ``Last-Event-ID`` is ignored on purpose: a retry is a new turn.
    """
    tuning = await tuning_port.for_org(authorized.claims.org_id)
    if not tuning.streaming_enabled:
        raise StreamingDisabledError
    turn = QueryTurn(
        authorized=authorized,
        rbac=rbac,
        sm=sm,
        llm=llm,
        fast_llm=fast_llm,
        embedding=embedding,
        search=search,
        tuning=tuning,
        transport="stream",
    )
    plan = await turn.prepare(body)
    channel = TurnChannel()
    in_flight.spawn(produce_stream(turn, plan, channel, instance=request.url.path))
    return TurnStreamResponse(
        stream_frames(channel, stream_meta(plan, tuning), tuning.heartbeat_interval_s),
        channel,
    )
