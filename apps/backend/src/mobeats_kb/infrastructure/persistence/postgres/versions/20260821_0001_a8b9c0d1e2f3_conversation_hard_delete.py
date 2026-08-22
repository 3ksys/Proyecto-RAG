"""conversation-hard-delete — widen the grant by exactly one privilege: DELETE.

Revision ID: a8b9c0d1e2f3
Revises: f7a8b9c0d1e2
Create Date: 2026-08-21

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

WHY THIS EXISTS
---------------
``f7a8b9c0d1e2`` deliberately omitted ``DELETE`` from the grant: deleting a
conversation was out of scope with an open product decision (soft vs hard
delete), and Postgres refusing the statement was a stronger guarantee than a
convention nobody re-reads. That decision is now made — **hard delete**
(2026-08-21) — so this migration does exactly what that migration's own escape
clause promised: widen the grant in THIS change's migration, not before.

WHAT THIS MIGRATION IS, AND — LOUDER — WHAT IT IS NOT
-------------------------------------------------------
Two ``GRANT DELETE`` statements. Nothing else.

  * NO new RLS policy. The existing policies
    (``tenant_owner_isolation_conversations``,
    ``tenant_owner_isolation_conversation_messages``) are ``FOR ALL``, so their
    two-axis ``USING`` clause ALREADY scopes a ``DELETE`` — ``WITH CHECK`` is
    never consulted for a delete, only for INSERT/UPDATE. A second PERMISSIVE
    ``FOR DELETE`` policy would OR together with the first: redundant at best,
    and a silent WIDENING the moment the two expressions diverge later. See
    the behavioural proof in ``test_conversations_migration.py`` and
    ``test_conversation_persistence_rls.py`` — reading the policy text is a
    different claim from observing what a real ``DELETE`` does, and only the
    second is trusted here.
  * NO FK change, NO new index, NO new column. In particular,
    ``conversation_messages`` does NOT gain a ``project_id`` column: the
    project axis is not covered by RLS on either table (see
    ``conversation-endpoints/compuerta-de-tres-ejes-con-for-update-...`` — the
    application-level gate is what closes that axis, not this migration).

THE PRIVILEGE IS THE FLAG
--------------------------
There is no feature flag guarding the new ``DELETE /conversations/{id}``
route. Before this migration exists, the route (once deployed) would 500 with
"permission denied" on every attempt — a loud, safe failure. After it exists,
the route works. Deploy order inside one merge is: this migration runs before
the app that serves the route starts.

REVERSIBILITY — SYMMETRIC DDL, ASYMMETRIC DATA
------------------------------------------------
``downgrade()`` is a plain ``REVOKE DELETE``, child before parent, mirroring
``f7a8b9c0d1e2``'s own ordering convention. The DDL round-trips perfectly. The
DATA does not: any conversation deleted while this migration was applied is
gone, and downgrading afterwards does not — cannot — bring it back. Per W3,
``pg_dump`` on these tables needs a ``BYPASSRLS`` role plus
``--enable-row-security``, neither available on the managed deployment. The
honest statement is that there is no restore path for a deleted conversation,
with or without this migration in place.

ROLLBACK ORDER — DELIBERATELY THE INVERSE OF f7a8b9c0d1e2's CONTRACT
-----------------------------------------------------------------------
Revert the CODE first, then ``alembic downgrade f7a8b9c0d1e2``. Revoking
``DELETE`` while the route is still deployed turns every delete attempt into a
"permission denied" 500 instead of a clean 404/204 contract — the privilege
being revoked out from under a live route is the failure mode to avoid.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "a8b9c0d1e2f3"
down_revision: str = "f7a8b9c0d1e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---- widen the grant by exactly one privilege, on both tables --------- #
    # No policy, no FK, no index, no column. The existing FOR ALL policies'
    # USING clause already scopes DELETE on both axes (org_id, owner_sub);
    # WITH CHECK is never consulted for a delete.
    op.execute("GRANT DELETE ON conversations         TO mobeats_app")
    op.execute("GRANT DELETE ON conversation_messages TO mobeats_app")


def downgrade() -> None:
    # Reverse order: child before parent, mirroring f7a8b9c0d1e2's convention.
    # Symmetric DDL; the data is not (see module docstring).
    op.execute("REVOKE DELETE ON conversation_messages FROM mobeats_app")
    op.execute("REVOKE DELETE ON conversations         FROM mobeats_app")
