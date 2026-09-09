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

THE COLUMN IS ``collection_id``; SO IS THE PYTHON FIELD, AS OF ADR-040 PR3a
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
from mobeats_kb.domain.value_objects.scope import ConversationScope
from mobeats_kb.ports.conversation_repository_port import (
    ConversationDetail,
    ConversationLockTimeoutError,
    ConversationRef,
    ConversationRepositoryPort,
    ConversationShareSource,
    ConversationSummary,
    ConversationTurn,
    ConversationTurnConflictError,
    ConversationVanishedError,
    DeletedConversationRef,
    InsertedMessageRef,
)

if TYPE_CHECKING:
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
_FIND_OWN_CONVERSATION_SQL = sa.text(
    "SELECT id::text AS id FROM conversations WHERE id = :conversation_id"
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
# ``scope_kind``/``area_id`` ARE NAMED EXPLICITLY EVEN THOUGH THE COLUMN HAS A
# DEFAULT (PR3c unidad 3.5). The migration gives ``scope_kind`` a
# ``DEFAULT 'general'``, so an INSERT that omitted it would still produce a
# legal row -- and that is exactly why omitting it would be wrong: an
# AREA-scoped conversation would silently land as General, which is a WIDER
# scope, and nothing would say so. Naming both columns makes the DEFAULT what
# it is meant to be (a backfill for rows written by something older) instead of
# a fallback this writer relies on.
#
# ``collection_id`` STAYS IN THE STATEMENT AND IS BOUND FROM THE ENTITY, WHICH
# IS NOT THE SAME AS BEING THE SCOPE. It is LEGACY (design.md Addendum 2):
# ``/query`` binds ``None`` for every row it creates, and the historical rows
# keep whatever they had. Hard-binding ``None`` here would make those rows
# inexpressible -- including the ones whose sensitivity ``find_own_for_share``
# reads -- so the column is nullable, not gone.
_INSERT_CONVERSATION_SQL = sa.text(
    "INSERT INTO conversations "
    "(id, org_id, collection_id, owner_user_id, title, scope_kind, area_id) "
    "VALUES (CAST(:id AS uuid), CAST(:org_id AS uuid), "
    "CAST(:collection_id AS uuid), CAST(:owner_user_id AS text), "
    "CAST(:title AS text), CAST(:scope_kind AS text), CAST(:area_id AS uuid)) "
    "RETURNING id::text"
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
    "confidence, retrieval_agreement, sources, usage) "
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
    "CAST(:usage AS jsonb) "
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
# ``LEFT JOIN areas``, NEVER ``INNER`` (B2, ``conversation-persistence
# §la-proyeccion-de-listado-expone-exactamente-ocho-campos`` /
# §una-conversacion-general-aparece-en-el-listado-con-area_name-nulo). A
# General conversation has ``area_id IS NULL`` by construction (the
# ``conversations_scope_shape`` CHECK), so an INNER JOIN would drop the row
# from the result set entirely instead of merely leaving ``area_name`` unset —
# the exact failure mode the row-count scenario exists to catch, because a
# key-enumeration assertion alone cannot see a row that never arrived.
#
# ``a.name`` is resolved HERE, on every read, never copied onto
# ``conversations`` at write time: renaming an area is reflected on the very
# next listing read with zero backfill, which is what
# ``test_list_projection_area_name_follows_the_area_rename_without_backfill``
# pins. Joined on ``(a.id = c.area_id AND a.org_id = c.org_id)`` rather than
# just ``id`` — belt-and-braces alongside the FK, since RLS already scopes
# ``c`` to this org.
_LIST_CONVERSATIONS_SQL = sa.text(
    "SELECT c.id::text AS id, c.title, c.updated_at, "
    "(SELECT count(*) FROM conversation_messages m WHERE m.conversation_id = c.id) "
    "AS message_count, "
    "c.project_id::text AS project_id, "
    "c.scope_kind, c.area_id::text AS area_id, a.name AS area_name "
    "FROM conversations c "
    "LEFT JOIN areas a ON a.id = c.area_id AND a.org_id = c.org_id "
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
_GET_CONVERSATION_SQL = sa.text(
    "SELECT id::text AS id, title, updated_at, scope_kind, area_id::text AS area_id "
    "FROM conversations WHERE id = :conversation_id"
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
_LIST_TURNS_SQL = sa.text(
    "SELECT id::text AS id, turn_index, question, answer, confidence, "
    "retrieval_agreement, sources, usage, created_at "
    "FROM conversation_messages "
    "WHERE conversation_id = :conversation_id "
    "AND (CAST(:before AS integer) IS NULL OR turn_index < CAST(:before AS integer)) "
    "ORDER BY turn_index DESC "
    "LIMIT :limit"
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
# Same LEFT JOIN reasoning as ``_LIST_CONVERSATIONS_SQL``: a rename of a
# General conversation (``area_id IS NULL``) must still return a row.
_RENAME_CONVERSATION_SQL = sa.text(
    "WITH renamed AS ( "
    "UPDATE conversations SET title = :title "
    "WHERE id = :conversation_id "
    "RETURNING id, title, updated_at, project_id, scope_kind, area_id, org_id "
    ") "
    "SELECT r.id::text AS id, r.title, r.updated_at, "
    "(SELECT count(*) FROM conversation_messages m WHERE m.conversation_id = r.id) "
    "AS message_count, "
    "r.project_id::text AS project_id, "
    "r.scope_kind, r.area_id::text AS area_id, a.name AS area_name "
    "FROM renamed r "
    "LEFT JOIN areas a ON a.id = r.area_id AND a.org_id = r.org_id"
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
    "DELETE FROM conversations WHERE id = :conversation_id "
    "RETURNING id::text, scope_kind, area_id::text"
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
_FIND_OWN_FOR_SHARE_SQL = sa.text(
    "SELECT id::text AS id, title, collection_id::text AS collection_id, "
    "scope_kind, area_id::text AS area_id "
    "FROM conversations "
    "WHERE id = :conversation_id"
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
_LIST_ALL_TURNS_FOR_SHARE_SQL = sa.text(
    "SELECT id::text AS id, turn_index, question, answer, confidence, "
    "retrieval_agreement, sources, usage "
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
# `scope_kind`/`area_id` ARE NAMED EXPLICITLY, FOR THE SAME REASON
# `_INSERT_CONVERSATION_SQL` NAMES THEM, and their absence here was a real
# defect rather than a stylistic gap. `scope_kind` has DEFAULT `'general'`, so
# an INSERT that omits the pair does not fail — it SUCCEEDS with a scope the
# source never declared, and the direction is the wrong one: `'general'` is the
# WIDER shape ("every area this Nivel reaches" against "this one area"), and the
# area is dropped on the way. A copy is a snapshot of a conversation, so it
# reproduces what that conversation SAID about itself; a copy that quietly
# reclassifies itself is the "lying row" ADR-040 rejected.
#
# `_seed_area_conversation`'s counterpart in the tests
# (`test_shared_copy_preserves_the_source_scope_kind_and_area`) is the killer:
# drop either column name from this statement and the copy comes back
# `('general', None)`.
_INSERT_SHARED_CONVERSATION_SQL = sa.text(
    "INSERT INTO conversations "
    "(id, org_id, collection_id, owner_user_id, shared_by_user_id, title, scope_kind, area_id) "
    "VALUES (:id, :org_id, :collection_id, :owner_user_id, :shared_by_user_id, :title, "
    ":scope_kind, CAST(:area_id AS uuid)) "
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
    "confidence, retrieval_agreement, sources, usage) "
    "VALUES (:id, :org_id, :owner_user_id, :conversation_id, :turn_index, :question, "
    ":answer, :confidence, :retrieval_agreement, CAST(:sources AS jsonb), CAST(:usage AS jsonb))"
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
        return ConversationRef(id=row[0])

    async def insert_conversation(self, conversation: Conversation) -> str:
        """See ``ConversationRepositoryPort.insert_conversation``.

        The returned id is read back from ``RETURNING id::text``, not echoed
        from ``conversation.id`` (RISK-001).
        """
        result = await self._conn.execute(
            _INSERT_CONVERSATION_SQL,
            {
                "id": str(conversation.id),
                "org_id": str(conversation.org_id),
                # `None` and not `str(None)`: the legacy column is NULL for
                # every row created after PR3c, and `str()` over a `None`
                # collection_id would bind the four characters "None" into a uuid
                # column -- a DataError at best, and the kind of stringified
                # absence that reads as populated at worst.
                "collection_id": (
                    str(conversation.collection_id)
                    if conversation.collection_id is not None
                    else None
                ),
                "owner_user_id": conversation.owner_user_id,
                "title": conversation.title,
                "scope_kind": conversation.scope.kind,
                "area_id": conversation.scope.area_id,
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
        return str(row[0])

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
        self, *, project_id: str | None, limit: int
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
        ``LIMIT`` as text.
        """
        result = await self._conn.execute(
            _LIST_CONVERSATIONS_SQL,
            {"project_id": project_id, "limit": limit},
        )
        return tuple(
            ConversationSummary(
                id=str(row[0]),
                title=row[1],
                updated_at=row[2],
                message_count=int(row[3]),
                project_id=row[4],
                scope_kind=row[5],
                area_id=row[6],
                area_name=row[7],
            )
            for row in result.fetchall()
        )

    async def get_own_detail(
        self, conversation_id: str, limit: int, before: int | None
    ) -> ConversationDetail | None:
        """See ``ConversationRepositoryPort.get_own_detail``.

        Header first. When the header is invisible the turn page is NOT read at
        all: reading turns whose parent the caller cannot see would be a read
        outside the caller's own data even if RLS would have filtered it anyway,
        and stopping early keeps that impossible instead of merely unlikely.

        The page arrives ``turn_index`` DESC (the most recent window) and is
        reversed here, so the tuple handed out is ASC as the port promises.
        """
        header = (
            await self._conn.execute(
                _GET_CONVERSATION_SQL,
                {"conversation_id": conversation_id},
            )
        ).fetchone()
        if header is None:
            return None

        page = (
            await self._conn.execute(
                _LIST_TURNS_SQL,
                {"conversation_id": conversation_id, "limit": limit, "before": before},
            )
        ).fetchall()

        turns = tuple(
            ConversationTurn(
                id=str(row[0]),
                turn_index=int(row[1]),
                question=row[2],
                answer=row[3],
                confidence=row[4],
                retrieval_agreement=row[5],
                sources=list(row[6] or []),
                usage=row[7],
                created_at=row[8],
            )
            for row in reversed(page)
        )
        return ConversationDetail(
            id=str(header[0]),
            title=header[1],
            updated_at=header[2],
            scope_kind=header[3],
            area_id=header[4],
            turns=turns,
        )

    async def rename(self, conversation_id: str, title: str) -> ConversationSummary | None:
        """See ``ConversationRepositoryPort.rename``.

        Returns ``None`` when no visible row matched, which the caller maps to
        404 — never 403, which would confirm the conversation exists.
        """
        result = await self._conn.execute(
            _RENAME_CONVERSATION_SQL,
            {"conversation_id": conversation_id, "title": title},
        )
        row = result.fetchone()
        if row is None:
            return None
        return ConversationSummary(
            id=str(row[0]),
            title=row[1],
            updated_at=row[2],
            message_count=int(row[3]),
            project_id=row[4],
            scope_kind=row[5],
            area_id=row[6],
            area_name=row[7],
        )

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
            area_id=str(row[2]) if row[2] is not None else None,
        )

    async def find_own_for_share(self, conversation_id: str) -> ConversationShareSource | None:
        """See ``ConversationRepositoryPort.find_own_for_share`` for the full contract.

        Split out of ``share_as_copy`` because the Area+Nivel check sits BETWEEN
        this read and the copy: it MUST reject before anything is written, and
        it is a composition-root decision that cannot live inside the adapter.

        ``ConversationScope.from_wire`` and NOT a hand-built pair: it is the one
        place that rejects the two shapes ``conversations_scope_shape`` also
        rejects, so a row that somehow violated the CHECK surfaces here as a
        ``ValidationError`` instead of being copied verbatim into a second bad
        row. Reading by NAME (``row.scope_kind``) rather than by position,
        because this projection now has five columns and positional access turns
        a future column reorder into a silent field swap.
        """
        row = (
            await self._conn.execute(
                _FIND_OWN_FOR_SHARE_SQL,
                {"conversation_id": conversation_id},
            )
        ).fetchone()
        if row is None:
            return None
        return ConversationShareSource(
            id=str(row.id),
            title=row.title,
            collection_id=row.collection_id,
            scope=ConversationScope.from_wire(kind=row.scope_kind, area_id=row.area_id),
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
                    # THE SOURCE ROW's DECLARED SCOPE — all three columns — never
                    # the request path's and never the column defaults. See
                    # `ConversationShareSource` on the port for why the copy
                    # reproduces the row's own statement about itself.
                    "collection_id": source.collection_id,
                    "scope_kind": source.scope.kind,
                    "area_id": source.scope.area_id,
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
                }
                for row in turns
            ]
            await self._conn.execute(_INSERT_SHARED_TURN_SQL, turn_params)

        return ConversationRef(id=str(inserted_conversation[0]))
