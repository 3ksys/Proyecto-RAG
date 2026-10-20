"""SQLAlchemy implementation of ``ConversationRepositoryPort`` (design Decision 9).

This module is INFRA-ONLY. It imports ``sqlalchemy``. It MUST NOT be imported
from ``domain/``, ``application/``, ``ports/`` or ``rag/``.

THIS IS WHERE THE CONNECTION TYPE LIVES, AND THAT IS NOT AN OVERSIGHT IN THE
PORT
------------------------------------------------------------------------------
``ports/conversation_repository_port.py`` names no connection type at all,
because ``mobeats_kb.ports`` may not import ``sqlalchemy`` and — measured, not
assumed — an ``if TYPE_CHECKING:`` guard does NOT hide the import from
import-linter (``include_external_packages = true`` with
``exclude_type_checking_imports`` undeclared, so it defaults to ``False``). The
port owes the reader the LIFECYCLE contract; this file owes it the type. Same
split as ``SourceRepositoryPort`` / ``SQLASourceRepository``.

THE LIFECYCLE CONTRACT, RESTATED BECAUSE THIS IS THE FILE THAT COULD BREAK IT
----------------------------------------------------------------------------
Every method runs inside a transaction the CALLER opened, on a connection whose
two tenant GUCs (``app.current_org_id``, ``app.current_user_id``) the CALLER
already set. This class never commits,
never rolls back, and never sets a GUC. Instances are built PER REQUEST from
``await session.connection()`` — never cached, because the object holds one live
transaction's connection.

SIXTEEN MODULE-LEVEL STATEMENTS, AND NO DECLARATIVE MODELS
----------------------------------------------------------
``env.py`` keeps ``target_metadata = None``: this change adds zero ORM models,
so autogenerate stays impossible and every DDL change stays an explicit
migration. The statements are module constants (not inline strings) so the
integration suite can import and assert over the SQL that actually ships —
``test_list_sources_rls.py`` records what happens when a test keeps its own copy
of a query instead: the copy stops covering the shipped SQL and nobody notices.
The count grew from eight to eleven with ``delete_own()``
(conversation-hard-delete): a gate, a child delete, and a parent delete — see
the section below on why the gate exists at all. It grew again to SIXTEEN with
``share_as_copy()`` (identity-authz-and-areas, design §7 S3b): a header read, an
all-turns read, the GUC-switch statement, and the two copy INSERTs — see
``share_as_copy``'s own docstring and the port's for the two-GUC-phase
reasoning.

THIS HEADING SAID FIFTEEN WHILE ITS OWN INCREMENTS SAID SIXTEEN: 8 + 3 = 11 and
11 + 5 = 16, and there are 16 ``sa.text`` constants between
``_FIND_OWN_CONVERSATION_SQL`` and ``_INSERT_SHARED_TURN_SQL``. Only the number
was wrong. The ARGUMENT of this section is ``target_metadata = None`` plus
"module constants, not inline strings, so the integration suite can assert over
the SQL that ships", and neither half depends on how many there are — so it
survives the correction intact. The count is here to be RECOUNTED, which is the
only reason a number in a docstring earns its keep.

THE SCOPE LIVES IN ``conversation_scope_entries`` SINCE ``a6b7c8d9e0f1``
------------------------------------------------------------------------------
consulta-multi-area-coleccion (design D7) DROPPED ``conversations.area_id`` and
``conversations.collection_id``. A conversation's scope is ``scope_kind``
(``'general'`` | ``'selection'``) on the row plus, for a selection, one entry
row per area in ``conversation_scope_entries`` (``position``, ``area_id``,
``sensitivities`` — ``NULL`` = the whole area). Three statements joined the
module for it — ``_LIST_SCOPE_ENTRIES_SQL``, ``_INSERT_SCOPE_ENTRIES_SQL`` and
``_DELETE_SCOPE_ENTRIES_SQL`` — so the count above is NINETEEN (TWENTY-ONE
since streaming-e-hilo-de-conversacion added ``_LIST_HISTORY_SQL`` and
``_SET_FEEDBACK_SQL``). No statement
names ``collection_id`` any more; the two sections below are the history of a
column that no longer exists and are kept because the identity argument they
make (``id`` alone, the two delete halves equal) still holds.

The read paths build the domain ``ConversationScope`` through
``_scope_from_persisted``, which turns a stored shape the domain cannot build
(a selection with no entries, a General with entries) into
``ScopeRevokedError``: fail CLOSED as a typed 403, never a 500 and never a
General fallback, which would WIDEN. The detail and listing projections carry
every entry with its resolved ``area_name`` (units 2.9/2.10, design D9/D10).

EVERY READ RE-EVALUATES THE READER'S CURRENT ACCESS (design D8)
------------------------------------------------------------------------------
The detail page, the detail header and the listing bind ``:readable`` — the
reader's CURRENT readable collection set — and evaluate each turn with
``_visible_turn``: visible iff ``source_collection_ids`` is NOT NULL and
contained in it. A hidden turn's six content columns are nulled by a ``CASE``
in the statement itself, so the content never leaves the database; the
counts behind ``access_state`` cover EVERY turn, not the page. This is a
repository filter and not RLS on purpose: hiding rows by policy would break
the hard delete (the turn DELETE would not see them) and the share copy.

THE COLUMN WAS ``collection_id``; SO WAS THE PYTHON FIELD, AS OF ADR-040 PR3a
------------------------------------------------------------------------------
Migration ``a4b5c6d7e8f9`` renamed the content grouper ``projects`` to
``collections`` and, with it, ``conversations.project_id`` to
``conversations.collection_id`` — so wherever a statement below names the
column at all, it names ``collection_id``, because that is what the database
calls it. Since A3 only THREE statements do: ``_INSERT_CONVERSATION_SQL``,
``_INSERT_SHARED_CONVERSATION_SQL`` and ``_FIND_OWN_FOR_SHARE_SQL``, and none
of the three READS it as a filter — two write the membership column, and the
third projects it so the copy can be faithful to the source row.

**UPDATE (ADR-040 rename-restante, PR3a — this is the change the paragraph
below used to defer to)**: ``Conversation.collection_id`` (the domain entity
field, renamed from ``project_id`` together with the ROUTE in this same PR)
is what ``insert_conversation`` now reads — see ``conversation.collection_id``
in ``insert_conversation``'s bind dictionary. The parameter, the route
(``/projects/{project_id}`` -> ``/collections/{collection_id}``, task 3.3) and
this repository's own read of the entity field moved TOGETHER, exactly as the
paragraph below always said they had to. What did NOT move in this PR, and
remains deliberately out of its enumerated scope: the personal-grouper
``project_id`` this module's docstring discusses below (``conversations.project_id``,
a DIFFERENT, real, live column — see "AND NOW THERE IS A SECOND project_id" further
down) — that one is the PERSONAL axis and this PR does not touch it.

This IS a name that no longer describes what it holds, and the repo rule is to
fix that in the revision that changes the meaning. PR4 introduced a REAL
``projects`` table (the personal grouper) before this rename was resolved;
ADR-040 rename-restante PR3a is the revision that renames the entity field,
the port's Python-side naming and the route TOGETHER, closing the gap this
paragraph used to describe as open.

THE IDENTITY OF A CONVERSATION IS ``id``, AND THE COLLECTION IS NOT AN AXIS
------------------------------------------------------------------------------
Every statement below that identifies ONE conversation row does it by ``id``
alone, bounded by the policy's two axes (``org_id`` and ``owner_user_id``, via
``tenant_owner_isolation_conversations``). Seven statements changed in PR3c:
``_FIND_OWN_CONVERSATION_SQL``, ``_TOUCH_CONVERSATION_SQL``,
``_GET_CONVERSATION_SQL``, ``_RENAME_CONVERSATION_SQL``, ``_DELETE_GATE_SQL``,
``_DELETE_CONVERSATION_SQL`` and ``_FIND_OWN_FOR_SHARE_SQL``.

WHY IT HAD TO GO, and this is not a simplification: a conversation in GENERAL
mode has ``collection_id IS NULL``, and in SQL ``collection_id = :cid`` against
NULL evaluates to NULL — never true. So the pair ``(id, collection_id)`` made a
General conversation unreadable, uncontinuable, unrenamable, undeletable and
unshareable BY ITS OWN OWNER, while creation kept working. A structure that lies
in exactly that direction is the worst kind: the happy path is green.

THE STATEMENTS THAT KEEP ``collection_id`` DO NOT IDENTIFY AND DO NOT FILTER.
The two INSERTs (``_INSERT_CONVERSATION_SQL``, ``_INSERT_SHARED_CONVERSATION_SQL``)
WRITE the membership column; ``_FIND_OWN_FOR_SHARE_SQL`` PROJECTS it so the copy
lands where the source row lives. ``_LIST_CONVERSATIONS_SQL`` used to FILTER by
it and no longer does — A3.4 retired that filter without replacement, because
``/query`` writes no ``collection_id`` and the predicate could therefore only
ever hit legacy rows. ``_LIST_TURNS_SQL`` never had the column at all.

AND NOW THERE IS A SECOND ``project_id``, WHICH IS A REAL COLUMN AGAIN — READ
THIS BEFORE TOUCHING ANY BIND DICTIONARY
------------------------------------------------------------------------------
The section above warned that PR4 would introduce a REAL ``projects`` table.
It did (``personal_projects``, migration ``e8f9a0b1c2d3``), and
``conversations.project_id`` is now the PERSONAL grouper — not the old content
grouper that got renamed to ``collection_id``. So inside this module the name
``project_id`` has TWO live meanings and they are one keyword argument apart:

* the PYTHON PARAMETER ``project_id`` in the ENTITY-driven INSERT path is still
  the content grouper, i.e. a COLLECTION, and it binds
  ``{"collection_id": ...}``;
* the BIND ``:project_id`` in ``_LIST_CONVERSATIONS_SQL`` and the COLUMN
  ``c.project_id`` are the PERSONAL project.

A3 narrowed that collision rather than widening it: ``list_own`` used to take
BOTH as keyword-only arguments one position apart, and now takes only the
PERSONAL one. The remaining mitigation is still mechanical, not vigilance — the
single parameter is keyword-only with no default, so a forgotten one cannot
silently mean "unfiltered". Renaming the path segment and the Python parameter
to ``collection_*`` remains the real fix and is still Decisión 5.

THE COLLECTION HAS NO SAY OVER A CONVERSATION ROUTE AT ALL (A3). PR3c had taken
it out of the WHERE clause while the ROUTE still demanded membership, and
declared the consequence: an owner could reach their own conversation through
the path of any collection they belonged to. Read the other way, that check
excluded nobody with ONE collection and excluded ENTIRELY whoever had NONE —
the legally-provisioned Miembro whose Nivel enables no folder. The five routes
therefore lost the segment as well; what bounds them is
``tenant_owner_isolation_conversations``, which is what bounded them all along.

THE PROPERTY THAT REPLACES THE AXIS: THE TWO DELETE HALVES MUST MATCH
------------------------------------------------------------------------------
``conversation_messages`` has NO ``collection_id`` column — it inherits the
collection through its parent, and the three-column foreign key
``(conversation_id, org_id, owner_user_id)`` is what closes both isolation axes
at once (foreign-key validation is NOT subject to RLS). That absence is
deliberate, and it is ALSO the reason the gate must not filter by collection.

The data-loss bug design D2 exists to prevent was never "the gate lacks an axis"
— it was the MISMATCH between the two halves. A gate filtering ``collection_id``
above a child delete that CANNOT filter it means: with a wrong collection the
turns are destroyed, the parent matches nothing, the destruction commits, and the
caller is told 404. Turns gone, caller informed that nothing happened. Removing
the axis from BOTH halves ELIMINATES that shape instead of reintroducing it — the
gate matches, both DELETEs run on the same row, and the 204 is truthful.

So the normative invariant is an EQUALITY, not a count of axes: the gate and the
parent delete MUST carry exactly the same identity predicate. Returning
``collection_id`` to the gate without returning it to the parent delete —
impossible in the child — recreates the bug. Guarded textually by
``test_delete_gate_and_parent_delete_share_the_same_identity_predicate``, because
a behavioural test can only observe the two halves TOGETHER and therefore cannot
see a disagreement its own fixture does not happen to reach.

EVERY PARAMETER IN THE ``INSERT ... SELECT`` CARRIES AN EXPLICIT CAST
--------------------------------------------------------------------
Unlike a plain ``INSERT ... VALUES`` — where PostgreSQL resolves an untyped
parameter from the target column, which is why ``SQLASourceRepository.insert``
needs no casts — parameter types inside the SELECT of an ``INSERT ... SELECT``
are resolved while analysing the SELECT, before the target columns are in play.
An unresolved parameter there is a parse-time error, not a wrong answer, so the
casts are written out rather than relied upon.
"""

