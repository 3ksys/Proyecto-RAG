"""Router for the conversation routes (spec ``conversation-endpoints``).

    GET    /conversations                                <- per PERSON
    GET    /conversations/{conversation_id}
    PATCH  /conversations/{conversation_id}
    DELETE /conversations/{conversation_id}
    POST   /conversations/{conversation_id}/share

NOT ONE OF THE FIVE CARRIES A COLLECTION IN ITS PATH (Addendum 3,
§rutas-de-conversacion-propia-sin-coleccion-en-el-path)
--------------------------------------------------------------------------
Four of them used to be nested under ``/projects/{project_id}/`` (renamed by
ADR-040 rename-restante PR3a to ``/collections/{collection_id}/`` for the
routes that kept the segment — these four never got it back), and the
argument for nesting was mechanical: ``_resolve_collection_id`` (then named
``_resolve_project_id``) reads the ``collection_id`` from the path or from the
JSON body, and a route protected by
``require()`` with neither is refused by the existing guardrail
``test_no_protected_endpoint_allows_optional_project_id``. That argument does
NOT survive, for two independent reasons, and the second one is a defect and
not a preference:

1. The machinery the prose said did not exist DOES: ``require_scope()``
   resolves the ``AccessProfile`` against the database BEFORE authorizing and
   demands no ``project_id`` anywhere in the request.
2. A titleholder whose authorized set is EMPTY had no legal value for the
   segment. ``POST /query`` persists conversations for that subject —
   ``general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error``
   makes the empty set a LEGAL configuration, not a provisioning error — and
   the row then showed up in ``GET /conversations``. Opening, renaming or
   deleting it went through ``require()``, whose
   ``rbac.authorize(profile, collection_id=…)`` refuses every collection
   outside the resolved set: with an EMPTY set no value passes, and
   ``GET /collections`` returns none to put in the URL. That is exactly the state
   the section further down calls *"actively WRONG"* — a permanently
   undeletable row — reached through the axis of MEMBERSHIP instead of the
   axis of named permission.

RETIRING THE SEGMENT WIDENS NOTHING, AND THE ARGUMENT IS ABOUT SETS
--------------------------------------------------------------------
* The set of REACHABLE ROWS does not change. Before and after it is *the
  caller's own*, and ``tenant_owner_isolation_conversations`` (``org_id`` +
  ``owner_user_id``, ``FORCE``) enforces that in the DATABASE, not here.
* The check being retired excluded NO attacker. Anybody holding a valid token
  and ONE collection passed it by naming that collection in the path — this
  module declared that as an accepted cost. A check that every attacker passes
  and that only excludes legitimate titleholders is not a defence: it is a
  filter with its sign inverted.
* The only set that GROWS is the set of CALLERS who reach what is already
  theirs.

Keeping the path and ignoring it is NOT an alternative: a segment that neither
authorizes nor identifies still forces the client to put *something* there, and
the subject above has nothing to put.

THE LISTING IS PER PERSON, AND ITS ONLY FILTER IS THE PERSONAL PROJECT
--------------------------------------------------------------------------
``project_id`` here is the OWNER's personal grouper, and a personal project
spans collections by design. It is not an authorization axis — the boundary is
RLS on ``owner_user_id`` — so a foreign project can only ever return an empty
page, never a 403 and never a foreign row.

THE COLLECTION FILTER IS RETIRED, AND NO AREA FILTER REPLACES IT (A3.4).
``/query`` is the only caller of ``insert_conversation`` and writes NO
``collection_id`` (design.md Addendum 2), so ``collection_id = <uuid>`` against
NULL is never true and the filter could only ever hit LEGACY rows — an axis
ageing towards zero. Replacing it with an area filter was considered and
refused: the whole corpus was swept and no requirement, use case or frame asks
for a history filtered by area. The area travels as a per-ROW label, which is a
different thing from a filter. Adding one now would swap an inert axis for
another one with a new name, no consumer and no index.

``require_org()`` MUST NOT be used for any of these and the reason is a silent
failure in the wrong direction: it is admin-only, so the route would be green
for whoever writes it — they test with an admin token — and 403 for every
Member, locking a person's OWN history behind an administration permission.

COMPOSITION ROOT, SEVEN STEPS, SAME ORDER IN ALL FIVE HANDLERS
---------------------------------------------------------------
1. ``require_scope()`` — authenticate, authorize, and refuse an empty
   ``claims.sub`` BEFORE anything else (the empty-``sub`` guard lives in every
   factory, so all five of these routes and ``POST /query`` are covered from
   one place, and moving from ``require()`` to ``require_scope()`` therefore
   preserves that coverage without copying it).
2. Open the session and the transaction.
3. Take the connection.
4. ``set_tenant_guc(conn, claims)`` — BEFORE any business SQL.
5. Build the adapter PER REQUEST on that connection.
6. Call the port method.
7. Map the projection to a response model — except the DELETE, whose success
   has no body (204 per RFC 9110 §15.3.5) and whose 404 is raised INSIDE step
   2's block rather than after it (see the DELETE handler's own docstring).

``org_id`` and ``sub`` ALWAYS come from the verified claims, never from a body or
a query string. The adapter is never a singleton: it holds the live
transaction's connection.

FOUR OF THE FIVE AUTHORIZE WITH NO NAMED PERMISSION -- A RULE, NOT A DEVIATION
-------------------------------------------------------------------------------
This used to be documented as three scattered "declared deviation" notes
(Q1/D5), one per route. After conversation-hard-delete added a fourth
owner-scoped handler, the spec states it ONCE, as a rule with no exceptions:
``autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones``
(design D4), covering these five routes plus ``POST /query``.

PR2b RE-EXPRESSED THE RULE WITHOUT WEAKENING IT. It used to read "these four
authorize with ``Action.READ``", the bottom tier of a monotone ladder. That
ladder is gone (see ``RbacService``): the four now pass ``require_scope()``
with NO named permission, which says the same thing in the new vocabulary --
the authorization decision for these routes carries NO capability axis at all.
It is the ABSENCE of a capability axis, not the lowest rung of one, and that
distinction is the whole point of the new model.

AND THE RULE MUST NOT COME BACK THROUGH THE COLLECTION AXIS (A3). Demanding
that the caller belong to a collection in order to reach WHAT IS THEIRS
produces the very same state -- a permanently unreachable row -- through a
different axis, and for the Miembro of §5.3 it produces it always.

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

That does NOT contradict the 403 rule for ``collection_id`` on the CONTENT routes:
a ``collection_id`` outside the caller's resolved collection set is resolved before
touching the database, and answering 404 there would leak whether collections of
other organizations exist. Two different resources, two different answers, both
deliberate — and ``GET|POST /collections/{collection_id}/sources`` keep theirs
unchanged.

NO COLLECTION IDENTIFIES, AUTHORIZES OR PARTITIONS ANYTHING HERE (A3)
-----------------------------------------------------------------------
The segment had three jobs and lost all three: identifying the row (the adapter
identifies by ``id`` under the owner policy since PR3c), being the sensitivity
boundary (the copy reads the SOURCE ROW's scope, never the path — see
``share_conversation``), and partitioning the listing (the listing is per
person). What was left was a membership check against a collection ALIEN to the
resource, gating a person's access to what is THEIRS. It is gone.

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

from mobeats_kb.api.dependencies.rbac import AuthorizedScope, get_rbac_service, require_scope
from mobeats_kb.api.schemas.conversations import (
    DETAIL_TURNS_DEFAULT_LIMIT,
    DETAIL_TURNS_MAX_LIMIT,
    LIST_CONVERSATIONS_DEFAULT_LIMIT,
    LIST_CONVERSATIONS_MAX_LIMIT,
    ConversationDetailResponse,
    ConversationDetailScopeEntryOut,
    ConversationDetailScopeOut,
    ConversationScopeEntryOut,
    ConversationSummaryOut,
    ConversationTurnOut,
    FeedbackRequest,
    FeedbackResponse,
    ListConversationsResponse,
    RenameConversationRequest,
    ShareConversationRequest,
    ShareConversationResponse,
    TurnFeedbackOut,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.application.services.access_resolution import is_permission_granted
from mobeats_kb.application.services.rbac import RbacService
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
from mobeats_kb.ports.identity_port import AccessProfile

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

router = APIRouter()

logger = logging.getLogger("mobeats_kb.conversations")

_NOT_FOUND = "Conversation not found."
#: ONE detail for every unvotable turn — hidden by D8, foreign, unknown, of
#: another conversation, failed, or an id that does not parse — so none of them
#: can be told apart (answer-feedback §un-turno-no-votable-responde-404-indistinguible).
_TURN_NOT_FOUND = "Turn not found."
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
    process. Naming the eight fields makes that impossible by construction, and
    the fact that this function had to be EDITED to let ``project_id`` (and now
    ``scope_entries``/``access_state``, consulta-multi-area-coleccion D9)
    through is the property being bought: a widened projection is a decision,
    not a side effect.
    """
    return ConversationSummaryOut(
        id=summary.id,
        title=summary.title,
        updated_at=summary.updated_at,
        message_count=summary.message_count,
        project_id=summary.project_id,
        scope_kind=summary.scope_kind,
        scope_entries=[
            ConversationScopeEntryOut(
                area_id=entry.area_id,
                area_name=entry.area_name,
                sensitivities=None if entry.sensitivities is None else list(entry.sensitivities),
            )
            for entry in summary.scope_entries
        ],
        access_state=summary.access_state,
    )


