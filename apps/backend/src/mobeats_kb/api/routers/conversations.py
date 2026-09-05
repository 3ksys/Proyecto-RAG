"""Router for the conversation routes (spec ``conversation-endpoints``).

    GET    /conversations                                            <- per PERSON
    GET    /projects/{project_id}/conversations
    GET    /projects/{project_id}/conversations/{conversation_id}
    PATCH  /projects/{project_id}/conversations/{conversation_id}
    DELETE /projects/{project_id}/conversations/{conversation_id}

WHY THE OWNER-SCOPED ROUTES ARE NESTED UNDER ``/projects/{project_id}`` —
MECHANICAL, NOT AESTHETIC
--------------------------------------------------------------------------
``api/dependencies/rbac.py``'s ``_resolve_project_id`` reads the ``project_id``
from the path params or from the JSON body, and the existing guardrail
``test_no_protected_endpoint_allows_optional_project_id`` fails the build for any
route protected by ``require()`` that has neither. Nesting reuses the
already-proven ``GET /projects/{project_id}/sources`` shape and touches no
RBAC code at all.

THE LISTING IS PER PERSON, AND IT HAS TWO OPTIONAL, INDEPENDENT FILTERS (PR3c
unidad 3.5; the personal one added with UC-P3's contract)
--------------------------------------------------------------------------
``collection_id`` is where the content lives; ``project_id`` is how the OWNER
grouped the conversation, and a personal project spans collections by design.
Neither is an authorization axis — the boundary is RLS on ``owner_user_id`` —
and they COMPOSE, so filtering by both narrows to the intersection rather than
one silently winning. Both are query parameters on THIS route; the nested route
below binds only the collection one, from its path.
``GET /conversations`` exists WITHOUT a collection segment, and the prose above
used to argue it could not: *"a GET /conversations/{id} has no body, so it would
need brand-new RBAC machinery that queries the database BEFORE authorizing"*.
That machinery EXISTS — ``require_scope()`` resolves the ``AccessProfile``
against the database before authorizing and demands no ``project_id`` anywhere
in the request. The premise went false, so the route is now mechanical too.

It is not a convenience. A conversation in General mode has
``collection_id IS NULL``, and ``_LIST_CONVERSATIONS_SQL`` used to filter
``c.collection_id = :collection_id`` unconditionally: ``= NULL`` is never true,
so such a row appeared in NO listing of ANY collection. Without this route,
unidad 3.5 creates conversations the owner loses the moment the page reloads.
The product decision was already written down three times in
``docs/requirements/casos-de-uso-…`` (a project groups conversations from
DIFFERENT areas; deleting a project returns them to the *historial general del
usuario*); what was missing was the spec saying so.

``require_org()`` MUST NOT be used there and the reason is a silent failure in
the wrong direction: it is admin-only, so the route would be green for whoever
writes it — they test with an admin token — and 403 for every Member, locking a
person's OWN history behind an administration permission.

The nested list is THE SAME CALL with its path collection bound as the filter
(``_list_conversations`` below). Two code paths with the same promise are two
places to diverge.

COMPOSITION ROOT, SEVEN STEPS, SAME ORDER IN ALL FOUR HANDLERS
---------------------------------------------------------------
1. ``require()`` — authenticate, authorize, and refuse an empty
   ``claims.sub`` BEFORE anything else (``require_scope()`` for the
   person-scoped list; the empty-``sub`` guard lives in every factory, so all
   of these routes and ``POST /query`` are covered from one place).
2. Open the session and the transaction.
3. Take the connection.
4. ``set_tenant_guc(conn, claims)`` — BEFORE any business SQL.
5. Build the adapter PER REQUEST on that connection.
6. Call the port method.
7. Map the projection to a response model — except the DELETE, whose success
   has no body (204 per RFC 9110 §15.3.5) and whose 404 is raised INSIDE step
   2's block rather than after it (see the DELETE handler's own docstring).

``org_id`` and ``sub`` ALWAYS come from the verified claims, never from a body or
a query string; ``project_id`` comes from the path. The adapter is never a
singleton: it holds the live transaction's connection.

ALL FOUR AUTHORIZE WITH NO NAMED PERMISSION -- A RULE, NOT A DEVIATION
-----------------------------------------------------------------------
This used to be documented as three scattered "declared deviation" notes
(Q1/D5), one per route. After conversation-hard-delete added a fourth
owner-scoped handler, the spec states it ONCE, as a rule with no exceptions:
``autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`` (design
D4), covering these four routes plus ``POST /query``.

PR2b RE-EXPRESSED THE RULE WITHOUT WEAKENING IT. It used to read "these four
authorize with ``Action.READ``", the bottom tier of a monotone ladder. That
ladder is gone (see ``RbacService``): the four now pass ``require()`` with NO
named permission, which says the same thing in the new vocabulary -- the
authorization decision for these routes is *membership of the collection in the
caller's resolved set*, and nothing else. It is the ABSENCE of a capability
axis, not the lowest rung of one, and that distinction is the whole point of the
new model.

Why demanding a capability here would be actively WRONG, in the terms of the new
model: the real boundary is ``owner_user_id`` and the DATABASE enforces it
through RLS. Gating these routes on, say, ``gestionar_fuentes_propias`` would
leave a subject that is allowed to CREATE a conversation (anyone who can query
can) unable to rename or delete it -- a permanently undeletable row, the exact
inverse of what W2 wants. The old prose made this argument with
``Action.DELETE`` and the ``org_admin``/``project_manager`` tiers; the argument
survives, its vocabulary does not.

``POST .../share`` IS THE ONE EXCEPTION, AND IT IS NEW
-------------------------------------------------------
Sharing is a real capability and the requirement names it, so it is the only
route in this module gated on a ``permission_key``:
``compartir_conversaciones``. It is also the only one of the 13 migrated
endpoints that GAINS a gate it did not have -- under the old model
``Action.READ`` was enough, so anyone who could read could share.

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

THE PATH'S COLLECTION AUTHORIZES THE ROUTE; IT DOES NOT IDENTIFY THE ROW (PR3c)
-------------------------------------------------------------------------------
Read the two paragraphs above together and the boundary is exact. The
``project_id`` segment is still a real gate — membership in the caller's
resolved set, 403 before any SQL — but it is NOT part of the WHERE clause that
finds the conversation. Since PR3c the adapter identifies a conversation by
``id`` alone, under the policy's ``org_id`` + ``owner_user_id``.

Consequence, declared rather than discovered later: the owner may read, rename,
continue and delete THEIR OWN conversation through the path of ANY collection
they belong to. Accepted, because the resource is the caller's own and because a
conversation in General mode has ``collection_id IS NULL`` — under the old pair
it was unreachable by its own owner in every one of those five operations while
creation kept working. The one place where the row's collection still decides
something is ``POST .../share``, and there it is read from the SOURCE ROW and
never from the path: see ``share_conversation`` for the sensitivity downgrade
that substitution would open.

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

import logging
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies.rbac import AuthorizedScope, require, require_scope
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
    ShareConversationRequest,
    ShareConversationResponse,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.conversation_repository_port import (
    ConversationDetail,
    ConversationLockTimeoutError,
    ConversationSummary,
    ConversationVanishedError,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

router = APIRouter()

logger = logging.getLogger("mobeats_kb.conversations")

_NOT_FOUND = "Conversation not found."
_TURN_COMMITTED_MID_DELETE = (
    "A turn committed to this conversation while the delete was in progress."
)
# PR5 — LOS CUATRO MOTIVOS DE RECHAZO DE UNA COMPARTICION, SEPARADOS A PROPOSITO.
#
# El mensaje que reemplazan era UNO solo: "The recipient does not have access to
# this collection." Decia dos cosas falsas a la vez —acusaba al destinatario de
# algo que no es cierto, y nombraba una coleccion que ya no participa de la
# decision— y el spec exige lo contrario: *"un error explicito que identifica la
# causa (no coincide el Nivel)"*.
#
# LO QUE SE FILTRA AL DECIR LA CAUSA, Y POR QUE ES ACEPTABLE. Distinguir "otra
# Area" de "otro Nivel" le confirma al emisor algo sobre el sujeto del
# destinatario. No es un oraculo nuevo: para llegar aca el emisor ya tuvo que
# nombrar un `user_id` valido de su propia organizacion. Y las dos causas que SI
# serian un oraculo —el destinatario no existe, o no tiene sujeto— comparten el
# mensaje generico, que es el mismo que recibe cualquier destinatario inelegible.
_RECIPIENT_NOT_ELIGIBLE = "Sharing requires a recipient with an area and a level, like yours."
_RECIPIENT_OTHER_AREA = "Sharing requires the recipient to be in your same area."
_RECIPIENT_OTHER_LEVEL = "Sharing requires the recipient to be in your same level."
_SHARER_HAS_NO_SUBJECT = "Sharing requires you to have an area and a level assigned."

# EL SUJETO DE UNA PERSONA — Area y Nivel — EN UNA SOLA LECTURA.
#
# `users` NO tiene `area_id`: el Area se DERIVA del Nivel (`api/routers/users.py`
# dice por que — dos fuentes para el mismo hecho divergen). Aca el `COALESCE`
# con la Sub-area de ese otro SELECT sobra, y su ausencia es deliberada: esta
# consulta solo alimenta un predicado que YA exige un Nivel, asi que la rama en
# la que la Sub-area ganaria —usuario sin Nivel— es justamente la que se
# rechaza. Traerla haria expresable un "Area sin Nivel" que este predicado no
# puede aceptar.
#
# `is_admin` viaja aunque el LEFT JOIN ya deje `area_id`/`level_number` en NULL
# para un Admin (`users_subject_shape` prohibe que un Admin tenga Nivel). No es
# redundancia defensiva: sin el, "Admin" y "Miembro todavia sin sujeto" llegarian
# indistinguibles, y son dos estados con causas y arreglos opuestos.
#
# LEFT JOIN y no JOIN: un usuario sin Nivel tiene que devolver UNA fila que dice
# "sin sujeto", no CERO filas. Con `JOIN`, esa persona seria indistinguible de un
# `user_id` inexistente, y las dos ya comparten respuesta HTTP pero no deberian
# compartir camino de codigo — el `None` de "no existe" es el unico que puede
# significar tambien "de otra organizacion" (RLS).
_SHARE_SUBJECT_SQL = text(
    "SELECT u.is_admin, lv.area_id::text AS area_id, lv.level_number "
    "FROM users u LEFT JOIN area_levels lv ON lv.id = u.level_id "
    "WHERE u.id = :user_id"
)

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
    process. Naming the five fields makes that impossible by construction, and
    the fact that this function had to be EDITED to let ``project_id`` through is
    the property being bought: a widened projection is a decision, not a
    side effect.
    """
    return ConversationSummaryOut(
        id=summary.id,
        title=summary.title,
        updated_at=summary.updated_at,
        message_count=summary.message_count,
        project_id=summary.project_id,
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


async def _list_conversations(
    *,
    claims: Claims,
    sm: async_sessionmaker[AsyncSession],
    collection_id: str | None,
    project_id: str | None,
    limit: int,
) -> ListConversationsResponse:
    """THE listing. Both routes are this function; only the filter differs.

    ``conversation-endpoints``
    §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad states
    it as a MUST: *"GET /projects/{project_id}/conversations MUST comportarse
    exactamente como el listado por persona filtrado por {project_id}, y MUST
    NOT ser una implementacion distinta: dos caminos con la misma promesa son
    dos lugares donde divergir."* Sharing the function is what makes that true
    by construction instead of by two tests agreeing today.

    ``collection_id=None`` does NOT restrict. It is not an authorization axis
    either way: the boundary is RLS comparing ``owner_user_id`` against
    ``app.current_user_id``, so filtering by a collection the caller cannot
    reach can only ever return the caller's own rows or none at all.

    ``project_id`` is the SECOND filter — the caller's own personal grouper —
    with the same two rules: ``None`` does not restrict, and it is not an
    authorization axis (a foreign project can only ever return an empty page,
    never a 403 and never a foreign row). The two axes COMPOSE: a personal
    project crosses collections by design, so neither may cancel the other.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        repo = PostgresConversationRepository(conn)  # per-request: holds the txn conn
        summaries = await repo.list_own(
            collection_id=collection_id, project_id=project_id, limit=limit
        )

    return ListConversationsResponse(conversations=[_to_summary(s) for s in summaries])


@router.get(
    "/conversations",
    status_code=200,
    response_model=ListConversationsResponse,
    summary="List the caller's own conversations, most recent activity first",
    tags=["conversations"],
    responses=_AUTH_RESPONSES,
)
async def list_person_conversations(
    limit: int = Query(
        default=LIST_CONVERSATIONS_DEFAULT_LIMIT, gt=0, le=LIST_CONVERSATIONS_MAX_LIMIT
    ),
    collection_id: str | None = Query(
        default=None,
        description=(
            "Optional collection filter. Absent returns the caller's whole history, "
            "including General conversations, which belong to no collection."
        ),
    ),
    project_id: str | None = Query(
        default=None,
        description=(
            "Optional personal-project filter — the caller's own grouper, a DIFFERENT axis "
            "from collection_id, which the two compose over. Present returns only the "
            "conversations grouped in that project; absent does not restrict. There is "
            "deliberately no 'ungrouped' mode: conversations leaving a project return to the "
            "unfiltered history, which is what UC-P3 and UC-P4 ask for."
        ),
    ),
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListConversationsResponse:
    """Return the caller's OWN conversations, ``updated_at`` DESC. PER PERSON.

    THE HISTORY IS THE PERSON'S, ACROSS EVERY SCOPE — an area, General, or
    grouped into a personal project. It is the *historial general del usuario*
    UC-P3 and UC-P4 name as the place a conversation RETURNS to when it leaves
    a project, and it is what makes a General conversation reachable at all:
    with ``collection_id IS NULL`` it appears in no listing of any collection.

    ``require_scope()`` and not ``require()``/``require_org()``: the first
    fail-closes without a ``project_id`` (and relaxing it is forbidden), the
    second is admin-only and would lock a Member's own history behind an
    administration permission. This route resolves no ``project_id`` at all —
    its boundary is RLS on ``owner_user_id``.

    ``authorized.collection_ids`` is deliberately NOT used to filter. The
    authorized set is the CONTENT scope — which chunks a query may read — and
    the caller's own conversations are not content: a conversation asked
    against an area whose grant was later revoked is still the caller's own
    history, and hiding it would be a different (and undeclared) product
    decision. The filter below is the client's, not an authorization axis.
    """
    return await _list_conversations(
        claims=authorized.claims,
        sm=sm,
        collection_id=collection_id,
        project_id=project_id,
        limit=limit,
    )


@router.get(
    "/projects/{project_id}/conversations",
    status_code=200,
    response_model=ListConversationsResponse,
    summary="List the caller's own conversations in a collection, most recent activity first",
    tags=["conversations"],
    responses=_AUTH_RESPONSES,
)
async def list_conversations(
    project_id: str,
    limit: int = Query(
        default=LIST_CONVERSATIONS_DEFAULT_LIMIT, gt=0, le=LIST_CONVERSATIONS_MAX_LIMIT
    ),
    claims: Claims = Depends(require()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListConversationsResponse:
    """The person-scoped listing FILTERED by the path collection. Nothing else.

    It used to be documented as a PARTITION — *"two projects mean two disjoint
    lists for the same person"* — and PR3c unidad 3.5 retires that claim, not
    the filter. The filter is real and the screen of an area needs it; what
    stops being true is that it is the only way to see a conversation. A
    project groups conversations from DIFFERENT areas, so a history partitioned
    by collection cannot return them anywhere.

    The person axis is enforced by the database (the policy compares
    ``owner_user_id`` against ``app.current_user_id``); the collection is a
    WHERE clause and MUST NOT be treated as an authorization axis.

    The ordering is maintained by the database, not by the client — a new turn
    plus the explicit parent touch is what moves a conversation up.

    No named permission (a read-only subject can query, so it has conversations).
    """
    # READ THE TWO ARGUMENTS BELOW TOGETHER. This handler's own `project_id`
    # parameter is the PATH SEGMENT of `/projects/{project_id}`, which names a
    # COLLECTION -- the column was renamed to `collection_id` and the path was
    # not. So it binds `collection_id=`, and the PERSONAL grouper is
    # `project_id=None`: this nested route filters by its path collection and
    # nothing else. Writing `project_id=project_id` would compile, typecheck,
    # and silently filter the wrong axis, which is exactly why the port makes
    # both parameters keyword-only.
    return await _list_conversations(
        claims=claims, sm=sm, collection_id=project_id, project_id=None, limit=limit
    )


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
    claims: Claims = Depends(require()),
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
        detail = await repo.get_own_detail(canonical_id, limit, before)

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
    claims: Claims = Depends(require()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ConversationSummaryOut:
    """Rename the caller's own conversation and return its refreshed summary.

    THIS HANDLER AUTHORIZES WITH NO NAMED PERMISSION, AND THAT IS THE RULE
    (module docstring, design D4) — READ IT BEFORE COPYING THE LINE ELSEWHERE.

    A named capability in this codebase gates changes to the collection's SHARED
    knowledge: sources, generated documents. The title of your own conversation is
    not shared knowledge — nobody else can even see the conversation, because the
    real boundary is ``owner_user_id`` and the DATABASE enforces it through RLS, not
    application code. Demanding a capability here would leave a subject holding
    conversations it is allowed to create (anyone who can query can) and not
    allowed to title, which is an inconsistency with no security benefit: the
    permission would not protect anything RLS is not already protecting.

    Read together with D3 (``POST /query`` demands no capability either, even
    though it writes). This is a decision a review lens is meant to evaluate, not
    a convention to propagate silently.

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
        summary = await repo.rename(canonical_id, body.title)

    if summary is None:
        raise HTTPException(404, detail=_NOT_FOUND)
    return _to_summary(summary)


_DELETE_RESPONSES: dict[int | str, dict[str, object]] = {
    **_AUTH_AND_NOT_FOUND_RESPONSES,
    409: {
        "model": ProblemDetail,
        "description": (
            "A turn committed mid-delete, translated from a foreign-key conflict — retryable"
        ),
    },
}


@router.delete(
    "/projects/{project_id}/conversations/{conversation_id}",
    status_code=204,
    summary="Permanently delete one of the caller's own conversations and every one of its turns",
    tags=["conversations"],
    responses=_DELETE_RESPONSES,
)
async def delete_conversation(
    project_id: str,
    conversation_id: str,
    claims: Claims = Depends(require()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> Response:
    """Hard-delete the caller's own conversation and ALL of its turns (spec design D1-D5).

    RBAC: no named permission — see the module docstring's "ALL FOUR
    AUTHORIZE WITH NO NAMED PERMISSION" section. Demanding a capability is not
    viable here: RLS scopes this row to ``owner_user_id``, so a subject without
    that capability would be left holding a permanently undeletable
    conversation.

    HARD DELETE, NOT SOFT (decided 2026-08-21): physically removes the row
    from ``conversations`` and every one of its rows from
    ``conversation_messages``. No ``deleted_at``, no visibility filter, ever.

    THREE ORDERED STATEMENTS INSIDE ONE TRANSACTION, NEVER
    ``ON DELETE CASCADE`` (design D1/D2) — see
    ``PostgresConversationRepository.delete_own`` and its module docstring for
    the full reasoning:

    1. ``SELECT ... FOR UPDATE`` on ``conversations``, identifying the row by
       ``id`` under the policy's two axes — the GATE. MUST match before
       anything destructive runs. ``None`` means unknown, already deleted, or
       somebody else's.
    2. Child delete on ``conversation_messages``, filtered by
       ``conversation_id`` — the only column it has.
    3. Parent delete on ``conversations``, carrying EXACTLY the gate's
       predicate, ``RETURNING id::text`` — read back for the reported id, never
       echoed from the caller's raw string (RISK-001).

    THE ``project_id`` OF THE PATH IS NOT AN AXIS OF THIS DELETE (PR3c), and
    that is declared, not overlooked. It still authorizes the ROUTE — a
    collection outside ``claims.project_ids`` is a 403 resolved before any SQL
    runs — but it does not participate in identifying the row, so the owner may
    delete their own conversation through the path of any collection they belong
    to. Accepted because the resource is the caller's own, and because it is the
    only way a General conversation (``collection_id IS NULL``) is deletable at
    all. What the gate really guarantees is that the two destructive statements
    identify the SAME row: see
    ``compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo``
    and the adapter's module docstring for why that symmetry — not a third axis
    — is what prevents the D2 data loss.

    THE 404 IS RAISED **INSIDE** ``session.begin()`` — A DECLARED DEVIATION
    FROM THE OTHER THREE HANDLERS ABOVE, AND ONLY THIS ONE (design D5). The
    read and rename handlers raise their 404 AFTER their transaction block
    closes (see ``get_conversation`` and ``rename_conversation`` above):
    harmless for them, because leaving the block commits nothing destructive
    either way. For a delete, any future divergence between the gate and the
    statements it guards MUST turn into a ROLLBACK, not a COMMIT — raising
    inside the block is what makes that true, because an exception
    propagating out of ``session.begin()`` rolls the transaction back instead
    of committing it.

    Not idempotent BY DESIGN: a second DELETE of an already-deleted
    conversation is 404, never a second 204. A future UI exposing this MUST
    treat 404 as success.

    ``conversation_id`` is parsed and canonicalized BEFORE the transaction
    opens via ``_canonical_conversation_id``, unchanged — an id that does not
    even parse as a UUID is 404, exactly like an unknown one, and destroys
    nothing (no transaction was ever opened for it).

    A 23503 ON THE PARENT DELETE (a turn committed mid-delete) IS CAUGHT
    INLINE AND MAPPED TO 409 — expected UNREACHABLE under the gate's
    ``FOR UPDATE`` lock (design D3's mirror case), translated anyway rather
    than surfacing as a paged 500. Catching it HERE also consumes it before
    it would ever reach the DEDICATED 410 handler ``POST /query`` relies on
    for the SAME exception class (``api/error_handlers.py``) — the two
    routers give the identical exception two different meanings on purpose.

    THE AUDIT LINE (design D6) — ONE ``logger.info``, AFTER THE COMMIT, ONLY
    ON SUCCESS. **This is a STATED ASSUMPTION, NOT A USER RULING**: adopted
    because adding a line later is trivial. Two caveats stay recorded, not
    settled: the line cannot answer WHO — ``owner_user_id`` is what would, and it
    is barred from here for the SAME privacy reason it is barred from every
    projection, response and span (module docblock of
    ``ports/conversation_repository_port.py``); and a product persisting
    user questions may carry a retention obligation a log line does not
    satisfy (out of scope here). ``turns_deleted`` comes from
    ``DeletedConversationRef`` — the child delete's own rowcount, already
    read inside the SAME transaction — so no extra query is needed for it.
    """
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)
        repo = PostgresConversationRepository(conn)
        try:
            ref = await repo.delete_own(canonical_id)
        except ConversationLockTimeoutError as exc:
            # RESI-001: the gate's row-lock wait is BOUNDED, so a delete queued
            # behind a slow holder fails fast instead of hanging on a pooled
            # connection that `/query` and the other conversation routes share.
            # 409 and not 410: the conflict is transient, so retrying later is
            # meaningful — the opposite of a conversation that is already gone.
            raise HTTPException(
                409, detail="Timed out waiting for a concurrent operation to finish."
            ) from exc
        except ConversationVanishedError as exc:
            # RESI-002: this branch is "expected UNREACHABLE under the gate's
            # FOR UPDATE lock", so its firing means an invariant broke. Until now
            # it was observable only as an ACCIDENTAL side effect of the generic
            # handler's detail-mismatch warning — coverage that would vanish the
            # day either string is edited. Logged deliberately, same reasoning as
            # SEV-OVERWRITE-UNOBSERVABLE: for a should-never-happen event, this
            # line is the ONLY server-side record that it happened.
            logger.warning(
                "delete_conversation: turn committed mid-delete (gate invariant broken) "
                "org_id=%s project_id=%s conversation_id=%s",
                claims.org_id,
                project_id,
                canonical_id,
            )
            raise HTTPException(409, detail=_TURN_COMMITTED_MID_DELETE) from exc
        if ref is None:
            raise HTTPException(404, detail=_NOT_FOUND)

    logger.info(
        "delete_conversation: OK org_id=%s project_id=%s conversation_id=%s turns_deleted=%d",
        claims.org_id,
        project_id,
        ref.id,
        ref.turns_deleted,
    )
    return Response(status_code=204)


@dataclass(frozen=True)
class _ShareSubject:
    """The Area+Nivel identity of one party to a share. NEVER a partial one.

    Both fields or no object at all: ``_share_subject`` returns ``None`` for an
    Admin, for somebody with no Nivel, and for a user id that resolves to no
    visible row. Making "half a subject" unrepresentable is what keeps the
    predicate from comparing a present Area against an absent one and calling
    that a match — the same reason ``ConversationScope`` refuses its two illegal
    shapes instead of trusting callers.
    """

    area_id: str
    level_number: int


async def _share_subject(conn: AsyncConnection, *, user_id: str) -> _ShareSubject | None:
    """The Area and Nivel of ``user_id``, or ``None`` when there is no subject to compare.

    ``None`` covers FOUR situations on purpose, and the caller MUST treat them
    identically: no visible ``users`` row (unknown id, or another organization —
    RLS makes those indistinguishable and that is deliberate), an Admin (§3: no
    Area and no Nivel, so nothing can match), a Miembro with no Nivel assigned
    yet (the normal state of a self-provisioned account since PR2a), and a Nivel
    id that resolves to no ``area_levels`` row.

    Read under the caller's already-set GUC. ``users`` and ``area_levels`` are
    isolated by ORG ONLY, not by person, so this is an ordinary read of the
    caller's own organization and needs no GUC switch.
    """
    row = (await conn.execute(_SHARE_SUBJECT_SQL, {"user_id": user_id})).first()
    if row is None or bool(row.is_admin):
        return None
    if row.area_id is None or row.level_number is None:
        return None
    return _ShareSubject(area_id=str(row.area_id), level_number=int(row.level_number))


async def _share_refusal(
    conn: AsyncConnection, *, sharer_user_id: str, recipient_user_id: str
) -> str | None:
    """The 403 detail for this share, or ``None`` when it is allowed.

    ``conversation-sharing-area-level §compartir-exige-coincidencia-exacta-de-area-y-nivel``:
    a conversation MAY be shared ONLY with somebody whose Area AND Nivel match
    the sharer's exactly. Matching on one of the two is not a partial pass, it
    is a refusal.

    THIS REPLACED THE COLLECTION CHECK RATHER THAN JOINING IT, AND THE REASON IS
    THAT THE OLD CHECK BECAME UNREACHABLE
    ------------------------------------------------------------------------
    R11 used to ask whether the SOURCE ROW's collection was inside the
    recipient's effective set. Two subjects that match exactly on (Area, Nivel)
    resolve to the SAME ``area_levels`` row — ``UNIQUE (org_id, area_id,
    level_number)`` leaves no second row to resolve to — and ``level_area_access``
    is keyed by ``subject_level_id``, so their grant sets are IDENTICAL BY
    CONSTRUCTION. The collection question therefore cannot answer "no" for
    anybody this predicate answers "yes" for, and a branch no legal input can
    reach is not a guard: it is a comment that compiles, plus two tests that
    would pass for a reason other than their name.

    The single case the old check refused and this one allows is a sharer
    sharing a row whose collection THEIR OWN Nivel no longer reaches. That is
    the accepted, documented snapshot risk of
    §compartir-es-snapshot-y-el-riesgo-esta-aceptado, not a hole opened quietly.

    It is also the check that made the capability WORK AGAIN. Every conversation
    created since PR3c carries ``collection_id IS NULL`` (design.md Addendum 2:
    ``POST /query`` binds ``None`` unconditionally and it is the only writer), so
    the transitional ``if source.collection_id is None: raise 403`` refused 100%
    of new conversations — with a message that blamed the recipient.

    THE TWO CONJUNCTS ARE COMPARED SEPARATELY, NOT AS ONE ``level_id`` EQUALITY.
    Comparing the ids would be logically equivalent (see above) and strictly
    worse to verify: a single expression has no half to remove, so neither
    "relax the Nivel, keep the Area" nor its mirror would be an expressible
    mutation, and the two scenarios the spec writes separately would share one
    killer. Written apart, each conjunct has its own.

    Returns:
        ``None`` when the share is authorized; otherwise the exact ``detail``
        string for the 403.
    """
    sharer = await _share_subject(conn, user_id=sharer_user_id)
    if sharer is None:
        # The CALLER has no Area/Nivel — an Admin, or a Miembro nobody has
        # assigned yet. Said plainly rather than folded into the recipient's
        # message: this one is actionable by the person reading it.
        return _SHARER_HAS_NO_SUBJECT
    recipient = await _share_subject(conn, user_id=recipient_user_id)
    if recipient is None:
        return _RECIPIENT_NOT_ELIGIBLE
    if sharer.area_id != recipient.area_id:
        return _RECIPIENT_OTHER_AREA
    if sharer.level_number != recipient.level_number:
        return _RECIPIENT_OTHER_LEVEL
    return None


@router.post(
    "/projects/{project_id}/conversations/{conversation_id}/share",
    status_code=201,
    response_model=ShareConversationResponse,
    summary="Copy one of the caller's own conversations to a recipient in the same area and level",
    tags=["conversations"],
    responses={
        **_AUTH_AND_NOT_FOUND_RESPONSES,
        403: {
            "model": ProblemDetail,
            "description": (
                "Forbidden — no `compartir_conversaciones`, or the recipient's area and "
                "level do not match the sharer's exactly"
            ),
        },
    },
)
async def share_conversation(
    project_id: str,
    conversation_id: str,
    body: ShareConversationRequest,
    claims: Claims = Depends(require("compartir_conversaciones")),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ShareConversationResponse:
    """Copy the caller's own conversation into a NEW one owned by the recipient (D10, §7 S3b).

    ``compartir_conversaciones`` — the ONE route in this module that demands a
    named permission, and the only one of the 13 migrated endpoints that GAINS a
    gate: under the old model ``Action.READ`` sufficed, so anyone who could read
    could share. Sharing is a capability the requirement enumerates
    (``level-access-grants`` §cinco-permisos-de-plataforma-por-area-mas-nivel),
    which is exactly what separates it from the other four routes, where the
    boundary that matters is ``owner_user_id`` under RLS.

    WHO MAY RECEIVE is a separate check further down and it is NOT this
    permission: holding ``compartir_conversaciones`` lets you share, it does not
    decide who may receive.

    THREE-STEP COMPOSITION, ALL INSIDE ONE TRANSACTION UNDER THE SHARER'S GUC:

    1. ``find_own_for_share`` — is this conversation actually the CALLER's own,
       visible under their policy? ``None`` means unknown or somebody else's,
       and BOTH answer 404, never 403, for the standard existence-oracle reason
       (see ``_canonical_conversation_id``'s neighbours above). Checked
       FIRST, so a request for a foreign/unknown conversation always 404s
       regardless of the recipient's subject — the checks below never run for a
       conversation the caller could not see anyway.
    2. ``_share_refusal`` — Area AND Nivel must match EXACTLY
       (``conversation-sharing-area-level``). MUST run, and MUST reject with 403
       and write NOTHING, before any copy is attempted. This is what the two
       named mutations of PR5 target: relax either conjunct and one of the two
       rejection tests goes red.
    3. ``repo.share_as_copy`` — the two-GUC-phase copy (R12: turn_index
       preserved verbatim). See the port method's docstring for the full
       mechanism.

    PR5 REPLACED THE PREDICATE OF STEP 2; IT DID NOT ADD TO IT. Step 2 used to
    ask whether the SOURCE ROW's collection was in the recipient's effective
    set, with a transitional ``if source.collection_id is None: raise 403`` in
    front of it. That pair had stopped working: since PR3c every conversation
    ``POST /query`` creates carries ``collection_id IS NULL`` (design.md
    Addendum 2 — the scope moved to ``(scope_kind, area_id)``), so the guard
    refused 100% of new conversations and did it with a message that blamed the
    recipient. ``_share_refusal``'s docstring carries the argument for why the
    collection check is now unreachable rather than merely redundant.

    THE DECLARED SCOPE THE COPY CARRIES IS STILL THE SOURCE ROW'S, NEVER THE
    PATH'S (PR3c), and that half of the fix survives untouched — it just stopped
    being an AUTHORIZATION input and became FIDELITY. With identity on ``id``
    alone the URL's collection need not equal the row's, so a copy built from the
    path would land in a collection whose content it does not carry: the "lying
    row" ADR-040 rejected. ``share_as_copy`` therefore reproduces all three
    columns of the source's declared scope — ``collection_id`` (legacy rows),
    ``scope_kind`` and ``area_id`` (every row since PR3c) — from ``source``.
    """
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # the SHARER's GUC — phase 1 of the copy
        repo = PostgresConversationRepository(conn)

        source = await repo.find_own_for_share(canonical_id)
        if source is None:
            raise HTTPException(404, detail=_NOT_FOUND)

        refusal = await _share_refusal(
            conn,
            sharer_user_id=claims.sub,
            recipient_user_id=body.recipient_user_id,
        )
        if refusal is not None:
            raise HTTPException(403, detail=refusal)

        copy_ref = await repo.share_as_copy(
            source=source,
            org_id=claims.org_id,
            sharer_user_id=claims.sub,
            recipient_user_id=body.recipient_user_id,
        )

    return ShareConversationResponse(id=copy_ref.id)
