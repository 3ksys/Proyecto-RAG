"""identity-authz-and-areas — S1b: users lifecycle, role_grants, mobeats_identity.

Revision ID: c0d1e2f3a4b5
Revises: b9c0d1e2f3a4
Create Date: 2026-08-24

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

WHAT THIS MIGRATION ADDS (design.md §1.1, §2, §4)
---------------------------------------------------
1. Four columns on ``users``: ``status`` (lifecycle: pending/active/inactive),
   ``idp_subject`` (mutable — the OIDC ``sub`` is only known once the person
   logs in, D9), ``activated_at``, ``tokens_valid_from`` (per-person token
   revocation, design §5).
2. ``role_grants``: the (user, scope, role) table. THIS REVISION ships only
   the ``org``/``collection`` scopes — ``area`` lands in S4 (a LATER
   migration widens the CHECK and adds ``area_id``; see design §1.2). Adding
   the third scope now would ship a CHECK that accepts a value
   (``scope_type = 'area'``) nothing in this slice can populate — the same
   "no inert structure" rule that kept `app.current_project_ids` out of a
   fresh migration.
3. The ``mobeats_identity`` role and its ``identity_lookup_users`` policy —
   the egg-and-chicken answer of design §4: to read the row that reveals
   ``org_id``, the caller needs ``org_id`` already. This role can see EXACTLY
   six columns of ``users``.

   WHAT THE POLICY DOES **NOT** SAY: it does not restrict this role to the
   GUC-unset window. ``identity_lookup_users`` opens that window, but
   ``tenant_isolation_users`` (pre-existing, B2 migration) has no ``TO`` clause,
   so it applies to this role too, and Postgres ORs PERMISSIVE policies. The
   real predicate is therefore

       ``org_id = current GUC``  **OR**  ``GUC IS NULL``

   — with the GUC set to a real org, this role DOES see that org's rows. Not an
   exposure in this slice (the identity connection is a physically separate
   engine and ``_lookup`` runs with NO GUC, and the six columns are a subset of
   what ``mobeats_app`` already reads), but stating the tidier property would
   leave a future change resting on an invariant the database never enforced.
   ``tenant_isolation_users`` is the policy that would have to move to close the
   window, not this one. Pinned by
   ``test_mobeats_identity_with_a_matching_org_guc_sees_that_orgs_users``.

TWO UNIQUE INDEXES, NOT ONE ``UNIQUE (user_id, scope_type, collection_id)``
-----------------------------------------------------------------------------
Postgres treats NULLs as distinct by default, so a single UNIQUE over
``(user_id, scope_type, collection_id)`` would let the SAME user get two
``org`` grants (both rows have ``collection_id = NULL``, and NULL <> NULL in
uniqueness terms). ``NULLS NOT DISTINCT`` fixes this in PG15+, but this schema
does not assume a Postgres version — two PARTIAL unique indexes, one per
scope, do the same job without that assumption (design §1.1).

WHY THE FK ON ``granted_by`` IS NULLABLE
-------------------------------------------
The very first admin is bootstrapped by a CLI command (task 2.6), not granted
by another admin — there is no one to attribute the grant to yet. Making
``granted_by`` NOT NULL would make the bootstrap either lie (self-reference
before the row exists) or need a second migration-time hack. Nullable is
the honest shape for "nobody granted this, an operator ran a command".

``mobeats_identity`` — WHY ``LOGIN`` (unlike ``mobeats_reconciler``)
-----------------------------------------------------------------------
``mobeats_reconciler`` (``20260816_0001``) shipped ``NOLOGIN`` because nothing
consumed it yet — a deliberate, auditable, LATER step. ``mobeats_identity`` is
on the hot path of every protected request from the moment this migration
lands (Phase 2 wires ``get_current_claims`` to call it), so it MUST be able to
connect. Same defaults otherwise: ``NOINHERIT``, ``NOCREATEROLE``,
``NOCREATEDB``, re-asserted ``NOSUPERUSER``/``NOBYPASSRLS``/``NOREPLICATION``
only when ``current_user`` really is a superuser (RDS's ``rds_superuser``
master is not, and `CREATE ROLE` defaults are already safe there).

WHERE ITS PASSWORD COMES FROM
--------------------------------
NOT from this file. It is read at run time from the ``IDENTITY_DATABASE_URL``
environment variable — the SAME DSN the API authenticates with — so the role
this migration creates and the credential the API presents cannot drift apart.
There is no fallback: a missing or password-less DSN aborts the migration.
See ``_identity_password`` for the full account of why the previous
module-level literal was a production credential despite claiming otherwise.

ROLLBACK CONTRACT
-------------------
``downgrade()`` reverses: drop the ``identity_lookup_users`` policy, then
``DROP OWNED BY mobeats_identity`` to sweep every privilege the role holds in
THIS database (see the note on ``downgrade()`` for why this is not a list of
``REVOKE``s), drop ``role_grants`` and its two indexes, drop the four
``users`` columns. Dropping ``role_grants`` destroys every grant ever
recorded — declared, not hidden: S1 is new capability, there is no prior
grant to preserve.

**The ``mobeats_identity`` ROLE itself is deliberately NOT dropped** — same
precedent as ``mobeats_reconciler`` in ``20260816_0001``. Roles are
CLUSTER-wide, grants are per-database; dropping the role would fail loudly
the moment it still holds privileges in any OTHER database of the cluster,
which is the normal shape once more than one database exists (and is exactly
what the test suite's shared-template cloning produces). Leaving the empty,
privilege-less role standing is the same trade this repo already made once.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine import make_url

# Revision identifiers, used by Alembic.
revision: str = "c0d1e2f3a4b5"
down_revision: str = "b9c0d1e2f3a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The env var this migration takes the role's password FROM. It is the SAME
# variable the API reads (``Settings.identity_database_url``), on purpose — see
# ``_identity_password`` below.
_IDENTITY_DSN_ENV = "IDENTITY_DATABASE_URL"

# Transaction-local GUC used to hand the password to the DO block WITHOUT
# interpolating it into SQL text. See ``_identity_password``.
# noqa S105: this is the NAME of a Postgres run-time parameter, not a
# password. The password itself never becomes a Python constant here.
_IDENTITY_PASSWORD_GUC = "mobeats.identity_role_password"  # noqa: S105


def _identity_password() -> str:
    """Return ``mobeats_identity``'s password, read from ``IDENTITY_DATABASE_URL``.

    WHY NOT A LITERAL IN THIS FILE (correction RISK-001, 2026-08-25)
    ---------------------------------------------------------
    This constant used to be a module-level ``_IDENTITY_PASSWORD`` holding the
    dev password verbatim, carrying a
    ``# noqa: S105 - dev/test credential, not a prod secret``. That claim was
    FALSE. (The value is deliberately not repeated here: a grep for the
    credential must not hit this file, and
    ``test_the_migration_module_contains_no_password_literal`` enforces that.)
    ``.gitlab/ci/deploy.yml`` runs ``alembic upgrade head``
    against the real database as part of every deploy, so the ``CREATE ROLE ...
    PASSWORD`` below executed in production with the committed value — and
    ``deploy.yml`` told the operator to copy that same value into the External
    Secrets entry. A repository-readable string was the production credential of
    the ONE role whose ``SELECT`` predicate on ``users`` is org-agnostic (with no
    org GUC set, ``identity_lookup_users`` ORs with ``tenant_isolation_users``
    and EVERY org's rows are visible, ``idp_subject`` included).

    WHY ``IDENTITY_DATABASE_URL`` AND NOT A NEW ENV VAR
    ------------------------------------------------------
    Because it removes a whole failure mode instead of moving it. The API
    connects with EXACTLY this DSN (``Settings.identity_database_url``, whose
    validator already refuses an empty value), so deriving the password from it
    makes "the migration set one password and the Secret carries another"
    unrepresentable rather than merely unlikely. It also adds no new setup
    anywhere: this variable is ALREADY a hard precondition for running any
    migration at all — ``env.py`` builds the whole ``Settings`` object at import
    time, so alembic cannot even start without it. ``apps/backend/.env``,
    ``tests/conftest.py``'s ``pytest_configure`` and the chart's dev
    ``secrets.yaml`` all already carry a throwaway dev password in that DSN, so
    local, container-test and in-cluster-dev runs keep working untouched.

    There is deliberately NO fallback and NO "is this production" heuristic. A
    heuristic would have to read something like ``APP_ENV``, which the migration
    Job does not set — so the dev default would have been chosen in production,
    which is precisely the defect being fixed. A DSN with no password fails
    loudly, everywhere, including locally.
    """
    dsn = os.environ.get(_IDENTITY_DSN_ENV, "").strip()
    if not dsn:
        raise RuntimeError(
            f"{_IDENTITY_DSN_ENV} must be set: this migration takes the "
            "`mobeats_identity` password from it so the role it creates and the DSN "
            "the API connects with can never disagree. See charts/mobeats-kb/"
            "templates/migration-job.yaml and .gitlab/ci/deploy.yml."
        )
    password = make_url(dsn).password
    if not password:
        raise RuntimeError(
            f"{_IDENTITY_DSN_ENV} carries no password. `CREATE ROLE mobeats_identity` "
            "needs one, and the API authenticates with it on every protected request. "
            "Point this variable at the real credential (in AWS: the "
            "IDENTITY_DATABASE_URL key of the mobeats-kb-app-secret Secret) rather "
            "than at a password-less placeholder."
        )
    return password


def upgrade() -> None:
    # ---- users: lifecycle + mutable idp_subject + revocation column ------- #
    op.execute(
        """
        ALTER TABLE users
          ADD COLUMN status text NOT NULL DEFAULT 'pending'
              CHECK (status IN ('pending', 'active', 'inactive')),
          ADD COLUMN idp_subject text NULL UNIQUE,
          ADD COLUMN activated_at timestamptz NULL,
          ADD COLUMN tokens_valid_from timestamptz NOT NULL DEFAULT now()
        """
    )
    # An `active` row MUST carry the subject it was activated for. Without this,
    # `status = 'active' AND idp_subject IS NULL` is a state the resolver's
    # subject guard has nothing to compare against, and the guard's earlier
    # `idp_subject is not None and ...` form resolved it for ANY token subject.
    # The code guard was made a positive match; this is the layer that does not
    # depend on remembering. Existing rows all default to 'pending', so the
    # constraint is satisfiable at migration time. The only writer today
    # (`_ACTIVATE_PENDING_SQL`) already sets both columns in one statement — the
    # constraint exists for the writers that do not exist yet (the `POST /users`
    # of S3).
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_active_requires_idp_subject "
        "CHECK (status <> 'active' OR idp_subject IS NOT NULL)"
    )

    # ---- role_grants: (user, scope, role) ---------------------------------- #
    # Scope shape THIS REVISION: exactly one of {org catch-all, collection_id}.
    # `area` is NOT a valid scope_type yet — S4 widens both this CHECK and the
    # scope_shape constraint when it adds the column.
    op.execute(
        """
        CREATE TABLE role_grants (
            id            uuid PRIMARY KEY,
            org_id        uuid NOT NULL REFERENCES orgs(id),
            user_id       uuid NOT NULL,
            scope_type    text NOT NULL CHECK (scope_type IN ('org', 'collection')),
            collection_id uuid NULL,
            role          text NOT NULL CHECK (role IN
                            ('org_admin', 'project_manager', 'analyst', 'qa', 'viewer')),
            granted_at    timestamptz NOT NULL DEFAULT now(),
            granted_by    uuid NULL,
            FOREIGN KEY (user_id, org_id)       REFERENCES users(id, org_id),
            FOREIGN KEY (collection_id, org_id) REFERENCES projects(id, org_id),
            FOREIGN KEY (granted_by, org_id)    REFERENCES users(id, org_id),
            CONSTRAINT role_grants_scope_shape CHECK (
                (scope_type = 'org'        AND collection_id IS NULL)
             OR (scope_type = 'collection' AND collection_id IS NOT NULL)
            )
        )
        """
    )
    # Two PARTIAL unique indexes — see module docstring for why not one
    # UNIQUE (user_id, scope_type, collection_id).
    op.execute(
        "CREATE UNIQUE INDEX role_grants_org_uq ON role_grants (user_id) WHERE scope_type = 'org'"
    )
    op.execute(
        "CREATE UNIQUE INDEX role_grants_collection_uq "
        "ON role_grants (user_id, collection_id) WHERE collection_id IS NOT NULL"
    )

    op.execute("ALTER TABLE role_grants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_grants FORCE  ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation_role_grants ON role_grants
            FOR ALL
            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON role_grants TO mobeats_app")

    # ---- mobeats_identity: the pre-GUC read role (design §4) --------------- #
    # The password NEVER reaches the SQL TEXT. It travels as a bind parameter
    # into a transaction-local GUC, and the DO block reads it back through
    # `current_setting` + `format(%L)`, which quotes it correctly whatever it
    # contains. This is not decoration: with the password now coming from the
    # environment it is no longer a known-safe literal, and an f-string into a
    # `$$`-quoted body would break (or be injectable) on a password holding a
    # quote or a `$$`. `is_local => true` scopes the GUC to alembic's own
    # transaction (`env.py`'s `context.begin_transaction()`), so it is gone at
    # COMMIT and never lands in another session's `pg_settings`.
    op.execute(
        sa.text(f"SELECT set_config('{_IDENTITY_PASSWORD_GUC}', :pw, true)").bindparams(
            pw=_identity_password()
        )
    )
    # noqa S608: the ONLY value interpolated into this f-string is
    # `_IDENTITY_PASSWORD_GUC`, a module-level constant holding a parameter
    # NAME. The password reaches the database exclusively as the bind
    # parameter of the `set_config` above and is re-read here through
    # `current_setting` + `format(%L)` — it never appears in SQL text, which
    # is the whole point of the two-step shape.
    op.execute(
        f"""
        DO $$
        DECLARE
            pw text := current_setting('{_IDENTITY_PASSWORD_GUC}');
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mobeats_identity') THEN
                EXECUTE format(
                    'CREATE ROLE mobeats_identity LOGIN NOINHERIT '
                    || 'NOCREATEROLE NOCREATEDB PASSWORD %L',
                    pw
                );
            END IF;
            ALTER ROLE mobeats_identity LOGIN NOINHERIT NOCREATEROLE NOCREATEDB;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user AND rolsuper) THEN
                ALTER ROLE mobeats_identity NOSUPERUSER NOBYPASSRLS NOREPLICATION;
            END IF;
        END
        $$
        """  # noqa: S608 - see below
    )
    # Clear it as soon as it is no longer needed. `is_local => true` already
    # bounds it to this transaction; this makes the window narrower still, so a
    # later statement in THIS migration cannot read it back by accident.
    op.execute(sa.text(f"SELECT set_config('{_IDENTITY_PASSWORD_GUC}', '', true)"))
    op.execute("GRANT USAGE ON SCHEMA public TO mobeats_identity")
    op.execute("REVOKE CREATE ON SCHEMA public FROM mobeats_identity")

    # SELECT of COLUMNS, not of the table — Postgres itself rejects any other
    # column; this is not a convention the code has to remember (R4).
    op.execute(
        "GRANT SELECT (id, org_id, email, status, idp_subject, tokens_valid_from) "
        "ON users TO mobeats_identity"
    )

    # The window this policy opens: the org GUC being empty/absent. With the GUC
    # set this policy matches nothing and `tenant_isolation_users` (no TO clause,
    # so it also applies to this role) is the only one left standing — which is
    # why the EFFECTIVE predicate for this role is the OR of the two, not this
    # one alone. See the module docstring; narrowing THIS policy does not close
    # the GUC-set path.
    op.execute(
        """
        CREATE POLICY identity_lookup_users ON users FOR SELECT
            TO mobeats_identity
            USING (NULLIF(current_setting('app.current_org_id', true), '') IS NULL)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS identity_lookup_users ON users")
    # `DROP OWNED BY`, not a list of REVOKEs — same precedent and same reason
    # as `20260816_0001_e6f7a8b9c0d1`'s downgrade for `mobeats_reconciler`:
    # `REVOKE SELECT ON users FROM mobeats_identity` (no column list) does
    # NOT clear the COLUMN-level ACL entries a column-scoped GRANT created,
    # and `DROP OWNED BY` sweeps every privilege the role holds in THIS
    # database in one statement regardless of column granularity.
    #
    # AND THE ROLE IS DELIBERATELY NOT DROPPED, for the same reason recorded
    # there: roles are CLUSTER-wide, grants are per-database. `DROP ROLE`
    # fails with `DependentObjectsStillExistError` while the role still holds
    # privileges in ANY other database of the same cluster — which is exactly
    # what happens in this test suite (it clones a migrated
    # `kb_test_template`, so the role has grants in at least two databases at
    # once) and in production the moment a second database exists. Found
    # running this downgrade for real
    # (`test_vector_persistence.py::test_migration_downgrade_removes_column_and_index`,
    # which downgrades through this revision as part of a longer chain), not
    # assumed.
    op.execute("DROP OWNED BY mobeats_identity")

    op.execute("DROP POLICY IF EXISTS tenant_isolation_role_grants ON role_grants")
    op.execute("DROP INDEX IF EXISTS role_grants_collection_uq")
    op.execute("DROP INDEX IF EXISTS role_grants_org_uq")
    op.execute("DROP TABLE IF EXISTS role_grants")

    # Explicit, though `DROP COLUMN` would cascade to a CHECK that references
    # only dropped columns: naming it keeps the rollback readable and survives a
    # future revision that keeps one of the two columns.
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_active_requires_idp_subject")

    op.execute(
        """
        ALTER TABLE users
          DROP COLUMN tokens_valid_from,
          DROP COLUMN activated_at,
          DROP COLUMN idp_subject,
          DROP COLUMN status
        """
    )