from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.rbac import ScopeRevokedError
from mobeats_kb.domain.exceptions import ValidationError
from mobeats_kb.domain.value_objects.scope import ConversationScope
from mobeats_kb.ports.conversation_repository_port import (
    ConversationDetail,
    ConversationHistoryTurn,
    ConversationLockTimeoutError,
    ConversationRef,
    ConversationRepositoryPort,
    ConversationScopeEntryView,
    ConversationShareSource,
    ConversationSummary,
    ConversationTurn,
    ConversationTurnConflictError,
    ConversationVanishedError,
    DeletedConversationRef,
    InsertedMessageRef,
    RecordedFeedback,
    TurnFeedback,
)


def _scope_from_persisted(
    conversation_id: str, kind: object, entry_rows: Sequence[Any]
) -> ConversationScope:
    """Build the domain scope of a STORED row, failing CLOSED on a shape it cannot build.

    ``entry_rows`` are ``(area_id, sensitivities)`` pairs in ``position`` order,
    exactly as ``_LIST_SCOPE_ENTRIES_SQL`` returns them. ``from_wire`` is the
    one constructor that validates every shape (kind, entries, folder
    literals), so a row that slipped past the database's CHECKs surfaces here.

    A selection with ZERO entries — the shape the domain refuses and no CHECK
    can forbid (the constraint trigger was discarded, design D7) — or a General
    WITH entries is mapped to ``ScopeRevokedError``: a typed 403 with nothing
    retrieved, generated or written (``conversation-persistence``: "un lector
    que encuentre una seleccion sin entradas MUST fallar cerrado"). Not a 500,
    and NEVER a fallback to General, which would widen the scope.
    """
    try:
        return ConversationScope.from_wire(
            kind=kind,
            entries=[
                {
                    "area_id": str(row[0]),
                    "sensitivities": list(row[1]) if row[1] is not None else None,
                }
                for row in entry_rows
            ],
        )
    except ValidationError as exc:
        raise ScopeRevokedError(
            f"conversation {conversation_id} has a persisted scope that cannot be built "
            f"(scope_kind={kind!r}, {len(entry_rows)} entries); refusing instead of guessing."
        ) from exc


#: The three values of ``access_state`` (design D8).
_ACCESS_OK = "ok"
_ACCESS_PARTIAL = "partial"
_ACCESS_BLOCKED = "blocked"


def _access_state(*, turn_count: int, visible_count: int) -> str:
    """``ok`` | ``partial`` | ``blocked`` from the counts over EVERY turn (D8).

    ``blocked`` needs at least one turn and none visible; a conversation with
    no turns hides nothing and is ``ok``.
    """
    if visible_count >= turn_count:
        return _ACCESS_OK
    if visible_count == 0:
        return _ACCESS_BLOCKED
    return _ACCESS_PARTIAL


def _entry_view(
    area_id: object, sensitivities: Any, area_name: object
) -> ConversationScopeEntryView:
    """One resolved entry, from a row or from one element of the aggregated jsonb."""
    return ConversationScopeEntryView(
        area_id=str(area_id),
        area_name=str(area_name),
        sensitivities=None if sensitivities is None else tuple(str(v) for v in sensitivities),
    )


def _entry_views_from_json(raw: Any) -> tuple[ConversationScopeEntryView, ...]:
    """The ``scope_entries`` jsonb array of a listing row, in ``position`` order.

    The dialect's jsonb codec hands back Python objects; a ``str`` is accepted
    too so a codec change cannot turn every label into a crash.
    """
    items = json.loads(raw) if isinstance(raw, str) else (raw or [])
    return tuple(
        _entry_view(item["area_id"], item["sensitivities"], item["area_name"]) for item in items
    )


def _visible_turn(table: str) -> str:
    """The visibility predicate of ONE turn against the bound ``:readable`` set (D8).

    ``source_collection_ids IS NOT NULL``: an uncertain legacy turn (Q2) is
    hidden for EVERY reader — NULL never defaults to visible. ``<@`` is
    CONTAINMENT, not overlap: every cited collection must be readable now. A
    turn without citations (``'{}'``) is contained in any set, the empty one
    included. ``:readable`` is ``authorized.profile.collection_ids``.
    """
    return (
        f"({table}.source_collection_ids IS NOT NULL "
        f"AND {table}.source_collection_ids <@ CAST(:readable AS uuid[]))"
    )


def _scope_entries_json(conversation: str) -> str:
    """A correlated scalar subquery: the conversation's entries as ONE jsonb array (D9).

    In ``position`` order, each with its ``area_name`` resolved from ``areas``
    on every read (a rename shows on the next read, with no backfill), and
    ``'[]'`` — never NULL, never a dropped row — for a General conversation.
    Scalar, so it hangs off the plan as a ``SubPlan`` evaluated only for the
    rows that survive the ``LIMIT``. Joined on ``(id, org_id)``, belt-and-braces
    with the composite FK.
    """
    return (
        "(SELECT COALESCE(jsonb_agg(jsonb_build_object("  # noqa: S608 - only module constants are interpolated
        "'area_id', e.area_id::text, 'area_name', a.name, 'sensitivities', e.sensitivities"
        ") ORDER BY e.position), '[]'::jsonb) "
        "FROM conversation_scope_entries e "
        "JOIN areas a ON a.id = e.area_id AND a.org_id = e.org_id "
        f"WHERE e.conversation_id = {conversation}.id)"
    )


def _visible_turn_count(conversation: str) -> str:
    """A correlated scalar subquery: how many of the conversation's turns are visible."""
    return (
        "(SELECT count(*) FROM conversation_messages m "  # noqa: S608 - only module constants are interpolated
        f"WHERE m.conversation_id = {conversation}.id AND {_visible_turn('m')})"
    )


def _summary_from_row(row: Any) -> ConversationSummary:
    """One listing/rename row — the two share the projection, so they share this.

    ``message_count`` counts EVERY turn (hidden ones included: a blocked
    conversation keeps its count) and ``visible_count`` only feeds
    ``access_state``; it is not projected.
    """
    message_count = int(row[3])
    return ConversationSummary(
        id=str(row[0]),
        title=row[1],
        updated_at=row[2],
        message_count=message_count,
        project_id=row[4],
        scope_kind=row[5],
        scope_entries=_entry_views_from_json(row[6]),
        access_state=_access_state(turn_count=message_count, visible_count=int(row[7])),
    )


if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncConnection

    from mobeats_kb.domain.entities.conversation import Conversation, ConversationMessage

# 23505 = unique_violation — the SQLSTATE PostgreSQL raises when two concurrent
# submits computed the same ``turn_index`` and the second one hits
# ``UNIQUE (conversation_id, turn_index)``. Translated below, exactly as
# ``source_repository.py`` translates 55P03: a double click should surface as a
# 409, not as a 500 with a traceback.
_UNIQUE_VIOLATION_SQLSTATE = "23505"

