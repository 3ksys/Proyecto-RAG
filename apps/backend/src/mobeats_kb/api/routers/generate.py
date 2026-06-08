"""Router for POST /documents/generate (B3.2, design §2.1).

Enqueues a document generation job and returns 202 Accepted with the job_id.
The actual document generation (DOCX/PDF) is B5.

Queue adapter (ArqQueueAdapter) is DEFERRED to Fase 6 (B3.4).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from mobeats_kb.api.dependencies import get_queue_port
from mobeats_kb.api.dependencies.rbac import require
from mobeats_kb.api.schemas.generate import GenerateRequest, GenerateResponse
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.application.services.rbac import Action
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.queue_port import QueuePort

router = APIRouter()


@router.post(
    "/documents/generate",
    status_code=202,
    response_model=GenerateResponse,
    summary="Enqueue a document generation job",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
        422: {"model": ProblemDetail, "description": "Invalid request body"},
    },
)
async def generate_document(
    body: GenerateRequest,
    claims: Claims = Depends(require(Action.WRITE)),
    queue: QueuePort = Depends(get_queue_port),
) -> GenerateResponse:
    """Enqueue a document generation job for a project.

    Returns 202 Accepted with the job_id immediately. The actual document
    generation (DOCX/PDF via template engine) is wired in B5.

    Action: WRITE (document generation requires write permission).
    project_id: resolved from the request body.

    SCOPE DEFERRAL: Real ArqQueueAdapter is Fase 6 (B3.4).
    """
    # Payload contract (design §4.3): project_ids (plural) required by
    # generate_document_stub. org_id ALWAYS from claims (security invariant).
    job_id = await queue.enqueue(
        "generate_document_stub",
        {
            "org_id": claims.org_id,
            "project_ids": list(claims.project_ids),
            "template": body.template,
            "parameters": body.parameters,
        },
    )
    status_url = f"/jobs/{job_id}"
    return GenerateResponse(job_id=job_id, status_url=status_url)
