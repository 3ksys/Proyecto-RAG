"""B2 RLS multi-tenant: orgs/users/projects/project_roles + RLS + mobeats_app role.

Revision ID: a1b2c3d4e5f6
Revises:
Create Date: 2026-06-03

THE most critical data-isolation migration of B2 (R7: cross-tenant leakage). It is
hand-written DDL (no autogenerate) because it creates a database ROLE, ENABLE +
FORCE ROW LEVEL SECURITY, and RLS POLICIES — none of which SQLAlchemy's ORM
metadata models.

Defense in depth (design §6.3):
  * Tables carry ``org_id`` (and ``project_id`` for roles) as NOT NULL FKs.
  * RLS is ENABLED and FORCED on every tenant table. FORCE matters: without it the
    table OWNER bypasses RLS, so even a migration/admin role would see all tenants.
  * The runtime role ``mobeats_app`` is created LOGIN NOINHERIT WITHOUT BYPASSRLS
    (and is NOT a superuser) — so the policies always apply to the app's queries.
    The OWNER role (the migration connection) stays separate from the app role.
  * Each policy filters by ``current_setting('app.current_org_id', true)::uuid``,
    the GUC set per-transaction with SET LOCAL by ``tenant_guc.set_tenant_guc``.
    Both USING (read/update/delete) and WITH CHECK (insert/update) are set so an
    INSERT with a mismatched org_id is rejected by the policy.

The ``mobeats_app`` password here is a dev/test value; in prod it comes from the
Secret ``mobeats-kb-postgres-secret``. The CREATE ROLE is idempotent so re-running
against a cluster that already has the role does not fail.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Dev/test password for the runtime app role. In K8s this is overridden from the
# Secret mobeats-kb-postgres-secret (the migration is re-run idempotently with the
# real password, or the role is created out-of-band). Kept here so the integration
# tests can connect as mobeats_app.
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - dev/test credential, not a prod secret

_TENANT_TABLES = ("orgs", "users", "projects", "project_roles")

# The 6 values of the domain Role value object (enums.py): the 5 PRD roles + none.
_ROLE_CHECK = "role IN ('org_admin','project_manager','analyst','qa','viewer','none')"


def upgrade() -> None:
    # ---- Tables (map the domain entities) ---------------------------------- #
    op.execute(
        """
        CREATE TABLE orgs (
            id          uuid PRIMARY KEY,
            name        text NOT NULL,
            created_at  timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    # users/projects carry a UNIQUE (id, org_id) so project_roles can reference them
    # with a COMPOSITE FK. id is already unique (PK), but Postgres requires a UNIQUE
    # constraint on the EXACT referenced column tuple for a composite FK to target.
    # This is what makes cross-tenant integrity a CONSTRAINT guarantee (R7), not just
    # a policy predicate the FK check could bypass (FK validation is not RLS-bound).
    op.execute(
        """
        CREATE TABLE users (
            id            uuid PRIMARY KEY,
            org_id        uuid NOT NULL REFERENCES orgs(id),
            email         text NOT NULL UNIQUE,
            display_name  text NOT NULL,
            created_at    timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE projects (
            id          uuid PRIMARY KEY,
            org_id      uuid NOT NULL REFERENCES orgs(id),
            name        text NOT NULL,
            created_at  timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id)
        )
        """
    )
    # project_roles uses COMPOSITE FKs ((user_id, org_id) and (project_id, org_id)) so
    # a row's org_id MUST match the org_id of BOTH the referenced user AND project.
    # This closes the cross-tenant integrity leak (R7): with GUC=org A you cannot
    # forge a project_role with org_id=A pointing at org B's user/project, because the
    # FK requires (user_id, A) and (project_id, A) to exist — and org B's rows have
    # org_id=B, so the composite FK fails BEFORE RLS even matters. The single-column
    # org_id FK to orgs is kept for the orgs relationship.
    op.execute(
        f"""
        CREATE TABLE project_roles (
            user_id     uuid NOT NULL,
            project_id  uuid NOT NULL,
            org_id      uuid NOT NULL REFERENCES orgs(id),
            role        text NOT NULL CHECK ({_ROLE_CHECK}),
            granted_at  timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, project_id),
            FOREIGN KEY (user_id, org_id) REFERENCES users(id, org_id),
            FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)
        )
        """
    )

    # ---- Runtime app role: NO BYPASSRLS, NOT superuser (the R7 guard) ------- #
    # Idempotent AND FAIL-CLOSED. The security-critical attributes (NOSUPERUSER,
    # NOBYPASSRLS, NOREPLICATION) are the CREATE ROLE DEFAULTS, so the role is safe
    # even when they are not stated explicitly. We still RE-ASSERT them via ALTER ROLE
    # to close the R7 leak (a role pre-created out-of-band WITH BYPASSRLS/SUPERUSER) —
    # but ONLY when the current role is a real SUPERUSER, because setting those three
    # attributes REQUIRES SUPERUSER. On managed Postgres (AWS RDS, B8) the master is
    # ``rds_superuser`` (NOT a real SUPERUSER): it cannot set them — and cannot grant
    # them to anyone either — so falling back to the safe defaults preserves the
    # isolation guarantee on RDS. The non-gated attributes (LOGIN, NOINHERIT,
    # NOCREATEROLE, NOCREATEDB) do not require SUPERUSER and are re-asserted always.
    # noqa S608: ``_APP_PASSWORD`` is a module-level constant (dev/test credential),
    # NOT user input — there is no injection surface here. PostgreSQL's CREATE ROLE
    # does not accept bind parameters, so the literal is interpolated by necessity.
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mobeats_app') THEN
                CREATE ROLE mobeats_app LOGIN NOINHERIT NOCREATEROLE NOCREATEDB
                    PASSWORD '{_APP_PASSWORD}';
            END IF;
            -- Non-superuser-gated attrs: re-assert ALWAYS (idempotent, no SUPERUSER needed).
            ALTER ROLE mobeats_app LOGIN NOINHERIT NOCREATEROLE NOCREATEDB;
            -- Superuser-gated attrs (NOSUPERUSER/NOBYPASSRLS/NOREPLICATION): re-assert
            -- ONLY as a real SUPERUSER (e.g. the CNPG owner). RDS (rds_superuser) skips
            -- this; the CREATE ROLE defaults already make the role safe there.
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user AND rolsuper) THEN
                ALTER ROLE mobeats_app NOSUPERUSER NOBYPASSRLS NOREPLICATION;
            END IF;
        END
        $$
        """  # noqa: S608
    )
    # Schema-level hardening: PUBLIC must not be able to CREATE objects in ``public``
    # (PG15+ default already removes it, but we do it EXPLICITLY so the isolation does
    # not depend on the engine version), and mobeats_app gets USAGE only — never
    # CREATE — so the app role cannot stage its own (RLS-free) tables in ``public``.
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA public TO mobeats_app")
    op.execute("REVOKE CREATE ON SCHEMA public FROM mobeats_app")
    # Minimal DML grants (no DDL, no ownership). The role can read/write rows but
    # every statement is still subject to RLS because it lacks BYPASSRLS.
    for table in _TENANT_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO mobeats_app")

    # ---- Enable AND force RLS on every tenant table ------------------------ #
    # FORCE → the policies apply even to the table owner; without it the owner
    # (and any future migration role) would silently bypass tenant isolation.
    for table in _TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # ---- Policies: filter by the per-transaction tenant GUC ---------------- #
    # orgs keys on id (the org IS the tenant); the rest key on org_id.
    #
    # NULLIF(current_setting(...), '') is CRITICAL and was a real finding: after a
    # SET LOCAL is reset at COMMIT on a reused (pooled) connection, the custom GUC
    # does NOT go back to NULL — Postgres returns an EMPTY STRING. A bare
    # ``current_setting('app.current_org_id', true)::uuid`` then raises
    # "invalid input syntax for type uuid: \"\"" → an unhandled ERROR (a 500),
    # instead of a clean 0-row filter. NULLIF maps '' → NULL → ``org_id = NULL`` is
    # false for every row → 0 rows. This is the fail-SAFE behavior: a missing/empty
    # tenant returns nothing, never another org's rows and never a cast crash (R7).
    op.execute(
        """
        CREATE POLICY tenant_isolation_orgs ON orgs
            FOR ALL
            USING (id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )
    for table in ("users", "projects", "project_roles"):
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
                FOR ALL
                USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
                WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            """
        )


def downgrade() -> None:
    for table in ("users", "projects", "project_roles"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_orgs ON orgs")
    op.execute("DROP TABLE IF EXISTS project_roles")
    op.execute("DROP TABLE IF EXISTS projects")
    op.execute("DROP TABLE IF EXISTS users")
    op.execute("DROP TABLE IF EXISTS orgs")
    # Revoke is implicit on table drop; drop the role last (idempotent).
    op.execute("DROP ROLE IF EXISTS mobeats_app")
