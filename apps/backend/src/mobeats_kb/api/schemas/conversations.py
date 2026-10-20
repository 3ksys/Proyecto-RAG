"""Pydantic schemas for the three conversation routes.

Spec: conversation-endpoints
  §esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id
  §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad
  §detalle-de-conversacion-con-turnos-acotados-por-limit
  §renombrado-de-conversacion-propia-no-exige-permiso-nombrado

WHAT THESE MODELS MUST NEVER DECLARE, AND WHY
--------------------------------------------
No model here has an ``owner_user_id`` or an ``org_id`` field, on ANY route, at ANY
nesting depth. Not omitted by habit — omitted because:

``owner_user_id`` is the KB's own user identifier (identity-authz-and-areas, D9;
before that change it held the OIDC subject directly). Emitting it turns a
conversation list into a directory of internal identifiers, lets a client
correlate the same person across systems, and hands anyone who finds ANY write
path the exact literal string needed to satisfy the policy's ``WITH CHECK``.
The UI does not need it: RLS already scopes every list to the caller, so there
is nothing to filter client-side.

``org_id`` is a tenancy fact the client must not learn or echo — the same reason
it is never accepted from a request body.

The precedent is live, not stylistic: ``ActiveSourceRef`` omits ``config``
because ``config`` can carry an ``api_key``.

BOUNDS LIVE IN MODULE CONSTANTS
------------------------------
Both ``limit`` bounds follow the ``top_k`` precedent (``gt=0, le=100``) for the
same mechanical reason: the value reaches ``LIMIT :limit`` in SQL, where ``0`` is
a page of nothing and a negative makes PostgreSQL raise — an unhandled 500 in
place of a 422. The upper bound bounds over-retrieval cost.

``CONVERSATION_TITLE_MAX_LEN`` is IMPORTED, never re-declared. It has exactly one
owner (``application/services/conversation_title.py``), which the router also
imports to derive titles. A second hand-copied number here would let the server
derive a title the client cannot send back unchanged: a 422 on a value the server
itself produced.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from mobeats_kb.application.services.conversation_title import CONVERSATION_TITLE_MAX_LEN

#: Listing page size. Default 20 — a sidebar's worth. Hard maximum 100.
LIST_CONVERSATIONS_DEFAULT_LIMIT = 20
LIST_CONVERSATIONS_MAX_LIMIT = 100

#: Detail page size. Default 50 turns, hard maximum 100. There is deliberately NO
#: ceiling on how many turns a conversation may HAVE (Q5): the read is bounded
#: instead, and cursor pagination is explicitly deferred.
DETAIL_TURNS_DEFAULT_LIMIT = 50
DETAIL_TURNS_MAX_LIMIT = 100


#: ``access_state`` of a conversation for THIS reader (design D8): ``ok`` when no
#: turn is hidden, ``partial`` when some are, ``blocked`` when it has turns and
#: none is visible. Computed over EVERY turn, never over a page.
AccessState = Literal["ok", "partial", "blocked"]

#: The persisted scope discriminator (``query-scope-selection``).
ScopeKind = Literal["general", "selection"]


class ConversationScopeEntryOut(BaseModel):
    """One persisted entry of a selection, as the listing labels it (design D9, P7).

    ``area_name`` is resolved server-side on every read: the only area catalog
    (``GET /areas``) is Admin-gated and the sidebar is used by every Miembro.
    ``sensitivities`` is ``null`` for the whole area, else the explicit folders
    (DDL literals). NEVER a collection id: those do not travel (D7).
    """

    area_id: str
    area_name: str
    sensitivities: list[str] | None


class ConversationDetailScopeEntryOut(ConversationScopeEntryOut):
    """A detail entry: the listing entry plus ``available`` (design D10).

    ``available`` is computed on EACH read with the reader's profile and the
    same rules as the re-authorization of a follow-up: it paints the read-only
    selector and decides whether the composer is enabled.
    """

    available: bool


class ConversationDetailScopeOut(BaseModel):
    """``scope`` of the detail: ``kind`` plus the entries in persisted order.

    ``entries`` is ``[]`` for General and ALWAYS present — an absent key would
    be indistinguishable from "the server forgot to send it".
    """

    kind: ScopeKind
    entries: list[ConversationDetailScopeEntryOut]


class ConversationSummaryOut(BaseModel):
    """One row of the activity-ordered list, and the body of a successful rename.

    Exactly EIGHT fields (grew from five with the scope axis, B2). ``question``/
    ``answer`` are absent on purpose: a list needs the title, not the transcript,
    and returning the bodies would put the full content of every conversation
    into a listing payload.

    ``project_id`` IS THE PERSONAL GROUPER, AND IT IS NOT AN EXCEPTION TO THE
    MODULE-WIDE EXCLUSION ABOVE
    ---------------------------------------------------------------------------
    What that rule protects is somebody ELSE'S identity and the transcript. This
    value is the caller's own: owner RLS already bounds every row in this
    payload to the caller, and a personal project is not shareable, so it cannot
    name anything the caller does not own.

    It travels because UC-P3 -- "quitar una conversacion de un proyecto" --
    needs the PAIR (project, conversation) and the client cannot reconstruct the
    first half. The delta of ``conversation-endpoints`` already asserts a
    detached conversation *"aparece en GET /conversations con project_id nulo"*,
    a THEN that reads a field the contract did not transport.

    ``str | None`` AND NEVER OPTIONAL. Pydantic would happily accept
    ``project_id: str | None = None``, and that default is the defect: an absent
    key reads as ``undefined`` on the client, which makes "not grouped"
    indistinguishable from "the server did not send it" -- exactly the
    distinction the UI uses to decide whether to OFFER the remove action. The
    field is required so the server can never answer without it.

    ``collection_id`` deliberately does NOT enter. Nothing in this cycle reads
    it here, and adding it for symmetry would be inert structure. It is the same
    projection on BOTH routes that use this model -- the listing row and the
    rename body -- so the two cannot drift.

    ``scope_kind``/``scope_entries`` (consulta-multi-area-coleccion D9): the
    per-row scope, every entry resolved server-side, in persisted order.
    ``scope_entries`` is REQUIRED and ``[]`` for General — never omitted, same
    reasoning as ``project_id`` above. It replaced the single-area
    ``area_id``/``area_name`` pair, which could not describe several areas.

    ``access_state`` (D8): the row is listed WHATEVER its state — a blocked
    conversation keeps its ORIGINAL ``title`` and its ``message_count``, and the
    "(Conversación no disponible)" marker is presentation the client adds (Q3).
    """

    id: str
    title: str
    updated_at: datetime
    message_count: int
    project_id: str | None
    scope_kind: ScopeKind
    scope_entries: list[ConversationScopeEntryOut]
    access_state: AccessState


class ListConversationsResponse(BaseModel):
    """``GET /conversations``.

    Wrapped in an object rather than returned as a bare array, matching
    ``ListSourcesResponse``: a top-level array cannot grow a sibling field (a
    cursor, a total) without breaking every existing client.
    """

    conversations: list[ConversationSummaryOut]


#: The two values a vote can take (answer-feedback); "no vote" is ``null``.
FeedbackValue = Literal["up", "down"]


class TurnFeedbackOut(BaseModel):
    """The owner's vote on one visible turn (answer-feedback, design D6).

    ``comment`` exists only next to ``"down"``. The vote's DATE is deliberately
    not part of the contract.
    """

    value: FeedbackValue
    comment: str | None


class ConversationTurnOut(BaseModel):
    """One persisted turn — or, with ``hidden: true``, its marker (design D8).

    A HIDDEN TURN keeps ``id``, ``turn_index`` and ``created_at`` and carries
    ``question``, ``answer``, ``confidence``, ``retrieval_agreement``,
    ``sources`` and ``usage`` as ``null`` — nulled in SQL, so the content never
    left the database. ``sources`` is ``null`` there and NOT ``[]``: an empty
    list would claim "no citations", a fact about content the reader may not
    see. ``hidden`` is ALWAYS present (``false`` on a visible turn), so a
    renderer must discriminate before reading the content.

    ``answer`` is nullable BY DESIGN, not defensively: a turn whose generation
    failed is still persisted, in the same transaction, with ``answer = null``,
    and appears here rather than being omitted. A visibly failed turn the user
    can retry beats losing it silently.

    BOTH confidence fields are emitted, always, carrying the same value.
    ``confidence`` is DEPRECATED and still cannot be dropped: an already-open tab
    reads an absent field as ``undefined``, the ``confidence !== null`` guard is
    then true, and ``confidence.toFixed(2)`` throws. ``api/schemas/query.py``
    documents that exact chain and a frontend test pins it.

    ``sources`` and ``usage`` are re-emitted EXACTLY as persisted. They are a
    stored copy of a response this same owner already saw, so re-emitting them is
    not new exposure. Standing invariant: what gets stored MUST be only what
    ``QueryResponse.sources`` already emitted to that owner. If a future
    ``/query`` ever puts internal ids or a presigned URL in there, this model
    needs a filtering projection first.
    """

    id: str
    turn_index: int
    hidden: bool
    question: str | None
    answer: str | None
    confidence: float | None
    retrieval_agreement: float | None
    sources: list[dict[str, Any]] | None
    usage: dict[str, Any] | None
    created_at: datetime
    #: streaming-e-hilo-de-conversacion D6: ``null`` when there is no vote AND on a
    #: hidden marker (nulled in SQL with the rest of the content). Required, never
    #: defaulted: an absent key would read as "the server forgot" on the client.
    feedback: TurnFeedbackOut | None


class ConversationDetailResponse(BaseModel):
    """``GET /conversations/{conversation_id}``.

    ``turns`` is ALWAYS ``turn_index`` ascending, and the page is the MOST RECENT
    window: the adapter reads it descending and reverses. Opening a long
    conversation at its oldest turns would force the reader to page forward to
    where they left off.

    ``scope`` — THE CONVERSATION'S OWN PERSISTED SCOPE, with each entry's
    ``available`` computed for THIS reader (D10). A client hitting this route
    directly (bookmark, pasted link, refresh) has no other source for it, and a
    follow-up submitted before the listing cache resolved used to fall back to
    General. It replaced the top-level ``scope_kind``/``area_id`` pair.

    ``access_state`` is computed over EVERY turn, not over the page: a
    ``"blocked"`` detail is still HTTP 200, with every turn a hidden marker.
    """

    id: str
    title: str
    updated_at: datetime
    access_state: AccessState
    scope: ConversationDetailScopeOut
    turns: list[ConversationTurnOut]


class RenameConversationRequest(BaseModel):
    """``PATCH /conversations/{conversation_id}`` body.

    ``title`` is stripped BEFORE the length constraints are applied, which is
    what makes ``"   "`` a 422: a bare ``min_length=1`` would accept three
    spaces, and "not empty after trimming" is what the spec requires. Stripping
    first also means ``"  Onboarding  "`` and ``"Onboarding"`` cannot become two
    different stored titles for the same intent.

    ``max_length`` is ``CONVERSATION_TITLE_MAX_LEN``, imported so the derive rule
    and the rename rule cannot drift apart. Sharing the constant is necessary and
    NOT sufficient: ``derive_title`` also has to count its ellipsis INSIDE that
    maximum, which is what it failed to do (C2) — it returned
    ``CONVERSATION_TITLE_MAX_LEN + 1`` and this field then answered 422 on a value
    the server itself had persisted. Do NOT widen this bound to absorb a longer
    derived title: that recreates the defect from the other side, as two numbers a
    reader has to reconcile instead of one.
    """

    title: str = Field(min_length=1, max_length=CONVERSATION_TITLE_MAX_LEN)

    @field_validator("title", mode="before")
    @classmethod
    def _strip_title(cls, value: Any) -> Any:
        """Trim before validating, so a whitespace-only title fails ``min_length``.

        Non-string input is passed through untouched: Pydantic's own type error
        is a better message than an ``AttributeError`` raised from here.
        """
        return value.strip() if isinstance(value, str) else value


#: The longest comment a ``down`` vote may carry (answer-feedback). The migration
#: repeats the number in its CHECK (immutable history); the migration test reads
#: the constraint back, so the two copies are tied by a test.
FEEDBACK_COMMENT_MAX_LEN = 1000


class FeedbackRequest(BaseModel):
    """``PUT /conversations/{conversation_id}/messages/{message_id}/feedback`` body.

    ``value`` is REQUIRED and nullable: ``null`` clears the vote and its comment
    (there is no DELETE on this route, design D6). ``comment`` is optional and
    exists only next to ``"down"``, with 1..1000 characters — a comment with
    any other value is a 422, and so is an empty one (``""`` is not "no
    comment"; ``null`` is). ``up`` therefore always persists ``comment = null``,
    which is what makes switching to ``up`` clear a previous comment. The
    database CHECKs hold the same invariant underneath this validation.
    """

    value: FeedbackValue | None
    comment: str | None = Field(default=None, min_length=1, max_length=FEEDBACK_COMMENT_MAX_LEN)

    @model_validator(mode="after")
    def _comment_only_with_down(self) -> FeedbackRequest:
        if self.comment is not None and self.value != "down":
            raise ValueError("comment is only allowed with value 'down'")
        return self


class FeedbackResponse(BaseModel):
    """``200`` body: the vote AS PERSISTED (read back from the UPDATE's RETURNING).

    Exactly three keys. No owner, no tenant, no turn content, no date.
    """

    message_id: str
    value: FeedbackValue | None
    comment: str | None


class ShareConversationRequest(BaseModel):
    """``POST /conversations/{conversation_id}/share`` body.

    ``recipient_user_id`` is the KB's own ``users.id`` — the same id
    ``GET /users/directory`` (design §7 S3b) lists as ``UserDirectoryItem.id`` —
    NOT an email and NOT an OIDC subject. Validated as a UUID shape here so a
    malformed value 422s before it ever reaches a query, rather than silently
    resolving to zero grants and surfacing as an indistinguishable 403.
    """

    recipient_user_id: str

    @field_validator("recipient_user_id")
    @classmethod
    def _must_be_a_uuid(cls, value: str) -> str:
        try:
            return str(uuid.UUID(value))
        except (TypeError, ValueError) as exc:
            raise ValueError("recipient_user_id must be a valid UUID") from exc


class ShareConversationResponse(BaseModel):
    """``201`` body — only the new copy's id (design §7 S3b's minimal contract).

    No ``owner_user_id``/``org_id``/``shared_by_user_id`` here either, same
    module-wide rule as every other response model above.
    """

    id: str
