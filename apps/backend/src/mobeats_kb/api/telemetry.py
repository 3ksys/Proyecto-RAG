"""Bootstrap OTel para el proceso (B7 F1).

Módulo responsable de construir y registrar el pipeline de tracing:
- ``configure_otel(app, *, service_name)`` — función pública, idempotente,
  no-op si ``OTEL_ENABLED=false`` (rollback nivel 1).
- ``_install_auto_instrumentation()`` — instala los 3 instrumentors automáticos
  (SQLAlchemy, Redis, httpx) DENTRO del guard ``_CONFIGURED``.

Nota OpenSearch: NO existe ``opentelemetry-instrumentation-opensearch-py`` en PyPI
(opensearch-py no tiene soporte oficial). ``opentelemetry-instrumentation-elasticsearch``
apunta al paquete ``elasticsearch``, no a ``opensearch-py``, y no aplica aquí.
El timing de queries OpenSearch queda cubierto por el span inline ``rag.retriever``
añadido en F2. Una mejora futura podría usar ``opentelemetry-instrumentation-aiohttp-client``
(AsyncOpenSearch usa aiohttp internamente).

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


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------


def configure_otel(app: Any = None, *, service_name: str | None = None) -> None:
    """Bootstrap OTel para el proceso actual. Idempotente. No-op si OTEL_ENABLED=false.

    Args:
        app:          Instancia de FastAPI (api/rag) o ``None`` (worker).
                      Si no es ``None``, instala ``FastAPIInstrumentor``.
        service_name: Override del ``service.name`` del Resource (AD-B7-7).
                      Si es ``None``, usa ``settings.otel_service_name``.

    Orden interno estricto (design §3.1):
      1. Short-circuit si ``otel_enabled`` es False (rollback nivel 1).
      2. Guard con ``_LOCK`` + ``_CONFIGURED`` para idempotencia.
      3. Construir Resource, TracerProvider, OTLPSpanExporter, BatchSpanProcessor.
      4. Registrar el provider globalmente con ``trace.set_tracer_provider``.
      5. Instalar los 3 auto-instrumentors (AD-B7-5: SQLAlchemy vía sync_engine).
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
            exporter = OTLPSpanExporter(endpoint=settings.otel_otlp_endpoint)
            provider.add_span_processor(BatchSpanProcessor(exporter))
            trace.set_tracer_provider(provider)
            _CONFIGURED = True
            _install_auto_instrumentation()  # §4.1

    # (3) FastAPIInstrumentor — fuera del lock; idempotente por instancia de app
    if app is not None:
        FastAPIInstrumentor.instrument_app(app)


# ---------------------------------------------------------------------------
# Auto-instrumentación (AD-B7-5: SQLAlchemy via sync_engine, NO asyncpg)
# ---------------------------------------------------------------------------


def _install_auto_instrumentation() -> None:
    """Instala los 3 instrumentors automáticos tras registrar el provider.

    Llamada ÚNICAMENTE desde el guard ``_CONFIGURED`` en ``configure_otel`` —
    nunca directamente. Las importaciones son locales para evitar overhead cuando
    ``otel_enabled=False`` (short-circuit en la primera línea de ``configure_otel``).

    Instrumentors instalados (AD-B7-5 — NO asyncpg):
      - SQLAlchemy via get_engine().sync_engine (todas las queries del sessionmaker).
      - Redis global (ValkeyBlacklistAdapter + pool arq).
      - httpx global (embeddings Ollama en ollama_adapter).

    OpenSearch NO tiene instrumentor automático en PyPI: ``opensearch-py`` no está
    soportado por ningún contrib OTel oficial. ``opentelemetry-instrumentation-elasticsearch``
    apunta al paquete ``elasticsearch``, no a ``opensearch-py``. El timing de queries
    OpenSearch queda cubierto por el span inline ``rag.retriever`` (F2). Una mejora
    futura podría usar ``opentelemetry-instrumentation-aiohttp-client`` dado que
    AsyncOpenSearch usa aiohttp internamente.
    """
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    from mobeats_kb.infrastructure.persistence.postgres.session import get_engine

    # SQLAlchemy — instrumentar el sync_engine del async engine (AD-B7-5)
    SQLAlchemyInstrumentor().instrument(engine=get_engine().sync_engine)

    # Redis — global; cubre ValkeyBlacklistAdapter y pool arq
    RedisInstrumentor().instrument()

    # httpx — global; cubre embeddings Ollama
    HTTPXClientInstrumentor().instrument()
