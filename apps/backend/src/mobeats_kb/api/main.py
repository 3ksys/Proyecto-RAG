"""FastAPI application entry point.

This module defines the app instance, lifespan, and the /health endpoint.
Additional routers are registered in B3+ as features are implemented.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mobeats_kb.api.error_handlers import register_exception_handlers


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler.

    Startup: initialize connections, run migrations, etc. (B3+)
    Shutdown: close connections, flush buffers, etc. (B3+)
    """
    # Startup
    yield
    # Shutdown


app = FastAPI(
    title="Mobeats Knowledge Base API",
    version="0.1.0",
    description=(
        "Knowledge management platform with RAG capabilities. "
        "Multi-tenant, hexagonal architecture, cloud-agnostic."
    ),
    lifespan=lifespan,
)

# Map auth/authorization exceptions to HTTP responses (B2.4, design §3.2):
# AuthError → 401 (WWW-Authenticate: Bearer, generic body), ForbiddenError → 403.
register_exception_handlers(app)


@app.get("/health", summary="Health check", tags=["infra"])
async def health() -> dict[str, str]:
    """Return service health status.

    Returns:
        {"status": "ok"} when the service is running.
    """
    return {"status": "ok"}
