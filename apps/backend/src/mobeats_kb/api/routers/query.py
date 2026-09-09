"""Router for POST /query (B3.2 + F6 real RAG pipeline + #2b-1 turn persistence).

The handler is a composition root (same shape as sources.py and
conversations.py). Since #2b-1 it also PERSISTS the turn it just produced, in
the SAME transaction that produced it, and its exact statement order is a
specified requirement rather than an implementation detail.

THE ORDER, AND WHY IT IS THIS ONE (design Decision 1)
-----------------------------------------------------
  0.   require_scope() -> AuthorizedScope (claims + scope + authorized set); an
       empty `claims.sub` is refused with 403 inside the factory, and an area
       absent from the resolved map is refused with 403 there too -- BEFORE the
       transaction is opened.
  1.   async with sm() as session: async with session.begin():
  2.   conn = await session.connection()
  3.   await set_tenant_guc(conn, claims)      <- RLS armed before ANY business SQL
  4.   per-request adapters on that connection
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

THE AUTHORIZATION AXIS IS THE SCOPE, NOT A COLLECTION ID (PR3c unidad 3.5)
--------------------------------------------------------------------------
Step 0 is `require_scope()`, and TWO things left with the `require()` it
replaced.

`project_id` is gone from the body. It was the axis: `require()` resolved it
from the body to authorize, and the retrieval was filtered by exactly that one
id. A scope is 0..N collections -- one area spans its three sensitivity folders,
and General spans every area the subject reaches -- so a scalar cannot name it.
The authorized set now arrives on `AuthorizedScope.collection_ids` and is
handed to the use case VERBATIM. Re-deriving it here from
`profile.collection_ids` would be authorizing by scope in the handler, which is
the exact axis this change separates; with the decision and the set coming out
of the same call, they cannot disagree.

The `SELECT 1 FROM collections` existence probe (the old step 4b) is gone too,
and the cost guard it carried is NOT lost -- it moved EARLIER and to a stronger
instrument. The probe existed because the axis came from the TOKEN
(`claims.project_ids`), which can name a deleted row, and the failure was paid
for late: the composite FK rejected it with a 500 AFTER a full generation.
`require_scope()` resolves `AccessProfile` against the database on EVERY
request, so an id that is not a row cannot enter the authorized set at all --
the class closes by DERIVATION rather than by a later check -- and an area
absent from the resolved map is refused with 403 in the dependency, i.e. before
this handler opens the session, which is earlier than the probe ever ran (it
lived inside `session.begin()`). 403 and not 404, preserving the non-oracle
posture the probe already argued for.

A conversation born here gets NO `collection_id`. An area spans N folders and
picking one would be the "lying row" ADR-040 rejected; the honest scope is the
persisted pair `(scope_kind, area_id)`. See design.md Addendum 2 for why the
column stays nullable instead of being dropped.

SECURITY INVARIANTS
-------------------
  org_id ALWAYS from claims, owner_user_id ALWAYS from claims.sub — NEVER from the
  request body. The authorized collection set comes from the dependency that
  authorized it, never from the body and never re-derived here.
  set_tenant_guc(conn, claims) MUST run before retrieval AND before any
  conversation SQL (the adapters do not set the GUC — this router does).
  `owner_user_id` reaches no span and no log: a span leaves the process, so the same
  prohibition applies to it as to the read projections (Decision 8).

NO NAMED PERMISSION IS DEMANDED, even though the endpoint writes (design D3). The row
written is the asker's OWN turn: a side effect of an action they are already
authorized to perform. The real write boundary is RLS on `owner_user_id`, not the
RBAC action. Promoting this endpoint to a write action would deny a read-only
subject the ability to query at all — a product regression pinned by the
read-only-subject scenario. That survived the move from `require()` to
`require_scope()` untouched: both are called with no named permission.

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
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import (
    get_embedding_adapter,
    get_fast_llm_adapter,
    get_llm_adapter,
    get_search_adapter,
)
from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require_scope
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

# `_PROJECT_NOT_FOUND` LIVED HERE and is retired with the probe that raised it
# (PR3c unidad 3.5). It was the W8 fix: `claims.project_ids` proved token-time
# membership and never that the row still existed, so a stale token for a
# deleted collection reached the `conversations` INSERT and violated the
# composite FK with a 500 -- after a full generation was already paid for.
#
# There is no replacement constant because there is no replacement 403 HERE.
# `require_scope()` refuses an area that is absent from the resolved map, in the
# dependency, with RbacService's own generic message; and the id-that-is-not-a-
# row case cannot arise at all, because the set is derived from the database per
# request instead of read out of the token.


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
    authorized: AuthorizedScope = Depends(require_scope()),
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
    * The authorized collection set is `authorized.collection_ids` and is used
      as-is. An EMPTY set means 0 chunks and never "no filter" -- an area that
      is granted but classifies no folder is a legitimate scope that answers
      200 (`general-query-scope §general-con-conjunto-vacio…`), which is why
      nothing here tests the set for truthiness.

    No named permission — a read-only subject can query, and therefore has
    conversations (design D3). The endpoint writes, and it still authorizes with
    no capability; the write boundary is row-level security on `owner_user_id`.
    """
    claims = authorized.claims
    with trace.get_tracer(_PIPELINE_TRACER_NAME).start_as_current_span("rag.pipeline") as span:
        # THE SCOPE IS THE IDENTITY DIMENSION OF THIS REQUEST, and `project.id`
        # is GONE rather than renamed (custom-spans-llm-rag
        # §span-raiz-rag-pipeline-en-query-router). An area spans N collections,
        # so no single id can name it; filling the old attribute with one of the
        # N would be telemetry that lies, and no suite can detect that.
        #
        # The values come from the `AuthorizedScope` -- the scope DECLARED in
        # the request and already resolved against the database -- and NEVER
        # from a token claim. That invariant is the one `project.id` carried;
        # its source is now strictly stronger, because the value has passed
        # authorization before it reaches the span.
        #
        # `scope.area_id` is emitted ONLY for an area scope. In General the
        # attribute is ABSENT, not `None`: `set_attribute(key, None)` is invalid
        # in OTel, and an absence dressed as a value would read as a missing
        # field rather than the other legal shape. Same precedent this span
        # already sets with `rag.faithfulness_score`.
        span.set_attribute("scope.kind", authorized.scope.kind)
        if authorized.scope.area_id is not None:
            span.set_attribute("scope.area_id", authorized.scope.area_id)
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
                        # NO collection, and this is the load-bearing `None` of
                        # unidad 3.5: an area spans N folders — its three
                        # sensitivity levels — so choosing one to store here
                        # would be the "lying row" ADR-040 rejected. The scope
                        # below is the honest one.
                        collection_id=None,
                        owner_user_id=claims.sub,
                        title=derive_title(body.question),
                        # Both are DB-generated and NOT persisted from here; the
                        # entity requires them, the INSERT does not name them.
                        created_at=now,
                        updated_at=now,
                        # THE SCOPE THAT AUTHORIZED THIS REQUEST, not a
                        # re-derivation of it. Taken from the same object the
                        # dependency returned, so "authorized on X, persisted
                        # as Y" has nowhere to happen — the two halves are
                        # observable separately and no other test compares them.
                        scope=authorized.scope,
                    )
                    conversation_id = str(new_conversation.id)
                    conversation_created = True
                else:
                    existing = await conversations.find_own(body.conversation_id)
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
                    # EL CONJUNTO AUTORIZADO, TAL CUAL LO DEVOLVIO LA DEPENDENCIA
                    # ----------------------------------------------------------
                    # Hasta la unidad 3.5 esto era `(body.project_id,)`, y el
                    # comentario que vivia aca advertia por que no habia que
                    # generalizarlo a mano: derivar el conjunto en el handler
                    # desde `profile.collection_ids` "seria autorizar por alcance
                    # en el handler, que es el eje que el design separa a
                    # proposito". `require_scope()` es la dependencia que
                    # faltaba, y devuelve la decision Y el conjunto juntos, asi
                    # que esa divergencia ya no tiene donde ocurrir.
                    #
                    # VACIO SIGNIFICA 0 CHUNKS, NUNCA "SIN FILTRO", y por eso no
                    # hay ningun `if` sobre la verdad del conjunto: un area
                    # concedida cuya sensibilidad no clasifica ninguna carpeta
                    # tiene entrada `()` y es un scope LEGITIMO que responde 200
                    # (`general-query-scope`). El retriever ya trata `ANY('{}')`
                    # como 0 filas.
                    result = await uc.execute(
                        question=body.question,
                        collection_ids=authorized.collection_ids,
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
                    await conversations.touch(conversation_id)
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
