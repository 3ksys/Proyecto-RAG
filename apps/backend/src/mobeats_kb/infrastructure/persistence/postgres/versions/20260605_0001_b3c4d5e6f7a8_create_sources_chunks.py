"""B3.11 — Create sources + chunks tables with RLS (Fase 9).

Revision ID: b3c4d5e6f7a8
Revises: a1b2c3d4e5f6
Create Date: 2026-06-05

Hand-written DDL (no autogenerate). env.py has target_metadata=None.
Depends on B2 migration (a1b2c3d4e5f6) which created:
  - orgs, users, projects, project_roles tables
  - mobeats_app role (no BYPASSRLS)
  - RLS policies on those tables

This migration replicates the EXACT hardened B2 RLS pattern on two new tables:
  - sources: ingestion source per project
  - chunks: text fragments of a source (NO embedding column — B4 adds vector(1024))

Design §8 is the authoritative DDL source. Key decisions:
  - UNIQUE(id, org_id) on sources enables the composite FK from chunks
  - FOREIGN KEY (project_id, org_id) on both tables closes cross-tenant integrity (R3)
  - FOREIGN KEY (source_id, org_id) on chunks ties every chunk to its source IN the same tenant
  - NULLIF(current_setting('app.current_org_id', true), '')::uuid is CRITICAL:
    after SET LOCAL resets at COMMIT on a pooled connection, the custom GUC returns
    an empty string (not NULL), which would cause a cast crash (500). NULLIF maps
    '' → NULL → 0 rows (fail-safe, R7).
  - FORCE ROW LEVEL SECURITY: even the table owner is filtered — without it the
    migration role could bypass RLS.
  - NO embedding column in B3. B4 adds vector(1024) + ivfflat/hnsw index.

downgrade() drops chunks before sources (FK dependency order).
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "b3c4d5e6f7a8"
down_revision: str = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---- sources table ---------------------------------------------------- #
    # UNIQUE(id, org_id) is needed so chunks can reference it with a COMPOSITE
    # FK (source_id, org_id). id is already unique as PK, but Postgres requires
    # an explicit UNIQUE constraint on the exact referenced column tuple for a
    # composite FK to work. This is the same pattern as B2 (users/projects).
    op.execute(
        """
        CREATE TABLE sources (
            id          uuid PRIMARY KEY,
            org_id      uuid NOT NULL REFERENCES orgs(id),
            project_id  uuid NOT NULL,
            name        text NOT NULL,
            source_type text NOT NULL CHECK (source_type IN
                          ('google_drive','openproject','transcript','video','manual')),
            config      jsonb NOT NULL DEFAULT '{}'::jsonb,
            source_url  text,
            status      text NOT NULL DEFAULT 'queued'
                          CHECK (status IN
                            ('queued','processing','completed','failed','pending_transcription')),
            version     integer NOT NULL DEFAULT 1,
            created_at  timestamptz NOT NULL DEFAULT now(),
            deleted_at  timestamptz,
            UNIQUE (id, org_id),
            FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)
        )
        """
    )

    # ---- chunks table ----------------------------------------------------- #
    # No embedding column in B3. B4 adds vector(1024) + index.
    # FOREIGN KEY (project_id, org_id) and (source_id, org_id) are composite FKs
    # that close cross-tenant integrity (R3 / design §8): a chunk can only reference
    # a source and project that belong to the SAME org_id. Without this, an attacker
    # with GUC=org A could create a chunk with org_id=A pointing at a source of org B
    # (FK validation is not subject to RLS on the referenced table).
    op.execute(
        """
        CREATE TABLE chunks (
            id          uuid PRIMARY KEY,
            org_id      uuid NOT NULL REFERENCES orgs(id),
            project_id  uuid NOT NULL,
            source_id   uuid NOT NULL,
            text        text NOT NULL,
            source_type text NOT NULL,
            source_url  text NOT NULL DEFAULT '',
            chunk_index integer NOT NULL,
            language    text NOT NULL DEFAULT 'en',
            version     integer NOT NULL DEFAULT 1,
            created_at  timestamptz NOT NULL DEFAULT now(),
            deleted_at  timestamptz,
            FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id),
            FOREIGN KEY (source_id, org_id)  REFERENCES sources(id, org_id)
        )
        """
    )

    # Partial index for efficient reads of active (non-deleted) chunks per source.
    # Used by the worker and RAG queries (B5) — design §8.1.
    op.execute(
        "CREATE INDEX ix_chunks_source_active ON chunks (source_id) WHERE deleted_at IS NULL"
    )

    # ---- DML grants to the runtime app role ------------------------------- #
    # mobeats_app has no BYPASSRLS (created by B2 migration). Every statement
    # it executes is subject to the RLS policies below.
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON sources TO mobeats_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON chunks  TO mobeats_app")

    # ---- Enable AND force RLS --------------------------------------------- #
    # FORCE: policies apply even to the table owner (same pattern as B2).
    op.execute("ALTER TABLE sources ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sources FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chunks  ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chunks  FORCE ROW LEVEL SECURITY")

    # ---- Tenant isolation policies --------------------------------------- #
    # NULLIF(current_setting(..., true), '')::uuid is the hardened B2 pattern:
    #   - true = missing_ok: GUC not set → returns '' not NULL
    #   - NULLIF → maps '' to NULL → org_id = NULL is false → 0 rows (fail-safe)
    # Both USING (read/update/delete visibility) and WITH CHECK (insert/update)
    # are set so an INSERT or UPDATE with mismatched org_id is rejected.
    op.execute(
        """
        CREATE POLICY tenant_isolation_sources ON sources FOR ALL
            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )
    op.execute(
        """
        CREATE POLICY tenant_isolation_chunks ON chunks FOR ALL
            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    # Drop policies first, then tables in FK-dependency order: chunks before sources.
    op.execute("DROP POLICY IF EXISTS tenant_isolation_chunks ON chunks")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_sources ON sources")
    op.execute("DROP INDEX IF EXISTS ix_chunks_source_active")
    op.execute("DROP TABLE IF EXISTS chunks")
    op.execute("DROP TABLE IF EXISTS sources")