# 23503 = foreign_key_violation (conversation-hard-delete, design D3). Raised
# by TWO different statements, in TWO different directions, and translated to
# the SAME exception class either way (see ConversationVanishedError's own
# docstring for why one class serves both):
#   - _INSERT_MESSAGE_SQL: the parent was hard-deleted between /query's
#     find_own probe and this INSERT.
#   - _DELETE_CONVERSATION_SQL: a child re-appeared (a turn committed) between
#     the gate's FOR UPDATE match and this statement — expected unreachable
#     under the gate, translated anyway.
_FK_VIOLATION_SQLSTATE = "23503"

# ---------------------------------------------------------------------------
# The sixteen statements
# ---------------------------------------------------------------------------

# The hot path's existence/ownership probe. A plain SELECT with NO ``FOR
# UPDATE``: there is no read-modify-write to protect (``turn_index`` is computed
# in SQL and a constraint enforces its uniqueness), and a row lock taken here
# would be held for the whole 5-30 s generation that follows it.
#
# ``id::text`` is RETURNING-equivalent for a read: the id handed back is the one
# read off the matched row, never the caller's raw string. asyncpg normalizes a
# UUID client-side before comparing (upper case and missing hyphens both match),
# so a non-canonical spelling of a real id DOES match the row — and anything
# derived downstream from that raw string would then be built from a spelling
# that never existed in the database. Same RISK-001 correction as
# ``DeletedSourceRef.id``.
#
# ``scope_kind`` joins the projection (design D3, step 4c): a follow-up is
# re-authorized against the ROW's persisted scope, and its entries come from
# ``_LIST_SCOPE_ENTRIES_SQL`` right after — bound by the canonical id read here.
_FIND_OWN_CONVERSATION_SQL = sa.text(
    "SELECT id::text AS id, scope_kind FROM conversations WHERE id = :conversation_id"
)

# The entries of ONE conversation, in the order the selection was sent (design
# D7). A separate statement rather than a correlated aggregate in the header
# reads: the header's first WHERE stays the identity predicate the identity
# guards read, and the rows come back as plain ``(area_id, sensitivities,
# area_name)`` triples with no JSON round-trip. Subject to the entry table's
# two-axis policy, so a foreign conversation's entries are invisible exactly
# like its row.
#
# ``area_name`` joined the projection for the detail's ``scope.entries`` (unit
# 2.9, D10): resolved on every read, never persisted. The JOIN cannot drop an
# entry the composite FK guarantees; and if one ever went missing the scope
# would only NARROW (or, with none left, fail closed in ``_scope_from_persisted``),
# never widen. ``find_own`` and the share read ignore the third column.
_LIST_SCOPE_ENTRIES_SQL = sa.text(
    "SELECT conversation_scope_entries.area_id::text AS area_id, sensitivities, "
    "a.name AS area_name "
    "FROM conversation_scope_entries "
    "JOIN areas a ON a.id = conversation_scope_entries.area_id "
    "AND a.org_id = conversation_scope_entries.org_id "
    "WHERE conversation_id = :conversation_id "
    "ORDER BY position"
)

# ``created_at``/``updated_at`` are deliberately NOT named: both are
# DB-generated (``DEFAULT now()``). A writer that sent its own clock value would
# make the activity ordering depend on process clock skew instead of on the
# database's transaction timestamp, and ``updated_at`` is the sort key the whole
# listing relies on.
#
# The INSERT is subject to the policy's ``WITH CHECK`` on BOTH axes, so a row
# whose ``org_id`` or ``owner_user_id`` disagrees with the GUCs is refused by
# PostgreSQL rather than by a convention in this file.
#
# ``scope_kind`` IS NAMED EXPLICITLY EVEN THOUGH THE COLUMN HAS A DEFAULT (PR3c
# unidad 3.5). The column has ``DEFAULT 'general'``, so an INSERT that omitted
# it would still produce a legal row -- and that is exactly why omitting it
# would be wrong: a SELECTION would silently land as General, which is a WIDER
# scope, and nothing would say so.
#
# ``collection_id`` and ``area_id`` ARE GONE: ``a6b7c8d9e0f1`` dropped both
# columns (design D7). A selection's areas are written by
# ``_INSERT_SCOPE_ENTRIES_SQL`` right after this statement, in the same
# transaction.
_INSERT_CONVERSATION_SQL = sa.text(
    "INSERT INTO conversations "
    "(id, org_id, owner_user_id, title, scope_kind) "
    "VALUES (CAST(:id AS uuid), CAST(:org_id AS uuid), "
    "CAST(:owner_user_id AS text), CAST(:title AS text), CAST(:scope_kind AS text)) "
    "RETURNING id::text"
)

# The entries of a selection, ONE statement for all of them (design D7, "un
# INSERT ... unnest"). Three parallel arrays: positions from 0, area ids, and
# each entry's folders as a comma-joined literal list -- ``NULL`` for the whole
# area. ``string_to_array`` rebuilds the ``text[]``; the three literals contain
# no comma, and the shape CHECK refuses anything that is not one of them. A
# ragged ``text[][]`` cannot be bound, which is why the folders travel joined.
#
# ``org_id``/``owner_user_id`` are the CONVERSATION's: the two-axis
# ``WITH CHECK`` and the composite FK to the parent both refuse a mismatch.
# Shared by ``insert_conversation`` and ``share_as_copy`` -- the two writers
# the spec names -- so the copy cannot drift from the original's shape.
_INSERT_SCOPE_ENTRIES_SQL = sa.text(
    "INSERT INTO conversation_scope_entries "
    "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
    "SELECT CAST(:conversation_id AS uuid), CAST(:org_id AS uuid), "
    "CAST(:owner_user_id AS text), u.position, u.area_id, "
    "string_to_array(u.sensitivities, ',') "
    "FROM unnest(CAST(:positions AS smallint[]), CAST(:area_ids AS uuid[]), "
    "CAST(:sensitivities AS text[])) AS u(position, area_id, sensitivities)"
)

# THE MOST LOAD-BEARING STATEMENT IN THIS CHANGE.
#
# ``COALESCE(MAX(m.turn_index) + 1, 0)`` does two jobs and only one of them is
# obvious. It numbers the turn server-side (base 0), closing the race a
# Python-side ``len(turns)`` would open. AND — this is the part a green suite
# would not catch — the AGGREGATE is what makes the source SELECT yield EXACTLY
# ONE ROW when the WHERE matches nothing, i.e. for a brand-new conversation's
# first turn. Remove the aggregate and that SELECT returns zero rows, the INSERT
# becomes a SILENT NO-OP, and the endpoint answers 200 with an empty message id
# and no turn stored. ``insert_message`` below therefore treats an empty
# RETURNING as a hard failure; the two guards together are what make the trap
# detectable.
#
# The source SELECT reads ``conversation_messages`` UNDER RLS, so ``MAX`` only
# ever sees turns of this caller's own conversation — a foreign row cannot
# influence the next index.
#
# RETURNING is table-qualified because the statement also has an alias ``m`` in
# scope; qualifying removes any doubt about which relation ``id`` resolves to.
_INSERT_MESSAGE_SQL = sa.text(
    "INSERT INTO conversation_messages "
    "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
    "confidence, retrieval_agreement, sources, usage, source_collection_ids) "
    "SELECT CAST(:id AS uuid), "
    "CAST(:org_id AS uuid), "
    "CAST(:owner_user_id AS text), "
    "CAST(:conversation_id AS uuid), "
    "COALESCE(MAX(m.turn_index) + 1, 0), "
    "CAST(:question AS text), "
    "CAST(:answer AS text), "
    "CAST(:confidence AS double precision), "
    "CAST(:retrieval_agreement AS double precision), "
    "CAST(:sources AS jsonb), "
    "CAST(:usage AS jsonb), "
    # The turn's provenance (consulta-multi-area-coleccion D5): a list binds as
    # ``uuid[]``, ``None`` as NULL (uncertain -> hidden), ``[]`` as '{}' (no citations).
    "CAST(:source_collection_ids AS uuid[]) "
    "FROM conversation_messages m "
    "WHERE m.conversation_id = CAST(:conversation_id AS uuid) "
    "RETURNING conversation_messages.id::text, conversation_messages.turn_index"
)

# WHY THIS STATEMENT EXISTS AT ALL: an INSERT into ``conversation_messages`` does
# not fire the ``BEFORE UPDATE`` trigger on ``conversations``, so without an
# explicit UPDATE a new turn produces no trigger event and the activity list
# never re-orders. ``SET updated_at = now()`` is then recomputed by the trigger
# to the same transaction timestamp, and ``WHEN (pg_trigger_depth() = 0)`` keeps
# that idempotent instead of recursive.
#
# Call it LAST in a write block, and only for a conversation that already
# existed: a brand-new one was just inserted with ``updated_at = now()``, so this
# would rewrite an identical value and produce nothing but a dead tuple.
_TOUCH_CONVERSATION_SQL = sa.text(
    "UPDATE conversations SET updated_at = now() WHERE id = :conversation_id RETURNING id::text"
)

