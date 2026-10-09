"""ConversationRepositoryPort — persistence interface for conversations and turns.

Nine methods, six projections, TWO translated conflicts (design Decision 8).
The eighth method, ``delete_own`` (conversation-hard-delete), adds the sixth
projection (``DeletedConversationRef``) and shares the second translated
conflict, ``ConversationVanishedError`` (SQLSTATE 23503 on the composite FK),
with ``insert_message`` — see that exception's own docstring for why the
SAME class maps to two DIFFERENT statuses (410 on ``/query``, 409 on DELETE)
depending on which router catches it. The ninth, ``share_as_copy``
(identity-authz-and-areas, design §7 S3b / D10), reuses the FIRST projection,
``ConversationRef`` — the new copy's id is the only thing its caller needs.

THERE IS NO ``AsyncConnection`` ANYWHERE IN THIS FILE, AND ``TYPE_CHECKING``
WOULD NOT HAVE HELPED
---------------------------------------------------------------------------
``sqlalchemy`` is a forbidden module for ``mobeats_kb.ports`` in the
"Domain/application/ports/rag are pure (no external SDKs)" contract
(``apps/backend/pyproject.toml``), and ``uv run lint-imports`` is a BUILD gate,
not a test.

The design for this change asked for ``AsyncConnection`` to be imported "only
under ``TYPE_CHECKING``" on the assumption that a guarded import is invisible to
the linter. MEASURED HERE, IT IS NOT: import-linter 2.11 / grimp 3.14 collect
imports inside ``if TYPE_CHECKING:`` blocks like any other, and the escape hatch
(``exclude_type_checking_imports``) is a single session-wide switch that is
``False`` by default and would relax all three contracts for the whole package.
The guarded import produced, verbatim:

    mobeats_kb.ports is not allowed to import sqlalchemy:
    -   mobeats_kb.ports.conversation_repository_port -> sqlalchemy (l.61)

So the port names no connection type at all — exactly like
``SourceRepositoryPort``, which has no constructor and no infrastructure type
either. The connection is the ADAPTER's concern: it is typed in
``infrastructure/persistence/postgres/conversation_repository.py``, the layer
where the SDK is allowed. What the port owes the reader instead is the LIFECYCLE
contract, and that is stated on the class and repeated in every method docstring.

The domain entities stay under ``TYPE_CHECKING`` for the ordinary reason
(``mobeats_kb.domain`` is a permitted dependency of ``ports``; the guard just
avoids an import cycle and keeps import time down), matching
``SourceRepositoryPort``.

WHAT THE READS RETURN, AND WHAT THEY MUST NEVER RETURN
------------------------------------------------------
Reads return NARROW frozen projections, never an entity. The narrowness is a
live security precedent, not a style preference: ``ActiveSourceRef`` omits
``config`` because ``config`` can carry an ``api_key``.

===================  =========================================================
Field                Rule and reason
===================  =========================================================
``owner_user_id``        NEVER, in any projection or response model. It is the OIDC
                     subject of a real person: a stable, issuer-scoped
                     identifier. Emitting it turns a conversation list into a
                     directory of internal identifiers, lets a client correlate
                     the same person across systems, and hands anyone who finds
                     ANY write path the exact literal string needed to satisfy
                     the policy's WITH CHECK. The UI does not need it — RLS
                     already scopes every list to the caller.
``org_id``           NEVER. Same reason it is never accepted from a request
                     body: tenancy is a fact the client must not learn or echo.
The whole entity     Never returned from a read. It carries both fields above,
                     so returning it leaves them one attribute access away from
                     a response model.
``sources``/``usage``  Re-emitted EXACTLY as persisted, nothing more. They are a
                     stored copy of a response this same owner already saw.
                     Standing invariant: ``conversation_messages.sources`` MUST
                     contain only what ``QueryResponse.sources`` already emitted
                     to that owner. If a future ``/query`` puts internal ids or
                     a presigned URL in there, this read needs a filtering
                     projection first.
===================  =========================================================

None of these reach an OpenTelemetry span either — a span leaves the process, so
``owner_user_id`` is barred there for the same reason.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mobeats_kb.domain.value_objects.access import Sensitivity
from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry

if TYPE_CHECKING:
    from datetime import datetime

    from mobeats_kb.domain.entities.conversation import Conversation, ConversationMessage


@dataclass(frozen=True)
class ConversationRef:
    """Existence/ownership probe for the hot path (``POST /query``, step 4c).

    Carries ``id`` and the row's PERSISTED ``scope`` and nothing else —
    ``/query`` has no use for a pre-existing conversation's title, and a
    projection without a field cannot filter it wrongly. The scope is there
    because a follow-up is re-authorized against what the ROW declared, never
    against the request body (consulta-multi-area-coleccion, design D3/P5): it
    is ``scope_kind`` plus the ``conversation_scope_entries`` rows in
    ``position`` order. A stored shape the domain cannot build (a selection
    with no entries) is never handed out — ``find_own`` raises
    ``ScopeRevokedError`` instead.

    ``id`` is the canonical ``id::text`` read back from the matched row, never
    echoed from the caller-supplied string. asyncpg normalizes a UUID string
    client-side before the comparison (it accepts upper case and missing
    hyphens), so a non-canonical alias of a real id still matches the row —
    anything derived from that raw string downstream would then be built from a
    spelling that never existed in the database. Same RISK-001 correction as
    ``DeletedSourceRef.id``.
    """

    id: str
    scope: ConversationScope


@dataclass(frozen=True)
class ConversationShareSource:
    """The SOURCE row of a share: its id, its title, and ITS WHOLE DECLARED SCOPE.

    SINCE ``a6b7c8d9e0f1`` THE DECLARED SCOPE IS ``scope`` ALONE
    ----------------------------------------------------------
    consulta-multi-area-coleccion dropped ``conversations.collection_id`` and
    ``area_id`` (design D7): the scope is ``scope_kind`` plus the entry rows,
    and the copy reproduces both verbatim (``share_as_copy``). The field
    ``collection_id`` left this projection with its column. The history below
    explains why the copy reproduces the ROW's statement about itself, which
    still holds.

    THE DECLARED SCOPE WAS THREE COLUMNS, AND THE COPY REPRODUCED ALL THREE
    -----------------------------------------------------------------------
    ``collection_id`` is the LEGACY half (populated only on rows created before
    PR3c) and ``scope`` is the current one — ``(scope_kind, area_id)``, which is
    what ``POST /query`` has written since unidad 3.5 (design.md Addendum 2).
    They are not each other's complement: a legacy row has a populated
    collection AND a backfilled ``'general'`` scope, so deriving either from the
    other's absence would be wrong for every historical row.

    WHY THEY COME FROM THE ROW AND NEVER FROM THE PATH OR A DEFAULT
    ---------------------------------------------------------------
    Since the identity axis moved to ``id`` alone (PR3c) the URL's collection no
    longer has to equal the row's, so a copy built from the path would land in a
    collection whose content it does not carry. Under the PR3c predicate that was
    an AUTHORIZATION defect (a sensitivity downgrade: recipient validated against
    the permissive collection, copy created carrying the restricted one's
    content). Under PR5's Area+Nivel predicate it is no longer that — two
    subjects that match exactly resolve to the same ``area_levels`` row and
    therefore to the same grants — but it remains a row that MISDESCRIBES
    ITSELF, the "lying row" ADR-040 rejected, so the value is still read once
    here and used for the copy.

    ``scope`` has the same requirement from the other direction. The copy INSERT
    did not name ``scope_kind``/``area_id`` at all, so every copy was born with
    the column DEFAULT ``'general'`` — the WIDER of the two shapes, and with the
    area dropped. Nothing authorizes off the pair today (``POST /query`` scopes
    retrieval from the REQUEST's own ``AuthorizedScope``), which is exactly why
    it needed pinning: a lying row has no symptom until something reads it.

    ``collection_id`` is ``None`` for any row created after PR3c. That is not a
    missing value to fall back from — ``scope`` is where those rows declare
    themselves — and it MUST NOT be substituted with the path's.
    """

    id: str
    title: str
    scope: ConversationScope


@dataclass(frozen=True)
class InsertedMessageRef:
    """What a successful ``insert_message()`` reports back.

    ``turn_index`` is assigned by the SERVER inside the INSERT itself
    (``COALESCE(MAX(m.turn_index) + 1, 0)``, base 0 for the first turn), so the
    caller CANNOT know it beforehand — reading it back here is the only way to
    learn it, and 0 is a legitimate value rather than a sentinel.
    """

    id: str
    turn_index: int


@dataclass(frozen=True)
class ConversationScopeEntryView:
    """One persisted entry of a selection, as the READ side reports it (design D9/D10).

    ``area_name`` is the RESOLVED name, joined from ``areas`` on every read —
    never persisted on the conversation, so renaming an area shows on the next
    read with zero backfill. ``sensitivities`` is ``None`` for the whole area,
    else the explicit folders as the DDL literals, in the stored order.

    No collection id, ever: collection ids never travel to the client (D7).
    """

    area_id: str
    area_name: str
    sensitivities: tuple[str, ...] | None

    def to_scope_entry(self) -> ScopeEntry:
        """The domain entry, for rules that decide over it (``entry_availability``, D10)."""
        return ScopeEntry(
            area_id=self.area_id,
            sensitivities=(
                None
                if self.sensitivities is None
                else frozenset(Sensitivity(value) for value in self.sensitivities)
            ),
        )


@dataclass(frozen=True)
class ConversationHistoryTurn:
    """One prior turn of a thread, as a follow-up may see it (design D5).

    Only VISIBLE (D8) and ANSWERED turns ever become one: ``answer`` is a plain
    ``str``, never ``None``, because a failed turn never reaches this projection.
    The answer is the PERSISTED text, untruncated and with its citation markers
    -- truncation and stripping belong to the prompt builder (``rag/history.py``),
    which is the layer that knows the budget.

    ``source_collection_ids`` is the turn's persisted provenance, never ``None``
    (a NULL provenance is hidden, so it never reaches this projection). A
    follow-up whose prompt carries this answer inherits it: the model can
    restate this turn's content, so the new turn's provenance is the union of
    its own citations and the provenance of every history turn in its prompt.
    No default on purpose: a forgotten provenance would contribute nothing to
    that union, which is the D8 bypass the union exists to close.
    """

    turn_index: int
    question: str
    answer: str
    source_collection_ids: tuple[str, ...]


@dataclass(frozen=True)
class RecordedFeedback:
    """The vote as PERSISTED by ``set_feedback`` -- read back from ``RETURNING`` (design D6).

    ``value`` is ``"up"``, ``"down"`` or ``None`` (no vote); ``comment`` exists only
    next to ``"down"`` (a database CHECK holds that too). This is what the
    feedback endpoint answers with, so the response reflects the row, never
    the request. ``feedback_updated_at`` is deliberately absent: the date of a
    vote is not exposed.
    """

    message_id: str
    value: str | None
    comment: str | None


@dataclass(frozen=True)
class ConversationSummary:
    """One row of the activity-ordered list, and of a rename's response.

    Exactly EIGHT fields. ``question``/``answer`` are absent on purpose: a list
    needs the title, not the transcript, and returning the bodies would put the
    full content of every conversation in a listing payload.

    ``project_id`` IS THE PERSONAL GROUPER, AND IT IS NOT AN EXCEPTION TO THE
    EXCLUSION RULE THAT KEEPS ``owner_user_id``/``org_id`` OUT
    ---------------------------------------------------------------------------
    What the exclusion protects is somebody else's identity and the transcript,
    not "extra fields". This value is the CALLER'S OWN: owner RLS already
    guarantees every row returned here belongs to the caller, and a personal
    project is not shareable (``personal-projects``
    §el-proyecto-es-estrictamente-personal-y-no-compartible), so it cannot name
    anything the caller does not own.

    Without it UC-P3 -- "quitar del proyecto" -- is INCONSTRUCTIBLE: the action
    needs the pair (project, conversation) and the client has no way to
    reconstruct the first half. Same defect class as the ``created_at DESC``
    ordering the client could not rebuild because the field did not travel.

    ``project_id: str | None`` and NEVER optional/defaulted. A default would
    make "not grouped" indistinguishable from "this code path forgot to read
    the column", which is exactly the distinction the UI decides on.

    ``scope_kind``/``scope_entries`` ARE THE ROW'S SCOPE, FOR THE PER-ROW LABEL
    (consulta-multi-area-coleccion D9, P7)
    ---------------------------------------------------------------------------
    ``scope_kind`` is ``"general"`` or ``"selection"`` and is NEVER optional.
    ``scope_entries`` is every entry in ``position`` order, each with its
    resolved ``area_name`` — ``()`` for General and NEVER defaulted, so "General"
    cannot be confused with "the adapter forgot to read the entries". The
    single-area ``area_id``/``area_name`` pair it replaced could not describe a
    selection of several areas. A General row MUST still come back: the entries
    are aggregated per row, never joined in a way that can drop it.

    ``access_state`` (D8/D9) is ``"ok" | "partial" | "blocked"`` over EVERY turn
    of the conversation against the reader's CURRENT readable set. It never
    removes the row: a blocked conversation stays listed with its original
    ``title`` and its ``message_count`` (which counts hidden turns too).
    """

    id: str
    title: str
    updated_at: datetime
    message_count: int
    project_id: str | None
    scope_kind: str
    scope_entries: tuple[ConversationScopeEntryView, ...]
    access_state: str


@dataclass(frozen=True)
class TurnFeedback:
    """The owner's vote on one VISIBLE turn, as the detail read reports it (design D6).

    ``value`` is ``"up"`` or ``"down"``; ``comment`` exists only next to
    ``"down"``. A turn without a vote carries ``feedback=None``, never a
    ``TurnFeedback`` with a ``None`` value. The vote's date is not projected.
    """

    value: str
    comment: str | None


@dataclass(frozen=True)
class ConversationTurn:
    """One persisted turn as the detail read returns it — or its hidden marker (D8).

    ``hidden`` DISCRIMINATES THE TWO SHAPES. A turn whose provenance is not
    contained in the reader's current readable set (or is NULL) comes back with
    ``hidden=True`` and its content fields — ``question``, ``answer``,
    ``confidence``, ``retrieval_agreement``, ``sources``, ``usage`` and, since
    streaming-e-hilo-de-conversacion, the owner's ``feedback`` — ``None``,
    nulled IN THE SQL so the content never leaves the database. ``id``,
    ``turn_index`` and ``created_at`` survive, so the marker keeps its place in
    the ``limit``/``before`` window. ``sources`` is ``None`` on a marker, not
    ``[]``: an empty list would claim "no citations", which is a fact about
    content the reader may not see.

    On a VISIBLE turn ``answer`` is nullable BY DESIGN, not defensively (design
    Decision 2): a turn whose generation failed is still persisted, with
    ``answer = NULL``. ``confidence`` and ``retrieval_agreement`` are ``None`` on
    that same path.
    """

    id: str
    turn_index: int
    hidden: bool
    question: str | None
    answer: str | None
    confidence: float | None
    retrieval_agreement: float | None
    sources: list[dict[str, object]] | None
    usage: dict[str, object] | None
    created_at: datetime
    feedback: TurnFeedback | None


@dataclass(frozen=True)
class ConversationDetail:
    """A conversation plus one page of its turns.

    ``turns`` is ALWAYS in ``turn_index`` ASC order and is a ``tuple``: the
    ordering is part of the contract, so the sequence handed to a caller cannot
    be re-sorted in place. The adapter reads the page DESC (so ``before`` can
    page backwards through recent turns) and reverses it before building this.

    ``scope_kind``/``scope_entries`` ARE THE CONVERSATION'S OWN PERSISTED SCOPE:
    a client reading ``GET /conversations/{id}`` directly (bookmark, pasted
    link, refresh) has no other source for it. The router adds each entry's
    ``available`` with the reader's profile (D10); that is a rule over grants,
    not a column, so it is not in this projection.

    ``access_state`` is computed over EVERY turn of the conversation, not over
    the page (D8): a page of two hidden turns in a conversation whose oldest
    turn is visible is ``"partial"``, not ``"blocked"``.
    """

    id: str
    title: str
    updated_at: datetime
    access_state: str
    scope_kind: str
    scope_entries: tuple[ConversationScopeEntryView, ...]
    turns: tuple[ConversationTurn, ...]


@dataclass(frozen=True)
class DeletedConversationRef:
    """What a successful ``delete_own()`` reports (conversation-hard-delete).

    ``id`` is read back from the parent DELETE's ``RETURNING id::text``, never
    echoed from the caller's raw string — same RISK-001 correction as
    ``ConversationRef.id`` and ``DeletedSourceRef.id``.

    ``turns_deleted`` is the rowcount of the CHILD delete statement, read
    inside the SAME transaction as the parent delete — never a second,
    separate query. It exists so the audit line the delete emits can carry a
    turn count without an extra round trip.

    ``scope_kind``/``area_ids`` ARE THE DELETED ROW'S DECLARED SCOPE, AND THEY
    REPLACED THE PATH'S ``project_id`` IN THE AUDIT LINE (A3,
    §rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log). The route no
    longer has a collection segment to log. Substituting the row's
    ``collection_id`` would be worse than dropping it: ``POST /query`` is the
    only writer and binds ``None``, so the field would be ``None`` for 100% of
    future deletions and a constant audit column is noise that looks like data.
    Both come out of the delete statements themselves, so they describe what
    was actually deleted. Since consulta-multi-area-coleccion ``area_ids`` is
    the ``area_id`` of EVERY selection entry that was deleted, in ``position``
    order (read off the entry DELETE's ``RETURNING``), and ``()`` for General.
    Never a collection id: the folders of an entry stay out of the audit line.
    """

    id: str
    turns_deleted: int
    scope_kind: str
    area_ids: tuple[str, ...]


class ConversationTurnConflictError(Exception):
    """SQLSTATE 23505 on ``UNIQUE (conversation_id, turn_index)`` — a double submit.

    Translated in the adapter and mapped to 409 by the router, exactly as
    ``source_repository.py`` translates ``55P03`` into
    ``SourceLockTimeoutError``. Without this the same double click surfaces as a
    500 with a traceback, and a double click should not page anyone.
    """


class ConversationLockTimeoutError(Exception):
    """Raised by ``delete_own()`` when the gate's row lock is not acquired in time.

    Postgres row locks block INDEFINITELY by default. ``delete_own()``'s gate is a
    ``SELECT ... FOR UPDATE``, so without a bound it waits forever behind whoever
    holds that row: a ``/query`` still inside its 5-30 s generation, a concurrent
    rename, or a connection that crashed before COMMIT. The request would hang
    while holding a checked-out connection from the SINGLE process-wide pool that
    every conversation route and ``POST /query`` also draw from, so enough stuck
    deletes starve endpoints that have nothing to do with deleting.

    Worse, a hung request is INVISIBLE: ``BatchSpanProcessor`` only exports a span
    once it closes, so an in-flight block produces no trace, no log and no metric
    until it resolves.

    Found by the 4R resilience lens (RESI-001) as a BLOCKER. The bound mirrors
    ``SourceLockTimeoutError`` in ``source_repository.py``, which guards the exact
    same shape for source soft-delete via ``Settings.delete_lock_timeout_ms``. That
    precedent existed in this codebase and this change simply had not considered it
    — the design, tasks and apply records never mention ``lock_timeout``.

    The caller maps it to 409: the wait is a transient conflict, so retrying later
    is meaningful, unlike the terminal 410 of a conversation that is already gone.
    """


class ConversationVanishedError(Exception):
    """SQLSTATE 23503 on the composite FK — a conversation vanished mid-flight.

    Two DIFFERENT call sites raise the SAME exception class, because both are
    the same underlying fact (a statement's composite FK could not be
    satisfied) even though the two violations point in opposite directions:

    1. ``insert_message`` — the parent was hard-deleted between ``/query``'s
       ``find_own`` probe (no lock) and this turn's INSERT. ``/query`` MUST
       NOT catch this inline: it is left to propagate to the app-level
       handler registered for it (``api/error_handlers.py``), which answers
       **410 Gone** with a DEDICATED, non-generic ``type`` — a plain
       ``HTTPException`` cannot carry one (every ``StarletteHTTPException``
       is forced to ``type="about:blank"``), and design D3's own scenario
       requires 409 (the sibling ``turn_index`` conflict) and 410 to be
       distinguishable by ``type``, not merely by ``status``: the two demand
       OPPOSITE client behaviour (410 is terminal, never retry; 409 is
       retryable), and collapsing them makes "may I retry?" unanswerable.
    2. ``delete_own`` — the parent DELETE statement found a live child it did
       not expect (see the ``_DELETE_CONVERSATION_SQL`` comment). The DELETE
       router MUST catch this one INLINE and map it to **409 Conflict**
       instead — retryable, and expected to be UNREACHABLE under the gate's
       ``FOR UPDATE`` lock (translated anyway: three lines against a paged
       500 if that reasoning is ever wrong). Catching it inline there also
       consumes it before it would ever reach the 410 handler above, so the
       SAME exception maps to two different statuses purely by which router
       gets to it first.
    """


class ConversationRepositoryPort(abc.ABC):
    """Abstract persistence interface for conversations and their turns.

    THE LIFECYCLE CONTRACT, ONCE HERE AND REPEATED IN EVERY METHOD DOCSTRING:
    every method runs INSIDE AN ALREADY-OPEN TRANSACTION whose TWO tenant GUCs
    (``app.current_org_id`` and ``app.current_user_id``) were already set by
    the caller. THE CALLER OWNS THE TRANSACTION LIFECYCLE. An implementation
    NEVER commits, NEVER rolls back, and NEVER sets a GUC itself — if an
    adapter assembled the GUC, tenant isolation would stop being a property of
    the composition root and start depending on every adapter remembering to
    do it.

    THEY WERE THREE UNTIL PR2b, AND THE THIRD IS NOW FORBIDDEN. This paragraph
    named ``app.current_project_ids`` as well, which is worse than merely
    stale: 2b.4 retired that GUC (it was set on every request and read by no
    policy — see ``tenant_guc.py``), and TWO guards now fail if any statement
    re-introduces it (``tests/unit/test_require_dependency.py`` and
    ``tests/unit/test_conversations_endpoint.py``). A caller obeying the old
    wording would have assembled a GUC that its own test suite forbids. The
    implementer's docstring
    (``infrastructure/persistence/postgres/conversation_repository.py``) said
    two all along; this contract is what disagreed.

    The repetition is deliberate: a single sentence on the class is what lets
    somebody implement the sixth method without ever reading it.

    Implementations are constructed PER REQUEST with the connection
    ``session.connection()`` returned after ``set_tenant_guc`` — that is how
    every statement lands inside the caller's transaction and under its GUCs.
    The constructor is deliberately NOT declared here: its parameter type lives
    in ``sqlalchemy``, which this layer may not import (see the module
    docstring), so the signature belongs to the adapter.
    """

    @abc.abstractmethod
    async def find_own(self, conversation_id: str) -> ConversationRef | None:
        """Return the caller's own conversation, or ``None`` if there is no such row.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle. A plain ``SELECT`` with
        NO ``FOR UPDATE``: there is no read-modify-write to protect here
        (``turn_index`` is computed in SQL and its uniqueness is enforced by a
        constraint), and taking a row lock would hold it for the whole 5-30 s
        generation that follows.

        THE ROW IS IDENTIFIED BY ``id`` ALONE (PR3c). There is no collection in
        the WHERE clause: a General conversation has ``collection_id IS NULL``,
        and ``collection_id = :cid`` against NULL is NULL — never true — so the
        pair made a General conversation unreadable, uncontinuable and
        undeletable for its own owner. What closes the read is the policy
        (``org_id`` AND ``owner_user_id``), which is the guard that was always
        primary; the collection clause was defense in depth and its cost turned
        out to be a whole product mode.

        Returns ``None`` both for "does not exist" and for "belongs to somebody
        else" — the two are indistinguishable through RLS, and the caller MUST
        answer 404 rather than 403 for both, because a 403 would confirm the row
        exists.
        """

    @abc.abstractmethod
    async def insert_conversation(self, conversation: Conversation) -> str:
        """Insert a new conversation and return its canonical ``id::text``.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        ``created_at``/``updated_at`` are DB-generated and NOT persisted from
        the entity. The id comes back from ``RETURNING id::text`` rather than
        being echoed from the caller's string (RISK-001).

        The INSERT is subject to the policy's WITH CHECK on BOTH axes, so a row
        whose ``org_id`` or ``owner_user_id`` disagrees with the GUCs is rejected by
        the database rather than by a convention.

        ``conversation.scope`` IS PERSISTED, AND ``conversation.collection_id`` IS
        LEGACY (PR3c unidad 3.5, design.md Addendum 2; field renamed from
        ``project_id`` in ADR-040 rename-restante PR3a). The implementation MUST
        write ``(scope_kind, area_id)`` from the scope and MUST NOT derive
        either from the collection: an area spans N folders, so no single
        collection identifies it. A ``collection_id`` of ``None`` MUST land as SQL
        NULL, which is what every row created after PR3c carries.
        """

    @abc.abstractmethod
    async def insert_message(self, message: ConversationMessage) -> InsertedMessageRef:
        """Insert one turn and return its id plus the SERVER-ASSIGNED ``turn_index``.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle. MUST be called AFTER the
        parent exists in this same transaction — the three-column foreign key
        requires it.

        ``turn_index`` is computed inside the statement with
        ``COALESCE(MAX(m.turn_index) + 1, 0)``. The aggregate is load-bearing:
        it makes the source ``SELECT`` yield exactly one row even when the
        conversation has no turns yet, and without it an ``INSERT ... SELECT``
        with no matching rows would be a SILENT no-op (200, an empty message id,
        and no turn stored).

        Raises:
            ConversationTurnConflictError: SQLSTATE 23505 on
                ``UNIQUE (conversation_id, turn_index)`` — two concurrent
                submits computed the same index. The caller maps it to 409.
            ConversationVanishedError: SQLSTATE 23503 on the composite FK —
                the parent conversation was hard-deleted between the
                caller's own existence probe and this INSERT
                (conversation-hard-delete design D3). ``/query`` MUST NOT
                catch this inline; it maps to 410 Gone via a dedicated
                app-level handler (see the exception's own docstring).
        """

    @abc.abstractmethod
    async def touch(self, conversation_id: str) -> bool:
        """Bump the parent's ``updated_at`` so the activity list re-orders.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        WHY THIS EXISTS AT ALL: an INSERT into ``conversation_messages`` does
        NOT fire the ``BEFORE UPDATE`` trigger on ``conversations``, so without
        this statement a new turn produces no trigger event and the list never
        re-orders by activity. The trigger recomputes the same value and
        ``pg_trigger_depth() = 0`` keeps it idempotent.

        Call it LAST in the write block, and only when the conversation already
        existed: for a brand-new conversation the INSERT already set
        ``updated_at`` to the transaction timestamp, so this would rewrite the
        identical value and produce nothing but a dead tuple.

        Returns:
            ``True`` when a row matched. ``False`` is UNREACHABLE by
            construction — the three-column foreign key guarantees a parent with
            our own ``(id, org_id, owner_user_id)``, and that tuple is visible under
            our own policy — so the caller MUST treat it as an assertion, not a
            control-flow branch. If it ever happens, an invariant is broken and
            it must fail loudly rather than degrade.
        """

    @abc.abstractmethod
    async def list_own(
        self, *, project_id: str | None, limit: int, readable: tuple[str, ...]
    ) -> tuple[ConversationSummary, ...]:
        """Return the caller's own conversations, most recent activity first.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        THE READER'S ``readable`` SET (consulta-multi-area-coleccion D8)
        ----------------------------------------------------------------
        ``readable`` is the reader's CURRENT readable collection set —
        ``authorized.profile.collection_ids``, the same set General would
        resolve — re-evaluated on every read and never cached. A turn is
        visible iff its ``source_collection_ids`` is NOT NULL and contained in
        it (``'{}'``, a turn without citations, is always visible). It applies
        to own AND received conversations alike. Keyword-only and without a
        default: a forgotten set would silently hide every cited turn.

        ``readable`` decides each row's ``access_state`` and NOTHING else: it
        is not a filter, and a blocked conversation stays in the list.

        THE AXIS IS THE PERSON, WITH NO PARTITION AT ALL
        (``conversation-endpoints``
        §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad).
        The listing MUST contain every conversation whose ``owner_user_id`` is
        the caller, WHATEVER its scope: a selection of one or several areas,
        General, grouped into a personal project, or blocked by the reader's
        current access.

        THE COLLECTION FILTER WAS RETIRED, AND NOTHING REPLACED IT (A3.4). It
        used to be a second keyword parameter here and the whole body of
        ``GET /projects/{project_id}/conversations``, the route A3 retired.
        Two reasons, and the
        first is enough: ``/query`` is the only caller of
        ``insert_conversation`` and writes no ``collection_id``, so the filter
        could only ever hit LEGACY rows -- an axis ageing towards zero. And no
        screen in the corpus is organized by sensitivity folder, nor by area,
        so replacing it with an area filter would swap an inert axis for
        another one with a new name.

        THE PERSONAL PROJECT IS THE ONLY FILTER
        ----------------------------------------
        ``project_id=None`` MUST NOT restrict by project; a value MUST return
        only the conversations grouped in it.

        It is KEYWORD-ONLY and has no default: a default would let a call site
        forget the axis while still compiling, and the difference between
        "every conversation of this person" and "only this project's" would be
        invisible at the call site.

        It is not an authorization axis: every reachable row is already bounded
        by ``owner_user_id``, so a foreign project can only ever return nothing
        -- an empty list, never a 403 and never a foreign row.

        A present ``project_id`` is what makes
        ``ix_conversations_project_activity`` -- partial on
        ``project_id IS NOT NULL``, ADDED by this same change -- walkable.
        Without this filter that index is inert structure, which this repo
        already registered as a defect once.

        There is deliberately NO "ungrouped" filter mode. Conversations leaving
        a project return to the unfiltered history, which is what UC-P3 and
        UC-P4 ask for; no requirement asks for a third mode.

        Ordered by ``updated_at DESC`` — the tuple the
        ``(org_id, owner_user_id, updated_at DESC)`` index exists for.
        Never returns entities, and never a row of another person or another
        organization: that is enforced by the policy, not by the WHERE clause
        alone.
        """

    @abc.abstractmethod
    async def get_own_detail(
        self, conversation_id: str, limit: int, before: int | None, *, readable: tuple[str, ...]
    ) -> ConversationDetail | None:
        """Return one page of the caller's own conversation, turns in ASC order.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        THE READER'S ``readable`` SET (consulta-multi-area-coleccion D8)
        ----------------------------------------------------------------
        ``readable`` is the reader's CURRENT readable collection set —
        ``authorized.profile.collection_ids``, the same set General would
        resolve — re-evaluated on every read and never cached. A turn is
        visible iff its ``source_collection_ids`` is NOT NULL and contained in
        it (``'{}'``, a turn without citations, is always visible). It applies
        to own AND received conversations alike. Keyword-only and without a
        default: a forgotten set would silently hide every cited turn.

        A hidden turn is a marker in its own place (``ConversationTurn.hidden``)
        and ``access_state`` counts EVERY turn, not the page. A conversation
        with no visible turn is still returned (``"blocked"``), never ``None``.

        Raises:
            ScopeRevokedError: the stored scope cannot be built (a selection
                with no entries, a General with entries) — fail closed, the
                same mapping as ``find_own``.

        ``before`` is an EXCLUSIVE ``turn_index`` cursor: the page contains
        turns strictly below it, which is how a client walks backwards through a
        long thread.

        Returns ``None`` when there is no such visible conversation — unknown
        and foreign are indistinguishable on purpose, and both are a 404.
        """

    @abc.abstractmethod
    async def rename(
        self, conversation_id: str, title: str, *, readable: tuple[str, ...]
    ) -> ConversationSummary | None:
        """Rename the caller's own conversation and return its refreshed summary.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        The summary is the LISTING projection, so it carries ``access_state``
        too, computed against ``readable`` exactly as ``list_own`` does.

        DECLARED CONSEQUENCE: this UPDATE fires the ``updated_at`` trigger, so
        renaming a conversation moves it to the top of the activity-ordered
        list. Accepted deliberately — suppressing it would mean disabling the
        trigger for this one statement, which is precisely the "every writer has
        to remember" failure mode a trigger exists to prevent.

        Returns ``None`` when no visible row matched, which the caller maps to
        404.
        """

    @abc.abstractmethod
    async def find_own_for_share(self, conversation_id: str) -> ConversationShareSource | None:
        """Resolve the caller's own conversation for a share, WITH its whole declared scope.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        SEPARATE FROM ``find_own`` BECAUSE THE SHARE PATH NEEDS THE FIELDS THE
        COPY REPRODUCES. ``find_own`` deliberately projects only ``id`` — the hot
        path has no use for anything else, and a projection without a field
        cannot filter on it wrongly. The share path needs the ``title`` (copied
        verbatim) plus the three columns that make up the row's declared scope:
        ``collection_id`` (legacy) and the ``(scope_kind, area_id)`` pair. See
        ``ConversationShareSource`` for why none of them may come from the path
        or from a column default.

        SEPARATE FROM ``share_as_copy`` BECAUSE THE AUTHORIZATION DECISION SITS
        BETWEEN THEM. The Area+Nivel check is a composition-root concern and it
        MUST run — and reject — before anything is written. It cannot run inside
        the adapter.

        Returns ``None`` for unknown and for somebody else's, indistinguishably;
        the caller answers 404 for both, never 403.
        """

    @abc.abstractmethod
    async def share_as_copy(
        self,
        source: ConversationShareSource,
        org_id: str,
        sharer_user_id: str,
        recipient_user_id: str,
    ) -> ConversationRef:
        """Copy the caller's own conversation into a new one owned by ``recipient_user_id``.

        Runs inside an already-open transaction whose tenant GUCs the CALLER
        already set for the SHARER (``set_tenant_guc``, before this method is
        ever invoked) — the caller owns the transaction lifecycle, same
        contract as every other method on this port.

        THE CALLER MUST HAVE ALREADY VERIFIED THE RECIPIENT'S ACCESS (design
        §7 S3b, R11) BEFORE CALLING THIS METHOD. This method does not, and
        cannot from inside a pure persistence adapter, decide whether
        ``recipient_user_id`` may receive this conversation — that is an
        authorization decision belonging to the composition root
        (``api/routers/conversations.py``), which asks it through
        ``_share_refusal``. This method's contract is "copy, having already
        been told it is allowed", never "decide whether to copy".

        THE PREDICATE IS AREA+NIVEL EQUALITY, NOT GRANT-SET MEMBERSHIP, AND
        THIS PARAGRAPH USED TO SAY OTHERWISE. It named
        ``application.services.permission_resolution.resolve_effective_grants``
        as the authority and described the question as "does the recipient's
        effective grant set include ``project_id``". Both halves are dead. The
        module was DELETED in 2b.4 — pointing an implementer at an import that
        does not resolve is worse than pointing at nothing — and the resolver
        that replaced it is
        ``application.services.access_resolution.resolve_access``. The
        collection question itself was then retired as UNREACHABLE: two
        subjects matching exactly on (Area, Nivel) resolve to the SAME
        ``area_levels`` row (``UNIQUE (org_id, area_id, level_number)``), and
        ``level_area_access`` is keyed by ``subject_level_id``, so their grant
        sets are identical by construction. ``_share_refusal``'s own docstring
        carries that argument in full; do not re-derive it here.

        TWO-GUC-PHASE TRANSACTION, AND WHY AN ``INSERT ... SELECT`` CANNOT DO
        THIS IN ONE STATEMENT: ``conversations``/``conversation_messages`` are
        isolated per person via ``WITH CHECK`` comparing ``owner_user_id``
        against ``app.current_user_id`` (``20260820_0001_f7a8b9c0d1e2``).
        Writing a row owned by ``recipient_user_id`` while the GUC still holds
        the sharer's id fails that check with SQLSTATE 42501. A single
        ``INSERT ... SELECT`` would need to READ the source rows (owned by the
        sharer, requires the sharer's GUC) and WRITE rows owned by the
        recipient (requires the recipient's GUC) in ONE statement — no single
        GUC value satisfies both halves. This method therefore:

        1. READS every existing turn under the GUC the CALLER already set
           (the sharer's) — an ordinary read of the caller's own data, already
           permitted by the existing policy. The HEADER is NOT re-read here: it
           arrives in ``source``, already resolved by ``find_own_for_share``, so
           the collection the copy lands in and the collection the recipient was
           checked against are the SAME value and cannot drift apart.
        2. Re-issues ``set_config('app.current_user_id', recipient_user_id,
           true)`` — transaction-LOCAL (``is_local=true``, the same discipline
           ``set_tenant_guc`` uses), so it resets automatically at
           COMMIT/ROLLBACK and nothing leaks onto the next request on a
           pooled connection.
        3. INSERTs the new conversation and its turns with explicit VALUES,
           now satisfied by the just-switched GUC.

        Any statement issued through THIS connection AFTER this method
        returns runs under the RECIPIENT's GUC for the rest of the
        transaction — callers MUST NOT rely on the sharer's identity being
        active again until the transaction commits or rolls back.

        ``turn_index`` IS PRESERVED VERBATIM, NEVER RECOMPUTED (R12): the
        source turns are read into Python during step 1 and each is
        INSERTed with its OWN ``turn_index`` value carried explicitly. This
        deliberately does NOT reuse the normal writer's
        ``COALESCE(MAX(turn_index) + 1, 0)`` — reusing it would renumber the
        copy from whatever order the turns happen to be inserted in,
        decoupling each turn_index from the CONTENT it originally paired
        with, and would break the cursor pagination (``turn_index <
        :before``) that assumes the sequence means something.

        ``title`` is copied VERBATIM, with NO prefix — see
        ``RenameConversationRequest.title``'s own docstring for why a
        prefix would make sharing a near-limit-length title fail with a
        422 the server itself would have caused.

        Args:
            source: the SHARER's conversation as resolved by
                ``find_own_for_share`` — its canonical id, its title, and the
                collection THE ROW lives in. The copy is created in
                ``source.collection_id``, never in the collection named by the
                request path; see ``ConversationShareSource`` for the
                sensitivity downgrade that substitution opens.
            org_id: the organization both sharer and recipient belong to.
                Passed explicitly (never read back from the GUC), same
                convention as ``insert_conversation``.
            sharer_user_id: becomes the copy's ``shared_by_user_id``.
            recipient_user_id: becomes the copy's ``owner_user_id`` — and,
                after step 2 above, the GUC's value for the remainder of this
                transaction.

        Returns:
            A ``ConversationRef`` carrying only the NEW copy's id. There is no
            ``None`` branch any more: visibility was decided by
            ``find_own_for_share`` before the authorization check, and this
            method is only reached once that read matched inside this same
            still-open transaction.
        """

    @abc.abstractmethod
    async def list_history(
        self, conversation_id: str, limit: int, *, readable: tuple[str, ...]
    ) -> tuple[ConversationHistoryTurn, ...]:
        """Return the last ``limit`` VISIBLE, ANSWERED turns of the caller's conversation.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        ONE statement carries membership (``conversation_id``), ``answer IS NOT
        NULL`` and the SAME visibility predicate the detail read uses (D8,
        ``readable`` = ``authorized.profile.collection_ids``, never the
        retrieval set) -- all of them BEFORE the ``LIMIT``, so the result is the
        last N visible turns, not the last N turns filtered afterwards. A hidden
        or failed turn MUST NOT reach a rewrite or a generator prompt.

        Ordered by ``turn_index`` ASCENDING (oldest first, as a multi-turn
        prompt reads). Ownership is RLS: another owner's conversation yields
        ``()``, indistinguishable from an empty thread. ``readable`` is
        keyword-only and without a default, for the same reason as on
        ``get_own_detail``.
        """

    @abc.abstractmethod
    async def set_feedback(
        self,
        conversation_id: str,
        message_id: str,
        *,
        value: str | None,
        comment: str | None,
        readable: tuple[str, ...],
    ) -> RecordedFeedback | None:
        """Write (or clear, with ``value=None``) the owner's vote on one turn.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        ONE ``UPDATE`` whose WHERE carries the identity (``id`` AND
        ``conversation_id``), the SAME visibility predicate as the detail read
        (D8, against ``readable`` = ``authorized.profile.collection_ids``) and
        ``answer IS NOT NULL``. Ownership is RLS. Zero rows -- hidden, foreign,
        unknown, of another conversation, or failed -- returns ``None``, and
        the caller answers ONE indistinguishable 404 for all of them; nothing
        is written in any of those cases.

        It writes the three feedback columns and nothing else -- the app role
        holds UPDATE on exactly those (migration ``b7c8d9e0f1a2``) -- and it
        MUST NOT touch ``conversations``: voting is not activity, so there is
        no ``touch`` and the sidebar order does not move. ``value``/``comment``
        arrive already validated (comment only with ``"down"``, 1..1000
        chars); the database CHECKs hold the same invariant underneath.
        """

    @abc.abstractmethod
    async def delete_own(self, conversation_id: str) -> DeletedConversationRef | None:
        """Hard-delete the caller's own conversation and every one of its turns.

        Runs inside an already-open transaction with the tenant GUCs already
        set; the caller owns the transaction lifecycle.

        THREE ORDERED STATEMENTS, GATED (design D1/D2): a ``SELECT ... FOR
        UPDATE`` on ``conversations`` identifying the row by ``id``, bounded by
        the policy's two axes (``org_id`` and ``owner_user_id``), MUST run and
        MUST match BEFORE either delete. Never ``ON DELETE CASCADE``: the child
        FK is ``NO ACTION`` on purpose, so a parent delete that skipped the
        child statement fails loudly (23503) instead of orphaning turns
        silently.

        THE TWO HALVES MUST CARRY THE SAME IDENTITY PREDICATE, and that symmetry
        is the property that REPLACES the retired collection axis (PR3c). The
        data-loss bug this gate exists to prevent was never "the gate lacks an
        axis" — it was the MISMATCH. ``conversation_messages`` has no collection
        column and cannot acquire one, so a gate that filtered by collection sat
        above a child delete that could not: with a wrong collection the turns
        were destroyed, the parent matched nothing, the destruction committed,
        and the caller was told 404. Removing the axis from BOTH halves
        eliminates the mismatch instead of reintroducing it.

        Returns ``None`` when the gate matches no row — unknown, already
        deleted, or belonging to somebody else — and in every one of those cases
        NO delete statement is issued. The caller maps ``None`` to 404, never
        403, for the same existence-oracle reason every other read on this port
        does.

        Raises:
            ConversationVanishedError: SQLSTATE 23503 on the composite FK
                from the PARENT delete statement — a turn committed to this
                conversation while the delete was in progress (design D3's
                mirror case). The caller maps it to 409, retryable. Expected
                UNREACHABLE under the gate's ``FOR UPDATE`` lock; translated
                anyway rather than surfacing as a paged 500.
        """
