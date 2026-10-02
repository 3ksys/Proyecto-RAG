"""consulta-multi-area-coleccion — the scope becomes a selection, turns get provenance.

Revision ID: a6b7c8d9e0f1
Revises: f5a6b7c8d9e0
Create Date: 2026-10-02

DDL written by hand (no autogenerate; ``env.py`` has ``target_metadata=None``).
ONE revision, ONE transaction (``env.py`` runs the whole run inside a single
``context.begin_transaction()``): PostgreSQL DDL is transactional, so a failure
anywhere leaves nothing half-applied.

WHAT IT DOES (design.md "Migración / rollout", D5, D6, D7)
---------------------------------------------------------
1. ``conversation_scope_entries``: one row per AREA of a selection, with its
   ``position`` and ``sensitivities text[]`` (``NULL`` = the whole area,
   dynamic). Composite FKs to ``conversations`` and ``areas`` — both ``NO
   ACTION``, never ``CASCADE`` — RLS ``ENABLE`` + ``FORCE`` with the same
   two-axis owner predicate as ``conversation_messages``, and ``GRANT SELECT,
   INSERT, DELETE``: NO ``UPDATE``, because the scope is immutable (P5) and the
   grant is what imposes it.
2. Every legacy ``area`` conversation gets ONE entry: position 0, its area,
   ``sensitivities NULL``. "The whole area, dynamic" resolves exactly the set
   the old ``area`` row resolved (P2). General conversations get none.
3. ``scope_kind``: the old CHECK and ``conversations_scope_shape`` go, ``area``
   rows become ``selection``, and the new CHECK goes on — data FIRST, CHECK
   after, same order as ``b5c6d7e8f9a0``.
4. ``conversations.area_id`` and ``conversations.collection_id`` are dropped;
   their FKs fall with them. ``collection_id`` has had no writer since PR3c.
5. ``conversation_messages.source_collection_ids uuid[] NULL`` and the Q2
   backfill of every existing turn (D6), with the counts LOGGED.

THE Q2 BACKFILL RULE, PER TURN (D6)
-----------------------------------
- ``sources = []`` -> ``'{}'``: no citations, visible to every reader.
- every cited ``source_url`` matches EXACTLY ONE collection among the LIVE
  (``deleted_at IS NULL``) sources of the turn's OWN org -> the union of them.
- any cited ``source_url`` matching ZERO collections (deleted source, empty url,
  a citation that is not even an object) or MORE THAN ONE -> ``NULL``: the
  provenance is uncertain and the turn is hidden from every reader. Uncertain
  never widens.
The source -> collection mapping is frozen on migration day; the collection's
CLASSIFICATION and the reader's grants keep being evaluated live on every read.

THE RLS POSTURE IS ``NO FORCE`` + ``row_security = off``, NOT THE ONE OF ``b5c6d7e8f9a0``
------------------------------------------------------------------------------------
The design pointed at ``b5c6d7e8f9a0`` ("the migration role is not limited by
RLS"). That is true for the test containers' superuser and FALSE in ``dev``,
where the RDS master owns the tables WITHOUT superuser or ``BYPASSRLS``
(measured, ``e4f5a6b7c8d9``'s docstring): under ``FORCE`` it sees ZERO rows
with no GUC set. Here that would not fail — it would succeed WRONG: zero
entries inserted (every legacy area conversation turned into an unreadable
selection with no entries) and every turn backfilled to ``NULL`` (the whole
history hidden). So the data steps run inside ``_without_rls``, the same
device as ``e4f5a6b7c8d9``: ``NO FORCE`` makes the OWNER unfiltered, and
``row_security = off`` makes Postgres RAISE instead of filtering if RLS still
applied to the role. A role that is not the owner fails at ``NO FORCE`` —
loudly, which is the point.

THE ``updated_at`` TRIGGER IS DISABLED AROUND THE ``scope_kind`` REWRITE
-----------------------------------------------------------------------
``conversations_set_updated_at`` is ``BEFORE UPDATE``. Rewriting ``scope_kind``
with it enabled would stamp every legacy area conversation with the deploy
time and move all of them to the top of their owners' activity lists — a
visible change of meaning on a migration that promises none.

EVERY LOCK WAIT IS BOUNDED: ``lock_timeout = 5s`` (RESILIENCE-001)
-----------------------------------------------------------------
Both directions take ACCESS EXCLUSIVE on all of ``_DATA_TABLES`` (the ``NO
FORCE`` of ``_without_rls``, the ``ALTER TABLE``s). Such a request does not
only WAIT for a transaction that already touched the table — a ``/query``
holds its transaction across the whole RAG pipeline, LLM call included — it
also blocks every request queued BEHIND it, so an unbounded wait turns one
slow question into an outage of the whole API that grows for as long as the
migration waits. ``SET LOCAL lock_timeout`` at the start of each direction
makes any such wait fail in 5 s with "canceling statement due to lock
timeout"; the single transaction rolls back whole (nothing half-applied) and
the deploy aborts before ``helm upgrade``. The operator retries in a quieter
moment (``docs/setup/consulta-multi-area-coleccion-deploy-runbook.md``). 5 s is
the repo's existing bound for a lock wait in the request path
(``Settings.delete_lock_timeout_ms = 5000``); it is long enough to get past an
ordinary short transaction and short enough that the queue behind the
migration stays a blip. ``SET LOCAL`` lasts until the end of the run's single
transaction, so a later revision applied in the same run inherits it — which
only bounds its lock WAITS too (never how long a statement runs), the same
posture.

There is deliberately NO ``statement_timeout``. It could not strand a half
state either (same single transaction), but the backfill is the one step whose
duration grows with the data, and a cap on it would turn a slow-but-correct
backfill into a deploy that fails deterministically on every retry, with a
code change as the only way out. Its size is measured BEFORE the deploy
instead (``scripts/measure_scope_selection_backfill.py``, task 2.5).

CONTRACT OF ROLLBACK
--------------------
``downgrade()`` REFUSES — before touching anything, with a marker, the cause
and the count — while any conversation has a scope the old pair cannot
express: two or more entries, or an entry with explicit folders. Otherwise it
rebuilds ``('area', area_id)`` from the single whole-area entry and
``('general', NULL)`` from none, re-creates ``area_id`` with its FK,
``collection_id`` NULLABLE and EMPTY (its legacy values were dropped by the
upgrade: declared loss, no semantic reader since PR3c) and the old CHECKs, and
drops the entry table and ``source_collection_ids`` (the snapshot in
``sources`` rules again). Consequence worth knowing: after a downgrade every
conversation has ``collection_id IS NULL``, so ``a4b5c6d7e8f9``'s guard
refuses to go further down — which it already did for every conversation
created since PR3c. The downgrade is NOT the recovery path after a deploy: the
runbook's rule is fix forward (``docs/setup/consulta-multi-area-coleccion-deploy-runbook.md``).
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "a6b7c8d9e0f1"
down_revision: str = "f5a6b7c8d9e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_log = logging.getLogger("alembic.conversation_scope_selection")

#: The sensitivity literals, REPEATED here on purpose instead of imported from
#: the domain: a migration is immutable history (same reasoning as
#: ``b5c6d7e8f9a0``). A test ties the copies, not an import.
_SENSITIVITY_LITERALS = "'publico_interno','restringido','confidencial'"

#: Every table the data steps read or write — plus the two the foreign keys
#: REFERENCE (``areas`` from the entries and the restored ``area_id``,
#: ``collections`` from the restored ``collection_id``). Measured: as the
#: non-superuser owner, ``ADD FOREIGN KEY ... REFERENCES areas`` under
#: ``row_security = off`` RAISED "query would be affected by row-level security
#: policy for table areas" while ``areas`` was still ``FORCE``d — the
#: validation query is a query like any other.
_DATA_TABLES = (
    "conversations",
    "conversation_messages",
    "conversation_scope_entries",
    "sources",
    "areas",
    "collections",
)

_ENTRIES = "conversation_scope_entries"
_ENTRIES_POLICY = "tenant_owner_isolation_conversation_scope_entries"
_UPDATED_AT_TRIGGER = "conversations_set_updated_at"

#: Same two-axis predicate as ``conversation_messages`` (``b9c0d1e2f3a4``), word
#: for word: ``NULLIF(..., '')`` turns a missing OR empty GUC into ``NULL``, so
#: with no GUC no row matches — fail-closed, and never a ``''::uuid`` 500.
_TWO_AXIS_PREDICATE = """(
        org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
    AND owner_user_id = NULLIF(current_setting('app.current_user_id', true), '')
)"""

#: Marker of the refusal. A test matches it literally so that "this migration
#: refused" cannot be confused with "the database raised something".
_REFUSAL_MARKER = "REFUSING TO DOWNGRADE"

#: Where the refusal sends the operator: fix forward, and what a downgrade can
#: and cannot do (RESILIENCE-001, option B).
_RUNBOOK = "docs/setup/consulta-multi-area-coleccion-deploy-runbook.md"

#: The bound on every lock wait of this revision (see the docstring).
_LOCK_TIMEOUT = "5s"
_SET_LOCK_TIMEOUT_SQL = f"SET LOCAL lock_timeout = '{_LOCK_TIMEOUT}'"


@contextmanager
def _without_rls(conn: Any) -> Iterator[None]:
    """Owner visibility with no GUC, and a LOUD failure if that is not enough.

    No ``try/finally`` on purpose (same as ``e4f5a6b7c8d9``): if the body fails,
    the single Alembic transaction rolls back entirely and that already restores
    ``FORCE``; a ``finally`` issuing SQL on an aborted transaction would mask
    the original error with "current transaction is aborted".

    ``FORCE`` is restored only on the tables that HAD it: the state after the
    migration is the state before it, not "every table forced".
    """
    forced = {
        str(name)
        for (name,) in conn.execute(
            sa.text(
                "SELECT relname FROM pg_class WHERE relkind = 'r' AND relforcerowsecurity "
                "AND relname = ANY(:tables)"
            ),
            {"tables": list(_DATA_TABLES)},
        )
    }
    for table in _DATA_TABLES:
        conn.execute(sa.text(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY"))
    conn.execute(sa.text("SET LOCAL row_security = off"))
    yield
    conn.execute(sa.text("SET LOCAL row_security = on"))
    for table in _DATA_TABLES:
        if table in forced:
            conn.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))


def _require_rls_off(conn: Any) -> None:
    """Raise unless running under ``row_security = off`` (see ``_without_rls``)."""
    setting = conn.execute(sa.text("SELECT current_setting('row_security')")).scalar_one()
    if setting != "off":
        raise RuntimeError(
            f"row_security is {setting!r}: the data steps MUST run inside _without_rls, or RLS "
            "may hide every row and the migration would convert nothing while reporting success"
        )


# ---- upgrade statements ---------------------------------------------------- #

_CREATE_ENTRIES_SQL = f"""
    CREATE TABLE {_ENTRIES} (
        conversation_id uuid     NOT NULL,
        org_id          uuid     NOT NULL,
        owner_user_id   text     NOT NULL,
        position        smallint NOT NULL CHECK (position >= 0),
        area_id         uuid     NOT NULL,
        sensitivities   text[]   NULL,
        PRIMARY KEY (conversation_id, area_id),
        UNIQUE (conversation_id, position),
        CONSTRAINT conversation_scope_entries_conversation_fkey
            FOREIGN KEY (conversation_id, org_id, owner_user_id)
            REFERENCES conversations (id, org_id, owner_user_id),
        CONSTRAINT conversation_scope_entries_area_id_org_id_fkey
            FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id),
        CONSTRAINT conversation_scope_entries_sensitivities_shape CHECK (
            sensitivities IS NULL OR (
                cardinality(sensitivities) BETWEEN 1 AND 3
                AND sensitivities <@ ARRAY[{_SENSITIVITY_LITERALS}]::text[]
            )
        )
    )
