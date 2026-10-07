"""Bootstrap OTel para el proceso (B7 F1/F2).

Módulo responsable de construir y registrar el pipeline de tracing:
- ``configure_otel(app, *, service_name)`` — función pública, idempotente,
  no-op si ``OTEL_ENABLED=false`` (rollback nivel 1).
- ``_install_auto_instrumentation()`` — instala los instrumentors automáticos
  (SQLAlchemy, Redis, httpx, aiohttp-client; el worker omite Redis) DENTRO del
  guard ``_CONFIGURED``.

OpenSearch auto-instrumentado: ``AsyncOpenSearch(hosts=[...])`` sin ``connection_class``
usa ``AIOHttpConnection`` (aiohttp) por defecto.  El instrumentor
``opentelemetry-instrumentation-aiohttp-client`` parchea ``aiohttp.ClientSession``
globalmente y captura todas las llamadas HTTP de OpenSearch.
No existe ``opentelemetry-instrumentation-opensearch-py`` en PyPI (ADR-036).

Frontera arquitectónica (design §0.1):
  ``api/`` puede importar ``opentelemetry-sdk`` y ``opentelemetry-exporter.*`` — esta
  es la capa de bootstrap; NO es un source_module del contrato de pureza hexagonal.

AD-B7-5: SQLAlchemy instrumentor via sync_engine, NO asyncpg (evita doble conteo).
AD-B7-3: opentelemetry-sdk e importaciones pesadas están SOLO en api/ e infrastructure/.
"""

from __future__ import annotations

import threading
from typing import Any

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from mobeats_kb import __version__
from mobeats_kb.api.settings import get_settings

# ---------------------------------------------------------------------------
# Estado de idempotencia (módulo-level, protegido por lock)
# ---------------------------------------------------------------------------

_CONFIGURED: bool = False
_LOCK = threading.Lock()

# Deadline TOTAL de un export OTLP, reintentos incluidos (segundos). Explícito a
# propósito: sin él, el exporter lo toma de ``OTEL_EXPORTER_OTLP_TIMEOUT`` y un valor
# grande ahí haría que el apagado del proceso esperara el join de 30 s del
# ``BatchSpanProcessor`` con un endpoint inalcanzable (spec otel-bootstrap
# §export-otlp-inalcanzable-no-degrada-la-api). No es un campo de Settings: no hay
# un caso de uso que pida variarlo por entorno.
_OTLP_EXPORT_TIMEOUT_S = 10


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------


def configure_otel(
    app: Any = None,
    *,
    service_name: str | None = None,
    instrument_redis: bool = True,
) -> None:
    """Bootstrap OTel para el proceso actual. Idempotente. No-op si OTEL_ENABLED=false.

    Args:
        app:          Instancia de FastAPI (api/rag) o ``None`` (worker).
                      Si no es ``None``, instala ``FastAPIInstrumentor``.
        service_name: Override del ``service.name`` del Resource (AD-B7-7).
                      Si es ``None``, usa ``settings.otel_service_name``.
        instrument_redis: Si es ``False`` no se instala ``RedisInstrumentor``. Lo
                      pasa el worker: el polling ocioso de arq corre fuera de
                      todo span de job, y con Redis instrumentado cada consulta
                      sería una traza raíz de un solo span (~2/s por worker)
                      hacia el SigNoz compartido. El api conserva el default.

    Orden interno estricto (design §3.1):
      1. Short-circuit si ``otel_enabled`` es False (rollback nivel 1).
      2. Guard con ``_LOCK`` + ``_CONFIGURED`` para idempotencia.
      3. Construir Resource, TracerProvider, OTLPSpanExporter (deadline explícito
         ``_OTLP_EXPORT_TIMEOUT_S``), BatchSpanProcessor. Nada de esto conecta: el
         canal gRPC es perezoso y el export corre en el hilo del procesador.
      4. Registrar el provider globalmente con ``trace.set_tracer_provider``.
      5. Instalar los auto-instrumentors (AD-B7-5: SQLAlchemy vía sync_engine;
         Redis solo si ``instrument_redis``).
      6. (Fuera del lock) Instalar FastAPIInstrumentor si ``app`` no es ``None``.
    """
    global _CONFIGURED

    settings = get_settings()

    # (1) Short-circuit — rollback nivel 1 (proposal §rollback)
    if not settings.otel_enabled:
        return

    # (2) Guard de idempotencia
    with _LOCK:
        if not _CONFIGURED:
            resource = Resource.create(
                {
                    "service.name": service_name or settings.otel_service_name,
                    "service.version": __version__,
                    "deployment.environment": settings.environment,
                }
            )
            provider = TracerProvider(resource=resource)
            # ``http://`` => gRPC sin TLS: el SDK deriva ``insecure`` del esquema.
            exporter = OTLPSpanExporter(
                endpoint=settings.otel_otlp_endpoint,
                timeout=_OTLP_EXPORT_TIMEOUT_S,
            )
            provider.add_span_processor(BatchSpanProcessor(exporter))
            trace.set_tracer_provider(provider)
            _CONFIGURED = True
            _install_auto_instrumentation(instrument_redis=instrument_redis)  # §4.1

    # (3) FastAPIInstrumentor — fuera del lock; idempotente por instancia de app
    if app is not None:
        FastAPIInstrumentor.instrument_app(app)