def _can_view_usage(profile: AccessProfile) -> bool:
    """``ver_consumo`` OR Admin — an ENUMERATED exception, and it lives HERE.

    The closed list of decision points allowed this shape lives in
    ``rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado``; the other
    entry today is ``_can_create_personal_project`` (``personal_projects.py``).
    Adding a third one means editing that list first.

    ``is_permission_granted`` returns ``not is_admin and permission in
    platform_permissions`` for EVERY platform key
    (``application/services/access_resolution.py``): an Admin can never hold
    ``ver_consumo`` because it is a platform permission and Admin/Level are
    disjoint subjects (§6.4) — it is INAPPLICABLE to that subject, not toggled
    off. Gating this field on the permission alone would therefore hide it
    from every Admin, taking away something the Admin has today.

    THIS DOES NOT GENERALIZE. It is NOT "an Admin has every platform
    permission" — this repo has twice refused letting one permission imply
    another (``is_permission_granted``'s "sin jerarquia" invariant, and the
    disjoint-subjects check itself). The exception is scoped to THIS gate, and
    it stays here rather than moving into ``is_permission_granted`` or
    ``resolve_platform_permissions`` on purpose: doing so would make an Admin
    pass every platform-permission check, which IS the escalation §6.4
    forbids. If this needs to move, it needs its own explicit decision, not a
    refactor.
    """
    return profile.is_admin or is_permission_granted(
        permission="ver_consumo",
        platform_permissions=profile.platform_permissions,
        admin_permissions=profile.admin_permissions,
        is_admin=profile.is_admin,
    )


