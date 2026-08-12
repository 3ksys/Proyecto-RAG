"""web-source-upload-and-delete — add sources.storage_key (design.md D1).

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-08-11

Hand-written DDL (no autogenerate). env.py has target_metadata=None.
Depends on the B3 migration (b3c4d5e6f7a8) which created the ``sources`` table
and on B4 (c4d5e6f7a8b9), the current head.

design.md D1: persist the raw-bucket object key at upload time instead of
re-deriving it at delete time. Purely additive — nullable, no backfill, no
destructive DDL:
  - Existing rows (all 4 JSON source types, created before this change) keep
    ``storage_key IS NULL``; the DELETE endpoint (shipped in this same change)
    falls back to deriving the legacy key from ``config->>'filename'``.
  - Only the upload endpoint (also shipped in this same change) ever writes a
    non-NULL value.

ROLLBACK CONTRACT — read this before running ``downgrade()`` against a live
environment. ``downgrade()`` drops the column, and this is NOT a DB-only-safe
rollback:

  ``SQLASourceRepository.insert()`` (shipped in this same change) NAMES
  ``storage_key`` in its INSERT statement for EVERY source type — it writes NULL
  for the 4 JSON types, but the column still has to exist for the statement to
  parse. Dropping the column under a running new app therefore breaks
  ``POST /projects/{id}/sources`` for ALL FIVE source types with an
  UndefinedColumn error surfacing as a 500, not just the upload path.

  So the order is: **roll the application image back FIRST, then downgrade the
  database.** This matters operationally because the migration Job is deployed
  independently of the app (see docs/setup/b8-app-deploy-plan.md: RDS → secrets →
  migration → app), which makes "DB rolled back, app still new" a reachable state
  rather than a hypothetical one.

Losing the persisted keys is the expected data cost of downgrading past this
revision; the delete path falls back to deriving the legacy key from
``config->>'filename'``.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "d5e6f7a8b9c0"
down_revision: str = "c4d5e6f7a8b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable, no default: legacy rows (all 5 source types created before this
    # change) simply have storage_key = NULL. No backfill — there is nothing to
    # backfill from (the raw key was never persisted before).
    op.execute("ALTER TABLE sources ADD COLUMN storage_key text")


def downgrade() -> None:
    op.execute("ALTER TABLE sources DROP COLUMN IF EXISTS storage_key")