"""

#: Step 2: one whole-area entry per legacy ``area`` conversation. ``org_id`` and
#: ``owner_user_id`` come from the SAME row, so a cross-tenant entry is
#: impossible by construction (and the composite FKs would refuse it anyway).
_BACKFILL_ENTRIES_SQL = sa.text(
    "INSERT INTO conversation_scope_entries "
    "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
    "SELECT id, org_id, owner_user_id, 0, area_id, NULL "
    "FROM conversations WHERE scope_kind = 'area'"
)

_COUNT_UNCONVERTED_SQL = sa.text(
    "SELECT count(*) FROM conversations c WHERE c.scope_kind = 'area' AND NOT EXISTS ("
    "SELECT 1 FROM conversation_scope_entries e WHERE e.conversation_id = c.id)"
)

#: Step 5, D6. ``cited`` explodes every citation of every turn (``->>`` on a
#: non-object yields NULL, which matches nothing -> uncertain). ``resolved``
#: counts the DISTINCT live collections of the turn's own org with that url.
#: A turn resolves only if EVERY citation resolved to exactly one; then its
#: provenance is the sorted, distinct union. ``coalesce(..., 0)`` because
#: ``bool_and`` IGNORES nulls: without it a citation matching nothing would be
#: skipped instead of making the turn uncertain.
_BACKFILL_PROVENANCE_SQL = sa.text(
    """
    WITH cited AS (
        SELECT m.id AS message_id, m.org_id, c.citation ->> 'source_url' AS url
        FROM conversation_messages m
        CROSS JOIN LATERAL jsonb_array_elements(
            CASE WHEN jsonb_typeof(m.sources) = 'array' THEN m.sources ELSE '[]'::jsonb END
        ) AS c(citation)
    ),
    resolved AS (
        SELECT ct.message_id,
               (SELECT array_agg(DISTINCT s.collection_id)
                  FROM sources s
                 WHERE s.org_id = ct.org_id
                   AND s.deleted_at IS NULL
                   AND s.source_url = ct.url
                   AND ct.url <> '') AS collections
        FROM cited ct
    ),
    per_turn AS (
        SELECT message_id,
               bool_and(coalesce(cardinality(collections), 0) = 1) AS certain,
               ARRAY(SELECT DISTINCT u FROM unnest(array_agg(collections[1])) AS u ORDER BY u)
                   AS provenance
        FROM resolved
        GROUP BY message_id
    )
    UPDATE conversation_messages m
       SET source_collection_ids = p.provenance
      FROM per_turn p
     WHERE m.id = p.message_id AND p.certain
    """
)

_BACKFILL_NO_CITATIONS_SQL = sa.text(
    "UPDATE conversation_messages SET source_collection_ids = '{}'::uuid[] "
    "WHERE jsonb_typeof(sources) = 'array' AND jsonb_array_length(sources) = 0"
)

_COUNT_PROVENANCE_SQL = sa.text(
    "SELECT "
    "count(*) FILTER (WHERE cardinality(source_collection_ids) > 0), "
    "count(*) FILTER (WHERE source_collection_ids = '{}'::uuid[]), "
    "count(*) FILTER (WHERE source_collection_ids IS NULL) "
    "FROM conversation_messages"
)


def upgrade() -> None:
    op.execute(_SET_LOCK_TIMEOUT_SQL)
    conn = op.get_bind()

    # ---- 1. the child table, its RLS and its grant -------------------------- #
    op.execute(_CREATE_ENTRIES_SQL)
    op.execute(f"ALTER TABLE {_ENTRIES} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_ENTRIES} FORCE  ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {_ENTRIES_POLICY} ON {_ENTRIES} FOR ALL
            USING      {_TWO_AXIS_PREDICATE}
            WITH CHECK {_TWO_AXIS_PREDICATE}
        """
    )
    # SELECT, INSERT, DELETE — and NO UPDATE: the scope is immutable (P5).
    op.execute(f"GRANT SELECT, INSERT, DELETE ON {_ENTRIES} TO mobeats_app")

    op.execute("ALTER TABLE conversation_messages ADD COLUMN source_collection_ids uuid[] NULL")

    with _without_rls(conn):
        _require_rls_off(conn)

        # ---- 2. legacy area rows -> one whole-area entry --------------------- #
        conn.execute(_BACKFILL_ENTRIES_SQL)
        unconverted = conn.execute(_COUNT_UNCONVERTED_SQL).scalar_one()
        if unconverted:
            raise RuntimeError(f"{unconverted} legacy area conversation(s) got no scope entry")

        # ---- 3. scope_kind: data first, CHECK after -------------------------- #
        op.execute("ALTER TABLE conversations DROP CONSTRAINT conversations_scope_shape")
        op.execute("ALTER TABLE conversations DROP CONSTRAINT conversations_scope_kind_check")
        op.execute(f"ALTER TABLE conversations DISABLE TRIGGER {_UPDATED_AT_TRIGGER}")
        conn.execute(
            sa.text("UPDATE conversations SET scope_kind = 'selection' WHERE scope_kind = 'area'")
        )
        op.execute(f"ALTER TABLE conversations ENABLE TRIGGER {_UPDATED_AT_TRIGGER}")
        op.execute(
            "ALTER TABLE conversations ADD CONSTRAINT conversations_scope_kind_check "
            "CHECK (scope_kind IN ('general','selection'))"
        )

        # ---- 5. provenance backfill (D6) ------------------------------------- #
        conn.execute(_BACKFILL_NO_CITATIONS_SQL)
        conn.execute(_BACKFILL_PROVENANCE_SQL)
        visible, no_citations, hidden = conn.execute(_COUNT_PROVENANCE_SQL).one()

    # ---- 4. the legacy pair goes; their FKs fall with the columns ----------- #
    op.execute("ALTER TABLE conversations DROP COLUMN area_id")
    op.execute("ALTER TABLE conversations DROP COLUMN collection_id")

    _log.info(
        "conversation_messages.source_collection_ids backfilled: "
        "visible=%d no_citations=%d hidden_uncertain=%d",
        visible,
        no_citations,
        hidden,
    )


