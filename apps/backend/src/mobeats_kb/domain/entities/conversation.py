"""Conversation entities — a per-person thread of Q/A turns inside a project.

Two entities, because the two rows have different lifetimes: a ``Conversation``
is renamed and re-ordered by activity, while a ``ConversationMessage`` is
written once and never updated (which is also why only the parent table carries
an ``updated_at`` trigger).

Stdlib only — no ``sqlalchemy``, no ``asyncpg``, nothing from
``mobeats_kb.infrastructure``. Enforced by the import-linter purity contracts
(``apps/backend/pyproject.toml``, "Domain/application/ports/rag are pure" and
"Only adapters touch infrastructure SDKs"), not by convention.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.ids import (
    CollectionId,
    ConversationId,
    ConversationMessageId,
    OrgId,
)
from mobeats_kb.domain.value_objects.scope import ConversationScope


@dataclass(frozen=True)
class Conversation:
    """A conversation: one person's Q/A thread within one project.

    Isolation runs on TWO axes, organization AND person, so both ``org_id`` and
    ``owner_user_id`` are first-class fields — they are what the row-level-security
    policy compares against ``app.current_org_id`` and ``app.current_user_id``.
    ``collection_id`` IS LEGACY AND IS THE ONLY NULLABLE FIELD (PR3c unidad 3.5,
    design.md Addendum 2). It is the column ``conversations.collection_id``
    (renamed by migration ``a4b5c6d7e8f9``; the field itself kept the name
    ``project_id`` until ADR-040 rename-restante PR3a renamed it here too, in
    the same PR as the route and the port). It stopped being the identity
    axis in PR3c unidad A, it stopped being the listing partition in 3.5, and
    every row created from here on carries ``None``: an area spans N folders --
    its three sensitivity levels -- so picking ONE of them to store would be the
    "lying row" ADR-040 rejected when it discarded ``subareas``.

    It is NULLABLE rather than DELETED because the historical rows still have it
    populated, and for them that value is the only scope they ever declared --
    it is what ``_FIND_OWN_FOR_SHARE_SQL`` reads to keep a share from
    downgrading their sensitivity. That guard protects the OLD rows and is
    superseded for the new ones, whose share predicate is Area+Level (PR5).

    ``scope`` IS WHAT REPLACED IT, AND IT IS A VALUE, NEVER AN ABSENCE.
    ``general-query-scope`` §el-scope-de-conversacion-es-un-valor-persistido
    requires the scope to be persisted EXPLICITLY and to distinguish "one
    concrete area" from "General". Deriving it from ``collection_id is None`` would
    be precisely that absence: a legacy row has a populated collection and still
    declares no scope, so the two are not each other's complement. The pair
    ``(scope_kind, area_id)`` lands on the row and the database's
    ``conversations_scope_shape`` CHECK rejects the same two illegal
    combinations ``ConversationScope`` does.

    The listing index is unaffected: it has been keyed by PERSON since PR1
    (``ix_conversations_owner_activity`` is
    ``(org_id, owner_user_id, updated_at DESC)``), which is what makes the
    person-scoped listing of 3.5 walkable at all.

    ``owner_user_id`` IS A BARE ``str``, AND THAT IS DELIBERATE (design Decision 7).
    It is an OIDC subject: an opaque, issuer-scoped string this system never
    mints. ``UserId`` is the id of a row of ``users`` and its ``generate()``
    mints a UUID v4, so typing ``owner_user_id`` as ``UserId`` would assert a
    ``sub`` <-> ``users.id`` mapping that exists nowhere here. The single
    invariant ``UserId`` would contribute (non-empty) is already enforced twice
    outside the entity: ``CHECK (owner_user_id <> '')`` on the column and the
    empty-``sub`` guard at the HTTP edge. If ``users`` provisioning ever lands,
    THAT change introduces ``UserId`` here and backfills; the bare ``str`` is
    what keeps that migration honest instead of a silent re-interpretation.

    ``created_at`` and ``updated_at`` LIVE ON THE ENTITY BUT ARE NEVER
    PERSISTED FROM HERE. Both columns are DB-generated (``DEFAULT now()``, plus
    the ``conversations_set_updated_at`` trigger for ``updated_at``), exactly
    like ``Source.created_at``. The adapter's INSERT does not name them: a
    writer that sends its own clock value would make ordering depend on process
    clock skew rather than on the database's transaction timestamp, and
    ``updated_at`` in particular is the sort key the whole activity list relies
    on.

    NO DEFAULTED FIELDS. All eight are required, so the "defaults last" rule has
    nothing to order here; ``ConversationMessage`` below is where it applies.
    ``collection_id`` accepts ``None`` but has NO default on purpose: a writer that
    forgets the legacy collection and a writer that deliberately leaves it NULL
    must not look the same at the call site.
    """

    id: ConversationId
    org_id: OrgId
    collection_id: CollectionId | None
    owner_user_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    scope: ConversationScope


@dataclass(frozen=True)
class ConversationMessage:
    """One turn: a question, and whatever the answering pipeline produced for it.

    ``org_id`` and ``owner_user_id`` are DENORMALIZED onto the turn on purpose.
    Without ``owner_user_id`` on this row the child table's RLS policy could only
    check ``org_id``, and a colleague in the same organization could read
    somebody else's turns by guessing a conversation id. The composite foreign
    key ``(conversation_id, org_id, owner_user_id)`` is what makes the
    denormalization impossible to get out of sync with the parent — foreign-key
    validation is NOT subject to RLS, so one constraint closes both axes.

    THERE IS NO ``turn_index`` FIELD, ON PURPOSE (design Decision 3). The value
    is computed inside the INSERT itself with
    ``COALESCE(MAX(m.turn_index) + 1, 0)`` — base 0 for the first turn — so a
    field here would either be ignored by the adapter or invite a caller to
    compute it in Python, widening the race the SQL aggregate exists to close.
    The server-assigned value comes back to the caller in
    ``InsertedMessageRef.turn_index``.

    ``created_at`` is DB-generated (``DEFAULT now()``) and not persisted from
    here, same contract as ``Conversation``.

    THE FIVE DEFAULTED FIELDS ARE DECLARED LAST AND THEIR DEFAULTS ARE THE
    FAILED-TURN SHAPE (design Decision 2). A hard failure of the LLM, embedding
    or search adapter is still persisted, in the same transaction, with
    ``answer = NULL`` — a visibly failed turn the user can retry beats losing it
    silently, which is what happens today. Because the defaults already spell
    that row, the error path constructs a turn from the question alone and
    cannot forget a field. ``answer``, ``confidence`` and
    ``retrieval_agreement`` are also legitimately ``None`` on the SOFT-failure
    path, where the graph returns 200 with ``answer: null``.

    ``sources`` is a ``tuple``, not a ``list``, because a ``list`` default on a
    frozen dataclass needs ``field(default_factory=list)`` and then hands every
    holder of a "frozen" instance a mutable attribute. The dicts inside stay
    opaque (``dict[str, object]``, persisted as ``jsonb``) exactly like
    ``Source.config``. Standing invariant: whatever lands here MUST be only what
    ``QueryResponse.sources`` already emitted to this same owner, because the
    read path re-emits it verbatim.
    """

    id: ConversationMessageId
    org_id: OrgId
    owner_user_id: str
    conversation_id: ConversationId
    question: str
    created_at: datetime
    answer: str | None = None
    confidence: float | None = None
    retrieval_agreement: float | None = None
    sources: tuple[dict[str, object], ...] = ()
    usage: dict[str, object] | None = None
