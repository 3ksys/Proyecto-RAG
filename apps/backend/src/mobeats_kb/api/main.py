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

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mobeats_kb import __version__
from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.in_flight import InFlightTurns, shutdown_drain_grace_s
from mobeats_kb.api.logging_config import configure_logging
from mobeats_kb.api.settings import get_settings
from mobeats_kb.api.telemetry import configure_otel
from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
    get_identity_engine,
    get_identity_sessionmaker,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_engine, get_sessionmaker


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler.

    Startup (B3.0): build the AsyncEngine + sessionmaker singletons.
    Startup (B3.4/Fase 6): create ArqRedis pool for the QueuePort adapter.

    Startup (identity-authz-and-areas, design §8 R3): PROBE the
    ``mobeats_identity`` connection.

    NOTE: ``create_async_engine`` is LAZY — no connection is opened here.
    ArqRedis pool (arq.create_pool) IS eager — it connects to Valkey at startup.
    If Valkey is unreachable, startup will fail. This is intentional for the queue:
    the worker needs a live connection to accept jobs.

    That laziness is exactly why the identity probe below is explicit. The
    ``mobeats_identity`` role resolves ``email -> (user_id, org_id, status)``
    before any org GUC exists, on EVERY protected request. Left ``NOLOGIN``,
    given a wrong password, or missing its column grants, it produced a deploy
    that went green and then answered every user with a generic 401 —
    indistinguishable from an invalid token (R3). One round trip at startup turns
    that into a failed rollout, which is the recoverable version.

    Shutdown (B3.0): dispose the engine.
    Shutdown (B3.4): close the ArqRedis pool.
    """
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import create_arq_pool

    # --- Startup ---
    engine = get_engine()
    get_sessionmaker()

    # BEFORE the Arq pool on purpose: this check is local and cheap, and running
    # it first keeps a broken identity role from being reported behind (or masked
    # by) a Valkey connection failure.
    identity_engine = get_identity_engine()
    get_identity_sessionmaker()
    try:
        async with identity_engine.connect() as identity_connection:
            await identity_connection.execute(sa.text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - any failure here must abort startup
        raise RuntimeError(
            "startup health check failed: cannot connect as the `mobeats_identity` "
            "role. Every protected request resolves identity through it, so the API "
            "refuses to start rather than answer 401 to everyone. Check "
            "IDENTITY_DATABASE_URL, and that the role has LOGIN plus a password "
            "(`ALTER ROLE mobeats_identity LOGIN PASSWORD ...`) and its column "
            f"grants on `users`. Underlying error: {exc}"
        ) from exc

    settings = get_settings()
    # Create ArqRedis pool via the adapter factory — keeps arq imports inside
    # the adapter package (import-linter boundary enforcement).
    arq_pool = await create_arq_pool(settings.redis_url)
    app.state.arq_pool = arq_pool

    # streaming-e-hilo-de-conversacion D4: the producer tasks of turns in flight.
    # Created HERE, on whatever app runs this lifespan, so the registry requests
    # register into is exactly the one drained below. A server started without the
    # lifespan has no registry, and `get_in_flight_turns` refuses loudly instead of
    # serving turns nobody would ever drain.
    in_flight_turns = InFlightTurns()
    app.state.in_flight_turns = in_flight_turns

    yield

    # --- Shutdown ---
    # FIRST, before the engine goes: turns in flight still need it for T2
    # (streaming-e-hilo-de-conversacion D4). The grace is a whole turn plus its T2,
    # derived from the ceiling (RESILIENCE-002); uvicorn's
    # --timeout-graceful-shutdown and the chart's terminationGracePeriodSeconds are
    # sized above it. What still outlives it is lost -- logged, and its span ends
    # with the outcome `shutdown`.
    await in_flight_turns.drain(shutdown_drain_grace_s(settings.turn_max_duration_s))
    await arq_pool.aclose()
    await engine.dispose()
    await identity_engine.dispose()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    get_identity_engine.cache_clear()
    get_identity_sessionmaker.cache_clear()


app = FastAPI(
    title="Mobeats Knowledge Base API",
    version=__version__,
    description=(
        "Multi-tenant knowledge management platform with RAG capabilities. "
        "Hexagonal architecture, cloud-agnostic (MinIO↔S3 / Valkey↔ElastiCache). "
        "All error responses use RFC 7807 application/problem+json."
    ),
    lifespan=lifespan,
)

# --- CORS (B6, AD-B6-6) -------------------------------------------------------
# Additive middleware — allows the Next.js frontend origin to make cross-origin
# requests including credentialed requests (Authorization header). Origin comes
# from settings so it is overridable per environment without code changes.
# Middleware must be added BEFORE error handlers (Starlette processes outermost
# middleware first — CORS headers must be set even on error responses).
_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[_settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # inventario-documentos-por-cliente D19: a cross-origin `fetch` can only read the
    # CORS-safelisted response headers. The download's file name travels in
    # `Content-Disposition`, and the 429 tells the client when to retry in `Retry-After`.
    expose_headers=["Content-Disposition", "Retry-After"],
)

# Bootstrap de logging estándar (Fase 1, logging-bootstrap). A NIVEL DE MÓDULO,
# ANTES de configure_otel — no dentro de `lifespan` (:29-63 arriba), que nunca
# invoca configure_otel y llegaría tarde a cualquier logger.info de import-time
# o de arranque. Ver design D3 y api/logging_config.py para la asimetría con
# el worker (que configura logging en `_worker_startup`, no a nivel de módulo).
configure_logging(_settings.log_level)

# RESIL-002 (multi-domain-workspace-access): la frontera de autenticación
# efectiva es la tupla PARSEADA, no el string del ConfigMap, y la guarda de
# arranque de `Settings` se dispara SOLO con el conjunto vacío — cualquier
# valor mal formado pero no vacío (separado por espacios, una secuencia YAML,
# un typo en uno de dos dominios) arranca sano y rechaza logins con el motivo
# únicamente acá. Emitirla una vez al arrancar es la única confirmación de que
# se parseó lo que el operador quiso escribir, y en dev no hay otra vía (el
# export a signoz-dev lleva solo trazas, no logs; API server privado tras el
# túnel SSM; el job de logs read-only vuelca el worker). No es material
# sensible: son nombres de dominio públicos, no credenciales.
logging.getLogger(__name__).info(
    "effective Google Workspace domain set for the `hd` check: %r",
    _settings.google_workspace_hds,
)

# Bootstrap OTel (B7 F1 — no-op si OTEL_ENABLED=false).
# Debe ir DESPUÉS de add_middleware(CORS) y ANTES de register_exception_handlers/include_router
# para que FastAPIInstrumentor envuelva el app antes de los middlewares/routers.
configure_otel(app)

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
from mobeats_kb.api.routers import (  # noqa: E402
    areas,
    auth,
    conversations,
    drive_sync_events,
    generate,
    identity,
    personal_projects,
    projects,
    query,
    roles_permissions,
    source_download,
    sources,
    users,
    validate,
)

# identity-authz-and-areas §5: POST /auth/logout retired — Google publishes no
# end_session_endpoint and its ID tokens carry no jti, so server-side logout
# via a jti-keyed blacklist cannot exist anymore, and it stays unregistered.
# Server-side revocation goes through users.status/tokens_valid_from instead.
# google-idp-and-backend-session: POST /auth/session — the login exchange. The ONLY
# endpoint that talks to the IdP and the only place the client secret is used. It has
# no auth dependency BY NECESSITY: it is what produces the credential the others check.
# sesion-multipestana-y-proyectos-admin D3: DELETE /auth/session — the logout. It IS
# authenticated, and raises the caller's own tokens_valid_from (every device).
app.include_router(
    auth.router,
    tags=["auth"],
)
app.include_router(
    identity.router,
    tags=["identity"],
)
app.include_router(
    projects.router,
    tags=["collections"],
)
app.include_router(
    sources.router,
    tags=["sources"],
)
# inventario-documentos-por-cliente D16: GET /sources/{source_id}/download — the original file of a
# source, streamed. BARE on purpose, and NOT under /collections/{collection_id}/sources: that
# prefix is the Admin-only surface (test_sources_routes_require_admin_subject), and a collection in
# the path would make "not granted" a 403 distinguishable from "no such source". Gated by
# `require_content_reader()` (any authorized reader, no Admin) + a single 404 for every denial.
app.include_router(
    source_download.router,
    tags=["sources"],
)
app.include_router(
    query.router,
    tags=["query"],
)
# drive-sync-event-log D4/D10 + bitacora-seleccion-multiple D1/D2:
# GET /drive-sync-events?collection_id=a&collection_id=b — la bitacora de
# sincronizacion de Drive de UNA O VARIAS colecciones, SOLO LECTURA. Bare, y
# reemplaza a la ruta anidada bajo la coleccion, que se retiro. Gateada con
# `require_admin_subject_many()`: CADA id en el conjunto resuelto Y el sujeto
# Admin; un id ajeno, en blanco o la lista vacia es 403, nunca un recorte. La
# cubren sus propios guards (`_is_protected`, el de la lista requerida de
# `test_require_dependency.py` y el de la superficie). Sin permiso nombrado.
# Escribe el MOTOR, nunca la API.
app.include_router(
    drive_sync_events.router,
    tags=["drive-sync-events"],
)
# conversation-domain-backend + conversation-hard-delete + A3: the five
# per-person conversation routes. FLAT, not nested under any collection
# segment (``/collections/...``) — see
# routers/conversations.py's own docblock for why the route USED TO be
# nested and stopped: ``require_scope()`` resolves the AccessProfile without
# needing any collection_id in the request, and a caller with an empty
# authorized set had no legal value for the segment anyway.
app.include_router(
    conversations.router,
    tags=["conversations"],
)
app.include_router(
    generate.router,
    tags=["documents"],
)
app.include_router(
    validate.router,
    tags=["validate"],
)
# identity-authz-and-areas, S3: GET /users, POST /users (require_org(ADMIN)),
# GET /users/directory (authenticated only, R10). Org-scoped — not nested
# under /collections/{collection_id} (design §7 S3's guardián table).
app.include_router(
    users.router,
    tags=["users"],
)
# areas-niveles-proyectos-mvp1, PR3b: GET /areas — el catalogo ASIGNABLE de
# Areas con sus Niveles y sus Sub-areas. Gateado con
# require_org("asignar_area_subarea_nivel") y NO con la clave de gestion de
# usuarios: quien asigna sujeto es justamente quien necesita ver las Areas
# (ver el docstring del router para la asimetria declarada con POST /users).
# Org-scoped — no anidado bajo /collections/{collection_id}, misma razon que /users.
app.include_router(
    areas.router,
    tags=["areas"],
)
# areas-niveles-proyectos-mvp1, PR4: el agrupador ESTRICTAMENTE PERSONAL de
# conversaciones. Prefijo propio `/personal-projects` y NO `/collections/...`:
# `_resolve_collection_id` lee ese segmento como COLECCION y se lo pasa a
# `rbac.authorize(collection_id=...)`, asi que un proyecto personal montado ahi
# daria URLs que se ven legales y 403 sistematico. Ver el docstring del router.
# Crear lo puede el Admin o quien tenga `crear_proyectos` (`require_scope()` mas
# el predicado local `_can_create_personal_project`); el resto de las rutas van
# sin permiso nombrado y su frontera es RLS por `owner_user_id`.
app.include_router(
    personal_projects.router,
    tags=["personal-projects"],
)
# areas-niveles-proyectos-mvp1, PR6-B-BE: la API de Roles y Permisos — escribe
# level_area_access / platform_permission_grants. Gateada con
# require_org("configurar_roles_y_permisos") en 5 de sus 6 rutas; GET
# /admin/permissions es la excepcion deliberada (ver el docstring del router).
app.include_router(
    roles_permissions.router,
    tags=["roles-permissions"],
)


@app.get("/health", summary="Health check", tags=["infra"])
async def health() -> dict[str, str]:
    """Return service health status.

    Returns:
        {"status": "ok"} when the service is running.
    """
    return {"status": "ok"}
