"""Router for POST /query (B3.2 + F6 real RAG pipeline + #2b-1 turn persistence).

The handler is a composition root (same shape as sources.py and
conversations.py). Since #2b-1 it also PERSISTS the turn it just produced, in
the SAME transaction that produced it, and its exact statement order is a
specified requirement rather than an implementation detail.

THE ORDER, AND WHY IT IS THIS ONE (design Decision 1)
-----------------------------------------------------
  0.   require() -> claims; an empty `claims.sub` is refused with 403
       inside `require`, BEFORE the transaction is opened.
  1.   async with sm() as session: async with session.begin():
  2.   conn = await session.connection()
  3.   await set_tenant_guc(conn, claims)      <- RLS armed before ANY business SQL
  4.   per-request adapters on that connection
  4b.  VERIFY the project_id (body) exists as a real row in `collections`, same
       org_id as claims; absent -> 403, before conversation resolution and
       before a single token of generation is paid for (W8 fix)
  4c.  RESOLVE the conversation, READ ONLY: a SELECT with NO `FOR UPDATE`;
       `None` is a 404 before a single token of generation is paid for
  5.   QueryKnowledgeUseCase(...)
  6.   result = await uc.execute(...)          <- inside try/except; see below
  6b.  WRITES, LAST AND CONTIGUOUS: INSERT the conversation (only when new),
       INSERT the turn, then UPDATE ... updated_at as the LAST statement (only
       when the conversation already existed). A `ConversationTurnConflictError`
       from the turn INSERT becomes a 409 here — this handler is the ONLY caller
       of `insert_message`, so if it does not map the error nothing does.
       A `ConversationVanishedError` from the SAME statement (the parent was
       hard-deleted by a concurrent DELETE between step 4c's probe and this
       INSERT — conversation-hard-delete design D3) is deliberately NOT caught
       here: it propagates to a DEDICATED app-level handler
       (`api/error_handlers.py`) that answers 410 Gone with a `type` distinct
       from this 409's — a bare `HTTPException` cannot carry one, and the two
       failures demand OPPOSITE client behaviour (409 retryable, 410 terminal).
  7.   leaving `session.begin()` -> COMMIT
  7b.  re-raise a parked generation failure, AFTER the COMMIT
  8.   return QueryResponse(...)

WRITES GO LAST, AND THE INTUITIVE ORDER IS THE WRONG ONE. PostgreSQL assigns no
real XID until the first write, so with the writes at the end the transaction
stays VIRTUAL across the 5-30 s LLM call: no XID, no row locks, nothing that
looks like a long-running writer. Inserting the parent early would keep a
WRITER transaction open for the whole generation — long-running writers in
`pg_stat_activity`, `VACUUM` unable to reclaim dead tuples newer than the oldest
such XID, and a concurrent title PATCH on the same row blocked until generation
finished. And it would buy ZERO durability: an abort rolls that row back anyway.
Do not "improve" this by moving the writes earlier.

The parent `updated_at` touch is the LAST statement and it is CONDITIONAL. It
exists because an INSERT into `conversation_messages` does not fire the parent's
`BEFORE UPDATE` trigger, so without it the activity list never re-orders;
`pg_trigger_depth() = 0` keeps it idempotent. It is skipped for a brand-new
conversation, whose INSERT already set `updated_at` to the transaction
timestamp.

THE FAILED TURN (design Decision 2)
-----------------------------------
A hard failure of the LLM/embedding/search adapter is CAUGHT, parked in a local,
and re-raised only after the block has been left cleanly — because
`async with session.begin()` ROLLS BACK when an exception propagates out of it,
which would silently undo the very failed turn the requirement asks us to keep.
`sqlalchemy.exc.DBAPIError` is deliberately EXCLUDED from that except: after a
failed statement asyncpg leaves the transaction aborted and a subsequent INSERT
raises `InFailedSQLTransaction` (25P02) — the same mechanic documented in
`api/routers/sources.py`'s `_failure_code` comment. On a database error the turn
is LOST, and that is declared rather than hidden.

SECURITY INVARIANTS
-------------------
  org_id ALWAYS from claims, owner_user_id ALWAYS from claims.sub — NEVER from the
  request body. project_id comes from the body and RBAC already authorized it.
  set_tenant_guc(conn, claims) MUST run before retrieval AND before any
  conversation SQL (the adapters do not set the GUC — this router does).
  `owner_user_id` reaches no span and no log: a span leaves the process, so the same
  prohibition applies to it as to the read projections (Decision 8).

NO NAMED PERMISSION IS DEMANDED, even though the endpoint writes (design D3). The row
written is the asker's OWN turn: a side effect of an action they are already
authorized to perform. The real write boundary is RLS on `owner_user_id`, not the
RBAC action. Promoting this endpoint to a write action would deny a `viewer` the
ability to query at all — a product regression pinned by the viewer scenario.

HEXAGONAL BOUNDARY:
  The router (api/) MAY import infrastructure adapters — it is the composition
  root. rag/ and application/ MUST NOT import infrastructure.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from opentelemetry import trace
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import (
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_search_adapter,
)
from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.query import QueryRequest, QueryResponse
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.conversation_title import derive_title
from mobeats_kb.application.use_cases.query_knowledge import QueryKnowledgeUseCase
from mobeats_kb.domain.entities.conversation import Conversation, ConversationMessage
from mobeats_kb.domain.value_objects.ids import (
    ConversationId,
    ConversationMessageId,
    OrgId,
    ProjectId,
)
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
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
from mobeats_kb.ports.conversation_repository_port import (
    ConversationTurnConflictError,
)
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.search_port import SearchPort

router = APIRouter()

_PIPELINE_TRACER_NAME = "mobeats_kb.rag.pipeline"

# Deliberately generic and identical to the conversations router's message: a
# conversation that belongs to somebody else and one that never existed MUST be
# indistinguishable from outside. A distinct message for either case would turn
# the endpoint into an existence oracle over other people's conversations.
_CONVERSATION_NOT_FOUND = "Conversation not found."

# A double submit, not a server fault: two requests computed the same
# turn_index and the UNIQUE constraint refused the second.
_TURN_CONFLICT = "This turn conflicts with one already stored for this conversation."

# W8 fix: claims.project_ids only proves token-time membership, never that the
# row still exists. A stale token for a deleted or never-provisioned project
# used to sail through to the `conversations` INSERT and violate the composite
# FK (project_id, org_id) with a 500 raised AFTER a full LLM generation was
# already paid for. `_http_exception_handler` (api/error_handlers.py) forces
# every 403 body to the same generic "Forbidden" detail RBAC already uses, so
# this string never reaches a client — it exists for the suppressed-detail log
# line only. No dedicated `ForbiddenError` for the same reason: it would carry
# a detail nothing downstream can surface.
_PROJECT_NOT_FOUND = "Project not found."


def _failed_generation_result() -> dict[str, Any]:
    """The result shape a HARD generation failure leaves behind.

    Built fresh per call rather than kept as a module constant: it is handed to
    the write block and to the span, and a shared mutable dict is one aliasing
    bug away from leaking one request's sources into another's.

    `answer`, `confidence` and `retrieval_agreement` are all null on this path,
    which is exactly the row `ConversationMessage`'s defaults already spell —
    the failed turn is the DESIGNED shape of that entity, not a degraded one.
    """
    return {"answer": None, "sources": [], "confidence": None, "usage": None}


@router.post(
    "/query",
    status_code=200,
    response_model=QueryResponse,
    summary="Query the project knowledge base and persist the turn",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": ("Forbidden — insufficient role, not a member, or empty subject claim"),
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
    claims: Claims = Depends(require()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    llm: LLMPort = Depends(get_llm_adapter),
    fast_llm: LLMPort = Depends(get_fast_llm_adapter),
    embedding: EmbeddingPort = Depends(get_embedding_adapter),
    search: SearchPort = Depends(get_search_adapter),
) -> QueryResponse:
    """Answer a question through the real RAG pipeline and persist the turn.

    See the module docstring for the full ordered sequence and the reasons
    behind it. The three things worth repeating at the call site:

    * The conversation resolve (step 4c) is a plain SELECT with no `FOR UPDATE`.
      A row lock here would be held for the whole generation and would protect
      nothing: `turn_index` is computed in SQL and a constraint enforces its
      uniqueness.
    * The writes are the last three statements. That is what keeps this
      transaction virtual — no XID, no row locks — while the model runs.
    * A generation failure is parked and re-raised AFTER the commit, so the
      failed turn survives with `answer = NULL` and the HTTP response is still
      an error. Database errors are excluded from that path on purpose.

    Action: READ — a viewer can query, and therefore a viewer has conversations
    (design D3). The endpoint writes, and it still authorizes with READ; the
    write boundary is row-level security on `owner_user_id`.
    """
    with trace.get_tracer(_PIPELINE_TRACER_NAME).start_as_current_span("rag.pipeline") as span:
        span.set_attribute("project.id", body.project_id)
        span.set_attribute("org.id", claims.org_id)  # NUNCA del body — invariante de seguridad

        t0 = time.perf_counter()
        # Step 6's hard failure is parked HERE and re-raised in step 7b, after the
        # COMMIT. Re-raising inside the block would roll the failed turn back.
        failure: BaseException | None = None

        async with sm() as session:
            async with session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims)  # RLS — BEFORE retrieval and conversation SQL
                retrieval = PgVectorRetrievalAdapter(conn)  # per-request (holds the txn conn)
                # tabular-aggregation-guard D2: built AFTER set_tenant_guc, same
                # composition-root pattern as PgVectorRetrievalAdapter above — RLS
                # armed before any source-format lookup can run.
                source_format_reader = PostgresSourceFormatReader(conn)
                # Per-request for the same reason: it carries this transaction's
                # connection, so every statement lands inside it and under its GUCs.
                conversations = PostgresConversationRepository(conn)

                # --- 4b: verify the project exists as a real row. ------------- #
                # RBAC (`require()`) already confirmed `project_id` is
                # in `claims.project_ids` — token-time membership. This confirms
                # the row itself is still there. Same query shape as
                # `GET /projects` (api/routers/projects.py:43-44); `org_id` from
                # claims, never the body, same invariant as everywhere else here.
                #
                # `AND org_id` is DEFENSE IN DEPTH, not the primary guard, and is
                # currently REDUNDANT with RLS: `collections` is in `_TENANT_TABLES`
                # with ENABLE + FORCE ROW LEVEL SECURITY, `mobeats_app` is
                # NOBYPASSRLS, and `set_tenant_guc` (step 3) has already set
                # `app.current_org_id`, so Postgres re-adds the same restriction
                # whatever this SQL text says. Measured, not assumed: the
                # unqualified query returns 0 rows as the caller's org and 1 row
                # as the owning org for the same existing row.
                #
                # Consequence for testing: NO black-box test can isolate this
                # clause -- dropping it leaves every HTTP response identical,
                # because RLS filters the row anyway. Do not read a green suite
                # as evidence that removing it is safe; it would only be safe for
                # as long as the RLS policy on `collections` stays exactly as it is.
                # Keep both, and keep them independent.
                project_exists = await conn.execute(
                    text("SELECT 1 FROM collections WHERE id = :project_id AND org_id = :org_id"),
                    {"project_id": body.project_id, "org_id": claims.org_id},
                )
                if project_exists.first() is None:
                    # 403, not 404: a distinguishable "does not exist" response
                    # would make this endpoint an existence oracle over collections,
                    # exactly the reasoning `proyecto-invisible-retorna-403`
                    # already applies to RBAC's own membership check. Raising
                    # here leaves the block with an exception, so the whole
                    # transaction rolls back before retrieval or generation ran.
                    raise HTTPException(403, detail=_PROJECT_NOT_FOUND)

                # --- 4c: resolve the conversation. READ ONLY. ----------------- #
                # Nothing is written here, so the transaction is still virtual: no
                # XID has been assigned and no row is locked while the model runs.
                new_conversation: Conversation | None = None
                if body.conversation_id is None:
                    # No `POST /conversations` exists by design (D2): a conversation
                    # is born from its first question and can never exist with zero
                    # turns. The title is derived by a pure function — no second
                    # model call for something the user can rename in one click.
                    now = datetime.now(UTC)
                    new_conversation = Conversation(
                        id=ConversationId.generate(),
                        org_id=OrgId(claims.org_id),
                        project_id=ProjectId(body.project_id),
                        owner_user_id=claims.sub,
                        title=derive_title(body.question),
                        # Both are DB-generated and NOT persisted from here; the
                        # entity requires them, the INSERT does not name them.
                        created_at=now,
                        updated_at=now,
                    )
                    conversation_id = str(new_conversation.id)
                    conversation_created = True
                else:
                    existing = await conversations.find_own(body.conversation_id, body.project_id)
                    if existing is None:
                        # 404, NEVER 403: "does not exist" and "belongs to somebody
                        # else" are indistinguishable through RLS, and a 403 would
                        # confirm the row exists. Raising here leaves the block with
                        # an exception, so the transaction rolls back and nothing at
                        # all is written — which is what the requirement asks for.
                        raise HTTPException(404, detail=_CONVERSATION_NOT_FOUND)
                    # The canonical id read back from the row, not the caller's
                    # string echoed: asyncpg matches a non-canonical spelling of a
                    # real id, so anything derived from the raw input would carry a
                    # spelling that never existed in the database (RISK-001).
                    conversation_id = existing.id
                    conversation_created = False

                uc = QueryKnowledgeUseCase(
                    embedding=embedding,
                    search=search,
                    llm=llm,
                    retrieval=retrieval,
                    fast_llm=fast_llm,
                    source_format_reader=source_format_reader,
                    aggregate_guard_enabled=get_settings().aggregate_guard_enabled,
                )

                # --- 6: generation. The except does NOT re-raise here. -------- #
                try:
                    # EL SCOPE DE RECUPERACION, HOY UN CONJUNTO DE UN ELEMENTO
                    # ----------------------------------------------------------
                    # `require()` ya verifico que `body.project_id` pertenece al
                    # conjunto resuelto del llamante (`AccessProfile.collection_ids`,
                    # que PR2a construyo filtrando por la sensibilidad concedida).
                    # Asi que el conjunto autorizado para esta consulta es
                    # exactamente `{body.project_id}` y pasarlo como tupla de un
                    # elemento no relaja nada.
                    #
                    # LA UNIDAD 3.5 REEMPLAZA ESTA LINEA, NO LA GENERALIZA A MANO.
                    # El conjunto de mas de un elemento --consultar un AREA (sus 3
                    # carpetas) o el modo General-- necesita `require_scope()` y el
                    # scope persistido de la conversacion. Construirlo aca desde
                    # `profile.collection_ids` sin esa dependencia seria autorizar
                    # por alcance en el handler, que es el eje que el design separa
                    # a proposito.
                    result = await uc.execute(
                        question=body.question,
                        collection_ids=(body.project_id,),
                        org_id=claims.org_id,
                        top_k=body.top_k,
                    )
                except DBAPIError:
                    # EXCLUDED ON PURPOSE, and this branch is the exclusion. After
                    # a failed statement asyncpg leaves the transaction aborted, so
                    # the INSERT below would raise InFailedSQLTransaction (25P02)
                    # and bury the real cause under a confusing traceback. Same
                    # mechanic as the `_failure_code` comment in sources.py. The
                    # turn is lost on a database error: declared, not hidden.
                    raise
                except Exception as exc:  # noqa: BLE001 — parked, re-raised at 7b
                    # A soft failure (the graph returning `answer: None`) never gets
                    # here: it is an ordinary 200. This is the HARD path — the LLM,
                    # embedding or search adapter raised.
                    failure = exc
                    result = _failed_generation_result()

                # --- 6b: the writes. LAST, CONTIGUOUS, AND IN THIS ORDER. ----- #
                # The XID is assigned by the first of these, milliseconds before
                # the COMMIT. Parent before child: the three-column foreign key
                # requires it.
                if new_conversation is not None:
                    conversation_id = await conversations.insert_conversation(new_conversation)

                try:
                    inserted = await conversations.insert_message(
                        ConversationMessage(
                            id=ConversationMessageId.generate(),
                            org_id=OrgId(claims.org_id),  # from the JWT, never the body
                            owner_user_id=claims.sub,  # from the JWT, never the body
                            conversation_id=ConversationId(conversation_id),
                            question=body.question,
                            created_at=datetime.now(UTC),  # DB-generated; not persisted from here
                            answer=result["answer"],
                            # Both confidence fields carry the SAME value, exactly as the
                            # response does (tabular-aggregation-guard D4): the stored
                            # turn is a copy of a response this owner already saw.
                            confidence=result["confidence"],
                            retrieval_agreement=result["confidence"],
                            sources=tuple(result["sources"]),
                            usage=result.get("usage"),
                        )
                    )
                except ConversationTurnConflictError as exc:
                    # SQLSTATE 23505 on UNIQUE (conversation_id, turn_index): two
                    # submits computed the same index. 409, not 500 — a double
                    # click should not page anyone, and this handler is the ONLY
                    # caller of insert_message, so if it does not map the error
                    # nothing does. Design Decision 8 assigns the mapping here.
                    #
                    # Raising leaves the block with an exception, so the whole
                    # transaction rolls back and the losing submit writes nothing
                    # observable. If a generation failure was already parked, it
                    # is deliberately discarded: the conflict is the actionable
                    # thing that happened, and the turn was not stored either way.
                    raise HTTPException(409, detail=_TURN_CONFLICT) from exc

                if not conversation_created:
                    # THE LAST STATEMENT of the transaction, and only for a
                    # pre-existing conversation. An INSERT into the child does not
                    # fire the parent's BEFORE UPDATE trigger, so without this the
                    # activity list never re-orders. A brand-new conversation was
                    # just inserted with `updated_at = now()`, so touching it would
                    # rewrite an identical value and leave nothing but a dead tuple.
                    await conversations.touch(conversation_id, body.project_id)
            # --- 7: leaving session.begin() commits. ------------------------- #

        span.set_attribute("rag.retrieval_latency_ms", (time.perf_counter() - t0) * 1000)
        span.set_attribute("rag.chunks_retrieved", len(result.get("sources", [])))
        # Set AFTER the commit, so the trace describes what was actually
        # persisted rather than what was about to be attempted. `owner_user_id` is
        # NOT here and must never be: a span leaves the process (Decision 8).
        span.set_attribute("conversation.id", conversation_id)
        span.set_attribute("conversation.created", conversation_created)
        span.set_attribute("conversation.turn_index", inserted.turn_index)
        # rag.faithfulness_score: NO se emite — RAGAS offline-only (R6, ADR-036)

        # --- 7b: re-raise the parked failure, AFTER the COMMIT. -------------- #
        # The turn is durable at this point; the client still gets an error, in
        # application/problem+json, rather than a 200 shaped like a success.
        if failure is not None:
            raise failure

    return QueryResponse(
        answer=result["answer"],
        sources=result["sources"],
        # tabular-aggregation-guard D4: both fields carry the SAME value — additive,
        # not a rename. `confidence` is deprecated but never stops being emitted;
        # api/schemas/query.py documents the exact breakage if it does.
        confidence=result["confidence"],
        retrieval_agreement=result["confidence"],
        usage=result.get("usage"),  # Pydantic coerces dict → UsageInfo; None when not reported
        # NOT OPTIONAL, AND THE EASIEST THING TO DROP WHILE EDITING THIS RETURN:
        # QueryResponse.status DEFAULTS to "not_implemented_until_b5", so omitting
        # it answers 200 with a body claiming the endpoint is not implemented.
        status="ok",
        conversation_id=conversation_id,
        message_id=inserted.id,
    )
