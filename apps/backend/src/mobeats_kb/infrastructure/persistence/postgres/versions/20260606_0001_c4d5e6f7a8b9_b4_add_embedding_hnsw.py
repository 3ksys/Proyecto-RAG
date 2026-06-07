"""B4.3 — Add embedding vector(1024) column + HNSW partial index to chunks.

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-06-06

Hand-written DDL (no autogenerate). env.py has target_metadata=None.
Depends on B3 migration (b3c4d5e6f7a8) which created sources + chunks tables
with RLS. This migration does NOT touch B3 — it only extends chunks.

Design §4 (ADR D1 + D2):
  - D1: vector(1024) — BGE-m3 real dimension (NOT 768, that was a copy-paste error).
    The column acts as the last line of defense: any vector with dim != 1024
    causes a Postgres error at INSERT time.
  - D2: HNSW index with m=16, ef_construction=64, vector_cosine_ops, partial
    WHERE deleted_at IS NULL — same pattern as ix_chunks_source_active (B3).
    Cosine similarity is the metric B5 will use for retrieval.
    HNSW (not IVFFlat) because: no need for reindex, better for dynamic inserts,
    good recall out-of-the-box.

The embedding column is NULLABLE: chunks from B3 (persisted before B4) keep
embedding = NULL and remain valid. B4 backfill is out of scope.

This migration runs CREATE EXTENSION IF NOT EXISTS vector FIRST (idempotent): in
prod B1 already created it (ADR-017, postInitApplicationSQL) so it is a no-op; in
testcontainers / fresh DBs it makes the vector type resolvable. The DB image MUST
ship the pgvector binaries (pgvector/pgvector:pg16 in tests; CNPG image in prod).

downgrade() drops the index BEFORE the column (dependency order).
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "c4d5e6f7a8b9"
down_revision: str = "b3c4d5e6f7a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Ensure the pgvector extension exists BEFORE using the vector type.
    # In prod B1 already creates it (ADR-017, postInitApplicationSQL), so this is an
    # idempotent no-op there. In testcontainers / any fresh DB it is what makes
    # vector(1024) resolvable. IF NOT EXISTS → safe to re-run; pgvector is a trusted
    # extension so the owner/app role can create it. The DB image MUST ship the
    # pgvector binaries (pgvector/pgvector:pg16 in tests; the CNPG image in prod).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Add nullable embedding column to chunks.
    # vector(1024): pgvector enforces exact dimension at INSERT — any other dim
    # raises "expected 1024 dimensions, not N". This is D1's last-resort guard.
    op.execute(
        "ALTER TABLE chunks ADD COLUMN embedding vector(1024)"
    )

    # Create partial HNSW index over active (non-deleted) chunks only.
    # - USING hnsw: Hierarchical Navigable Small World graph (D2)
    # - vector_cosine_ops: cosine distance — the metric B5 retrieval uses
    # - WITH (m=16, ef_construction=64): recall/build-time balance per D2
    # - WHERE deleted_at IS NULL: partial, mirrors ix_chunks_source_active (B3 §8.1)
    #   HNSW cannot index NULLs anyway, so this condition is also the correct guard
    op.execute(
        "CREATE INDEX ix_chunks_embedding_hnsw ON chunks "
        "USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64) "
        "WHERE deleted_at IS NULL"
    )


def downgrade() -> None:
    # Drop index FIRST (depends on column), then drop column.
    op.execute("DROP INDEX IF EXISTS ix_chunks_embedding_hnsw")
    op.execute("ALTER TABLE chunks DROP COLUMN IF EXISTS embedding")
