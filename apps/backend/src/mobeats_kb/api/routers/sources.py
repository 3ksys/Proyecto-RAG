"""Router for POST /projects/{project_id}/sources (B3.2, design §2.2).

Entrypoint for source ingestion:
  1. Authorize WRITE on the project (require(Action.WRITE)).
  2. Generate a source_id (UUID).
  3. Enqueue the ingest_source job via QueuePort.
  4. Return 201 Created with {source_id, job_id, status="queued"}.

DB persistence of the Source entity is DEFERRED to Fase 9 (B3.11).
In B3.2, the endpoint establishes the CONTRACT: it generates a source_id,
enqueues via QueuePort, and returns 201. Tests override QueuePort via
dependency_overrides. No SQL is executed here — that comes in B3.11.

Queue adapter (ArqQueueAdapter) is DEFERRED to Fase 6 (B3.4). In B3.2
``get_queue_port`` returns a stub that generates fake job IDs.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from mobeats_kb.api.dependencies import get_queue_port
from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.sources import CreateSourceRequest, CreateSourceResponse
from mobeats_kb.application.services.rbac import Action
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
) -> CreateSourceResponse:
    """Create a new ingestion source for a project.

    Validates the request, authorizes WRITE on the project, generates a source
    UUID, enqueues the ingest_source background job, and returns 201 Created.

    SCOPE DEFERRALS:
      - DB persistence (INSERT into sources table): Fase 9 / B3.11.
      - Real ArqQueueAdapter (Valkey): Fase 6 / B3.4.

    Security:
      - org_id ALWAYS from claims (never from the request body).
      - project_id from the URL path; RBAC already validated membership.
      - The queue payload carries the tenant context (claims.org_id/project_ids)
        so the worker can set the tenant GUC in its own transaction.
    """
    source_id = str(uuid.uuid4())

    # Enqueue the ingestion job with tenant context.
    # The real adapter (Fase 6) will connect to Valkey. Tests override via
    # dependency_overrides[get_queue_port].
    #
    # IMPORTANT: body.config is a SourceConfig Pydantic model (Fase 4 / B3.6).
    # The domain entity Source.config is dict[str, object] OPAQUE — call
    # model_dump() here so the worker/domain never receives a Pydantic model
    # (requirement: config-opaco-en-la-entidad, design §6).
    # Payload contract (design §4.3): {org_id, project_ids, source_id, source_type,
    # config, storage_key}. 'name' is a Source entity field persisted in Fase 9 (B3.11)
    # — it must NOT travel in the job payload (the worker has no sources table yet).
    # 'source_type' is taken from the config discriminator (body.config.type).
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
