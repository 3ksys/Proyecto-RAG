"""Router for GET /projects (returns name+id for projects in the token claims)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims

router = APIRouter()


class ProjectInfo(BaseModel):
    id: str
    name: str


@router.get(
    "/projects",
    response_model=list[ProjectInfo],
    summary="List projects accessible to the current user",
    tags=["projects"],
)
async def list_projects(
    claims: Claims = Depends(get_current_claims),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> list[ProjectInfo]:
    """Return id + name for each project_id in the JWT claims."""
    if not claims.project_ids:
        return []

    ids = list(claims.project_ids)

    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            result = await conn.execute(
                text("SELECT id, name FROM collections WHERE id = ANY(:ids)"),
                {"ids": ids},
            )
            rows = result.fetchall()

    return [ProjectInfo(id=str(row[0]), name=str(row[1])) for row in rows]
