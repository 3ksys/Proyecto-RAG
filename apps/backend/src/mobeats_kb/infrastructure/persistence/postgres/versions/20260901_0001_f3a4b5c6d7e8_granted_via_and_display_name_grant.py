"""self-service-tekiio-provisioning — PR 1: `role_grants.granted_via` + the
`display_name` column GRANT to `mobeats_identity`.

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-09-01

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

TWO INDEPENDENT, ADDITIVE CHANGES (design.md D3, D8 touch point 1)
-------------------------------------------------------------------
1. `role_grants.granted_via text NOT NULL DEFAULT 'admin' CHECK (... IN
   ('admin', 'bootstrap', 'self_service'))` — so the self-service provisioning
   path (design D1), which ships in THIS SAME change, can tag its own grants
   `'self_service'` without depending on the implicit `granted_by IS NULL`
   match, which the bootstrap CLI ALSO produces for a different reason
   (`role = 'org_admin'`).
2. `GRANT SELECT (display_name) ON users TO mobeats_identity` — same pattern
   `email` was added under in `20260824_0002` (:313-316): a column added to an
   EXISTING column-scoped GRANT, no new policy, no new role.

WHY `granted_via` HAS NO DATA UPDATE, AND WHY THAT IS DELIBERATE (design D3)
-------------------------------------------------------------------------------
The obvious-looking fix — `UPDATE role_grants SET granted_via = 'admin' WHERE
granted_by IS NULL AND role = 'org_admin'` to make the one existing bootstrap
row's label MATCH ITS OWN DEFAULT explicitly — is not written here, and that is
not an oversight.

`role_grants` is `FORCE ROW LEVEL SECURITY` (`20260824_0002:251`) with
`tenant_isolation_role_grants USING (org_id = NULLIF(current_setting(
'app.current_org_id', true), '')::uuid)` (`:252-259`). FORCE RLS subjects the
table OWNER too — only a TRUE superuser bypasses it. The migration Job in AWS
runs as the RDS master, which is `rds_superuser`, NOT a true superuser
(`infra/secrets/60-bootstrap-admin.yaml:29` already says so). With no org GUC
set at migration time, a bare `UPDATE role_grants ...` there matches
`org_id = NULL` for every row — it affects ZERO rows and raises nothing. Every
test/CI environment (including the one that runs THIS file) runs migrations as
the real `postgres` superuser, which bypasses RLS entirely, so the exact same
UPDATE would report success there and prove nothing about the one environment
that actually holds the row. An UPDATE here would be green everywhere it is
tested and a silent no-op in the only place it matters.

A fast `DEFAULT` needs no data write at all: every row that predates this
migration reads `granted_via = 'admin'` through the DEFAULT clause itself, not
through a write this migration performs. The one pre-existing bootstrap row
stays labelled `'admin'` — technically imprecise (it was created by the
bootstrap CLI, which this migration's OWN default coincides with only by
accident, not because the CLI ran under a code path that sets `'admin'`
explicitly), but harmless and documented, exactly as design.md's D3 records.
No `UPDATE role_grants` or `UPDATE users` exists anywhere in this repository's
migration history (verified: `grep -rniE "UPDATE (role_grants|users) SET"
versions/` returns zero matches) — this migration does not start that pattern.

Every FUTURE writer sets the column explicitly, so the DEFAULT is for
EXISTING rows only: `POST /users` -> `'admin'` (`users.py:88-91`), the
bootstrap CLI -> `'bootstrap'` (`scripts/bootstrap_admin.py:109-118`), and the
self-service provisioning path in this same change -> `'self_service'`
(`identity_adapter.py`, `_INSERT_SELF_SERVICE_GRANT_SQL`).

ROLLBACK CONTRACT
-------------------
`downgrade()` reverses both halves independently: `REVOKE SELECT
(display_name)` (column-scoped, so it does not touch any of `mobeats_identity`'s
other column privileges — unlike `DROP OWNED BY`, which `20260824_0002`'s own
downgrade uses and which design.md's rollback section notes is NOT a surgical
revoke), then `DROP COLUMN granted_via` (the CHECK constraint goes with it,
Postgres does not need a separate `DROP CONSTRAINT`).

Design.md's rollback section for this piece is explicit about ORDER, and it is
LIVE, not conditional: the self-service provisioning code ships in this same
change and writes `granted_via`, so this column must be reverted AFTER that
code is reverted, never before — dropping it while the provisioning INSERT is
still live breaks every first login. The step-by-step lives in the runbook
(`infra/secrets/README.md` 7.5), not in this file.

(Corrected: this section used to say "if the self-service provisioning code
ever ships" and describe the writer as belonging to "the next cycle". Both
were written before the pieces were merged into one change, and a conditional
reads as "probably does not apply" exactly when it does.)
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "f3a4b5c6d7e8"
down_revision: str = "e2f3a4b5c6d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---- role_grants.granted_via — D3, DEFAULT only, no data UPDATE -------- #
    op.execute(
        """
        ALTER TABLE role_grants
          ADD COLUMN granted_via text NOT NULL DEFAULT 'admin'
              CHECK (granted_via IN ('admin', 'bootstrap', 'self_service'))
        """
    )

    # ---- mobeats_identity: widen the existing column GRANT ----------------- #
    # Same pattern `email` was added under (`20260824_0002:313-316`): one more
    # column name in the list, no new policy, no new role. `identity_lookup_users`
    # (the policy that scopes WHEN this role can read at all) is untouched.
    op.execute("GRANT SELECT (display_name) ON users TO mobeats_identity")


def downgrade() -> None:
    # Column-scoped REVOKE, not `DROP OWNED BY` — this migration only ever
    # GRANTed one column, so revoking exactly that column is the surgical
    # inverse. `DROP OWNED BY` (the pattern `20260824_0002`'s downgrade uses)
    # would sweep EVERY privilege `mobeats_identity` holds, including the five
    # columns and one policy this migration never touched.
    op.execute("REVOKE SELECT (display_name) ON users FROM mobeats_identity")
    op.execute("ALTER TABLE role_grants DROP COLUMN IF EXISTS granted_via")
