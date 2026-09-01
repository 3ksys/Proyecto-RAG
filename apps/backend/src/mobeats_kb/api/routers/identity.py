"""Router for GET /me — identity resolved from the database (design §3, §7 S1).

Spec: identity-provisioning
  §get-me-resuelve-identidad-permisos-y-colecciones-desde-la-base

MUST autorizar solo con ``Depends(get_current_claims)`` — sin ``require()``.
There is no resource to authorize against: the caller can always see their
own resolved identity. Same molde as ``GET /projects``
(``api/routers/projects.py``): authenticated, not nested under a
``project_id``, so it does not touch the ``require()`` guardrail either.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from mobeats_kb.api.middleware.auth import (
    get_current_claims,
    get_current_identity_display_name,
    get_current_identity_email,
    get_current_identity_status,
)
from mobeats_kb.ports.auth_port import Claims

router = APIRouter()


class MeResponse(BaseModel):
    """Response body for ``GET /me`` — everything resolved from the database.

    ``project_ids``/``roles`` reflect ``role_grants`` at request time, NOT
    whatever the token's (now-ignored) custom claims say — the whole point of
    adelantar ``/me`` to S1 (design §7).
    """

    org_id: str
    status: str
    project_ids: list[str]
    roles: dict[str, str]
    email: str
    display_name: str


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Return the caller's own identity, resolved from the database",
    tags=["identity"],
)
async def get_me(
    claims: Claims = Depends(get_current_claims),
    status: str = Depends(get_current_identity_status),
    email: str = Depends(get_current_identity_email),
    display_name: str = Depends(get_current_identity_display_name),
) -> MeResponse:
    return MeResponse(
        org_id=claims.org_id,
        status=status,
        project_ids=list(claims.project_ids),
        roles=dict(claims.roles),
        email=email,
        display_name=display_name,
    )
