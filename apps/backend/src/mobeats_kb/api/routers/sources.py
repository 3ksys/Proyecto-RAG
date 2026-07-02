"""Router for POST /projects/{project_id}/sources (B3.2 + B3.11, design §2.2).

Entrypoint for source ingestion:
  1. Authorize WRITE on the project (require(Action.WRITE)).
  2. Generate a source_id (UUID) and build the Source domain entity.
  3. Persist the Source row via SourceRepositoryPort (status='queued').
  4. Enqueue the ingest_source job via QueuePort.
  5. Return 201 Created with {source_id, job_id, status="queued"}.

The endpoint persists the Source row BEFORE enqueuing so the worker can UPDATE
sources.status and INSERT chunks (FK: chunks.(source_id, org_id) REFERENCES
sources(id, org_id)) without a ForeignKeyViolationError.

HEXAGONAL BOUNDARY (deuda #1 refactor):
  The raw INSERT lived inline here as sa.text(...). It now lives behind
  SourceRepositoryPort (SQLASourceRepository) — the SAME pattern the worker uses
  with ChunkRepositoryPort/SQLAChunkRepository. This router no longer knows the
  sources table schema; it speaks the domain (Source entity) + a port. The router
  remains the composition root for the request: it owns the transaction and sets
  the tenant GUC, exactly as the worker owns its own transaction.

TRANSACTION DESIGN (B3.11):
  The INSERT is committed in its OWN atomic transaction (a single
  ``async with sessionmaker().begin()`` block) BEFORE queue.enqueue(). This
  guarantees:
  - In production: the worker (async, later) sees the committed row.
  - In E2E tests with InlineExecutingQueuePort: the worker runs synchronously
    during the request, but after the INSERT transaction has already committed,
    so it sees the row under READ COMMITTED isolation.
  Using a yield dependency that commits after the endpoint returns would NOT work
  for the inline queue case (the INSERT would still be uncommitted when the
  worker runs).

Queue adapter (ArqQueueAdapter) connects to Valkey (Fase 6 / B3.4).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import get_queue_port
from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.sources import (
    CreateSourceRequest,
    CreateSourceResponse,
    ListSourcesResponse,
    SourceSummary,
)
from mobeats_kb.application.services.rbac import Action
from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import OrgId, ProjectId, SourceId
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.queue_port import QueuePort

router = APIRouter()


@router.post(
    "/projects/{project_id}/sources",
    status_code=201,
    response_model=CreateSourceResponse,
    summary="Ingest a new source into a project",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
        422: {"model": ProblemDetail, "description": "Invalid request body"},
    },
)
async def create_source(
    project_id: str,
    body: CreateSourceRequest,
    claims: Claims = Depends(require(Action.WRITE)),
    queue: QueuePort = Depends(get_queue_port),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> CreateSourceResponse:
    """Create a new ingestion source for a project (B3.11).

    1. Validate body + RBAC (WRITE on project_id via claims).
    2. Build the Source domain entity (source_id generated here).
    3. Persist it via SourceRepositoryPort in an immediately-committed atomic
       transaction with the tenant GUC set (design §0.1 invariant).
    4. Enqueue the ingest_source background job (QueuePort).
    5. Return 201 Created {source_id, job_id, status="queued"}.

    Security:
      - org_id ALWAYS from claims (never from the request body).
      - project_id from the URL path; RBAC already validated membership.
      - The queue payload carries the tenant context (claims.org_id/project_ids)
        so the worker can set the tenant GUC in its own transaction.
      - source_type comes from body.config.type (discriminated union).

    WHY persist before enqueue (in its own committed transaction):
      The worker's IngestDocumentUseCase calls persist_chunks which INSERT INTO
      chunks with a FK (source_id, org_id) REFERENCES sources(id, org_id).
      Without the sources row the worker fails with ForeignKeyViolationError.

      The INSERT MUST be in its own committed transaction (not a yield
      dependency) because InlineExecutingQueuePort (E2E test) runs the worker
      synchronously during the request — if the INSERT were still open
      (uncommitted), the worker's READ COMMITTED session would not see it. In
      production, Arq picks up the job AFTER the request transaction commits.
    """
    source_id = str(uuid.uuid4())

    # config is opaque to the domain (dict[str, object]); model_dump() once,
    # reuse for both the entity and the queue payload so the worker/domain never
    # receive a Pydantic model (requirement: config-opaco-en-la-entidad, design §6).
    config_dict = body.config.model_dump()

    # Build the domain entity. org_id ALWAYS from claims (security invariant);
    # project_id from the URL path (RBAC already validated membership).
    source = Source(
        id=SourceId(source_id),
        org_id=OrgId(claims.org_id),
        project_id=ProjectId(project_id),
        name=body.name,
        source_type=SourceType(body.config.type),
        config=config_dict,
        created_at=datetime.now(UTC),
    )

    # Persist the Source via the repository port, inside an immediately-committed
    # atomic transaction. The GUC is SET LOCAL inside the same transaction (design
    # §0.1: GUC before any SQL, cleared after commit). The repo owns NO transaction
    # and sets NO GUC — this router is the composition root, like the worker.
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            repo = SQLASourceRepository(conn)
            await repo.insert(source)
        # session.begin() auto-commits here — the row is visible to other connections

    # Enqueue the ingestion job with tenant context.
    # Payload contract (design §4.3): {org_id, project_ids, source_id, source_type,
    # config, storage_key}. storage_key=None means the worker derives the key as
    # {org_id}/{source_id}/{filename}. org_id ALWAYS from claims.
    job_id = await queue.enqueue(
        "ingest_source",
        {
            "org_id": claims.org_id,
            "project_ids": list(claims.project_ids),
            "source_id": source_id,
            "source_type": body.config.type,
            "config": config_dict,
            "storage_key": None,
        },
    )

    return CreateSourceResponse(source_id=source_id, job_id=job_id, status="queued")


# ---------------------------------------------------------------------------
# GET /projects/{project_id}/sources — Phase 2, T2-02/T2-03, R-GS-01..R-GS-07
# ---------------------------------------------------------------------------

_LIST_SOURCES_SQL = text(
    """
    SELECT
        s.name,
        s.source_type,
        s.status,
        COUNT(c.id) FILTER (WHERE c.deleted_at IS NULL) AS chunk_count
    FROM sources s
    LEFT JOIN chunks c ON c.source_id = s.id AND c.org_id = s.org_id
    WHERE s.project_id = :pid
      AND s.deleted_at IS NULL
    GROUP BY s.id, s.name, s.source_type, s.status
    ORDER BY s.created_at DESC
    """
)


@router.get(
    "/projects/{project_id}/sources",
    response_model=ListSourcesResponse,
    summary="List ingested sources for a project (read-only)",
    tags=["sources"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
    },
)
async def list_sources(
    project_id: str,
    claims: Claims = Depends(require(Action.READ)),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListSourcesResponse:
    """Return a read-only list of sources for a project with their chunk counts (R-GS-01..07).

    Security:
      - RBAC: require(Action.READ) — Viewer and above.
      - RLS: tenant GUC (app.current_org_id) set via SET LOCAL inside the transaction.
        After COMMIT on a pooled connection the GUC resets to '' → RLS sees NULLIF('',
        '')::uuid = NULL → 0 rows (fail-safe). Cross-tenant queries return [].

    Query design:
      - LEFT JOIN chunks so sources with 0 active chunks appear with chunk_count=0.
      - COUNT FILTER (WHERE c.deleted_at IS NULL) excludes soft-deleted chunks.
      - WHERE s.deleted_at IS NULL excludes soft-deleted sources.
      - GROUP BY s.id so each source appears exactly once regardless of chunk count.

    Response shape (R-GS-02):
      {sources: [{name, type, status, chunk_count}]}
      Field 'type' is populated from the source_type DB column via Pydantic alias.
    """
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            result = await conn.execute(_LIST_SOURCES_SQL, {"pid": project_id})
            rows = result.fetchall()

    sources = [
        SourceSummary(
            name=row[0],
            type=row[1],  # field name 'type'; alias 'source_type' used for dict construction
            status=row[2],
            chunk_count=int(row[3]),
        )
        for row in rows
    ]
    return ListSourcesResponse(sources=sources)