# ``message_count`` COMES FROM A CORRELATED SCALAR SUBQUERY, NOT FROM
# ``LEFT JOIN ... GROUP BY``, AND THE DIFFERENCE IS INVISIBLE IN THE RESULT.
#
# Both forms return identical rows; only the plan differs, and with a handful of
# fixture rows both are equally fast — which is exactly why the wrong one would
# ship unnoticed. Grouping has to aggregate EVERY conversation this owner has in
# this project before ``ORDER BY updated_at DESC LIMIT`` can be applied,
# throwing away the ordering
# ``ix_conversations_owner_activity (org_id, owner_user_id, updated_at DESC)``
# already provides. With the subquery the planner keeps the option of
# walking that index in order, cutting at LIMIT, and counting only the surviving
# rows — at most ``limit`` of them, each through
# ``UNIQUE (conversation_id, turn_index)``.
#
# Deliberate divergence from ``_LIST_SOURCES_SQL``, which does group: that query
# has neither a LIMIT nor an activity ordering to lose.
#
# The guard is a TEXTUAL assertion over this constant plus an ``EXPLAIN``
# assertion that only means anything with >= 200 seeded rows and
# ``SET LOCAL enable_seqscan = off``. Neither is a performance proof and both
# say so.
#
# THE COLLECTION IS NOT A FILTER AND NOT A PARTITION -- IT IS GONE (A3.4,
# ``conversation-endpoints``
# §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad).
#
# It used to be ``WHERE c.collection_id = :collection_id``, unconditionally,
# and that measured out as a hole rather than a restriction: a General
# conversation has ``collection_id IS NULL``, so ``= NULL`` is never true and
# the row appeared in NO listing of ANY collection. Unidad 3.5 softened it to
# ``:collection_id IS NULL OR ...`` so the unfiltered listing worked; A3
# removes the predicate entirely, because the FILTER half could only ever hit
# LEGACY rows. ``/query`` is the only caller of ``insert_conversation`` and
# writes no ``collection_id``, so binding a uuid returns 200 with an empty list
# for EVERY new row.
#
# NO AREA PREDICATE TAKES ITS PLACE, and that is a decision and not an
# omission: the corpus was swept and no requirement, use case or frame asks for
# a history filtered by area. The area travels as a per-ROW label. Adding a
# predicate here now would be inert structure with no consumer and no index --
# the exact defect just removed.
#
# The person axis is NOT in this WHERE and never was: the policy compares
# ``owner_user_id`` against ``app.current_user_id``, so RLS is the boundary.
# Filtering by somebody else's collection therefore cannot return anything that
# is not the caller's own -- which is why the filter is not an authorization
# axis and MUST NOT be treated as one.
#
# THE PERSONAL PROJECT IS PROJECTED *AND* IS A SECOND, INDEPENDENT FILTER
# (`personal-projects` §el-par-que-uc-p3-necesita-viaja-en-la-respuesta).
#
# Projected because UC-P3 -- "quitar del proyecto" -- needs the PAIR (project,
# conversation) and the client cannot reconstruct the first half from anything
# else the API returned. The delta of `conversation-endpoints` already contains
# a `THEN` that reads it ("aparece en GET /conversations con project_id nulo"),
# so before this column travelled that assertion was unverifiable.
#
# Filtered because this same change ADDED
# `ix_conversations_project_activity (org_id, owner_user_id, project_id,
# updated_at DESC) WHERE project_id IS NOT NULL`, and no other query in the
# codebase can walk it. Client-side filtering is NOT equivalent: `limit` has a
# HARD maximum of 100 and there is no cursor pagination, so a project detail
# built by filtering the whole history starts OMITTING conversations with
# nothing to indicate it.
#
# `CAST(:project_id AS uuid)` and never the bindparam followed by the cast
# operator: `sa.text()` cannot parse the latter -- the operator after a
# bindparam is handed to the driver verbatim. Measured gotcha, pinned by a test.
#
# The NULL-tolerant form (one statement, not a second constant for the filtered
# case) keeps the unfiltered history a STRICT SUPERSET of the filtered one by
# construction, instead of making that true only by two tests agreeing today.
#
# For the partial index to be usable the planner must see the predicate imply
# `project_id IS NOT NULL`. It does: with a bound non-null parameter the
# `CAST(:project_id AS uuid) IS NULL` arm folds to false during planning and the
# OR collapses to the equality. The EXPLAIN test is what proves that rather
# than assuming it.
# NO OUTER JOIN THAT CAN DROP A ROW (B2, ``conversation-persistence
# §una-conversacion-general-aparece-en-el-listado-con-area_name-nulo``). A
# General conversation has NO scope entry, so an INNER join on the entries or
# on ``areas`` would drop the row from the result set entirely instead of
# merely leaving ``area_name`` unset -- the exact failure mode the row-count
# scenario exists to catch, because a key-enumeration assertion alone cannot
# see a row that never arrived. Hence the scalar subqueries below.
#
# ``a.name`` is resolved HERE, on every read, never copied onto
# ``conversations`` at write time: renaming an area is reflected on the very
# next listing read with zero backfill, which is what
# ``test_list_projection_area_name_follows_the_area_rename_without_backfill``
# pins. Joined on ``(a.id = e.area_id AND a.org_id = e.org_id)`` rather than
# just ``id`` -- belt-and-braces alongside the composite FK.
#
# THE ENTRIES AND THE ACCESS STATE (consulta-multi-area-coleccion D9). Each row
# carries ``scope_entries`` (``_scope_entries_json``: every entry, resolved, in
# ``position`` order, ``'[]'`` for General) and ``visible_count`` (the turns
# visible to ``:readable``), from which the adapter derives ``access_state``
# against ``message_count``. ONE statement however many rows and entries — no
# N+1 (T6).
#
# D9 sketched this as a ``LATERAL`` after the ``LIMIT``. It is written as
# correlated SCALAR subqueries instead, and the property D9 wanted is the same:
# a scalar subquery hangs off the plan as a ``SubPlan`` evaluated only for the
# rows the ``LIMIT`` lets through, so the aggregation happens after the page is
# cut. What the scalar form keeps and a ``LATERAL`` join would lose is the plan
# SHAPE the two plan tests pin: their outer chain stays ``Limit -> Index Scan``
# (a ``LATERAL`` puts a Nested Loop above the Limit). The aggregation nodes
# live on ``SubPlan`` children, which those tests deliberately do not walk.
#
# ``readable`` decides ``access_state`` and NOTHING else: no predicate here drops
# a row, so a blocked conversation stays in the list with its title and count.
_LIST_CONVERSATIONS_SQL = sa.text(
    "SELECT c.id::text AS id, c.title, c.updated_at, "  # noqa: S608 - only module constants are interpolated
    "(SELECT count(*) FROM conversation_messages m WHERE m.conversation_id = c.id) "
    "AS message_count, "
    "c.project_id::text AS project_id, "
    "c.scope_kind, "
    f"{_scope_entries_json('c')} AS scope_entries, "
    f"{_visible_turn_count('c')} AS visible_count "
    "FROM conversations c "
    "WHERE (CAST(:project_id AS uuid) IS NULL "
    "       OR c.project_id = CAST(:project_id AS uuid)) "
    "ORDER BY c.updated_at DESC "
    "LIMIT :limit"
)

# The detail read is TWO statements — header, then page — on purpose. One
# statement with a join would repeat the header on every turn row and make the
# meaning of ``limit`` ambiguous (limit of turns, or of joined rows?).
# `scope_kind`/`area_id` ARE PROJECTED HERE for the same reason `list_own` and
# `rename` project them (B2/scope-persistence-follow-up): a caller reading this
# header — the ONLY source a direct `/chat/{id}` visit has before the person-
# history listing cache is warm — needs the conversation's OWN declared scope,
# not a derived or defaulted one. No `LEFT JOIN areas` here: unlike the listing
# row, this response does not carry a resolved `area_name`.
#
# ``a6b7c8d9e0f1``: the area moved to the entries, read by
# ``_LIST_SCOPE_ENTRIES_SQL`` right after this header.
#
# ``turn_count``/``visible_count`` (D8) are counted over EVERY turn — not the
# page — so ``access_state`` is a property of the conversation. They ride on the
# header through a ``LATERAL`` over a derived table whose WHERE is the FIRST one
# in the text, so the identity guard keeps reading the identity predicate. The
# aggregate always yields one row, so the header exists iff the row is visible.
_GET_CONVERSATION_SQL = sa.text(
    "SELECT h.id::text AS id, h.title, h.updated_at, h.scope_kind, "  # noqa: S608 - only module constants are interpolated
    "t.turn_count, t.visible_count "
    "FROM (SELECT id, title, updated_at, scope_kind "
    "FROM conversations WHERE id = :conversation_id) h "
    "CROSS JOIN LATERAL (SELECT count(*) AS turn_count, "
    f"count(*) FILTER (WHERE {_visible_turn('m')}) AS visible_count "
    "FROM conversation_messages m WHERE m.conversation_id = h.id) t"
)

# THE PAGE IS READ ``DESC`` AND REVERSED IN PYTHON, AND THAT IS THE WHOLE POINT.
#
# The port promises ``turn_index`` ASC. Getting there with ``ORDER BY turn_index
# ASC LIMIT :limit`` would open a long conversation at its OLDEST turns, forcing
# the reader to page forward to where they left off. Reading DESC takes the
# NEWEST page; reversing it satisfies the contract. A test with fewer turns than
# ``limit`` passes under both forms, which is why the behavioural guard seeds
# three turns and asks for two.
#
# ``before`` is an EXCLUSIVE cursor and is optional, so it is expressed as a
# NULL-tolerant predicate rather than by branching into a ninth statement: one
# constant, one plan, and no second copy of the projection to drift.
#
# THE OWNER'S VOTE (streaming-e-hilo-de-conversacion D6) is two more content
# columns, appended LAST so every existing column keeps its index, and nulled by
# the same ``CASE WHEN v.visible`` -- a hidden turn's comment never leaves the
# database either. ``feedback_updated_at`` is not projected at all.
#
# A HIDDEN TURN IS A MARKER, NULLED HERE (D8). ``v.visible`` is evaluated once
# per row; ``hidden`` reports it, and each of the six content columns goes
# through ``CASE WHEN v.visible`` so a hidden turn's question, answer,
# citations, consumption and confidence are NULL in the result set itself —
# they never leave the database. The marker keeps ``id``, ``turn_index`` and
# ``created_at`` and stays in the window, so ``limit``/``before`` are unchanged.
_LIST_TURNS_SQL = sa.text(
    "SELECT id::text AS id, turn_index, NOT v.visible AS hidden, "  # noqa: S608 - only module constants are interpolated
    "CASE WHEN v.visible THEN question END AS question, "
    "CASE WHEN v.visible THEN answer END AS answer, "
    "CASE WHEN v.visible THEN confidence END AS confidence, "
    "CASE WHEN v.visible THEN retrieval_agreement END AS retrieval_agreement, "
    "CASE WHEN v.visible THEN sources END AS sources, "
    "CASE WHEN v.visible THEN usage END AS usage, "
    "created_at, "
    "CASE WHEN v.visible THEN feedback_value END AS feedback_value, "
    "CASE WHEN v.visible THEN feedback_comment END AS feedback_comment "
    "FROM conversation_messages "
    f"CROSS JOIN LATERAL (SELECT {_visible_turn('conversation_messages')} AS visible) v "
    "WHERE conversation_id = :conversation_id "
    "AND (CAST(:before AS integer) IS NULL OR turn_index < CAST(:before AS integer)) "
    "ORDER BY turn_index DESC "
    "LIMIT :limit"
)

