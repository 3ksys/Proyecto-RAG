"""orphaned-source-reconciliation — sources.updated_at + the reconciler role.

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-08-16

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

WHY ANY OF THIS EXISTS
----------------------
A source can be left in a NON-TERMINAL state (`queued` / `processing`) forever,
with nothing in the system that will ever revisit it:

  * OOMKill — SIGKILL runs no handler, so neither the dead-letter nor
    `update_source_status('failed')` gets a chance. Observed in dev 2026-08-16.
  * arq exhausting `max_tries` — the queue drops the job and moves on.

A dying process cannot be relied on to record its own death, so the rescue has
to come from outside the job. That is the reconciler.

PART 1 — `updated_at`
---------------------
The reconciler needs to know HOW LONG a row has sat non-terminal. `created_at`
cannot answer that: an OVERWRITE re-ingestion REUSES the row, so a row created
days ago can have a job that started seconds ago. Reconciling on `created_at`
would mark every re-ingestion failed the instant it was enqueued.

A TRIGGER, not `SET updated_at = now()` in each statement: `sources` is written
from several places (status updates, the overwrite repoint, version bumps), and a
column each writer must remember to touch will be wrong the first time somebody
adds a writer and forgets — SILENTLY, which for a reconciler means either a stuck
row nobody rescues or a healthy row marked failed.

PART 2 — `mobeats_reconciler`
-----------------------------
The reconciler must scan across ALL tenants. `mobeats_app` cannot: the B2
migration creates it NOBYPASSRLS on purpose (guard R7) and every policy filters
by `current_setting('app.current_org_id')`. That guard is NOT weakened here — no
BYPASSRLS role is created, and `mobeats_app` is untouched.

Instead a second login role gets ONE narrow permissive policy. What bounds it:

  * Column-level UPDATE grant — `UPDATE (status, config)` ONLY. Postgres itself
    rejects a write to any other column; this is not a convention the code has to
    honour. No INSERT, no DELETE.
  * `USING` restricts the visible rows to undeleted, non-terminal ones untouched
    for at least `_POLICY_STALE_FLOOR`. The role literally cannot see a healthy
    or recent source, in any org.
  * `WITH CHECK` restricts the resulting row to `status = 'failed'`. The role
    cannot mark anything `completed`.

The floor in the policy is the SECURITY bound and is deliberately conservative;
the application passes its own, stricter threshold in the WHERE clause. If the
application ever asks for something reckless (a zero interval, say), the policy
still refuses to show it a row younger than the floor.

ACCEPTED FALSE-POSITIVE: a job that genuinely runs longer than the threshold —
which we now know is possible when a synchronous section blocks the event loop
and defeats `job_timeout` — gets its source marked `failed` while still running.
It self-heals: the job writes `completed` when it finishes and overwrites the
badge. A transient wrong badge is a far smaller cost than a row stuck forever.

ROLLBACK CONTRACT — `downgrade()` drops the policy, role, trigger, function and
column. DB-only-safe in both orders: nothing NAMES `updated_at` in an INSERT or
UPDATE (the trigger sets it), and the reconciler reads it only inside a SELECT,
which fails closed — the reconciler errors and logs, ordinary ingestion is
untouched. Roll the app back first anyway if you have the choice.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "e6f7a8b9c0d1"
down_revision: str = "d5e6f7a8b9c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# NO PASSWORD CONSTANT HERE, ON PURPOSE — see the NOLOGIN note in `upgrade()`.

# The SECURITY floor, not the operational threshold. `job_timeout` is 1800 s, so
# one hour is already double the longest a healthy job may legitimately take.
# The application passes a stricter value; this is what stops a buggy caller.
_POLICY_STALE_FLOOR = "1 hour"


def upgrade() -> None:
    # ---- Part 1: updated_at + trigger -------------------------------------- #
    op.execute("ALTER TABLE sources ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now()")
    # Backfill with created_at: the truthful answer for a row nobody has updated.
    op.execute("UPDATE sources SET updated_at = created_at")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION sources_touch_updated_at() RETURNS trigger AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    # `pg_trigger_depth() = 0` keeps this from firing on updates the trigger's own
    # cascade caused — a no-op today, a recursion hazard the moment another
    # trigger lands on this table.
    op.execute(
        """
        CREATE TRIGGER sources_set_updated_at
            BEFORE UPDATE ON sources
            FOR EACH ROW
            WHEN (pg_trigger_depth() = 0)
            EXECUTE FUNCTION sources_touch_updated_at()
        """
    )

    # ---- Part 2: the reconciler role --------------------------------------- #
    # Idempotent create + unconditional re-assert of the attributes, same shape
    # as B2's handling of mobeats_app: a role pre-created out-of-band WITH
    # BYPASSRLS or SUPERUSER is exactly the leak guard R7 exists to close, so the
    # attributes are re-applied rather than assumed.
    # NOLOGIN AND NO PASSWORD. B2 creates `mobeats_app` LOGIN with a literal
    # dev password, and copying that here would have published a working
    # credential for a role NOTHING CONSUMES YET — all of the risk, none of the
    # benefit, in every environment this migration touches.
    #
    # The role carries its grants and its policy and cannot be logged into. When
    # the reconciler job ships, whoever deploys it grants LOGIN with a password
    # from the secrets manager (`ALTER ROLE mobeats_reconciler LOGIN PASSWORD ...`)
    # and wires RECONCILER_DATABASE_URL. That step is deliberate and auditable
    # instead of implied by a migration.
    #
    # The integration tests grant LOGIN themselves against their throwaway
    # container, which is why they still pass — and makes the asymmetry with
    # production explicit rather than accidental.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mobeats_reconciler') THEN
                CREATE ROLE mobeats_reconciler NOLOGIN NOINHERIT NOCREATEROLE NOCREATEDB;
            END IF;
            ALTER ROLE mobeats_reconciler NOINHERIT NOCREATEROLE NOCREATEDB;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user AND rolsuper) THEN
                ALTER ROLE mobeats_reconciler NOSUPERUSER NOBYPASSRLS NOREPLICATION;
            END IF;
        END
        $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO mobeats_reconciler")
    # SELECT on the table, but UPDATE on TWO COLUMNS ONLY. Postgres enforces the
    # column list; it is not a convention the reconciler has to remember.
    op.execute("GRANT SELECT ON sources TO mobeats_reconciler")
    op.execute("GRANT UPDATE (status, config) ON sources TO mobeats_reconciler")

    # Permissive policies are OR'd, and `tenant_isolation_sources` has no TO
    # clause (so it applies to this role too). With no `app.current_org_id` set,
    # its NULLIF(...) pattern yields NULL and matches zero rows — so for
    # mobeats_reconciler the policy below is effectively the only one that grants
    # anything, and it grants nothing outside the orphan window.
    # TWO policies, not one `FOR ALL`. With `FOR ALL` the update was rejected
    # ("new row violates row-level security policy") because that form re-applies
    # its USING expression to the NEW row — and the new row has status='failed',
    # which is deliberately OUTSIDE the orphan window the USING clause describes.
    # In other words the policy forbade exactly the transition it existed to
    # perform. `FOR SELECT` / `FOR UPDATE` have unambiguous semantics: USING
    # picks the OLD row, WITH CHECK validates the NEW one.
    op.execute(
        f"""
        CREATE POLICY reconcile_read_orphans ON sources FOR SELECT
            TO mobeats_reconciler
            USING (
                deleted_at IS NULL
                AND status IN ('queued', 'processing')
                AND updated_at < now() - INTERVAL '{_POLICY_STALE_FLOOR}'
            )
        """
    )
    op.execute(
        f"""
        CREATE POLICY reconcile_fail_orphans ON sources FOR UPDATE
            TO mobeats_reconciler
            USING (
                deleted_at IS NULL
                AND status IN ('queued', 'processing')
                AND updated_at < now() - INTERVAL '{_POLICY_STALE_FLOOR}'
            )
            WITH CHECK (
                deleted_at IS NULL
                AND status = 'failed'
            )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS reconcile_fail_orphans ON sources")
    op.execute("DROP POLICY IF EXISTS reconcile_read_orphans ON sources")
    # DROP OWNED BY, not a list of REVOKEs. `REVOKE ALL ON sources` does NOT
    # remove the COLUMN-level grant (`UPDATE (status, config)`), so DROP ROLE
    # failed with DependentObjectsStillExistError — caught by
    # test_migration_downgrade_removes_column_and_index. DROP OWNED BY sweeps
    # every privilege the role holds in this database in one statement, which is
    # also immune to somebody adding a grant above and forgetting the matching
    # revoke here.
    # Revoke every privilege the role holds IN THIS DATABASE, then leave the role
    # standing. `REVOKE ALL ON sources` alone would not do it — that does not
    # remove the COLUMN-level grant (`UPDATE (status, config)`).
    #
    # AND THE ROLE IS DELIBERATELY NOT DROPPED. Roles are CLUSTER-wide while
    # grants are per-database, so `DROP ROLE` fails with
    # DependentObjectsStillExistError while the role still holds privileges in
    # ANY other database of the same cluster. The test suite makes that concrete
    # — it clones a migrated `kb_test_template`, so the role has grants in at
    # least two databases at once — and production has the same shape the moment
    # a second database exists. A downgrade that reaches outside its own database
    # to delete a cluster object is doing more than reversing itself.
    op.execute("DROP OWNED BY mobeats_reconciler")
    op.execute("DROP TRIGGER IF EXISTS sources_set_updated_at ON sources")
    op.execute("DROP FUNCTION IF EXISTS sources_touch_updated_at()")
    op.execute("ALTER TABLE sources DROP COLUMN IF EXISTS updated_at")
