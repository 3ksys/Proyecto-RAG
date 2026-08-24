"""identity-authz-and-areas — S4: `areas`, `projects.area_id`, `role_grants.area_id`.

Revision ID: d1e2f3a4b5c6
Revises: c0d1e2f3a4b5
Create Date: 2026-08-24

Hand-written DDL (no autogenerate). env.py has target_metadata=None.

WHAT THIS MIGRATION ADDS (design.md §1.2, §2, §6)
---------------------------------------------------
1. ``areas (id, org_id, name, created_at)`` — the middle scope level between
   ``org`` and ``collection``. RLS ENABLE + FORCE, same policy language as
   every other tenant table (``NULLIF(current_setting(...), '')``).
2. ``projects.area_id`` — nullable, composite FK to ``areas(id, org_id)``. This
   is what §6 reads to expand an area grant to its collections: ``SELECT id
   FROM projects WHERE org_id = :org AND area_id = :area``.
3. ``role_grants.area_id`` — nullable, composite FK to ``areas(id, org_id)``,
   plus the widened THREE-BRANCH ``role_grants_scope_shape`` CHECK and the
   widened ``scope_type`` CHECK (adds ``'area'``) and the new partial unique
   index ``role_grants_area_uq`` (at most one grant per (user, area)).

WHY THIS DID NOT LAND IN S1 (design.md §1.2)
-----------------------------------------------
``areas`` is deliberately a SEPARATE, LATER migration rather than part of
``c0d1e2f3a4b5``. The repo has the opposite precedent on record —
``app.current_project_ids`` is set on EVERY request and NO policy reads it,
"it is decorative" (`tenant_guc.py:47-52`) — and the norm that came out of
that is to never ship inert structure. S1's ``role_grants`` CHECK only allowed
``org``/``collection`` because nothing in S1 could populate ``scope_type =
'area'``; THIS migration is the one thing that can, and it ships together
with the adapter wiring that reads it (task 6.3).

``UNIQUE (id, org_id)`` ON ``areas`` — REQUIRED, NOT DECORATIVE
-------------------------------------------------------------------
Postgres requires a UNIQUE (or PK) constraint on the EXACT column tuple a
composite FK targets. Both ``projects.area_id`` and ``role_grants.area_id``
reference ``areas(id, org_id)``, so without this constraint neither FK could
be created — same pattern ``users``/``projects`` already carry
(``20260603_0001_a1b2c3d4e5f6``) for the FKs that target THEM.

WHY THE SHAPE CHECK IS DROPPED AND RECREATED, NOT ALTERED IN PLACE
-----------------------------------------------------------------------
Postgres has no ``ALTER CONSTRAINT ... CHECK (...)`` — a CHECK constraint is
immutable once created. Widening it is DROP + ADD, same as widening
``scope_type``'s enumeration CHECK below.

ROLLBACK CONTRACT
-------------------
``downgrade()`` reverses in FK-dependency order: drop the widened
``role_grants`` CHECKs and the area-scope index/column first (role_grants
references areas, not the other way around), then drop ``projects.area_id``
and its index, THEN drop ``areas`` itself (its RLS policy is dropped
implicitly by ``DROP TABLE``). Reverting re-creates the S1 two-branch shape
CHECK and the S1 ``scope_type IN ('org', 'collection')`` CHECK — declared
explicitly, not left to cascade, so a reader does not have to diff two
migrations to know what the schema looks like after a downgrade.

Downgrading DESTROYS every ``area`` grant and every ``areas.area_id``
assignment recorded since this migration landed — declared, not hidden: S4 is
new capability, there is nothing from before it to preserve.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "d1e2f3a4b5c6"
down_revision: str = "c0d1e2f3a4b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---- areas: the middle scope level ------------------------------------- #
    op.execute(
        """
        CREATE TABLE areas (
            id         uuid PRIMARY KEY,
            org_id     uuid NOT NULL REFERENCES orgs(id),
            name       text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id),
            UNIQUE (org_id, name)
        )
        """
    )
    op.execute("ALTER TABLE areas ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE areas FORCE  ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation_areas ON areas
            FOR ALL
            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON areas TO mobeats_app")

    # ---- projects.area_id: what §6 reads to expand an area to collections -- #
    op.execute(
        """
        ALTER TABLE projects
          ADD COLUMN area_id uuid NULL,
          ADD FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)
        """
    )
    op.execute("CREATE INDEX projects_area_idx ON projects (org_id, area_id)")

    # ---- role_grants: widen to the third scope ----------------------------- #
    op.execute(
        """
        ALTER TABLE role_grants
          ADD COLUMN area_id uuid NULL,
          ADD FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)
        """
    )

    # A CHECK constraint cannot be ALTERed in place — drop the S1 two-branch
    # shape and the S1 two-value scope_type enum, recreate both widened to
    # three.
    op.execute("ALTER TABLE role_grants DROP CONSTRAINT role_grants_scope_shape")
    op.execute(
        """
        ALTER TABLE role_grants ADD CONSTRAINT role_grants_scope_shape CHECK (
            (scope_type = 'org'        AND area_id IS NULL     AND collection_id IS NULL)
         OR (scope_type = 'area'       AND area_id IS NOT NULL AND collection_id IS NULL)
         OR (scope_type = 'collection' AND area_id IS NULL     AND collection_id IS NOT NULL)
        )
        """
    )
    op.execute("ALTER TABLE role_grants DROP CONSTRAINT role_grants_scope_type_check")
    op.execute(
        "ALTER TABLE role_grants ADD CONSTRAINT role_grants_scope_type_check "
        "CHECK (scope_type IN ('org', 'area', 'collection'))"
    )

    # Third partial unique index — at most one grant per (user, area), same
    # "NULLS are distinct, so two partial indexes instead of one NULLS-tolerant
    # UNIQUE" reasoning as the org/collection pair in c0d1e2f3a4b5.
    op.execute(
        "CREATE UNIQUE INDEX role_grants_area_uq "
        "ON role_grants (user_id, area_id) WHERE area_id IS NOT NULL"
    )


def downgrade() -> None:
    # role_grants first — it references areas, not the reverse.
    #
    # DESTRUCTIVE, DECLARED: every 'area'-scoped grant is deleted before the
    # narrower S1 CHECKs are restored. Re-adding `role_grants_scope_type_check
    # CHECK (scope_type IN ('org', 'collection'))` VALIDATES against existing
    # rows immediately — leaving an 'area' row in place would make the
    # downgrade itself fail with a constraint-violation error instead of
    # completing. This is the area-scope equivalent of c0d1e2f3a4b5's
    # downgrade dropping `role_grants` entirely: S4 is new capability, there
    # is no prior 'area' grant to preserve.
    op.execute("DELETE FROM role_grants WHERE scope_type = 'area'")
    op.execute("DROP INDEX IF EXISTS role_grants_area_uq")
    op.execute("ALTER TABLE role_grants DROP CONSTRAINT IF EXISTS role_grants_scope_type_check")
    op.execute(
        "ALTER TABLE role_grants ADD CONSTRAINT role_grants_scope_type_check "
        "CHECK (scope_type IN ('org', 'collection'))"
    )
    op.execute("ALTER TABLE role_grants DROP CONSTRAINT IF EXISTS role_grants_scope_shape")
    op.execute(
        """
        ALTER TABLE role_grants ADD CONSTRAINT role_grants_scope_shape CHECK (
            (scope_type = 'org'        AND collection_id IS NULL)
         OR (scope_type = 'collection' AND collection_id IS NOT NULL)
        )
        """
    )
    op.execute("ALTER TABLE role_grants DROP COLUMN IF EXISTS area_id")

    op.execute("DROP INDEX IF EXISTS projects_area_idx")
    op.execute("ALTER TABLE projects DROP COLUMN IF EXISTS area_id")

    op.execute("DROP POLICY IF EXISTS tenant_isolation_areas ON areas")
    op.execute("DROP TABLE IF EXISTS areas")
