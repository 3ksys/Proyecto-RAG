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
from typing import Any

from pydantic import BaseModel, Field, field_validator

from mobeats_kb.application.services.conversation_title import CONVERSATION_TITLE_MAX_LEN

#: Listing page size. Default 20 — a sidebar's worth. Hard maximum 100.
LIST_CONVERSATIONS_DEFAULT_LIMIT = 20
LIST_CONVERSATIONS_MAX_LIMIT = 100

#: Detail page size. Default 50 turns, hard maximum 100. There is deliberately NO
#: ceiling on how many turns a conversation may HAVE (Q5): the read is bounded
#: instead, and cursor pagination is explicitly deferred.
DETAIL_TURNS_DEFAULT_LIMIT = 50
DETAIL_TURNS_MAX_LIMIT = 100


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

    ``scope_kind``/``area_id``/``area_name`` (B2, ``sidebar-area-label-se-lee-de-
    la-fila-y-general-no-se-resuelve``): the per-row access axis, resolved
    server-side. ``area_name`` is ``str | None`` and NEVER optional/defaulted —
    same reasoning as ``project_id`` above: a default would make "General, no
    area" indistinguishable from "the server forgot to send it", and the
    client's render rule needs to tell the two apart. The key is ALWAYS present
    in the JSON, with an explicit ``null`` for a General row — never omitted.
    """

    id: str
    title: str
    updated_at: datetime
    message_count: int
    project_id: str | None
    scope_kind: str
    area_id: str | None
    area_name: str | None


class ListConversationsResponse(BaseModel):
    """``GET /conversations``.

    Wrapped in an object rather than returned as a bare array, matching
    ``ListSourcesResponse``: a top-level array cannot grow a sibling field (a
    cursor, a total) without breaking every existing client.
    """

    conversations: list[ConversationSummaryOut]


class ConversationTurnOut(BaseModel):
    """One persisted turn.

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
    question: str
    answer: str | None
    confidence: float | None
    retrieval_agreement: float | None
    sources: list[dict[str, Any]]
    usage: dict[str, Any] | None
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    """``GET /conversations/{conversation_id}``.

    ``turns`` is ALWAYS ``turn_index`` ascending, and the page is the MOST RECENT
    window: the adapter reads it descending and reverses. Opening a long
    conversation at its oldest turns would force the reader to page forward to
    where they left off.

    ``scope_kind``/``area_id`` — THE CONVERSATION'S OWN PERSISTED ACCESS AXIS.
    Added to close a scope-resolution gap: a client hitting this route directly
    (bookmark, pasted link, refresh) had no source for the conversation's scope
    on THIS response, and a follow-up question submitted before the person-
    history LISTING cache resolved silently fell back to General. This is the
    SAME response the frontend already awaits to seed the transcript, so
    widening it closes the window instead of narrowing it.

    ``area_id: str | None`` and NEVER OPTIONAL, same reasoning as
    ``ConversationSummaryOut.area_name`` above: an absent key would be
    indistinguishable from "the server forgot to send it", and ``null`` is the
    CORRECT value for a General conversation, not a fallback the client
    invents. The key is ALWAYS present in the JSON.
    """

    id: str
    title: str
    updated_at: datetime
    scope_kind: str
    area_id: str | None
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