# THE THREAD A FOLLOW-UP MAY SEE (streaming-e-hilo-de-conversacion D5).
#
# Membership, ``answer IS NOT NULL`` and the SAME ``_visible_turn`` predicate
# the detail uses all sit in the WHERE, so they apply BEFORE the LIMIT: the
# result is the last N VISIBLE answered turns, not the last N turns filtered
# afterwards (which would hand a follow-up fewer turns -- or none -- whenever
# the newest ones are hidden). Read ``DESC`` to take the newest window and
# reversed in Python, same device as ``_LIST_TURNS_SQL``. A failed turn
# (``answer IS NULL``) is visible under D8 when it cites nothing, so only the
# second condition keeps it out of a prompt.
_LIST_HISTORY_SQL = sa.text(
    "SELECT m.turn_index, m.question, m.answer, m.source_collection_ids::text[] "  # noqa: S608 - only module constants are interpolated
    "FROM conversation_messages m "
    "WHERE m.conversation_id = :conversation_id "
    "AND m.answer IS NOT NULL "
    f"AND {_visible_turn('m')} "
    "ORDER BY m.turn_index DESC "
    "LIMIT :limit"
)

# THE OWNER'S VOTE (streaming-e-hilo-de-conversacion D6) -- the FIRST runtime
# UPDATE of ``conversation_messages``, and the app role holds UPDATE on exactly
# the three columns it writes (migration ``b7c8d9e0f1a2``), so a bug here is a
# permission error rather than a rewritten answer or provenance.
#
# ONE WHERE carries identity (``id`` AND ``conversation_id`` -- ``id`` alone
# would accept a turn of ANOTHER own conversation), the shared ``_visible_turn``
# (a turn hidden by D8 accepts no vote and echoes nothing back) and
# ``answer IS NOT NULL`` (a failed turn is not votable). Zero rows is the single
# 404 signal for all of them. ``feedback_updated_at`` follows the vote: NULL
# when it is cleared. Both binds are CAST so asyncpg types the NULL of a
# cleared vote. There is NO statement on ``conversations``: voting is not
# activity, and the ``updated_at`` trigger lives on the parent.
_SET_FEEDBACK_SQL = sa.text(
    "UPDATE conversation_messages AS m "  # noqa: S608 - only module constants are interpolated
    "SET feedback_value = CAST(:value AS text), "
    "feedback_comment = CAST(:comment AS text), "
    "feedback_updated_at = CASE WHEN CAST(:value AS text) IS NULL THEN NULL ELSE now() END "
    "WHERE m.id = :message_id "
    "AND m.conversation_id = :conversation_id "
    "AND m.answer IS NOT NULL "
    f"AND {_visible_turn('m')} "
    "RETURNING m.id::text, m.feedback_value, m.feedback_comment"
)

# A DATA-MODIFYING CTE, so the rename stays ONE statement and still reports
# ``message_count``. The outer SELECT is an ordinary select list, which keeps the
# correlated count in a construct with no ambiguity about scope.
#
# ``r.updated_at`` is the value the ``BEFORE UPDATE`` trigger wrote: RETURNING
# reflects the row AFTER BEFORE-triggers ran. So a rename really does move the
# conversation to the top of the activity order, and the response says so rather
# than reporting a stale timestamp. That re-ordering is an ACCEPTED consequence
# (the trigger cannot tell which column changed) and is pinned by a scenario, so
# a later change does not read it as a defect.
#
# `project_id` comes out of the CTE's own RETURNING, not from a second read and
# not from anything the handler assumed: the rename body IS the listing
# projection (`conversation-endpoints`: *"El mismo esquema es el cuerpo del
# renombrado (PATCH), que devuelve esa misma proyeccion"*). A PATCH answering
# with four fields while the listing answers with five would put two shapes
# behind one response model.
# Same no-dropped-row reasoning as ``_LIST_CONVERSATIONS_SQL``: a rename of a
# General conversation (no entries) must still return a row, and the body is
# the listing projection — the same ``scope_entries`` and ``visible_count``
# subqueries (D9), so a blocked conversation renames to a ``"blocked"`` body.
_RENAME_CONVERSATION_SQL = sa.text(
    "WITH renamed AS ( "  # noqa: S608 - only module constants are interpolated
    "UPDATE conversations SET title = :title "
    "WHERE id = :conversation_id "
    "RETURNING id, title, updated_at, project_id, scope_kind "
    ") "
    "SELECT r.id::text AS id, r.title, r.updated_at, "
    "(SELECT count(*) FROM conversation_messages m WHERE m.conversation_id = r.id) "
    "AS message_count, "
    "r.project_id::text AS project_id, "
    "r.scope_kind, "
    f"{_scope_entries_json('r')} AS scope_entries, "
    f"{_visible_turn_count('r')} AS visible_count "
    "FROM renamed r"
)

# THE DELETE GATE (design D1/D2, conversation-hard-delete) — MUST run and MUST
# match BEFORE either delete statement below. Identifies the row by ``id``;
# identity (``org_id`` + ``owner_user_id``) is closed by the existing FOR ALL
# policy's USING clause, which a plain SELECT is subject to exactly like every
# other read on this connection.
#
# ITS PREDICATE MUST STAY IDENTICAL TO ``_DELETE_CONVERSATION_SQL``'s. That
# equality is the property that replaced the collection axis in PR3c, and it is
# the one this gate is really for — see the module docstring for why the D2
# data-loss bug was the MISMATCH between the two halves and not the absence of
# an axis in the child. ``FOR UPDATE`` takes the row lock for the rest of THIS
# transaction — microseconds here, unlike ``find_own``'s deliberate omission
# of it (that probe precedes a 5-30 s generation; this handler has no
# generation phase). MUST NOT be "simplified" away: without it, the lock that
# makes the ``/query`` interleave deterministic (design D3) is gone too, and
# ``test_delete_blocks_until_inflight_query_turn_commits_then_returns_204``
# MUST die if it is dropped.
#
# Reads exactly one column (``id::text``) because this statement's only job is
# existence + a lock, never a value the caller could instead have supplied.
_DELETE_GATE_SQL = sa.text(
    "SELECT id::text AS id FROM conversations WHERE id = :conversation_id FOR UPDATE"
)

# Statement 2 of 3 — the CHILD delete. Filtered ONLY by ``conversation_id``,
# because ``conversation_messages`` has no collection column and cannot acquire
# one (see the module docstring). That constraint is what DICTATES the identity
# predicate of the other two statements rather than being compensated by them:
# if the child cannot carry the axis, neither may the gate, or the two halves
# disagree and the disagreement is the data-loss bug. RLS still applies
# (``org_id`` + ``owner_user_id``), and by the time this statement runs the gate
# has already proven this exact row is the caller's own under a FOR UPDATE lock,
# so it is scoped in practice to exactly the turns of that one conversation.
#
# NO ``RETURNING``: the caller reads ``rowcount`` instead (``turns_deleted``),
# which is one integer rather than N rows nobody needs the content of. NEVER
# ``ON DELETE CASCADE`` — the FK is ``NO ACTION`` on purpose (design D1), so a
# parent delete that ever skipped this statement fails loudly with 23503
# instead of orphaning turns silently.
_DELETE_CONVERSATION_MESSAGES_SQL = sa.text(
    "DELETE FROM conversation_messages WHERE conversation_id = :conversation_id"
)

# Between the turns and the parent (design D7): the entry FK to
# ``conversations`` is ``NO ACTION``, never ``CASCADE``, so a parent delete that
# skipped this statement fails with 23503 instead of orphaning entries. Same
# predicate shape as the turn delete, under the same gate. ``RETURNING`` feeds
# the audit line's list of areas (§rastro-de-auditoria-del-borrado-en-una-sola-
# linea-de-log); ``position`` comes back too because a DELETE's RETURNING has
# no order of its own, and the list is reported in the selection's order.
_DELETE_SCOPE_ENTRIES_SQL = sa.text(
    "DELETE FROM conversation_scope_entries WHERE conversation_id = :conversation_id "
    "RETURNING position, area_id::text"
)

# Statement 3 of 3 — the PARENT delete. Repeats the gate's predicate EXACTLY
# rather than trusting the gate's lock alone, and "exactly" is normative: the
# two halves of the delete MUST identify the row identically, which is what
# ``test_delete_gate_and_parent_delete_share_the_same_identity_predicate``
# compares. ``RETURNING id::text`` is read back for
# ``DeletedConversationRef.id``, never echoed from the caller's raw string
# (RISK-001) — same reasoning as every other ``id::text`` in this module.
#
# `scope_kind` AND `area_id` JOIN THE `RETURNING`, AND ONLY THE `RETURNING`
# (A3, §rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log). The audit
# line used to carry the `project_id` OF THE PATH, and that segment no longer
# exists. They are read here rather than by a fourth statement because a row
# being deleted can only be described by the statement that deletes it, and
# because the alternative -- reading them in the gate -- would put a value in
# the log that a concurrent writer could have changed in between.
#
# The PREDICATE is untouched: adding columns to a projection is not adding an
# axis, and `test_delete_gate_and_parent_delete_share_the_same_identity_predicate`
# compares the WHERE clauses, not the select lists.
_DELETE_CONVERSATION_SQL = sa.text(
    "DELETE FROM conversations WHERE id = :conversation_id RETURNING id::text, scope_kind"
)