# ---------------------------------------------------------------------------
# Auto-instrumentación (AD-B7-5: SQLAlchemy via sync_engine, NO asyncpg)
# ---------------------------------------------------------------------------


def _install_auto_instrumentation(*, instrument_redis: bool = True) -> None:
    """Instala los instrumentors automáticos tras registrar el provider.

    Llamada ÚNICAMENTE desde el guard ``_CONFIGURED`` en ``configure_otel`` —
    nunca directamente. Las importaciones son locales para evitar overhead cuando
    ``otel_enabled=False`` (short-circuit en la primera línea de ``configure_otel``).

    Instrumentors instalados (AD-B7-5 — NO asyncpg):
      - SQLAlchemy sobre LOS DOS engines de Postgres (ver abajo).
      - Redis global (pool arq — la blacklist de JWT que este instrumentor también
        cubria fue retirada por identity-authz-and-areas §5: la revocacion ya no
        pasa por Valkey). SOLO si ``instrument_redis``: el worker lo omite (ver
        ``configure_otel``).
      - httpx global (embeddings Ollama en ollama_adapter).
      - aiohttp-client global: captura OpenSearch — AsyncOpenSearch usa AIOHttpConnection
        (aiohttp) por defecto cuando no se especifica ``connection_class`` (ADR-036).

    DOS ENGINES, NO UNO (corrección RESI-001, 2026-08-25)
    ------------------------------------------------------
    ``SQLAlchemyInstrumentor`` se instrumenta POR ENGINE, y desde
    identity-authz-and-areas hay DOS: ``session.get_engine()`` (rol
    ``mobeats_app``) y ``identity_session.get_identity_engine()`` (rol
    ``mobeats_identity``, un ``AsyncEngine`` físicamente separado a propósito —
    ver el docstring de ese módulo). Instrumentar sólo el primero dejaba SIN
    NINGÚN span el paso (A) de la resolución de identidad: una query sobre
    ``users`` que corre en TODOS los requests protegidos. El agujero no era
    visible en las trazas justamente porque no emitía trazas, y encima la spec
    seguía afirmando "cubre TODAS las queries".

    asyncpg NUNCA instrumentado (AD-B7-5): evita doble conteo con SQLAlchemy.
    """
    from opentelemetry.instrumentation.aiohttp_client import AioHttpClientInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import get_engine

    # SQLAlchemy — instrumentar el sync_engine de CADA async engine (AD-B7-5).
    # Dos llamadas y no una: el instrumentor se ata a un engine concreto.
    SQLAlchemyInstrumentor().instrument(engine=get_engine().sync_engine)
    SQLAlchemyInstrumentor().instrument(engine=get_identity_engine().sync_engine)

    # Redis — global; cubre el pool arq (la blacklist de JWT que tambien cubria
    # fue retirada, identity-authz-and-areas §5). El worker no lo instala: su
    # polling ocioso generaría trazas raíz de un solo span sin parar.
    if instrument_redis:
        RedisInstrumentor().instrument()

    # httpx — global; cubre embeddings Ollama
    HTTPXClientInstrumentor().instrument()

    # aiohttp-client — global; captura las llamadas HTTP de AsyncOpenSearch (ADR-036)
    AioHttpClientInstrumentor().instrument()
