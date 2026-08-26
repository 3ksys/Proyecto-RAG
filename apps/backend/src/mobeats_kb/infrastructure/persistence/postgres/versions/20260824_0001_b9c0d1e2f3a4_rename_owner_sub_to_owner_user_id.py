"""identity-authz-and-areas — S1a: rename owner_sub -> owner_user_id (D9).

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
Create Date: 2026-08-24

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

WHY THIS EXISTS
----------------
``owner_sub`` used to hold the OIDC subject. After identity-authz-and-areas the
column holds the KB's own ``users.id`` (resolved from the database, not minted
from the token) — same column, same type, DIFFERENT MEANING. The old name now
LIES about what it stores, and the repo rule is explicit: a name that no longer
describes what it holds gets renamed in the same revision that changes the
meaning, not deferred. This is a pure ``RENAME COLUMN`` — no data moves, no
type changes, no row is touched.

WHY THE THIRD GUC RENAMES TOO
------------------------------
``app.current_user_sub`` is the GUC the two RLS policies compare the renamed
column against (``20260820_0001_f7a8b9c0d1e2``). Renaming the column and
leaving the GUC name behind would make ``tenant_guc.py`` and the policy text
disagree about what axis they are both talking about — the exact
"nombre-que-miente" defect this migration exists to fix, just moved one layer
down. Both rename in this one revision.

WHAT DOES NOT CHANGE
---------------------
  * Type: still ``text``. See ``design.md`` §1.1 for why a ``uuid`` + FK to
    ``users(id)`` is explicitly NOT done here (R13, declared debt).
  * The ``NULLIF`` wrapping on the GUC comparison: identical mechanism, new
    name.
  * ``CHECK (... <> '')`` on the parent table: same constraint, new column
    name, enforced by Postgres renaming the constraint's own column reference
    automatically on ``RENAME COLUMN`` (no separate ``DROP`` / ``ADD CHECK``
    needed — Postgres tracks constraints by column, not by the SQL text that
    created them).
  * The composite unique constraint / foreign key
    ``(id, org_id, owner_sub) -> (conversation_id, org_id, owner_sub)``:
    ``RENAME COLUMN`` on either table updates the constraint definition in
    place; the FK still closes both isolation axes at once, just with the new
    column name.
  * Grants, indexes: the activity index
    ``ix_conversations_owner_activity (org_id, owner_sub, project_id,
    updated_at DESC)`` is rebuilt automatically by Postgres under
    ``RENAME COLUMN`` — no ``DROP INDEX`` / ``CREATE INDEX`` needed, and doing
    it manually would risk a window with no index at all.

POLICIES ARE DROPPED AND RECREATED, NOT LEFT ALONE
----------------------------------------------------
``RENAME COLUMN`` updates the constraint/index definitions that reference the
column BY CATALOG OBJECT, but the two RLS policies compare against the GUC by
LITERAL SQL TEXT (``owner_sub = NULLIF(current_setting('app.current_user_sub',
true), '')``) — Postgres has no way to know that string is "about" a column,
so it does not rewrite it. The policies are therefore dropped and recreated
verbatim with the new names, same ``FOR ALL`` / ``USING`` / ``WITH CHECK``
structure as before — this is a rename, not a policy redesign.

ROLLBACK CONTRACT
-------------------
``downgrade()`` reverses the two policies first (drop new, recreate old), then
the two ``RENAME COLUMN`` statements back to ``owner_sub``/no GUC name change
needed (the GUC name is not a catalog object; the OLD policies below already
reference the old GUC name). No data loss: a rename has nothing to discard.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "b9c0d1e2f3a4"
down_revision: str = "a8b9c0d1e2f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TWO_AXIS_PREDICATE_NEW = """(
        org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
    AND owner_user_id = NULLIF(current_setting('app.current_user_id', true), '')
)"""

_TWO_AXIS_PREDICATE_OLD = """(
        org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
    AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), '')
)"""


def upgrade() -> None:
    # ---- drop the two policies that reference the OLD names as literal text -- #
    op.execute(
        "DROP POLICY IF EXISTS tenant_owner_isolation_conversation_messages "
        "ON conversation_messages"
    )
    op.execute("DROP POLICY IF EXISTS tenant_owner_isolation_conversations ON conversations")

    # ---- rename the column on both tables ---------------------------------- #
    # A pure RENAME COLUMN: Postgres updates the CHECK constraint, the
    # composite UNIQUE/FK, and the activity index in place — none of them are
    # touched explicitly here.
    op.execute("ALTER TABLE conversations         RENAME COLUMN owner_sub TO owner_user_id")
    op.execute("ALTER TABLE conversation_messages  RENAME COLUMN owner_sub TO owner_user_id")

    # ---- recreate the two policies with the new column and new GUC name ---- #
    op.execute(
        f"""
        CREATE POLICY tenant_owner_isolation_conversations ON conversations FOR ALL
            USING      {_TWO_AXIS_PREDICATE_NEW}
            WITH CHECK {_TWO_AXIS_PREDICATE_NEW}
        """
    )
    op.execute(
        f"""
        CREATE POLICY tenant_owner_isolation_conversation_messages
            ON conversation_messages FOR ALL
            USING      {_TWO_AXIS_PREDICATE_NEW}
            WITH CHECK {_TWO_AXIS_PREDICATE_NEW}
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS tenant_owner_isolation_conversation_messages "
        "ON conversation_messages"
    )
    op.execute("DROP POLICY IF EXISTS tenant_owner_isolation_conversations ON conversations")

    op.execute("ALTER TABLE conversations         RENAME COLUMN owner_user_id TO owner_sub")
    op.execute("ALTER TABLE conversation_messages  RENAME COLUMN owner_user_id TO owner_sub")

    op.execute(
        f"""
        CREATE POLICY tenant_owner_isolation_conversations ON conversations FOR ALL
            USING      {_TWO_AXIS_PREDICATE_OLD}
            WITH CHECK {_TWO_AXIS_PREDICATE_OLD}
        """
    )
    op.execute(
        f"""
        CREATE POLICY tenant_owner_isolation_conversation_messages
            ON conversation_messages FOR ALL
            USING      {_TWO_AXIS_PREDICATE_OLD}
            WITH CHECK {_TWO_AXIS_PREDICATE_OLD}
        """
    )
