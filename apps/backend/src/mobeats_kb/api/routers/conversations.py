"""Router for the three conversation routes (spec ``conversation-endpoints``).

    GET   /projects/{project_id}/conversations
    GET   /projects/{project_id}/conversations/{conversation_id}
    PATCH /projects/{project_id}/conversations/{conversation_id}

WHY THE ROUTES ARE NESTED UNDER ``/projects/{project_id}`` — MECHANICAL, NOT
AESTHETIC
--------------------------------------------------------------------------
``api/dependencies/rbac.py``'s ``_resolve_project_id`` reads the ``project_id``
from the path params or from the JSON body, and the existing guardrail
``test_no_protected_endpoint_allows_optional_project_id`` fails the build for any
protected route that has neither. A ``GET /conversations/{id}`` has no body, so it
would need brand-new RBAC machinery that queries the database BEFORE authorizing.
Nesting reuses the already-proven ``GET /projects/{project_id}/sources`` shape and
touches no RBAC code at all.

COMPOSITION ROOT, SEVEN STEPS, SAME ORDER IN ALL THREE HANDLERS
--------------------------------------------------------------
1. ``require(Action.READ)`` — authenticate, authorize, and refuse an empty
   ``claims.sub`` BEFORE anything else (the guard lives in ``require``, so it
   covers these three routes and ``POST /query`` from one place).
2. Open the session and the transaction.
3. Take the connection.
4. ``set_tenant_guc(conn, claims)`` — BEFORE any business SQL.
5. Build the adapter PER REQUEST on that connection.
6. Call the port method.
7. Map the projection to a response model.

``org_id`` and ``sub`` ALWAYS come from the verified claims, never from a body or
a query string; ``project_id`` comes from the path. The adapter is never a
singleton: it holds the live transaction's connection.

ALL THREE AUTHORIZE WITH ``Action.READ``, INCLUDING THE ``PATCH``
----------------------------------------------------------------
A DECLARED deviation (Q1/D5), not an omission — and the ``PATCH`` handler's own
docstring repeats it so nobody reads it as copy-paste. See that docstring for the
reasoning; it is the one that a review lens is meant to evaluate.

AN INVISIBLE CONVERSATION IS 404, NEVER 403
-------------------------------------------
A conversation belonging to somebody else is invisible under RLS, so the port
returns ``None`` and these handlers answer 404. A 403 would confirm the row
exists and turn the endpoint into an existence oracle over other people's
conversations. "Does not exist" and "belongs to somebody else" MUST be
indistinguishable from outside, which is why both go through the same generic
problem+json body.

That does NOT contradict the 403 rule for ``project_id``: a ``project_id``
outside ``claims.project_ids`` is resolved before touching the database, and
answering 404 there would leak whether projects of other organizations exist.
Two different resources, two different answers, both deliberate.

A MALFORMED ``conversation_id`` IS 404 TOO — NEVER 500 AND NEVER 422
-------------------------------------------------------------------
Both path routes parse the id with ``uuid.UUID`` before touching the database and
answer 404 when it does not parse. See ``_canonical_conversation_id`` for why the
parameter is typed ``str`` and why 422 would be the wrong answer here while it is
the RIGHT answer for the ``conversation_id`` in ``POST /query``'s body.

HEXAGONAL BOUNDARY: this module is in ``api/`` — the composition root — so it MAY
import an infrastructure adapter. ``application/`` and ``rag/`` may not.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.conversations import (
    DETAIL_TURNS_DEFAULT_LIMIT,
    DETAIL_TURNS_MAX_LIMIT,
    LIST_CONVERSATIONS_DEFAULT_LIMIT,
    LIST_CONVERSATIONS_MAX_LIMIT,
    ConversationDetailResponse,
    ConversationSummaryOut,
    ConversationTurnOut,
    ListConversationsResponse,
    RenameConversationRequest,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.application.services.rbac import Action
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.conversation_repository_port import (
    ConversationDetail,
    ConversationSummary,
)

router = APIRouter()

_NOT_FOUND = "Conversation not found."

_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ProblemDetail, "description": "Not authenticated"},
    403: {
        "model": ProblemDetail,
        "description": "Forbidden — insufficient role, not a member, or empty subject claim",
    },
    422: {"model": ProblemDetail, "description": "Invalid query parameter or request body"},
}

_AUTH_AND_NOT_FOUND_RESPONSES: dict[int | str, dict[str, object]] = {
    **_AUTH_RESPONSES,
    404: {
        "model": ProblemDetail,
        "description": (
            "No such conversation for this caller — deliberately indistinguishable from "
            "a conversation that belongs to somebody else"
        ),
    },
}


def _canonical_conversation_id(conversation_id: str) -> str:
    """Parse and canonicalize the path ``conversation_id``, or raise 404.

    C1 (edge normalization), mirroring the live precedent in
    ``api/routers/sources.py``'s DELETE: ``conversation_id`` is typed ``str`` and
    NOT ``UUID`` deliberately, so FastAPI never 422s on it, and an id that does
    not even parse is treated exactly like an unknown one.

    Two things would go wrong without this. First, the raw value binds into
    ``WHERE id = :conversation_id`` against a ``uuid`` column, so the driver
    cannot encode it and the request dies as a generic 500 — the same input then
    produces three different answers across the API (500 here, 422 on ``POST
    /query``, 404 on ``DELETE .../sources/{id}``). Second, a 422 would leak that
    the path SHAPE is being validated, which is a distinct oracle from "does it
    exist" and would undo the 404-not-403 posture the rest of this module keeps.

    The asymmetry with ``POST /query`` is deliberate: there ``conversation_id``
    arrives in the BODY and is validated by a pydantic ``field_validator``, where
    a 422 is the conventional answer and reveals nothing about a path.

    Canonicalizing (rather than only validating) also removes the non-canonical
    aliases asyncpg would otherwise accept client-side — upper-case hex, missing
    hyphens — so the value compared against the column is the same text the row
    returns.
    """
    try:
        return str(uuid.UUID(conversation_id))
    except ValueError as exc:
        raise HTTPException(404, detail=_NOT_FOUND) from exc


def _to_summary(summary: ConversationSummary) -> ConversationSummaryOut:
    """Map the port's projection to the response model. Field-by-field on purpose.

    A ``model_validate`` over the dataclass would silently start emitting any
    field a future projection gained — including one that should never leave the
    process. Naming the four fields makes that impossible by construction.
    """
    return ConversationSummaryOut(
        id=summary.id,
        title=summary.title,
        updated_at=summary.updated_at,
        message_count=summary.message_count,
    )


def _to_detail(detail: ConversationDetail) -> ConversationDetailResponse:
    """Map the detail projection, including every turn. Field-by-field, same reason."""
    return ConversationDetailResponse(
        id=detail.id,
        title=detail.title,
        updated_at=detail.updated_at,
        turns=[
            ConversationTurnOut(
                id=turn.id,
                turn_index=turn.turn_index,
                question=turn.question,
                answer=turn.answer,
                confidence=turn.confidence,
                retrieval_agreement=turn.retrieval_agreement,
                sources=list(turn.sources),
                usage=turn.usage,
                created_at=turn.created_at,
            )
            for turn in detail.turns
        ],
    )


@router.get(
    "/projects/{project_id}/conversations",
    status_code=200,
    response_model=ListConversationsResponse,
    summary="List the caller's own conversations in a project, most recent activity first",
    tags=["conversations"],
    responses=_AUTH_RESPONSES,
)
async def list_conversations(
    project_id: str,
    limit: int = Query(
        default=LIST_CONVERSATIONS_DEFAULT_LIMIT, gt=0, le=LIST_CONVERSATIONS_MAX_LIMIT
    ),
    claims: Claims = Depends(require(Action.READ)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListConversationsResponse:
    """Return the caller's OWN conversations in this project, ``updated_at`` DESC.

    Isolation is per person AND per project: two projects mean two disjoint lists
    for the same person. The person axis is enforced by the database (the policy
    compares ``owner_sub`` against ``app.current_user_sub``), and the project axis
    by the WHERE clause plus the listing index.

    The ordering is maintained by the database, not by the client — a new turn
    plus the explicit parent touch is what moves a conversation up.

    Action: READ (a viewer can query, so a viewer has conversations).
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        repo = PostgresConversationRepository(conn)  # per-request: holds the txn conn
        summaries = await repo.list_own(project_id, limit)

    return ListConversationsResponse(conversations=[_to_summary(s) for s in summaries])


