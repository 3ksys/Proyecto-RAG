"""FastAPI application entry point.

This module defines the app instance, lifespan, and the /health endpoint.
Additional routers are registered in B3+ as features are implemented.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.infrastructure.persistence.postgres.session import get_engine, get_sessionmaker


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler.

    Startup (B3.0): warm up the AsyncEngine (pool_pre_ping validates the
    connection pool on first use; get_sessionmaker is also initialised once
    here to fail-fast if the DB is unreachable at boot).

    Shutdown (B3.0): dispose the engine — closes all pooled connections and
    prevents ResourceWarning from unclosed asyncpg sockets.
    """
    # --- Startup ---
    # Initialise the engine singleton; the first connection attempt triggers
    # pool_pre_ping which validates the DB is reachable at startup.
    engine = get_engine()
    get_sessionmaker()  # warm up the sessionmaker singleton as well

    yield

    # --- Shutdown ---
    await engine.dispose()
    # Clear the lru_cache so a fresh engine is created on the next startup
    # (relevant for testing where the app is started/stopped multiple times).
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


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
