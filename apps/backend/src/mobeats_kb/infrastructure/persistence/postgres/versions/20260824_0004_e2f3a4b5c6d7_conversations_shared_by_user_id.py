"""identity-authz-and-areas — S3b: conversations.shared_by_user_id (D10, sharing copy).

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-08-24

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

WHAT THIS ADDS, AND WHY IT IS SEPARATE FROM S1's IDENTITY MIGRATION
---------------------------------------------------------------------
``shared_by_user_id uuid NULL`` on ``conversations``, with a COMPOSITE foreign
key to ``users (id, org_id)``. ``NULL`` means "mine, never shared" — the
default and by far the common case. A non-NULL value is the id of the person
who shared THIS row's content with its current owner (design.md §7 S3b, D10).

NO READER SHIPPED. THE COLUMN IS WRITE-ONLY TODAY (corrected 2026-08-25,
READ-004). It is written by the sharing endpoint
(``conversation_repository.py``'s share path) and read by nothing: it appears
in no response model — ``api/schemas/conversations.py`` excludes it EXPLICITLY,
by name, alongside ``owner_user_id``/``org_id`` — and the frontend has zero
references to it. What it carries today is provenance for audit, readable only
with a direct SQL query.

This docstring used to say "This column has a reader from day one: the
listing/detail responses will show 'Shared by {name}'". That was the sentence an
auditor asking "did anything inert ship?" would have read and moved on from. The
UI need it describes is real — without it, a copy in the recipient's list is
indistinguishable from a conversation they started themselves: a title they never
wrote, a first turn asking a question they never asked, with no explanation — but
it is DEBT, not shipped behaviour. Recorded as such in
``openspec/changes/identity-authz-and-areas/tasks.md`` (§"Deuda abierta de S3b"),
which names what wiring it would take.

COMPOSITE FK, NOT A SIMPLE ONE — THIS IS THE POINT, NOT AN INCIDENTAL CHOICE
-----------------------------------------------------------------------------
``FOREIGN KEY (shared_by_user_id, org_id) REFERENCES users (id, org_id)``, not
``FOREIGN KEY (shared_by_user_id) REFERENCES users (id)``. A simple FK only
proves the id exists SOMEWHERE in ``users`` — it says nothing about which
organization that user belongs to, so it would happily accept a sharer from
a DIFFERENT org than the conversation's own ``org_id``. The composite form
closes both at once: the referenced ``users`` row MUST have the SAME
``org_id`` as this ``conversations`` row, or the INSERT is rejected by
Postgres. ``users`` already carries ``UNIQUE (id, org_id)``
(``20260603_0001_a1b2c3d4e5f6``) — the same tuple every other composite FK in
this schema targets on that table (``role_grants.user_id``,
``role_grants.granted_by``) — so no supporting index/constraint is needed
here.

WHY NO ``copied_from`` COLUMN (design.md §7 S3b)
--------------------------------------------------
Deliberately NOT added. It would point at the ORIGINAL conversation, which
belongs to the ORIGINAL owner and is invisible under RLS to the very person
who would hold the column (the recipient can never read a row filtered out
by ``owner_user_id = app.current_user_id``). A column permanently unreadable
by its own holder is exactly the "decorative field" this repo has already
paid for once (``app.current_project_ids``, ``tenant_guc.py:47-52``) and
chose never to repeat.

NO RLS POLICY CHANGE, AND THAT IS THE WHOLE POINT OF THE COPY-BASED DESIGN
-----------------------------------------------------------------------------
``tenant_owner_isolation_conversations`` (``20260820_0001_f7a8b9c0d1e2``,
renamed by ``20260824_0001_b9c0d1e2f3a4``) is untouched: it only ever compared
``org_id``/``owner_user_id``, and this column is neither. A row's visibility
still depends SOLELY on who owns it, never on who shared it — the sharer has
NO standing read access to a copy once it exists, which is the property the
whole "copy, not shared access" decision (D10) exists to preserve.

WHY THIS IS ITS OWN MIGRATION, NOT FOLDED INTO S1's IDENTITY SCHEMA
-----------------------------------------------------------------------
Same reasoning `20260824_0003_d1e2f3a4b5c6` gives for ``areas`` landing on
its own: this column's only consumer is the sharing endpoint (task 5.8), which
ships in this same batch, so it does not sit unused the way
``app.current_project_ids`` did. It is a separate revision from ``areas``
because the two capabilities (sharing vs. area-scoped grants) are otherwise
unrelated and reviewing them together would conflate two different
justifications in one diff.

ROLLBACK CONTRACT
-------------------
``downgrade()`` drops the column (and, with it, the FK and the moot question
of what a dangling ``shared_by_user_id`` would mean). Declared data loss: any
recorded provenance ("who shared this with me") is gone after a downgrade,
but the copies themselves are NOT deleted — they remain ordinary
conversations, now indistinguishable from ones the owner started directly.
That is the correct amount of surgery for a rollback that undoes exactly one
column, no more.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "e2f3a4b5c6d7"
down_revision: str = "d1e2f3a4b5c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE conversations
          ADD COLUMN shared_by_user_id uuid NULL,
          ADD FOREIGN KEY (shared_by_user_id, org_id) REFERENCES users (id, org_id)
        """
    )


def downgrade() -> None:
    # Postgres drops the FK constraint implicitly with the column it is
    # defined on — no separate DROP CONSTRAINT needed, same as every other
    # single-column-add-with-inline-FK in this migration set.
    op.execute("ALTER TABLE conversations DROP COLUMN IF EXISTS shared_by_user_id")