@router.get(
    "/projects/{project_id}/conversations/{conversation_id}",
    status_code=200,
    response_model=ConversationDetailResponse,
    summary="Read one of the caller's own conversations with a bounded page of its turns",
    tags=["conversations"],
    responses=_AUTH_AND_NOT_FOUND_RESPONSES,
)
async def get_conversation(
    project_id: str,
    conversation_id: str,
    limit: int = Query(default=DETAIL_TURNS_DEFAULT_LIMIT, gt=0, le=DETAIL_TURNS_MAX_LIMIT),
    before: int | None = Query(
        default=None,
        ge=0,
        description=(
            "Exclusive turn_index cursor: return turns strictly below it. turn_index is base 0."
        ),
    ),
    claims: Claims = Depends(require(Action.READ)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ConversationDetailResponse:
    """Return the conversation and its MOST RECENT page of turns, in ASC order.

    The window is the newest one deliberately: opening a long conversation at its
    oldest turns forces the reader to page forward to where they left off. The
    adapter reads the page ``turn_index`` DESC and reverses it, so the output
    order is ASC and the window is still the end of the thread.

    ``None`` from the port means "no such conversation FOR THIS CALLER", which
    covers both "does not exist" and "belongs to somebody else" — RLS makes them
    indistinguishable and so does this response. 404, never 403. An id that does
    not parse as a UUID joins that same 404 (see
    ``_canonical_conversation_id``), so the path never becomes a shape oracle.

    Action: READ.
    """
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)
        repo = PostgresConversationRepository(conn)
        detail = await repo.get_own_detail(canonical_id, project_id, limit, before)

    if detail is None:
        raise HTTPException(404, detail=_NOT_FOUND)
    return _to_detail(detail)


@router.patch(
    "/projects/{project_id}/conversations/{conversation_id}",
    status_code=200,
    response_model=ConversationSummaryOut,
    summary="Rename one of the caller's own conversations",
    tags=["conversations"],
    responses=_AUTH_AND_NOT_FOUND_RESPONSES,
)
async def rename_conversation(
    project_id: str,
    conversation_id: str,
    body: RenameConversationRequest,
    claims: Claims = Depends(require(Action.READ)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ConversationSummaryOut:
    """Rename the caller's own conversation and return its refreshed summary.

    THIS HANDLER AUTHORIZES WITH ``Action.READ`` AND THAT IS A DECLARED DEVIATION
    (Q1 / design D5) — READ THIS BEFORE COPYING THE LINE ELSEWHERE.

    ``Action.WRITE`` in this codebase gates changes to the project's SHARED
    knowledge: sources, generated documents. The title of your own conversation is
    not shared knowledge — nobody else can even see the conversation, because the
    real boundary is ``owner_sub`` and the DATABASE enforces it through RLS, not
    application code. Choosing ``Action.WRITE`` would leave a ``viewer`` holding
    conversations it is allowed to create (a viewer can query) and not allowed to
    title, which is an inconsistency with no security benefit: WRITE would not
    protect anything RLS is not already protecting.

    Read together with D3 (``POST /query`` keeps ``Action.READ`` even though it
    writes). This is a decision a review lens is meant to evaluate, not a
    convention to propagate silently.

    DECLARED CONSEQUENCE: the rename fires the ``updated_at`` trigger, so a
    renamed conversation jumps to the top of the activity-ordered list. Accepted
    — suppressing it would mean disabling the trigger for this one statement,
    which is exactly the "every writer has to remember" failure mode a trigger
    exists to prevent. Pinned by a scenario so a later change does not read it as
    a defect.

    ``None`` from the port ⇒ 404, never 403, for the same existence-oracle reason
    as the read above, and so does an id that does not parse as a UUID (see
    ``_canonical_conversation_id``).
    """
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)
        repo = PostgresConversationRepository(conn)
        summary = await repo.rename(canonical_id, project_id, body.title)

    if summary is None:
        raise HTTPException(404, detail=_NOT_FOUND)
    return _to_summary(summary)