# ---- share_as_copy (identity-authz-and-areas, design §7 S3b / D10) -------- #
#
# STEP 1 of 2 — the share source header, read under the SHARER's GUC. Unlike
# `_FIND_OWN_CONVERSATION_SQL` this also reads `title` (the copy needs it
# verbatim, with no prefix) and THE ROW'S WHOLE DECLARED SCOPE: `collection_id`
# plus the pair `(scope_kind, area_id)`.
#
# `collection_id` STAYS PROJECTED, AND ITS REASON CHANGED WITH PR5. It used to
# be an AUTHORIZATION input — it governed the recipient's access check — and
# that is over: the predicate is now Area+Nivel, and two subjects that match
# exactly resolve to the SAME `area_levels` row and therefore to the same
# grants, so there is nothing left for the collection to decide. What survives
# is the OTHER half of the same fix: the copy's destination. With the identity
# axis on `id` alone the request path no longer coincides with the row's
# collection, so a copy built from the path would land in a collection whose
# content it does not carry — the "lying row" ADR-040 rejected. Read once, here,
# and used only to write the copy.
#
# `scope_kind`/`area_id` ARE PROJECTED FOR THE SAME REASON AND WERE MISSING.
# Without them `share_as_copy` had no source value to copy, so every copy was
# born with the column DEFAULT `'general'` — a scope WIDER than the source's and
# with the area dropped. Legacy rows carry `collection_id` and a backfilled
# `'general'`; every row since PR3c carries `NULL` and a real pair, so the three
# columns are one statement about the row and are read together.
#
# ``a6b7c8d9e0f1``: ``collection_id``/``area_id`` are gone. The declared scope is
# ``scope_kind`` here plus the entries, read by ``_LIST_SCOPE_ENTRIES_SQL`` under
# the same (sharer's) GUC and copied verbatim by ``share_as_copy``.
_FIND_OWN_FOR_SHARE_SQL = sa.text(
    "SELECT id::text AS id, title, scope_kind FROM conversations WHERE id = :conversation_id"
)

# Deliberately UNBOUNDED — no LIMIT. A share is a snapshot of EVERY turn that
# exists at the moment of sharing (design §7 S3b), not a page of them; this
# repository's own detail read (`_LIST_TURNS_SQL`) is capped at
# `DETAIL_TURNS_MAX_LIMIT` for a very different reason (bounding an HTTP
# response), and reusing it here would silently drop the oldest turns of any
# conversation longer than that cap. `ORDER BY turn_index ASC` because the
# copy INSERTs turns one at a time, explicitly carrying each source index —
# the read order here has no bearing on the values written (see
# `share_as_copy` below), but ASC keeps the Python-side data in the same
# order a reader would expect if they ever printed it.
#
# ``source_collection_ids`` is read so the copy carries each turn's provenance
# VERBATIM (``conversation-persistence §la-copia-preserva-la-procedencia``): a
# ``NULL`` stays ``NULL`` (hidden for the recipient too), ``'{}'`` stays ``'{}'``.
_LIST_ALL_TURNS_FOR_SHARE_SQL = sa.text(
    "SELECT id::text AS id, turn_index, question, answer, confidence, "
    "retrieval_agreement, sources, usage, source_collection_ids::text[] "
    "FROM conversation_messages "
    "WHERE conversation_id = :conversation_id "
    "ORDER BY turn_index ASC"
)

# STEP 2 of 2, statement 1 of 3 — the GUC switch. `is_local=true`, the SAME
# transaction-scoped discipline `set_tenant_guc` uses: this changes what the
# two-axis policy's WITH CHECK compares against for every statement issued
# through THIS connection from here on, and Postgres resets it automatically
# at COMMIT/ROLLBACK — nothing leaks onto the next request on a pooled
# connection. See the port method's docstring for why this is unavoidable:
# no single GUC value can satisfy both a READ of the sharer's rows and a
# WRITE of rows owned by the recipient inside one statement.
_SWITCH_GUC_TO_RECIPIENT_SQL = sa.text(
    "SELECT set_config('app.current_user_id', :recipient_user_id, true)"
)

# STEP 2 of 2, statement 2 of 3 — the new conversation. A plain INSERT ...
# VALUES (no jsonb columns here), so PostgreSQL resolves every parameter's
# type from the target column and no CAST is needed — same reasoning as
# `_INSERT_CONVERSATION_SQL`. Runs AFTER the GUC switch above, so `owner_user_id
# = :owner_user_id` (the recipient) satisfies the policy's WITH CHECK against
# the now-recipient GUC.
#
# `scope_kind` IS NAMED EXPLICITLY, FOR THE SAME REASON
# `_INSERT_CONVERSATION_SQL` NAMES IT, and its absence here was a real defect
# rather than a stylistic gap. `scope_kind` has DEFAULT `'general'`, so an INSERT
# that omits it does not fail — it SUCCEEDS with a scope the source never
# declared, and the direction is the wrong one: `'general'` is the WIDER shape.
# A copy is a snapshot of a conversation, so it reproduces what that
# conversation SAID about itself; its entries follow through
# `_INSERT_SCOPE_ENTRIES_SQL`, under the recipient's GUC, after this row.
_INSERT_SHARED_CONVERSATION_SQL = sa.text(
    "INSERT INTO conversations "
    "(id, org_id, owner_user_id, shared_by_user_id, title, scope_kind) "
    "VALUES (:id, :org_id, :owner_user_id, :shared_by_user_id, :title, :scope_kind) "
    "RETURNING id::text"
)

# STEP 2 of 2, statement 3 of 3 — one copied turn. `turn_index` is a BOUND
# PARAMETER carrying the SOURCE row's own value verbatim (R12) — this is
# NOT `COALESCE(MAX(turn_index) + 1, 0)` and MUST NEVER become it: that
# aggregate is correct for the NORMAL writer appending ONE new turn to an
# existing conversation, and wrong here, where every turn of a whole
# conversation is being inserted into a BRAND-NEW, initially empty table —
# reusing it would renumber the copy from whatever order the INSERTs happen
# to run in, decoupling each index from the CONTENT it originally paired
# with. `sources`/`usage` ARE jsonb columns, so — unlike the conversation
# INSERT just above — they DO need an explicit CAST even in a plain VALUES
# form; same reasoning `source_repository.py`'s `config` column already
# established for this codebase.
_INSERT_SHARED_TURN_SQL = sa.text(
    "INSERT INTO conversation_messages "
    "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
    "confidence, retrieval_agreement, sources, usage, source_collection_ids) "
    "VALUES (:id, :org_id, :owner_user_id, :conversation_id, :turn_index, :question, "
    ":answer, :confidence, :retrieval_agreement, CAST(:sources AS jsonb), "
    "CAST(:usage AS jsonb), CAST(:source_collection_ids AS uuid[]))"
)


def _is_unique_violation(exc: sa_exc.DBAPIError) -> bool:
    """True when the driver reported SQLSTATE 23505 (unique_violation)."""
    return bool(getattr(exc.orig, "sqlstate", None) == _UNIQUE_VIOLATION_SQLSTATE)


_LOCK_NOT_AVAILABLE_SQLSTATE = "55P03"


def _is_lock_timeout(exc: sa_exc.DBAPIError) -> bool:
    return getattr(exc.orig, "sqlstate", None) == _LOCK_NOT_AVAILABLE_SQLSTATE


def _is_fk_violation(exc: sa_exc.DBAPIError) -> bool:
    """True when the driver reported SQLSTATE 23503 (foreign_key_violation)."""
    return bool(getattr(exc.orig, "sqlstate", None) == _FK_VIOLATION_SQLSTATE)