def _to_detail(
    detail: ConversationDetail,
    *,
    can_view_usage: bool,
    profile: AccessProfile,
    rbac: RbacService,
) -> ConversationDetailResponse:
    """Map the detail projection, including every turn. Field-by-field, same reason.

    ``can_view_usage`` gates ``usage`` per ``_can_view_usage`` above — ``None``
    when the caller lacks ``ver_consumo`` and is not Admin, the persisted value
    otherwise.

    ``scope.entries[].available`` is computed HERE, on every read, with the
    reader's profile and ``RbacService.entry_availability`` — the SAME rule the
    re-authorization of a follow-up applies (design D10), never a second copy.
    A hidden turn's content arrives already NULL from SQL (D8); this mapping
    neither decides nor relaxes visibility.
    """
    return ConversationDetailResponse(
        id=detail.id,
        title=detail.title,
        updated_at=detail.updated_at,
        access_state=detail.access_state,
        scope=ConversationDetailScopeOut(
            kind=detail.scope_kind,
            entries=[
                ConversationDetailScopeEntryOut(
                    area_id=entry.area_id,
                    area_name=entry.area_name,
                    sensitivities=(
                        None if entry.sensitivities is None else list(entry.sensitivities)
                    ),
                    available=rbac.entry_availability(
                        profile=profile, entry=entry.to_scope_entry()
                    ).available,
                )
                for entry in detail.scope_entries
            ],
        ),
        turns=[
            ConversationTurnOut(
                id=turn.id,
                turn_index=turn.turn_index,
                hidden=turn.hidden,
                question=turn.question,
                answer=turn.answer,
                confidence=turn.confidence,
                retrieval_agreement=turn.retrieval_agreement,
                sources=None if turn.sources is None else list(turn.sources),
                usage=turn.usage if can_view_usage else None,
                created_at=turn.created_at,
                feedback=(
                    None
                    if turn.feedback is None
                    else TurnFeedbackOut(value=turn.feedback.value, comment=turn.feedback.comment)
                ),
            )
            for turn in detail.turns
        ],
    )


