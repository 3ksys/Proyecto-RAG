"""Router for POST /documents/generate (B3.2, design §2.1).

Enqueues a document generation job and returns 202 Accepted with the job_id.
The actual document generation (DOCX/PDF) is B5.

Queue adapter (ArqQueueAdapter) is DEFERRED to Fase 6 (B3.4).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from mobeats_kb.api.dependencies import get_queue_port
from mobeats_kb.api.dependencies.rbac import require_admin_subject
from mobeats_kb.api.schemas.generate import GenerateRequest, GenerateResponse
from mobeats_kb.api.schemas.problem import ProblemDetail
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
    claims: Claims = Depends(require_admin_subject()),
    queue: QueuePort = Depends(get_queue_port),
) -> GenerateResponse:
    """Enqueue a document generation job for a project.

    Returns 202 Accepted with the job_id immediately. The actual document
    generation (DOCX/PDF via template engine) is wired in B5.

    RBAC: ``require_admin_subject()`` — hueco declarado y reversible. Ninguno
    de los 11 permisos nombrados del requerimiento cubre la generacion de
    documentos, y se MIDIO que este endpoint no tiene llamador de producto (cero
    referencias a ``/documents/generate`` en ``apps/frontend/``). Ver
    ``RbacService.authorize_admin_subject``.
    collection_id: resolved from the request body.

    SCOPE DEFERRAL: Real ArqQueueAdapter is Fase 6 (B3.4).
    """
    # Payload contract (design §4.3): project_ids (plural) required by
    # generate_document_stub. org_id ALWAYS from claims (security invariant).
    #
    # PR2b: viaja LA coleccion del body, no el conjunto entero del llamante.
    # Para generar un documento de una coleccion, el resto del conjunto es
    # irrelevante, y es exactamente la coleccion que `require_admin_subject()`
    # acaba de autorizar unas lineas mas arriba. La forma del contrato (lista)
    # no cambia, asi que el worker no se toca.
    job_id = await queue.enqueue(
        "generate_document_stub",
        {
            "org_id": claims.org_id,
            "project_ids": [body.collection_id],
            "template": body.template,
            "parameters": body.parameters,
        },
    )
    status_url = f"/jobs/{job_id}"
    return GenerateResponse(job_id=job_id, status_url=status_url)