class PostgresConversationRepository(ConversationRepositoryPort):
    """Persist, read, and hard-delete conversations and turns over a SQLAlchemy async connection.

    Args:
        conn: An already-open ``AsyncConnection`` belonging to the caller's
            transaction, with the three tenant GUCs already set. The caller owns
            the transaction lifecycle; this class never commits, never rolls
            back and never sets a GUC. Build one PER REQUEST — the instance
            holds a live transaction's connection, so a cached one would execute
            against a transaction that is already gone.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def find_own(self, conversation_id: str) -> ConversationRef | None:
        """See ``ConversationRepositoryPort.find_own`` for the full contract.

        Returns ``None`` both for "no such conversation" and for "somebody
        else's conversation" — RLS makes them indistinguishable, and the caller
        MUST answer 404 for both, because a 403 would confirm the row exists.
        """
        result = await self._conn.execute(
            _FIND_OWN_CONVERSATION_SQL,
            {"conversation_id": conversation_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        conversation_id = str(row[0])
        entries = await self._read_scope_entries(conversation_id)
        return ConversationRef(
            id=conversation_id,
            scope=_scope_from_persisted(conversation_id, row[1], entries),
        )

    async def _read_scope_entries(self, conversation_id: str) -> Sequence[Any]:
        """The ``(area_id, sensitivities)`` rows of one conversation, in ``position`` order."""
        result = await self._conn.execute(
            _LIST_SCOPE_ENTRIES_SQL, {"conversation_id": conversation_id}
        )
        return result.fetchall()

    async def _write_scope_entries(
        self, *, conversation_id: str, org_id: str, owner_user_id: str, scope: ConversationScope
    ) -> None:
        """Write a selection's entries in one statement, and refuse a short write loudly.

        No-op for General (zero entries by definition). The row count is checked
        because an ``INSERT ... SELECT`` that yields fewer rows does not raise:
        a selection stored with fewer entries than it declared resolves a
        narrower — or, with none, an unreadable — scope.
        """
        if scope.is_general:
            return
        entries = scope.entries
        result = await self._conn.execute(
            _INSERT_SCOPE_ENTRIES_SQL,
            {
                "conversation_id": conversation_id,
                "org_id": org_id,
                "owner_user_id": owner_user_id,
                "positions": list(range(len(entries))),
                "area_ids": [entry.area_id for entry in entries],
                "sensitivities": [
                    ",".join(values) if (values := entry.sensitivity_values) is not None else None
                    for entry in entries
                ],
            },
        )
        if result.rowcount != len(entries):
            raise RuntimeError(
                f"INSERT INTO conversation_scope_entries stored {result.rowcount} scope entries "
                f"for conversation {conversation_id}, expected {len(entries)}."
            )

    async def insert_conversation(self, conversation: Conversation) -> str:
        """See ``ConversationRepositoryPort.insert_conversation``.

        The returned id is read back from ``RETURNING id::text``, not echoed
        from ``conversation.id`` (RISK-001). A selection's entries follow in the
        same transaction, bound to that canonical id (design D7). The entity has
        no ``collection_id`` any more (unit 2.6): the column and the field left
        together, so there is nothing to refuse.
        """
        result = await self._conn.execute(
            _INSERT_CONVERSATION_SQL,
            {
                "id": str(conversation.id),
                "org_id": str(conversation.org_id),
                "owner_user_id": conversation.owner_user_id,
                "title": conversation.title,
                "scope_kind": conversation.scope.kind,
            },
        )
        row = result.fetchone()
        if row is None:
            # Unreachable for an INSERT ... VALUES that did not raise, so it is
            # an assertion rather than a control-flow branch: if it ever fires,
            # an invariant is broken and it must be loud.
            raise RuntimeError(
                f"INSERT INTO conversations returned no row for conversation "
                f"{conversation.id}; the RETURNING clause produced nothing."
            )
        conversation_id = str(row[0])
        await self._write_scope_entries(
            conversation_id=conversation_id,
            org_id=str(conversation.org_id),
            owner_user_id=conversation.owner_user_id,
            scope=conversation.scope,
        )
        return conversation_id

    async def insert_message(self, message: ConversationMessage) -> InsertedMessageRef:
        """See ``ConversationRepositoryPort.insert_message``.

        ``turn_index`` is assigned by the statement, so it is read back rather
        than supplied. ``sources`` and ``usage`` are serialized with
        ``json.dumps`` and cast to ``jsonb`` (precedent:
        ``_REPOINT_MANUAL_PAYLOAD_SQL``); ``usage=None`` therefore persists as
        the jsonb value ``null``, which round-trips back to ``None`` and keeps
        the ``NOT NULL`` column satisfied.

        Raises:
            ConversationTurnConflictError: SQLSTATE 23505 — two concurrent
                submits computed the same ``turn_index``. The caller maps it to
                409.
            ConversationVanishedError: SQLSTATE 23503 on the composite FK —
                the parent conversation was hard-deleted between the
                caller's own existence probe (``find_own``) and this INSERT
                (conversation-hard-delete design D3). ``/query`` MUST NOT
                catch this inline; a dedicated app-level handler maps it to
                410 Gone.
            RuntimeError: the INSERT matched no row. See the comment on
                ``_INSERT_MESSAGE_SQL``: this is the silent-no-op trap made
                loud, and it is the only thing standing between a dropped
                aggregate and an HTTP 200 that stored nothing.
        """
        params: dict[str, Any] = {
            "id": str(message.id),
            "org_id": str(message.org_id),
            "owner_user_id": message.owner_user_id,
            "conversation_id": str(message.conversation_id),
            "question": message.question,
            "answer": message.answer,
            "confidence": message.confidence,
            "retrieval_agreement": message.retrieval_agreement,
            "sources": json.dumps(list(message.sources)),
            "usage": json.dumps(message.usage),
            # SERVER-ONLY provenance (D5), bound verbatim: never defaulted here, so a
            # turn that carries None persists NULL and one that carries () persists '{}'.
            "source_collection_ids": (
                list(message.source_collection_ids)
                if message.source_collection_ids is not None
                else None
            ),
        }
        try:
            result = await self._conn.execute(_INSERT_MESSAGE_SQL, params)
        except sa_exc.DBAPIError as exc:
            if _is_unique_violation(exc):
                raise ConversationTurnConflictError(
                    f"A turn with the computed turn_index already exists for conversation "
                    f"{message.conversation_id} (UNIQUE (conversation_id, turn_index)): two "
                    f"submits raced."
                ) from exc
            if _is_fk_violation(exc):
                raise ConversationVanishedError(
                    f"conversation {message.conversation_id} no longer exists — it was hard-"
                    f"deleted between the caller's find_own probe and this turn INSERT."
                ) from exc
            raise

        row = result.fetchone()
        if row is None:
            raise RuntimeError(
                f"INSERT INTO conversation_messages stored NO row for conversation "
                f"{message.conversation_id}. The source SELECT matched nothing, which means the "
                f"COALESCE(MAX(m.turn_index) + 1, 0) aggregate is missing: without it an "
                f"INSERT ... SELECT over a conversation with no turns yet yields zero rows and "
                f"the insert is a silent no-op."
            )
        return InsertedMessageRef(id=str(row[0]), turn_index=int(row[1]))

    async def touch(self, conversation_id: str) -> bool:
        """See ``ConversationRepositoryPort.touch``.

        ``False`` is unreachable by construction (the three-column foreign key
        guarantees a parent with our own ``(id, org_id, owner_user_id)``, and that
        tuple is visible under our own policy), so the caller MUST treat it as
        an assertion rather than as a branch.
        """
        result = await self._conn.execute(
            _TOUCH_CONVERSATION_SQL,
            {"conversation_id": conversation_id},
        )
        return result.fetchone() is not None

    async def list_own(
        self, *, project_id: str | None, limit: int, readable: tuple[str, ...]
    ) -> tuple[ConversationSummary, ...]:
        """See ``ConversationRepositoryPort.list_own``.

        ``project_id=None`` is the whole person-scoped history and MUST NOT
        restrict; a value filters to that personal project. It is the ONLY
        filter: A3.4 retired the collection one and put nothing in its place.

        Keyword-only and without a default on purpose: the difference between
        "every conversation of this person" and "only this project's" would be
        invisible at the call site otherwise.

        ``project_id`` is also read OFF THE ROW into the projection, never
        defaulted. A hardcoded ``None`` there would satisfy every
        field-enumeration and SQL-shape guard while making every conversation
        look ungrouped, which is exactly the state in which UC-P3 offers no
        action at all.

        ``limit`` is already bounded at the HTTP edge (``gt=0, le=100``); it is
        passed as a bound parameter so an out-of-range value could never reach
        ``LIMIT`` as text. ``readable`` is bound as a list for ``uuid[]`` and only
        decides each row's ``access_state`` (D9).
        """
        result = await self._conn.execute(
            _LIST_CONVERSATIONS_SQL,
            {"project_id": project_id, "limit": limit, "readable": list(readable)},
        )
        return tuple(_summary_from_row(row) for row in result.fetchall())

    async def get_own_detail(
        self, conversation_id: str, limit: int, before: int | None, *, readable: tuple[str, ...]
    ) -> ConversationDetail | None:
        """See ``ConversationRepositoryPort.get_own_detail``.

        Header first. When the header is invisible the turn page is NOT read at
        all: reading turns whose parent the caller cannot see would be a read
        outside the caller's own data even if RLS would have filtered it anyway,
        and stopping early keeps that impossible instead of merely unlikely.

        The page arrives ``turn_index`` DESC (the most recent window) and is
        reversed here, so the tuple handed out is ASC as the port promises.

        The entries are validated through ``_scope_from_persisted`` before they
        are reported: a stored shape the domain cannot build fails CLOSED as
        ``ScopeRevokedError``, exactly like ``find_own``, instead of reaching
        the router's availability rule half-built. A hidden turn's content
        arrives already NULL from the statement (D8); this method only reads
        ``hidden`` off the row and never decides visibility itself.
        """
        bound_readable = list(readable)
        header = (
            await self._conn.execute(
                _GET_CONVERSATION_SQL,
                {"conversation_id": conversation_id, "readable": bound_readable},
            )
        ).fetchone()
        if header is None:
            return None
        canonical_id = str(header[0])
        entries = await self._read_scope_entries(canonical_id)
        _scope_from_persisted(canonical_id, header[3], entries)

        page = (
            await self._conn.execute(
                _LIST_TURNS_SQL,
                {
                    "conversation_id": conversation_id,
                    "limit": limit,
                    "before": before,
                    "readable": bound_readable,
                },
            )
        ).fetchall()

        turns = tuple(
            ConversationTurn(
                id=str(row[0]),
                turn_index=int(row[1]),
                hidden=bool(row[2]),
                question=row[3],
                answer=row[4],
                confidence=row[5],
                retrieval_agreement=row[6],
                sources=None if row[2] else list(row[7] or []),
                usage=row[8],
                created_at=row[9],
                feedback=(
                    None if row[10] is None else TurnFeedback(value=row[10], comment=row[11])
                ),
            )
            for row in reversed(page)
        )
        return ConversationDetail(
            id=canonical_id,
            title=header[1],
            updated_at=header[2],
            access_state=_access_state(turn_count=int(header[4]), visible_count=int(header[5])),
            scope_kind=header[3],
            scope_entries=tuple(_entry_view(entry[0], entry[1], entry[2]) for entry in entries),
            turns=turns,
        )

    async def rename(
        self, conversation_id: str, title: str, *, readable: tuple[str, ...]
    ) -> ConversationSummary | None:
        """See ``ConversationRepositoryPort.rename``.

        Returns ``None`` when no visible row matched, which the caller maps to
        404 — never 403, which would confirm the conversation exists.
        """
        result = await self._conn.execute(
            _RENAME_CONVERSATION_SQL,
            {"conversation_id": conversation_id, "title": title, "readable": list(readable)},
        )
        row = result.fetchone()
        if row is None:
            return None
        return _summary_from_row(row)

    async def list_history(
        self, conversation_id: str, limit: int, *, readable: tuple[str, ...]
    ) -> tuple[ConversationHistoryTurn, ...]:
        """See ``ConversationRepositoryPort.list_history``.

        ``readable`` is bound as a list for ``uuid[]``. The page arrives DESC
        (the newest window) and is reversed here, so the tuple is oldest first.
        """
        page = (
            await self._conn.execute(
                _LIST_HISTORY_SQL,
                {"conversation_id": conversation_id, "limit": limit, "readable": list(readable)},
            )
        ).fetchall()
        return tuple(
            ConversationHistoryTurn(
                turn_index=int(row[0]),
                question=row[1],
                answer=row[2],
                # NOT NULL here: `_visible_turn` already excluded a NULL provenance.
                source_collection_ids=tuple(row[3]),
            )
            for row in reversed(page)
        )

    async def set_feedback(
        self,
        conversation_id: str,
        message_id: str,
        *,
        value: str | None,
        comment: str | None,
        readable: tuple[str, ...],
    ) -> RecordedFeedback | None:
        """See ``ConversationRepositoryPort.set_feedback``.

        ``None`` when the UPDATE matched no row -- the caller cannot (and must
        not) tell hidden, foreign, unknown, misplaced and failed apart.
        """
        row = (
            await self._conn.execute(
                _SET_FEEDBACK_SQL,
                {
                    "conversation_id": conversation_id,
                    "message_id": message_id,
                    "value": value,
                    "comment": comment,
                    "readable": list(readable),
                },
            )
        ).fetchone()
        if row is None:
            return None
        return RecordedFeedback(message_id=str(row[0]), value=row[1], comment=row[2])

    async def delete_own(self, conversation_id: str) -> DeletedConversationRef | None:
        """See ``ConversationRepositoryPort.delete_own``.

        Three ordered statements, gated (design D1/D2). The gate MUST run and
        MUST match before either delete — see ``_DELETE_GATE_SQL``'s comment
        for why, and for why its predicate and the parent delete's MUST stay
        identical. When it does not match, this method returns immediately:
        NEITHER delete statement is ever issued, so nothing is destroyed for
        an unknown, foreign or already-deleted id.

        Raises:
            ConversationVanishedError: SQLSTATE 23503 on the composite FK
                from the PARENT delete — a turn committed to this
                conversation between the gate's match and this statement
                (design D3's mirror case). The caller maps it to 409,
                retryable. Expected UNREACHABLE under the gate's
                ``FOR UPDATE`` lock; translated anyway rather than
                surfacing as a paged 500.
        """
        # RESI-001: bound the gate's row-lock wait. `set_config(..., true)` is
        # transaction-LOCAL, the same `is_local` discipline `set_tenant_guc` uses —
        # a session-global SET would leak onto this pooled connection's NEXT
        # transaction. Mirrors `source_repository.soft_delete`.
        settings = get_settings()
        await self._conn.execute(
            sa.text("SELECT set_config('lock_timeout', :ms, true)"),
            {"ms": str(settings.delete_lock_timeout_ms)},
        )
        try:
            gate = await self._conn.execute(
                _DELETE_GATE_SQL,
                {"conversation_id": conversation_id},
            )
        except sa_exc.DBAPIError as exc:
            if _is_lock_timeout(exc):
                raise ConversationLockTimeoutError(
                    f"Timed out after {settings.delete_lock_timeout_ms}ms waiting for the "
                    f"row lock on conversation {conversation_id} (RESI-001)."
                ) from exc
            raise
        if gate.fetchone() is None:
            return None

        children = await self._conn.execute(
            _DELETE_CONVERSATION_MESSAGES_SQL,
            {"conversation_id": conversation_id},
        )
        turns_deleted = children.rowcount
        deleted_entries = (
            await self._conn.execute(
                _DELETE_SCOPE_ENTRIES_SQL,
                {"conversation_id": conversation_id},
            )
        ).fetchall()

        try:
            result = await self._conn.execute(
                _DELETE_CONVERSATION_SQL,
                {"conversation_id": conversation_id},
            )
        except sa_exc.DBAPIError as exc:
            if _is_fk_violation(exc):
                raise ConversationVanishedError(
                    f"conversation {conversation_id} could not be deleted — a turn committed "
                    f"to it between the gate's match and this statement."
                ) from exc
            raise
        row = result.fetchone()
        if row is None:
            # Unreachable by construction: the gate above just matched this
            # EXACT id under a FOR UPDATE lock held on THIS SAME connection's
            # transaction, and the two statements carry the same predicate, so
            # nothing could have removed or changed it since. If this ever
            # fires, an invariant is broken and it must fail loudly rather than
            # return a silently wrong count.
            raise RuntimeError(
                f"The parent-delete statement matched no row for conversation "
                f"{conversation_id} after the gate had just matched it under "
                f"FOR UPDATE; its RETURNING clause produced nothing."
            )
        return DeletedConversationRef(
            id=str(row[0]),
            turns_deleted=turns_deleted,
            scope_kind=str(row[1]),
            area_ids=tuple(str(entry[1]) for entry in sorted(deleted_entries, key=lambda e: e[0])),
        )

    async def find_own_for_share(self, conversation_id: str) -> ConversationShareSource | None:
        """See ``ConversationRepositoryPort.find_own_for_share`` for the full contract.

        Split out of ``share_as_copy`` because the Area+Nivel check sits BETWEEN
        this read and the copy: it MUST reject before anything is written, and
        it is a composition-root decision that cannot live inside the adapter.

        The scope is built by ``_scope_from_persisted`` from ``scope_kind`` and
        the entries (read under the SHARER's GUC): a stored shape the domain
        cannot build raises ``ScopeRevokedError`` instead of being copied
        verbatim into a second bad row. Reading by NAME (``row.scope_kind``)
        rather than by position, so a future column reorder cannot become a
        silent field swap.
        """
        row = (
            await self._conn.execute(
                _FIND_OWN_FOR_SHARE_SQL,
                {"conversation_id": conversation_id},
            )
        ).fetchone()
        if row is None:
            return None
        source_id = str(row.id)
        entries = await self._read_scope_entries(source_id)
        return ConversationShareSource(
            id=source_id,
            title=row.title,
            scope=_scope_from_persisted(source_id, row.scope_kind, entries),
        )

    async def share_as_copy(
        self,
        source: ConversationShareSource,
        org_id: str,
        sharer_user_id: str,
        recipient_user_id: str,
    ) -> ConversationRef:
        """See ``ConversationRepositoryPort.share_as_copy`` for the full contract.

        The caller MUST have already resolved ``source`` with
        ``find_own_for_share`` and verified that the recipient's Area and Nivel
        match the sharer's exactly (``conversation-sharing-area-level``) — this
        method only copies.
        """
        # ---- STEP 1: READ the turns under the SHARER's GUC (set by the caller) - #
        conversation_id = source.id
        title = source.title

        turns = (
            await self._conn.execute(
                _LIST_ALL_TURNS_FOR_SHARE_SQL, {"conversation_id": conversation_id}
            )
        ).fetchall()

        # ---- STEP 2: SWITCH the GUC, then WRITE as the RECIPIENT ---------------- #
        # Transaction-local (`is_local=true`) — see the module constant's own
        # comment for why this is the only way a single transaction can
        # satisfy both halves of the two-axis WITH CHECK.
        await self._conn.execute(
            _SWITCH_GUC_TO_RECIPIENT_SQL, {"recipient_user_id": recipient_user_id}
        )

        new_conversation_id = str(uuid.uuid4())
        inserted_conversation = (
            await self._conn.execute(
                _INSERT_SHARED_CONVERSATION_SQL,
                {
                    "id": new_conversation_id,
                    "org_id": org_id,
                    # THE SOURCE ROW's DECLARED SCOPE, never the request path's
                    # and never the column default. See `ConversationShareSource`
                    # on the port for why the copy reproduces the row's own
                    # statement about itself; the entries follow below.
                    "scope_kind": source.scope.kind,
                    "owner_user_id": recipient_user_id,
                    "shared_by_user_id": sharer_user_id,
                    "title": title,
                },
            )
        ).fetchone()
        if inserted_conversation is None:
            # Unreachable for an INSERT ... VALUES that did not raise — same
            # assertion posture as `insert_conversation`'s own RETURNING guard.
            raise RuntimeError(
                f"INSERT INTO conversations returned no row for the share-copy of "
                f"conversation {conversation_id}; the RETURNING clause produced nothing."
            )
        copy_id = str(inserted_conversation[0])
        # The entries, verbatim and in order, owned by the RECIPIENT (the GUC
        # already switched), after the parent row their FK points at.
        await self._write_scope_entries(
            conversation_id=copy_id,
            org_id=org_id,
            owner_user_id=recipient_user_id,
            scope=source.scope,
        )

        if turns:
            turn_params = [
                {
                    "id": str(uuid.uuid4()),
                    "org_id": org_id,
                    "owner_user_id": recipient_user_id,
                    "conversation_id": new_conversation_id,
                    # R12: the SOURCE row's OWN turn_index, verbatim — never
                    # COALESCE(MAX(turn_index) + 1, 0). See the module
                    # constant's comment for why reusing the normal writer's
                    # aggregate here would be wrong, not merely different.
                    "turn_index": int(row[1]),
                    "question": row[2],
                    "answer": row[3],
                    "confidence": row[4],
                    "retrieval_agreement": row[5],
                    "sources": json.dumps(list(row[6] or [])),
                    "usage": json.dumps(row[7]),
                    # Verbatim, NULL included: never recomputed nor fabricated.
                    "source_collection_ids": (list(row[8]) if row[8] is not None else None),
                }
                for row in turns
            ]
            await self._conn.execute(_INSERT_SHARED_TURN_SQL, turn_params)

        return ConversationRef(id=copy_id, scope=source.scope)