def _readable(authorized: AuthorizedScope) -> tuple[str, ...]:
    """The reader's CURRENT readable set — what every conversation read binds (D8).

    ``profile.collection_ids``, the set General would resolve, and NOT
    ``authorized.collection_ids``: the latter is the scope authorized for THIS
    request, while visibility is about what the reader can read at all.
    """
    return tuple(authorized.profile.collection_ids)


async def _list_conversations(
    *,
    claims: Claims,
    sm: async_sessionmaker[AsyncSession],
    project_id: str | None,
    limit: int,
    readable: tuple[str, ...],
) -> ListConversationsResponse:
    """THE listing. ONE route calls it, and there is only one on purpose.

    ``GET /projects/{project_id}/conversations`` used to be a second caller of
    this same function with its path collection bound as the filter. A3 does
    not rename that route, it RETIRES it: a nested listing would be the same
    promise as the person-scoped listing with a filter, and two paths with the
    same promise are two places to diverge.

    ``project_id`` is the ONLY filter — the caller's own personal grouper.
    ``None`` does not restrict, and it is NOT an authorization axis: the
    boundary is RLS comparing ``owner_user_id`` against ``app.current_user_id``,
    so a foreign project can only ever return an empty page, never a 403 and
    never a foreign row.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        repo = PostgresConversationRepository(conn)  # per-request: holds the txn conn
        summaries = await repo.list_own(project_id=project_id, limit=limit, readable=readable)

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
    project_id: str | None = Query(
        default=None,
        description=(
            "Optional personal-project filter — the caller's own grouper, and the ONLY "
            "filter this listing accepts. Present returns only the conversations grouped "
            "in that project; absent does not restrict. There is deliberately no "
            "'ungrouped' mode: conversations leaving a project return to the unfiltered "
            "history, which is what UC-P3 and UC-P4 ask for. There is deliberately no "
            "collection filter and no area filter either — see A3.4."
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

    THE READER'S CURRENT ACCESS DECIDES ``access_state``, NEVER MEMBERSHIP OF
    THE LIST (consulta-multi-area-coleccion Q1, design D8/D9). This docstring
    used to say that hiding a conversation over revoked grants "would be a
    different (and undeclared) product decision"; Q1 DECLARED it, retroactive
    and for EVERY conversation, own and received alike. What it declared is
    turn-level: each row reports ``access_state`` over every turn against
    ``profile.collection_ids``, and a conversation whose turns are all hidden
    is ``"blocked"`` — but it STAYS in the list, with its original title and
    count, because hiding it would also hide the only way to open its notice
    or delete it. That set may be EMPTY and still legal (§5.3), which is
    precisely the subject A3 exists for. The ``project_id`` filter below is the
    client's, not an authorization axis.
    """
    return await _list_conversations(
        claims=authorized.claims,
        sm=sm,
        project_id=project_id,
        limit=limit,
        readable=_readable(authorized),
    )


