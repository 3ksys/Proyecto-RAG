"""conversation-domain-backend — conversations + conversation_messages with two-axis RLS.

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
Create Date: 2026-08-20

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

WHY ANY OF THIS EXISTS
----------------------
``POST /query`` answers a question and forgets it. Nothing is persisted, so a
follow-up question starts from nothing, a page reload loses the thread, and the
only record that a query happened at all is a log line. These two tables give
``/query`` a memory that has an OWNER, an ORDER and an ACTIVITY timestamp.

TWO AXES OF ISOLATION, NOT ONE
------------------------------
Every other table in this schema is isolated by ORGANIZATION alone. A
conversation is one PERSON's, so both tables also isolate by
``owner_sub`` — the OIDC subject, carried in the new ``app.current_user_sub``
GUC. A colleague inside the same organization must not read someone else's
thread, not even by guessing a conversation id, so BOTH tables carry
``owner_sub`` and BOTH policies constrain it. Dropping the term from the CHILD
policy is the specific defect that looks harmless in review and is invisible in
any single-owner fixture: the parent would still be protected and the turns
would not.

WHY ``NULLIF`` WRAPS BOTH TERMS — AND WHY THE REASONS ARE DIFFERENT
-------------------------------------------------------------------
After ``SET LOCAL`` resets at COMMIT on a pooled connection, a custom GUC reads
back as an EMPTY STRING, not NULL (the mechanism recorded in
``20260603_0001``). From there the two axes diverge:

  * ``org_id`` is ``uuid``, and ``''::uuid`` RAISES — a 500 instead of a denial.
    ``NULLIF`` maps ``''`` to NULL, and ``org_id = NULL`` is false. This is the
    cast-crash guard the existing tables already carry.
  * ``owner_sub`` is ``text``, SO THERE IS NO CAST TO CRASH. The ``NULLIF`` here
    is for a different and quieter reason: ``owner_sub = ''`` would MATCH a row
    literally owned by the empty string, whereas ``owner_sub = NULL`` is false
    for every row. DO NOT "SIMPLIFY" IT AWAY on the grounds that text needs no
    cast — that reasoning is correct and the conclusion is wrong. The
    ``CHECK (owner_sub <> '')`` below closes the same door from the other side,
    and the empty-``sub`` guard at the HTTP edge closes it before a request ever
    opens a transaction.

Designed outcome for an absent or empty GUC on either axis: ZERO ROWS AND NO
ERROR. Fail-closed in RLS means no rows, never a 500; the loud failure belongs
at the edge, not in a policy.

WHY ``FOR ALL`` IS CORRECT HERE
-------------------------------
``20260816_0001`` had to split its policy into ``FOR SELECT`` + ``FOR UPDATE``
because its ``USING`` described a WINDOW (``status IN ('queued','processing')``)
that the NEW row deliberately left, and ``FOR ALL`` re-applies ``USING`` to the
new row — the policy would have forbidden the very transition it existed to
perform. Here ``USING`` and ``WITH CHECK`` are IDENTICAL and no write moves a
row out of the predicate (``org_id`` and ``owner_sub`` never change), so that
caveat does not apply.

WHAT IS DELIBERATELY ABSENT
---------------------------
  * NO ``DELETE`` IN THE GRANT. Deleting conversations is out of scope with an
    open product decision (soft vs hard delete), and Postgres refusing the
    statement is a stronger guarantee than a convention. When deletion lands,
    the grant widens in THAT change's migration, not in advance.
  * NO separate index on ``(conversation_id, turn_index)``: the UNIQUE
    constraint already materializes one, and a second index over the same
    columns is dead weight on every INSERT.
  * NO ``project_id`` and no FK to ``projects`` on the CHILD table. It inherits
    the project through its parent, and the three-column foreign key closes both
    axes at once. Foreign-key validation is NOT subject to RLS — that is exactly
    the mechanism that closes cross-tenant integrity for ``chunks`` in
    ``20260605_0001`` — so one constraint also makes the denormalized
    ``owner_sub`` on the child impossible to desynchronize from its parent.
  * NO trigger on the child. A turn is immutable: it has no ``updated_at``, so
    there is nothing to touch.

ROLLBACK CONTRACT — AND THE DATA LOSS IS DECLARED, NOT HIDDEN
-------------------------------------------------------------
``downgrade()`` reverses in order: policies (child, then parent) -> trigger ->
function -> index -> tables in FK order. Running it DESTROYS every persisted
conversation and turn, and it deliberately does NOT dump them anywhere: the
capability is new, there is no prior data to preserve, and a dump would add real
DDL/DML surface to this migration and to its reversibility test for zero value.
The honest mechanism is an operational
``pg_dump -t conversations -t conversation_messages`` BEFORE the rollback. Order
matters: ``alembic downgrade e6f7a8b9c0d1`` first, the code revert second.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "f7a8b9c0d1e2"
down_revision: str = "e6f7a8b9c0d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The two-axis predicate, written ONCE and reused for USING and WITH CHECK on
# both tables. A single source keeps the four expressions literally identical —
# a hand-copied fourth variant is where an axis silently goes missing.
_TWO_AXIS_PREDICATE = """(
        org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
    AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), '')
)"""


def upgrade() -> None:
    # ---- conversations (parent) -------------------------------------------- #
    # UNIQUE (id, org_id, owner_sub) is what makes the child's three-column FK
    # legal: Postgres requires an explicit unique constraint on the EXACT
    # referenced tuple, and `id` already being the primary key is not enough.
    # Same pattern as `sources`' UNIQUE (id, org_id), widened by one column
    # because there is one more axis to close.
    #
    # `created_at` / `updated_at` are DB-generated. No writer names them: the
    # DEFAULT sets both on INSERT and the trigger below maintains `updated_at`.
    op.execute(
        """
        CREATE TABLE conversations (
            id          uuid PRIMARY KEY,
            org_id      uuid NOT NULL REFERENCES orgs(id),
            project_id  uuid NOT NULL,
            owner_sub   text NOT NULL CHECK (owner_sub <> ''),
            title       text NOT NULL,
            created_at  timestamptz NOT NULL DEFAULT now(),
            updated_at  timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id, owner_sub),
            FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)
        )
        """
    )

    # ---- conversation_messages (child) ------------------------------------- #
    # `turn_index` is BASE 0: the INSERT computes it as
    # COALESCE(MAX(m.turn_index) + 1, 0), so the first turn of every
    # conversation is 0 and the UNIQUE constraint must accept it. There is
    # deliberately NO CHECK on this column — a `> 0` guard would reject every
    # first turn.
    #
    # `answer` is NULLABLE BY DESIGN, not defensively: a turn whose generation
    # failed is still persisted, in the same transaction, with answer = NULL. A
    # visibly failed turn the user can retry beats losing it silently, which is
    # what happens today. `confidence` / `retrieval_agreement` are NULL on that
    # same path.
    op.execute(
        """
        CREATE TABLE conversation_messages (
            id                  uuid PRIMARY KEY,
            org_id              uuid NOT NULL REFERENCES orgs(id),
            owner_sub           text NOT NULL,
            conversation_id     uuid NOT NULL,
            turn_index          integer NOT NULL,
            question            text NOT NULL,
            answer              text,
            confidence          double precision,
            retrieval_agreement double precision,
            sources             jsonb NOT NULL DEFAULT '[]'::jsonb,
            usage               jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at          timestamptz NOT NULL DEFAULT now(),
            UNIQUE (conversation_id, turn_index),
            FOREIGN KEY (conversation_id, org_id, owner_sub)
                REFERENCES conversations(id, org_id, owner_sub)
        )
        """
    )

    # ---- the listing index ------------------------------------------------- #
    # The EXACT tuple of the listing query. `project_id` sits INSIDE the key,
    # not as a filter afterwards, because isolation is per person AND per
    # project — two projects mean two lists for the same person. `updated_at
    # DESC` is the sort the list is ordered by.
    op.execute(
        """
        CREATE INDEX ix_conversations_owner_activity
            ON conversations (org_id, owner_sub, project_id, updated_at DESC)
        """
    )

    # ---- updated_at trigger, table-specific -------------------------------- #
    # A TRIGGER, not `SET updated_at = now()` in each statement, for the reason
    # spelled out in `20260816_0001`: a column every writer must remember to
    # touch will be wrong the first time somebody adds a writer and forgets, and
    # here `updated_at` is the sort key the whole activity list depends on.
    #
    # Own function, not the reuse of `sources_touch_updated_at()`: that one
    # belongs to another migration's rollback contract, and sharing it would
    # make dropping it there break this table.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION conversations_touch_updated_at() RETURNS trigger AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    # `pg_trigger_depth() = 0` keeps this from firing on updates the trigger's
    # own cascade caused — a no-op today, a recursion hazard the moment another
    # trigger lands on this table. It is also what keeps the explicit parent
    # touch idempotent: the trigger recomputes the same `now()`.
    op.execute(
        """
        CREATE TRIGGER conversations_set_updated_at
            BEFORE UPDATE ON conversations
            FOR EACH ROW
            WHEN (pg_trigger_depth() = 0)
            EXECUTE FUNCTION conversations_touch_updated_at()
        """
    )

    # ---- DML grants to the runtime app role -------------------------------- #
    # SELECT, INSERT, UPDATE. NO DELETE — see "WHAT IS DELIBERATELY ABSENT".
    # `mobeats_app` has no BYPASSRLS (created that way by the B2 migration), so
    # every statement it runs is also subject to the policies below.
    op.execute("GRANT SELECT, INSERT, UPDATE ON conversations         TO mobeats_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON conversation_messages TO mobeats_app")

    # ---- enable AND force RLS ---------------------------------------------- #
    # FORCE matters as much as ENABLE: without it the table OWNER is exempt, so
    # anything connecting as owner (the migration role included) would read
    # across every tenant while the policy still looks present in review.
    op.execute("ALTER TABLE conversations         ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE conversations         FORCE  ROW LEVEL SECURITY")
    op.execute("ALTER TABLE conversation_messages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE conversation_messages FORCE  ROW LEVEL SECURITY")

    # ---- two-axis isolation policies --------------------------------------- #
    # One policy per table, `FOR ALL`, with USING and WITH CHECK IDENTICAL.
    # WITH CHECK is what makes inserting a conversation owned by somebody else
    # impossible — not a convention, a rejection from the database.
    op.execute(
        f"""
        CREATE POLICY tenant_owner_isolation_conversations ON conversations FOR ALL
            USING      {_TWO_AXIS_PREDICATE}
            WITH CHECK {_TWO_AXIS_PREDICATE}
        """
    )
    op.execute(
        f"""
        CREATE POLICY tenant_owner_isolation_conversation_messages
            ON conversation_messages FOR ALL
            USING      {_TWO_AXIS_PREDICATE}
            WITH CHECK {_TWO_AXIS_PREDICATE}
        """
    )


def downgrade() -> None:
    # Reverse order: policies (child first, then parent) -> trigger -> function
    # -> index -> tables in FK-dependency order.
    op.execute(
        "DROP POLICY IF EXISTS tenant_owner_isolation_conversation_messages "
        "ON conversation_messages"
    )
    op.execute("DROP POLICY IF EXISTS tenant_owner_isolation_conversations ON conversations")
    op.execute("DROP TRIGGER IF EXISTS conversations_set_updated_at ON conversations")
    op.execute("DROP FUNCTION IF EXISTS conversations_touch_updated_at()")
    # Redundant against the DROP TABLE below, and KEPT ON PURPOSE — same choice
    # as `20260605_0001`'s `DROP INDEX ix_chunks_source_active`. It makes the
    # reverse order readable, so a reader checking that the downgrade undoes the
    # upgrade can match statements one to one instead of reasoning about which
    # objects a DROP TABLE happens to take with it.
    op.execute("DROP INDEX IF EXISTS ix_conversations_owner_activity")
    op.execute("DROP TABLE IF EXISTS conversation_messages")
    op.execute("DROP TABLE IF EXISTS conversations")
