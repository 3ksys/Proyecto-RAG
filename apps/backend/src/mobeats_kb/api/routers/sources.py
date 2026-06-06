"""Router for POST /projects/{project_id}/sources (B3.2 + B3.11, design §2.2).

Entrypoint for source ingestion:
  1. Authorize WRITE on the project (require(Action.WRITE)).
  2. Generate a source_id (UUID).
  3. INSERT the source row into the sources table (B3.11 — Fase 9).
  4. Enqueue the ingest_source job via QueuePort.
  5. Return 201 Created with {source_id, job_id, status="queued"}.

B3.11 closes the gap: the endpoint persists the Source row BEFORE enqueuing so
the worker can UPDATE sources.status and INSERT chunks (FK: chunks.source_id
REFERENCES sources.id) without a ForeignKeyViolationError.

TRANSACTION DESIGN (B3.11):
  The INSERT is committed in its OWN atomic transaction (a single async with
  sessionmaker().begin() block) BEFORE queue.enqueue() is called. This guarantees:
  - In production: the worker (async, later) sees the committed row.
  - In E2E tests with InlineExecutingQueuePort: the worker runs synchronously
    during the request, but after the INSERT transaction has already committed,
    so it sees the row under READ COMMITTED isolation.
  Using get_db_session (a yield dependency that commits after the endpoint
  returns) would NOT work for the inline queue case because the INSERT would
  still be in-flight (uncommitted) when run_ingest_source executes.

Queue adapter (ArqQueueAdapter) connects to Valkey (Fase 6 / B3.4).
"""

from __future__ import annotations

import json
import uuid

import sqlalchemy as sa
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from mobeats_kb.api.dependencies import get_queue_port
from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.sources import CreateSourceRequest, CreateSourceResponse
from mobeats_kb.application.services.rbac import Action
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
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
        403: {"model": ProblemDetail, "description": "Forbidden — insufficient role or not a member"},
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
    2. Generate a source UUID.
    3. INSERT INTO sources in an immediately-committed atomic transaction.
       The GUC is set inside the transaction (design §0.1 invariant).
    4. Enqueue the ingest_source background job (QueuePort).
    5. Return 201 Created {source_id, job_id, status="queued"}.

    Security:
      - org_id ALWAYS from claims (never from the request body).
      - project_id from the URL path; RBAC already validated membership.
      - The queue payload carries the tenant context (claims.org_id/project_ids)
        so the worker can set the tenant GUC in its own transaction.
      - source_type comes from body.config.type (discriminated union).

    WHY INSERT before enqueue (in its own committed transaction):
      The worker's IngestDocumentUseCase calls persist_chunks which INSERT INTO
      chunks with a FK (source_id, org_id) REFERENCES sources(id, org_id).
      Without the sources row the worker fails with ForeignKeyViolationError.

      The INSERT MUST be in its own committed transaction (not get_db_session's
      yield dependency) because InlineExecutingQueuePort (E2E test) runs the
      worker synchronously during the request — if the INSERT were still open
      (uncommitted), the worker's READ COMMITTED session would not see it.
      In production, Arq picks up the job AFTER the request transaction commits,
      so timing is not an issue there — but using a separate committed txn here
      is the correct design for both cases (design §4.3 / B3.11).
    """
    source_id = str(uuid.uuid4())

    # Step 3: INSERT INTO sources in an immediately-committed atomic transaction.
    # The GUC must be SET LOCAL inside the same transaction that does the INSERT
    # (design §0.1: GUC before any SQL, SET LOCAL so it clears after commit).
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            await conn.execute(
                sa.text(
                    "INSERT INTO sources "
                    "(id, org_id, project_id, name, source_type, config, status) "
                    "VALUES (:id, :org_id, :project_id, :name, :source_type, "
                    "CAST(:config AS jsonb), :status)"
                ),
                {
                    "id": source_id,
                    "org_id": claims.org_id,
                    "project_id": project_id,
                    "name": body.name,
                    "source_type": body.config.type,
                    "config": json.dumps(body.config.model_dump()),
                    "status": "queued",
                },
            )
        # session.begin() auto-commits here — the row is visible to other connections

    # Step 4: Enqueue the ingestion job with tenant context.
    # IMPORTANT: body.config is a SourceConfig Pydantic model (Fase 4 / B3.6).
    # The domain entity Source.config is dict[str, object] OPAQUE — call
    # model_dump() here so the worker/domain never receives a Pydantic model
    # (requirement: config-opaco-en-la-entidad, design §6).
    # Payload contract (design §4.3): {org_id, project_ids, source_id, source_type,
    # config, storage_key}. storage_key=None means the worker derives the key as
    # {org_id}/{source_id}/{filename} (design §4.3 fallback).
    # org_id ALWAYS from claims — never from the request body (security invariant).
    job_id = await queue.enqueue(
        "ingest_source",
        {
            "org_id": claims.org_id,
            "project_ids": list(claims.project_ids),
            "source_id": source_id,
            "source_type": body.config.type,
            "config": body.config.model_dump(),
            "storage_key": None,
        },
    )

    return CreateSourceResponse(source_id=source_id, job_id=job_id, status="queued")