@router.get(
    "/conversations/{conversation_id}",
    status_code=200,
    response_model=ConversationDetailResponse,
    summary="Read one of the caller's own conversations with a bounded page of its turns",
    tags=["conversations"],
    responses=_AUTH_AND_NOT_FOUND_RESPONSES,
)
async def get_conversation(
    conversation_id: str,
    limit: int = Query(default=DETAIL_TURNS_DEFAULT_LIMIT, gt=0, le=DETAIL_TURNS_MAX_LIMIT),
    before: int | None = Query(
        default=None,
        ge=0,
        description=(
            "Exclusive turn_index cursor: return turns strictly below it. turn_index is base 0."
        ),
    ),
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    rbac: RbacService = Depends(get_rbac_service),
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

    ``require_scope()`` with NO named permission, and no collection in the path
    (A3): reading YOUR OWN conversation cannot be gated on belonging to a
    collection, or the Miembro of §5.3 — whose authorized set is legitimately
    empty — could never open what ``POST /query`` just persisted for them.

    EVERY READ RE-EVALUATES THE READER'S CURRENT ACCESS (D8): turns whose
    citations the reader cannot read now come back as hidden markers, and a
    conversation with no visible turn is ``"blocked"`` — still HTTP 200, never
    403/404, because the row is still the reader's own.
    """
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)
        repo = PostgresConversationRepository(conn)
        detail = await repo.get_own_detail(
            canonical_id, limit, before, readable=_readable(authorized)
        )

    if detail is None:
        raise HTTPException(404, detail=_NOT_FOUND)
    return _to_detail(
        detail,
        can_view_usage=_can_view_usage(authorized.profile),
        profile=authorized.profile,
        rbac=rbac,
    )


@router.patch(
    "/conversations/{conversation_id}",
    status_code=200,
    response_model=ConversationSummaryOut,
    summary="Rename one of the caller's own conversations",
    tags=["conversations"],
    responses=_AUTH_AND_NOT_FOUND_RESPONSES,
)
async def rename_conversation(
    conversation_id: str,
    body: RenameConversationRequest,
    authorized: AuthorizedScope = Depends(require_scope()),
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

    NO COLLECTION IN THE PATH (A3), same reason as the read: naming one gated
    the rename of what is YOURS on membership of something else, and the
    Miembro of §5.3 has no membership to name.
    """
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)
        repo = PostgresConversationRepository(conn)
        summary = await repo.rename(canonical_id, body.title, readable=_readable(authorized))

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
    "/conversations/{conversation_id}",
    status_code=204,
    summary="Permanently delete one of the caller's own conversations and every one of its turns",
    tags=["conversations"],
    responses=_DELETE_RESPONSES,
)
async def delete_conversation(
    conversation_id: str,
    authorized: AuthorizedScope = Depends(require_scope()),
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

    THERE IS NO COLLECTION IN THE PATH AT ALL (A3), and the two halves of the
    old note are what retired it. PR3c had already taken the ``project_id``
    segment out of the WHERE clause while leaving it authorizing the ROUTE, and
    declared the consequence: the owner could delete through the path of ANY
    collection they belonged to. Read together, that says the segment excluded
    nobody who had ONE collection and excluded ENTIRELY whoever had NONE — the
    Miembro of §5.3, for whom the only reachable outcome was a permanently
    undeletable row. What gates this delete is the owner policy, which is what
    was really gating it all along. What the gate really guarantees is that the
    two destructive statements identify the SAME row: see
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

    THE LINE CARRIES THE ROW'S SCOPE, NOT A COLLECTION (A3). It used to carry
    the ``project_id`` OF THE PATH, and that segment is gone. Substituting the
    row's ``collection_id`` would be WORSE than dropping it: ``/query`` binds
    ``None`` for every conversation it creates, so the field would read
    ``None`` for 100% of future deletions — a constant audit column is noise
    that looks like data. The row's scope is the honest axis (design.md
    Addendum 2) and it is always populated: ``scope_kind`` from the parent
    delete's ``RETURNING`` and ``area_ids`` — the area of EVERY selection entry,
    in order, ``[]`` for General — from the entry delete's, so both describe
    what was actually destroyed rather than anything the caller supplied
    (consulta-multi-area-coleccion 3.9).
    """
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)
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
                "org_id=%s conversation_id=%s",
                authorized.claims.org_id,
                canonical_id,
            )
            raise HTTPException(409, detail=_TURN_COMMITTED_MID_DELETE) from exc
        if ref is None:
            raise HTTPException(404, detail=_NOT_FOUND)

    logger.info(
        "delete_conversation: OK org_id=%s conversation_id=%s scope_kind=%s area_ids=[%s] "
        "turns_deleted=%d",
        authorized.claims.org_id,
        ref.id,
        ref.scope_kind,
        ",".join(ref.area_ids),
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
    sharing a row whose collection THEIR OWN Nivel no longer reaches. Since
    consulta-multi-area-coleccion that is no longer an accepted risk: the copy
    is created, and every later read — the recipient's and the sharer's own —
    hides the turns its reader can no longer read
    (§una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura).
    Sharing itself never filters turns: revocation happens on read, not on copy.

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


@router.put(
    "/conversations/{conversation_id}/messages/{message_id}/feedback",
    status_code=200,
    response_model=FeedbackResponse,
    summary="Set, change or clear the caller's vote on one of their own visible turns",
    tags=["conversations"],
    responses=_AUTH_AND_NOT_FOUND_RESPONSES,
)
async def put_answer_feedback(
    conversation_id: str,
    message_id: str,
    body: FeedbackRequest,
    authorized: AuthorizedScope = Depends(require_scope()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> FeedbackResponse:
    """Write the owner's vote on a turn and answer with the PERSISTED state (design D6).

    ``require_scope()`` with NO named permission: voting what is yours is not a
    capability, the same rule as reading, renaming or deleting it (module
    docstring). The empty-``sub`` guard lives in the factory, and the GUC is
    armed before the first statement, exactly like every sibling route.

    ONE ``UPDATE`` decides everything (``PostgresConversationRepository.
    set_feedback``): identity (``id`` AND ``conversation_id``), the shared D8
    visibility predicate against ``profile.collection_ids`` and ``answer IS NOT
    NULL``, with RLS as the owner boundary. Zero rows is ONE 404 for hidden,
    foreign, unknown, misplaced and failed turns alike — and so is an id that
    does not parse — and nothing is written in any of them.

    Idempotent: the same body leaves the same row. Clearing is ``value: null``.
    There is NO touch of ``conversations``: voting is not activity and does not
    reorder the sidebar.
    """
    try:
        canonical_conversation_id = str(uuid.UUID(conversation_id))
        canonical_message_id = str(uuid.UUID(message_id))
    except ValueError as exc:
        raise HTTPException(404, detail=_TURN_NOT_FOUND) from exc

    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, authorized.claims)  # RLS — BEFORE any business SQL
        repo = PostgresConversationRepository(conn)
        recorded = await repo.set_feedback(
            canonical_conversation_id,
            canonical_message_id,
            value=body.value,
            comment=body.comment,
            readable=_readable(authorized),
        )

    if recorded is None:
        raise HTTPException(404, detail=_TURN_NOT_FOUND)
    return FeedbackResponse(
        message_id=recorded.message_id,
        value=recorded.value,
        comment=recorded.comment,
    )


@router.post(
    "/conversations/{conversation_id}/share",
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
    conversation_id: str,
    body: ShareConversationRequest,
    authorized: AuthorizedScope = Depends(require_scope("compartir_conversaciones")),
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

    ``require_scope("compartir_conversaciones")`` AND NOT ``require(...)``, AND
    THE PERMISSION GATE IS NOT WEAKENED (A3). ``require()`` fail-closes without
    a ``project_id`` and relaxing it is forbidden
    (``general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed``),
    so a route with no collection in the path can only use the explicit sister.
    ``authorize_scope`` evaluates BOTH gates in order — scope membership, then
    the ``permission_key`` when the operation demands one — and this operation
    demands one. What changes is WHAT the permission resolves AGAINST: the
    scope instead of the path's collection. That widens nothing, because the
    path's collection was the CALLER's choice: a sharer holding the permission
    in any collection of their set could already name that collection to
    satisfy the gate. Resolving by scope says out loud what was already true.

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

       THE ORDER IS NORMATIVE AND NOTHING BUT THESE LINES HOLDS IT UP ANY MORE
       (A4). Under the OLD predicate a data dependency forced it: the check
       needed ``source.collection_id``, so it COULD NOT run before this read.
       ``_share_refusal`` takes two ``user_id`` and nothing else, so swapping
       the two blocks below compiles, typechecks, and turns this endpoint into
       an EXISTENCE ORACLE — a 403 would confirm to a stranger that somebody
       else's conversation exists.
       ``test_share_foreign_conversation_returns_404`` does NOT see that: its
       recipient is valid, so it passes under both orders.
       ``test_share_of_a_foreign_conversation_is_404_even_when_the_recipient_is_ineligible``
       is the one that does, and inverting these two blocks is its named
       mutation.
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

    THE DECLARED SCOPE THE COPY CARRIES IS THE SOURCE ROW'S (PR3c), and that
    half of the fix survives untouched — it just stopped being an AUTHORIZATION
    input and became FIDELITY. The unnesting takes away the OLD counterfactual:
    with no ``{project_id}`` in the path there is no "collection of the path" to
    substitute any more. The wrong value is still reachable by the other route,
    and it is the one ``POST /query`` binds for every row it creates: ``NULL``.
    ``share_as_copy`` therefore reproduces the source's whole declared scope —
    ``scope_kind`` and every ``conversation_scope_entries`` row, in order — and
    each turn's ``source_collection_ids`` verbatim, ``NULL`` included, from
    ``source`` (consulta-multi-area-coleccion D7; the old ``collection_id`` and
    ``area_id`` columns were dropped by ``a6b7c8d9e0f1``).
    """
    claims = authorized.claims
    canonical_id = _canonical_conversation_id(conversation_id)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # the SHARER's GUC — phase 1 of the copy
        repo = PostgresConversationRepository(conn)

        # STEP 1 BEFORE STEP 2, AND THE ORDER IS THE WHOLE GUARD. See point 1
        # of the docstring: nothing but this sequence keeps the endpoint from
        # answering 403 — and therefore "it exists" — for somebody else's
        # conversation.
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
