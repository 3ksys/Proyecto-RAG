"""FastAPI application entry point (B3.1).

This module defines the app instance, lifespan, /health endpoint, and
RFC 7807 error handlers. Additional business routers are registered in
B3.2 when the endpoint implementations are ready.

B3.1 changes (Fase 2):
  - ``register_exception_handlers`` migrated to RFC 7807 (application/problem+json)
    for ALL error responses (AuthError→401, ForbiddenError→403, 422, 404, 500).
  - ``api/routers/`` package scaffolded; router includes are commented until B3.2.
  - ``title`` / ``description`` / ``version`` set for autodocumented OpenAPI.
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

    Startup (B3.0): build the AsyncEngine + sessionmaker singletons. NOTE:
    ``create_async_engine`` is LAZY — it does NOT open a connection here, so this
    does NOT fail-fast if Postgres is unreachable at boot. ``pool_pre_ping`` only
    validates a connection on the FIRST checkout (first request that touches the
    DB), not at startup. DB readiness for liveness/readiness probes belongs in a
    dedicated health check (B3.2), not in this lifespan — we intentionally do not
    couple boot to the DB so rolling deploys survive a momentarily slow database.

    Shutdown (B3.0): dispose the engine — closes all pooled connections and
    prevents ResourceWarning from unclosed asyncpg sockets.
    """
    # --- Startup ---
    # Build the engine singleton (lazy: no connection opened until first checkout).
    engine = get_engine()
    get_sessionmaker()  # build the sessionmaker singleton as well

    yield

    # --- Shutdown ---
    await engine.dispose()
    # Clear the lru_cache so a fresh engine is created on the next startup
    # (relevant for testing where the app is started/stopped multiple times).
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


app = FastAPI(
    title="Mobeats Knowledge Base API",
    version="0.3.1",
    description=(
        "Multi-tenant knowledge management platform with RAG capabilities. "
        "Hexagonal architecture, cloud-agnostic (MinIO↔S3 / Valkey↔ElastiCache). "
        "All error responses use RFC 7807 application/problem+json."
    ),
    lifespan=lifespan,
)

# Map ALL exceptions to RFC 7807 application/problem+json responses (B3.1):
#   AuthError        → 401 (WWW-Authenticate: Bearer, generic body — no auth oracle)
#   ForbiddenError   → 403 (generic body — no RBAC oracle)
#   RequestValidationError → 422 (Pydantic details — safe to expose to client)
#   StarletteHTTPException → 4xx (covers 404, 405, …)
#   Exception (catch-all) → 500 (generic — no stack trace to client)
register_exception_handlers(app)

# ---------------------------------------------------------------------------
# Business routers (B3.2 — Fase 3)
# ---------------------------------------------------------------------------
# TODO: habilitar en B3.2 (Fase 3) cuando los endpoints estén implementados.
# from mobeats_kb.api.routers import sources, query, generate, validate
# app.include_router(sources.router, tags=["sources"])
# app.include_router(query.router, tags=["query"])
# app.include_router(generate.router, tags=["documents"])
# app.include_router(validate.router, tags=["validate"])


@app.get("/health", summary="Health check", tags=["infra"])
async def health() -> dict[str, str]:
    """Return service health status.

    Returns:
        {"status": "ok"} when the service is running.
    """
    return {"status": "ok"}