def downgrade() -> None:
    op.execute(_SET_LOCK_TIMEOUT_SQL)
    conn = op.get_bind()

    with _without_rls(conn):
        _require_rls_off(conn)

        # ---- the guard: refuse BEFORE touching anything --------------------- #
        several = conn.execute(
            sa.text(
                "SELECT count(*) FROM (SELECT conversation_id FROM conversation_scope_entries "
                "GROUP BY conversation_id HAVING count(*) > 1) AS t"
            )
        ).scalar_one()
        explicit = conn.execute(
            sa.text(
                "SELECT count(DISTINCT conversation_id) FROM conversation_scope_entries "
                "WHERE sensitivities IS NOT NULL"
            )
        ).scalar_one()
        if several or explicit:
            raise RuntimeError(
                f"{_REFUSAL_MARKER} below a6b7c8d9e0f1: {several} conversation(s) with several "
                f"entries and {explicit} conversation(s) with explicit folders cannot be "
                "expressed as the old (scope_kind, area_id) pair. Nothing was changed. Do not "
                f"downgrade a deployed environment: fix forward, see {_RUNBOOK} (it also covers "
                "deleting or re-scoping those conversations, and what that loses)."
            )

        # ---- the old pair comes back ---------------------------------------- #
        op.execute(
            "ALTER TABLE conversations "
            "ADD COLUMN area_id uuid NULL, "
            "ADD FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id), "
            "ADD COLUMN collection_id uuid NULL, "
            "ADD CONSTRAINT conversations_collection_id_org_id_fkey "
            "FOREIGN KEY (collection_id, org_id) REFERENCES collections (id, org_id)"
        )
        op.execute("ALTER TABLE conversations DROP CONSTRAINT conversations_scope_kind_check")
        op.execute(f"ALTER TABLE conversations DISABLE TRIGGER {_UPDATED_AT_TRIGGER}")
        conn.execute(
            sa.text(
                "UPDATE conversations c SET scope_kind = 'area', area_id = e.area_id "
                "FROM conversation_scope_entries e WHERE e.conversation_id = c.id"
            )
        )
        op.execute(f"ALTER TABLE conversations ENABLE TRIGGER {_UPDATED_AT_TRIGGER}")
        op.execute(
            "ALTER TABLE conversations ADD CONSTRAINT conversations_scope_kind_check "
            "CHECK (scope_kind IN ('area','general'))"
        )
        op.execute(
            """
            ALTER TABLE conversations
              ADD CONSTRAINT conversations_scope_shape CHECK (
                  (scope_kind = 'area'    AND area_id IS NOT NULL)
               OR (scope_kind = 'general' AND area_id IS NULL)
              )
            """
        )

    op.execute(f"DROP POLICY IF EXISTS {_ENTRIES_POLICY} ON {_ENTRIES}")
    op.execute(f"DROP TABLE {_ENTRIES}")
    op.execute("ALTER TABLE conversation_messages DROP COLUMN source_collection_ids")
