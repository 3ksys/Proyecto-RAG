"""WorkerSettings for the arq background worker (Fase 6.3 / B3.3, ADR-019).

This module defines:
  - WorkerSettings: arq worker configuration class
  - ingest_source:  the ingestion job; its body is `infrastructure/workers/ingest.py`
    (`run_ingest_source`), this module only registers it and owns the arq boundary
  - generate_document_stub: STUB job function
  - initial_sync: sincronizacion inicial de una carpeta de Drive recien
    vinculada. El nombre es el contrato con `areas.py`, que lo encola por
    cadena; el cuerpo vive en `infrastructure/workers/sync_drive.py`
  - make_dead_letter_on_job_failure: dead-letter helper (used internally by wrapper)
  - _make_job_wrapper: factory that wraps job functions with dead-letter logic (design §4.2)
  - _worker_startup / _worker_shutdown: lifecycle hooks

SCOPE (historical note: the Fase 6 deferrals are closed):
  - ingest_source runs the real pipeline (Fase 10 / B3.7), and the worker writes the
    source status itself (`failed`, `queued` on a throttling retry) besides the
    Valkey dead-letter list `arq:dead-letter`.
  - generate_document_stub is still a STUB.

arq RETRY BEHAVIOR (ADR-019, resiliencia-throttling-embeddings):
  - arq re-enqueues a job ONLY when it raises arq.Retry (or is cancelled); any other
    exception is final after one attempt. Retry is OPT-IN per failure class: today
    the only job that raises it is ingest_source, and only for embedding saturation
    on a non-final try (`_ingest_source_impl` translates the worker's own
    `IngestRetryRequested` into `arq.Retry(defer=...)`, 120/300/600 s).
  - Each Retry counts as one attempt.
  - After max_tries total attempts, arq checks job_try > max_tries at the NEXT
    dequeue: it calls finish_failed_job BEFORE invoking the function — so
    after_job_end is NOT called for the exhaustion event.
  - FIX (design §4.2): each job function is wrapped by _make_job_wrapper. The wrapper
    catches any exception (including arq.Retry), checks if job_try >= max_tries,
    and if so writes the dead-letter entry (to arq:dead-letter) BEFORE re-raising.
    This covers the terminal attempt in-process, without depending on after_job_end
    or a post-burst scan.

ANTI-PATTERN PROHIBITED (design §4.2 / R4):
  A try/except inside the job that swallows the exception and returns None
  would make the job appear "successful" (status=complete, 0 chunks). This
  is FORBIDDEN — exceptions (including arq.Retry) MUST propagate.

arq is ONLY imported in this package (import-linter boundary enforcement).

Traces to: design §4.1/§4.2/§4.3, spec queue-arq, tasks.md 6.3, ADR-019
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from arq import Retry, cron
from arq.connections import RedisSettings
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.drive_sync_schedule import DRIVE_SYNC_CRON_MINUTES
from mobeats_kb.infrastructure.workers.extract_clients import (
    ClientExtractionRetryRequested,
    run_extract_source_clients,
)
from mobeats_kb.infrastructure.workers.reconcile_orphaned_sources import (
    reconcile_orphaned_sources,
)
from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

logger = logging.getLogger("mobeats_kb.worker")

_WORKER_TRACER_NAME = "mobeats_kb.worker"

_DEAD_LETTER_KEY = "arq:dead-letter"


# ---------------------------------------------------------------------------
# Dead-letter helpers (design §4.2)
# ---------------------------------------------------------------------------


async def make_dead_letter_on_job_failure(
    ctx: dict[str, Any],
    redis: Any,
) -> None:
    """Persist a failed+exhausted job to the arq:dead-letter Valkey list.

    This function is called by the job wrapper when job_try >= max_tries and
    the job function raises an exception. It writes a dead-letter entry
    containing the job_id, function name, attempt number, and error message.

    Design §4.2 contract:
      - When a job exhausts max_tries: persist payload + last error to
        arq:dead-letter (Valkey list as audit/inspection queue).
      - NEVER fail-open: the exception is re-raised by the caller after this;
        this function only ADDS the dead-letter record.
      - "marcar Source status=failed" in Postgres is DEFERRED to Fase 10.
      - On write failure: log as ERROR (a dead-letter that cannot be written
        is a serious operational issue — NOT silently swallowed).
    """
    job_id: str = ctx.get("job_id", "unknown")
    job_try: int = ctx.get("job_try", 0)
    function_name: str = ctx.get("_function_name", "unknown")
    last_error: str = ctx.get("_last_error", "unknown")

    # Prevent duplicate dead-letter entries for the same job
    try:
        existing = await redis.lrange(_DEAD_LETTER_KEY, 0, -1)
        for raw in existing:
            try:
                entry_check = json.loads(raw)
                if entry_check.get("job_id") == job_id:
                    return  # Already recorded
            except (json.JSONDecodeError, AttributeError):
                continue
    except Exception as exc:
        logger.error(
            "dead-letter: failed to check existing entries for job_id=%s: %s",
            job_id,
            exc,
        )

    entry = {
        "job_id": job_id,
        "function": function_name,
        "job_try": job_try,
        "error": last_error,
    }

    try:
        await redis.rpush(_DEAD_LETTER_KEY, json.dumps(entry))
        logger.warning(
            "dead-letter: job_id=%s function=%s try=%d error=%s",
            job_id,
            function_name,
            job_try,
            last_error,
        )
    except Exception as exc:
        # FIX 4: log as ERROR, never swallow — a lost dead-letter entry is an
        # operational failure that must be visible in logs.
        logger.error(
            "CRITICAL: failed to write dead-letter entry for job_id=%s function=%s: %s",
            job_id,
            function_name,
            exc,
        )


# ---------------------------------------------------------------------------
# Job wrapper factory (design §4.2 — FIX 1)
# ---------------------------------------------------------------------------


def _make_job_wrapper(fn: Any, max_tries: int) -> Any:
    """Wrap a job function with terminal dead-letter logic (design §4.2).

    The wrapper intercepts exceptions raised by the job function.  When
    job_try >= max_tries (the terminal attempt), it writes the dead-letter
    entry to arq:dead-letter using ctx["redis"] BEFORE re-raising.

    This guarantees the dead-letter is written IN-PROCESS on the terminal
    attempt — without depending on after_job_end (which arq does NOT call
    on the exhaustion path via finish_failed_job) or a post-burst scan.

    Anti-pattern R4 compliance: exceptions are ALWAYS re-raised. The wrapper
    never swallows exceptions or returns None.

    Args:
        fn:        The original async job function to wrap.
        max_tries: The worker's max_tries value.  Used to detect the terminal
                   attempt (job_try >= max_tries).

    Returns:
        A coroutine function with the same signature as `fn`.
    """
    import functools

    _job_name = getattr(fn, "__name__", "unknown")

    @functools.wraps(fn)
    async def _wrapper(ctx: dict[str, Any], **kwargs: Any) -> Any:
        # B7 F1: span manual del job arq (design §4.1). No-op sin provider (R3).
        # trace.get_tracer() se resuelve aquí (en tiempo de ejecución) para usar
        # el provider activo en ese momento — permite testabilidad con InMemorySpanExporter.
        _job_tracer = trace.get_tracer(_WORKER_TRACER_NAME)
        # The span's automatic exception handling is OFF on purpose: it would mark arq's
        # retry signal as an ERROR. Every other exception is recorded below by hand with
        # the same event and status the automatic path produced.
        with _job_tracer.start_as_current_span(
            f"arq.job.{_job_name}", record_exception=False, set_status_on_exception=False
        ) as span:
            span.set_attribute("arq.job_id", ctx.get("job_id", "unknown"))
            span.set_attribute("arq.job_try", ctx.get("job_try", 0))
            try:
                return await fn(ctx, **kwargs)
            except BaseException as exc:
                if isinstance(exc, Retry):
                    # A deferred retry is not a failure (resiliencia-throttling-embeddings):
                    # no exception event, no ERROR status — the retry is in the attributes.
                    span.set_attribute("arq.job.retry_deferred", True)
                    span.set_attribute(
                        "arq.job.retry_defer_seconds", (exc.defer_score or 0) // 1000
                    )
                else:
                    span.record_exception(exc, escaped=True)
                    span.set_status(
                        Status(StatusCode.ERROR, description=f"{type(exc).__name__}: {exc}")
                    )
                if not isinstance(exc, Exception):
                    # CancelledError (job_timeout) and other BaseExceptions: recorded on
                    # the span as before, never dead-lettered here, always re-raised.
                    raise
                job_try: int = ctx.get("job_try", 0)
                if job_try >= max_tries:
                    # Terminal attempt: write dead-letter BEFORE re-raising.
                    redis = ctx.get("redis")
                    if redis is not None:
                        # Inject metadata needed by make_dead_letter_on_job_failure
                        ctx["_function_name"] = _job_name
                        ctx["_last_error"] = str(exc)
                        await make_dead_letter_on_job_failure(ctx, redis)
                    else:
                        logger.error(
                            "dead-letter: ctx['redis'] is None for job_id=%s — "
                            "cannot write dead-letter entry. Ensure on_startup sets ctx['redis'].",
                            ctx.get("job_id", "unknown"),
                        )
                raise  # MANDATORY: re-raise so arq counts the attempt correctly (R4)

    return _wrapper


# ---------------------------------------------------------------------------
# Job functions (ingest_source delegates to infrastructure/workers/; the rest are stubs)
# ---------------------------------------------------------------------------


async def _ingest_source_impl(
    ctx: dict[str, Any],
    *,
    org_id: str,
    project_ids: list[str],
    source_id: str,
    source_type: str,
    config: dict[str, Any],
    storage_key: str | None = None,
) -> dict[str, Any]:
    """Internal implementation — use ingest_source (wrapped) instead.

    Delegates to run_ingest_source (infrastructure/workers/ingest.py),
    which contains the real E2E pipeline (Fase 10 / B3.7).

    THE ARQ BOUNDARY LIVES HERE. The worker decides when a job deserves another try
    (embedding saturation on a non-final try) and writes the source status itself,
    but it cannot raise ``arq.Retry``: ``arq`` may only be imported inside this
    package. It raises its own ``IngestRetryRequested`` and this function translates
    it into ``arq.Retry(defer=...)``, the only signal that makes arq re-enqueue a job.
    """
    from mobeats_kb.infrastructure.workers.ingest import IngestRetryRequested, run_ingest_source

    try:
        return await run_ingest_source(
            ctx,
            org_id=org_id,
            project_ids=project_ids,
            source_id=source_id,
            source_type=source_type,
            config=config,
            storage_key=storage_key,
            job_try=int(ctx.get("job_try", 1)),
            max_tries=_MAX_TRIES,
        )
    except IngestRetryRequested as signal:
        raise Retry(defer=signal.defer_seconds) from signal


async def _extract_source_clients_impl(
    ctx: dict[str, Any],
    *,
    org_id: str,
    source_id: str,
) -> dict[str, Any]:
    """Internal implementation — use extract_source_clients (wrapped) instead.

    THE ARQ BOUNDARY LIVES HERE, as for ingestion: the worker raises its own
    ``ClientExtractionRetryRequested`` (LLM unavailable on a non-final try) and this
    function translates it into ``arq.Retry(defer=...)``. Nothing else is retried.
    """
    settings = get_settings()
    try:
        return await run_extract_source_clients(
            ctx,
            org_id=org_id,
            source_id=source_id,
            job_try=int(ctx.get("job_try", 1)),
            max_tries=_MAX_TRIES,
            enabled=settings.client_extraction_enabled,
            llm_timeout_s=settings.client_extraction_llm_timeout_s,
        )
    except ClientExtractionRetryRequested as signal:
        raise Retry(defer=signal.defer_seconds) from signal


async def _generate_document_stub_impl(
    ctx: dict[str, Any],
    *,
    org_id: str,
    project_ids: list[str],
    template: str,
    **kwargs: Any,
) -> dict[str, Any]:
    """Internal implementation — use generate_document_stub (wrapped) instead."""
    logger.info(
        "generate_document_stub STUB: org_id=%s template=%s",
        org_id,
        template,
    )
    return {
        "status": "stub_accepted",
        "org_id": org_id,
        "template": template,
        "deferred_to": "B5",
    }


# Public-facing wrapped versions (these are what WorkerSettings.functions uses)
# The wrapper is applied after WorkerSettings is defined so max_tries is available.
# See the bottom of this module where the wrappers are applied.


async def ingest_source(
    ctx: dict[str, Any],
    *,
    org_id: str,
    project_ids: list[str],
    source_id: str,
    source_type: str,
    config: dict[str, Any],
    storage_key: str | None = None,
) -> dict[str, Any]:
    """Ingest a source document: the job arq registers as ``ingest_source``.

    The pipeline (download -> raw S3 -> parse -> chunk -> embed -> persist) and every
    source status write live in ``run_ingest_source`` (infrastructure/workers/ingest.py),
    reached through ``_ingest_source_impl``. Only embedding saturation on a non-final
    try is retried (as ``arq.Retry``); every other failure is final after one attempt.

    The exception MUST propagate if something fails (anti-pattern: swallowing
    exceptions -> job appears complete with 0 chunks — FORBIDDEN by design §4.2).

    Wrapped by _make_job_wrapper at module level — dead-letter is written
    automatically on the terminal attempt (job_try >= max_tries).

    Args:
        ctx:         arq worker context (contains 'redis', 'sessionmaker', etc.)
        org_id:      Tenant org UUID. NEVER inferred in the worker (design §4.3).
        project_ids: Tenant project UUIDs.
        source_id:   Source entity UUID to ingest.
        source_type: SourceType value (e.g. 'manual', 'google_drive').
        config:      Validated source config dict.
        storage_key: Optional raw object key in S3/MinIO.
    """
    return await _ingest_source_impl(
        ctx,
        org_id=org_id,
        project_ids=project_ids,
        source_id=source_id,
        source_type=source_type,
        config=config,
        storage_key=storage_key,
    )


async def extract_source_clients(
    ctx: dict[str, Any],
    *,
    org_id: str,
    source_id: str,
) -> dict[str, Any]:
    """Attribute the clients of a source: the job arq registers as ``extract_source_clients``.

    EL NOMBRE DE ESTA FUNCION ES EL CONTRATO con el hook de ingesta
    (``EXTRACT_CLIENTS_TASK``): arq resuelve por nombre y un job encolado a un nombre que
    el worker no conoce no corre nunca, sin error. El payload es SOLO ``org_id`` y
    ``source_id``. El cuerpo vive en ``infrastructure/workers/extract_clients.py``.
    """
    return await _extract_source_clients_impl(ctx, org_id=org_id, source_id=source_id)


async def initial_sync(
    ctx: dict[str, Any],
    *,
    org_id: str,
    project_ids: list[str],
    collection_id: str,
) -> dict[str, Any]:
    """Sincronizacion inicial de una carpeta recien vinculada.

    EL NOMBRE DE ESTA FUNCION ES EL CONTRATO. `areas.py` encola la cadena
    `"initial_sync"` (`_INITIAL_SYNC_TASK`) cuando se guarda un link, y arq
    resuelve las funciones por nombre: un job encolado a un nombre que el worker
    no conoce se acepta, se guarda y NO CORRE NUNCA, sin warning y sin error.
    Por eso `test_worker_settings_registers_the_initial_sync_under_the_name_the_api_enqueues`
    compara los dos lados contra el mismo simbolo en vez de contra un literal.

    El cuerpo vive en `infrastructure/workers/sync_drive.py` por el mismo
    patron que `ingest_source`: este modulo es el registro, no el motor.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import initial_sync as run_initial_sync

    return await run_initial_sync(
        ctx, org_id=org_id, project_ids=project_ids, collection_id=collection_id
    )


async def generate_document_stub(
    ctx: dict[str, Any],
    *,
    org_id: str,
    project_ids: list[str],
    template: str,
    **kwargs: Any,
) -> dict[str, Any]:
    """STUB: generate a document (Fase 6 scope — real generation is B5).

    Wrapped by _make_job_wrapper at module level — dead-letter is written
    automatically on the terminal attempt (job_try >= max_tries).
    """
    return await _generate_document_stub_impl(
        ctx, org_id=org_id, project_ids=project_ids, template=template, **kwargs
    )


# ---------------------------------------------------------------------------
# Worker lifecycle hooks
# ---------------------------------------------------------------------------


async def _worker_startup(ctx: dict[str, Any]) -> None:
    """Build and attach shared resources to the arq worker context on startup.

    B7 F1: configure_otel se invoca como PRIMERA acción (antes de construir adapters)
    para que los auto-instrumentors (SQLAlchemy/httpx/aiohttp) estén activos durante
    todo el ciclo de vida del worker (design §3.2, AD-B7-7). Redis NO se instrumenta
    en el worker (query-latency-baseline): el polling ocioso de arq corre fuera de
    todo span de job y sería una traza raíz de un solo span por consulta.

    Fase 1 (logging-bootstrap, design D3): configure_logging se invoca ANTES que
    configure_otel — no hay una relación inversa (configure_logging no necesita
    nada de OTel), y si algo dentro de configure_otel loguea o falla logueando,
    el handler de root ya debe estar puesto.

    FIX 4: uses arq's ArqRedis pool via create_pool (same URL as the worker
    itself) instead of creating a separate redis.asyncio client. This avoids
    a redundant connection and aligns with how arq manages its own pool.

    Fase 10: sessionmaker + S3StorageAdapter are now initialised here.
    B4.6/B4.7: BgeTokenCounter + OllamaEmbeddingAdapter + OpenSearchSearchAdapter
        are loaded ONCE here (not per job) per design §7.
    """
    # Fase 1 — bootstrap de logging PRIMERO, antes que configure_otel y antes de
    # cualquier adapter. Import local, mismo patrón que configure_otel abajo.
    from mobeats_kb.api.logging_config import configure_logging, redact_dsn

    settings = get_settings()
    configure_logging(settings.log_level)

    # B7 F1 — bootstrap OTel, antes de cualquier adapter (design §3.2).
    # Import local para evitar ciclos de import a nivel de módulo (infrastructure → api).
    from mobeats_kb.api.telemetry import configure_otel

    configure_otel(app=None, service_name="mobeats-kb-worker", instrument_redis=False)

    from arq import create_pool as arq_create_pool

    from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import OllamaEmbeddingAdapter
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
    from mobeats_kb.infrastructure.persistence.postgres.session import get_engine, get_sessionmaker
    from mobeats_kb.infrastructure.tokenizers.bge_token_counter import BgeTokenCounter

    # Use arq's own create_pool so the worker's redis is an ArqRedis instance —
    # consistent with the pool used by enqueue/get_status.
    redis_pool = await arq_create_pool(RedisSettings.from_dsn(settings.redis_url))
    ctx["redis"] = redis_pool

    # Fase 10: wire up sessionmaker and S3 storage adapter.
    ctx["sessionmaker"] = get_sessionmaker()
    # inventario-documentos-por-cliente: the client catalog repository writes with its own
    # short transactions (read / write fence), so it is built on the engine.
    ctx["engine"] = get_engine()
    ctx["storage"] = S3StorageAdapter(
        endpoint_url=settings.storage_endpoint_url,
        access_key=settings.storage_access_key,
        secret_key=settings.storage_secret_key,
        region=settings.storage_region,
        bucket_raw=settings.storage_bucket_raw,
    )

    # B4.6: Load BgeTokenCounter ONCE (design §7 — not per job).
    # C2/D9 (sources-debt-paydown): KB_BGE_TOKENIZER_PATH is resolved HERE, at the
    # composition root, directly via `os.environ.get` — R2-010 review correction:
    # this is NOT the same mechanism the sibling adapters above use (e.g.
    # `settings.storage_endpoint_url`), which read through the `Settings`
    # (Pydantic) object. Both live in this same composition-root function, but
    # via different mechanisms; do not assume `Settings`-style validation or
    # env-prefix conventions apply to this variable. In the production image it
    # points at the tokenizer.json baked in at build time (Dockerfile builder
    # stage), so BgeTokenCounter routes to Tokenizer.from_file with zero outbound
    # network. Unset in local dev/tests, it falls back to the unchanged hub-id
    # default ("BAAI/bge-m3" → Tokenizer.from_pretrained).
    ctx["token_counter"] = BgeTokenCounter(os.environ.get("KB_BGE_TOKENIZER_PATH", "BAAI/bge-m3"))

    # B4.7: Build embedding + search adapters ONCE at startup (not per job).
    # INGESTION embedding timeout is DECOUPLED from settings.ollama_timeout_seconds.
    # That setting (default 30s) is tuned for the QUERY path (embed one short question,
    # fail fast). Ingestion embeds BATCHES on CPU (~8s/chunk for bge-m3): a batch of 8
    # takes ~60s, which blows the 30s query timeout. The worker uses a generous fixed
    # timeout so batched CPU embedding has ample headroom regardless of the .env value.
    _INGEST_EMBED_TIMEOUT_S = 180.0
    if settings.embedding_provider == "bedrock":
        # B8: ingestion embeddings via Cohere on Bedrock (pay-per-use API, NOT CPU-bound).
        # No fixed timeout knob here — boto3 manages its own; Cohere accepts up to 96 texts
        # per request, so we keep the adapter's default cap (not the small Ollama batch_size=8
        # that exists only to dodge CPU timeouts). Import is lazy so the local/Ollama path
        # never loads boto3. Mirrors get_embedding_adapter() (the query path).
        from mobeats_kb.infrastructure.adapters.embedding.bedrock_embedding_adapter import (
            BedrockEmbeddingAdapter,
            ThrottlingRetryPolicy,
        )

        # PATIENT throttling policy: ingestion can wait, a query cannot (the API injects
        # its own fail-fast policy). 5 retries at ~5/10/20/40/60 s — worst case with jitter
        # ~149 s, far below `job_timeout`. If it still runs out, the ingest job itself is
        # re-enqueued with a longer defer (`infrastructure/workers/ingest.py`).
        ctx["embedding_port"] = BedrockEmbeddingAdapter(
            region=settings.bedrock_region,
            model=settings.bedrock_embedding_model,
            retry_policy=ThrottlingRetryPolicy(waits_s=(5.0, 10.0, 20.0, 40.0, 60.0)),
        )
    else:
        ctx["embedding_port"] = OllamaEmbeddingAdapter(
            base_url=settings.ollama_base_url,
            model=settings.embedding_model,
            timeout_s=_INGEST_EMBED_TIMEOUT_S,
            # 8 texts/request ≈ 60s, well under the 180s ingestion timeout. Large docs
            # (50+ chunks) are split across many small requests instead of one giant
            # request that always times out.
            batch_size=8,
        )
    ctx["search_port"] = OpenSearchSearchAdapter(
        base_url=settings.opensearch_url,
        use_ssl=settings.opensearch_use_ssl,
        auth_mode=settings.opensearch_auth_mode,
        aws_region=settings.opensearch_aws_region,
    )

    # inventario-documentos-por-cliente (D11): the tool-calling model of the client extraction.
    # NEVER fatal here: a missing key for the LLM provider must not take ingestion down with
    # it. The job fails loudly (RuntimeError) when it finds no `fast_llm`, which is visible,
    # instead of the whole worker refusing to boot.
    if settings.client_extraction_enabled:
        try:
            from mobeats_kb.api.dependencies import get_fast_llm_adapter

            ctx["fast_llm"] = get_fast_llm_adapter()
        except Exception as exc:  # noqa: BLE001
            ctx["fast_llm"] = None
            logger.error(
                "arq worker startup: fast_llm unavailable, client extraction will fail: %r", exc
            )

    # `redact_dsn` NO es cosmético: este `settings.redis_url` incluye la
    # contraseña de Valkey, y esta línea estuvo filtrándola en texto plano —
    # inerte mientras todo `INFO` de `mobeats_kb.*` se descartaba, y visible en
    # cada arranque desde que I-LOG-1 hizo que los records se emitieran. Fue
    # observado en AWS dev el 2026-08-13, en el primer boot tras el deploy.
    # Nunca loguear un DSN crudo acá.
    logger.info("arq worker startup — redis_url=%s", redact_dsn(settings.redis_url))

    # BASELINE DE MEMORIA. Sin esta línea no hay forma de dimensionar el límite de
    # memoria del pod: el techo de 300 MiB del parser de JSON mide el PICO DEL
    # PARSEO, no el total del proceso. Lo que tiene que entrar en el límite es
    # `baseline + pico`, y el baseline (tokenizer BGE, langchain, SQLAlchemy,
    # boto3, opensearch-py) nunca se había medido — se asumía chico.
    #
    # El 2026-08-15 eso costó un OOMKill en dev: 512Mi de límite, ~270 MiB de pico
    # de parseo, y un baseline desconocido que resultó no dejar lugar. El pod moría
    # por SIGKILL, así que ni el dead-letter ni el `update_source_status('failed')`
    # llegaban a correr y la fuente quedaba en `queued` para siempre.
    #
    # No hay metrics-server en dev, así que este log ES la instrumentación.
    _mem = _process_memory_mib()
    if _mem is not None:
        logger.info("arq worker baseline RSS=%.1f MiB (post-tokenizer, pre-job)", _mem[0])


_PROC_SELF_STATUS = "/proc/self/status"


def _process_memory_mib(status_path: str = _PROC_SELF_STATUS) -> tuple[float, float] | None:
    """RSS actual y pico histórico (VmHWM) del proceso, en MiB.

    Lee ``/proc/self/status`` en vez de depender de ``psutil``: el worker corre
    SIEMPRE en Linux, y agregar una dependencia para dos números no se justifica.
    Todo el cuerpo está guardado y devuelve ``None`` donde ``/proc`` no existe
    (macOS/Windows en desarrollo), así que nunca rompe un arranque local.

    ``VmHWM`` es el máximo histórico del proceso, no el instantáneo: es el número
    que hay que comparar contra el límite del pod, porque es el que dispara el
    OOMKill.

    Args:
        status_path: parametrizado SÓLO para poder testear el parseo con un
            fixture real de ``/proc``. En producción nunca se pasa: si el parseo
            estuviera mal, esta función devolvería un número plausible pero falso
            y nadie se enteraría hasta el próximo OOM.
    """
    try:
        values: dict[str, float] = {}
        with open(status_path, encoding="ascii") as fh:
            for line in fh:
                key, _, rest = line.partition(":")
                if key in ("VmRSS", "VmHWM"):
                    values[key] = int(rest.split()[0]) / 1024  # kB -> MiB
                    if len(values) == 2:
                        break
    except (OSError, ValueError, IndexError):
        return None
    if "VmRSS" not in values or "VmHWM" not in values:
        return None
    return values["VmRSS"], values["VmHWM"]


async def _worker_shutdown(ctx: dict[str, Any]) -> None:
    """Clean up shared resources on worker shutdown."""
    redis_client = ctx.get("redis")
    if redis_client is not None:
        await redis_client.aclose()
    logger.info("arq worker shutdown complete")


async def _after_job_end(ctx: dict[str, Any]) -> None:
    """Hook called after EVERY job end (Retry-path and success, but NOT on exhaustion).

    Note: this hook fires after intermediate Retry attempts and final success,
    but NOT when max_tries is exceeded (arq uses finish_failed_job directly for
    that case). The primary dead-letter mechanism is now the _make_job_wrapper —
    this hook is kept as a secondary safety net for non-Retry exceptions.
    """
    # The wrapper handles the terminal case. This hook writes no dead-letter for
    # the common Retry path — that already happened on the terminal attempt.
    #
    # Lo que SÍ hace es dejar el pico de memoria del proceso en el log. `VmHWM` es
    # el máximo histórico, o sea el número contra el que el kernel decide el
    # OOMKill, y compararlo con el límite del pod es la única forma de saber
    # cuánto margen queda de verdad. Un job que termina bien pero con el pico
    # pegado al límite es el que va a matar al worker con el documento siguiente.
    #
    # Este hook NO corre cuando se agota max_tries ni cuando el pod muere por
    # SIGKILL, así que sólo instrumenta el camino sano. Ésa es exactamente la
    # medición que falta para dimensionar el límite: cuánto consume un job que
    # SÍ entra.
    #
    # SE LLAMA `peak_process` Y NO `peak` POR UNA RAZÓN CONCRETA. `VmHWM` no baja
    # nunca, así que la marca queda pegada al proceso, no al job. Como este hook
    # corre para TODOS los jobs —incluido el cron del reconciliador, que no hace
    # nada— el 2026-08-17 el log de dev mostraba esto:
    #
    #     15:39  job end — RSS=705.5 MiB peak=929.9 MiB   <- la ingesta real
    #     15:45  job end — RSS=703.6 MiB peak=929.9 MiB   <- el barrido, que no hizo NADA
    #
    # Un `peak` a secas invita a leer 930 MiB como el costo del barrido, y a
    # dimensionar el pod con esa cifra. Es plausible y es falsa. El nombre largo
    # es el arreglo: el número sigue sirviendo para vigilar el techo del pod
    # —que es contra lo que el kernel decide el OOMKill— pero deja de mentir
    # sobre a qué corresponde.
    _mem = _process_memory_mib()
    if _mem is not None:
        logger.info(
            "job end — RSS=%.1f MiB peak_process=%.1f MiB "
            "(high-water since worker start, NOT this job alone)",
            _mem[0],
            _mem[1],
        )


# ---------------------------------------------------------------------------
# WorkerSettings (ADR-019)
# ---------------------------------------------------------------------------

# max_tries used by the wrapper — defined before WorkerSettings so the
# wrappers below can reference it.
_MAX_TRIES = 4


class WorkerSettings:
    """arq WorkerSettings for the Mobeats Knowledge Platform worker.

    ADR-019 decisions:
      - max_tries = 4: four total attempts before dead-letter (NOT 3 — design §4.1
        reconciles the spec's "default 3" to 4 per ADR-019). Individual tests may
        use a lower max_tries by instantiating arq.Worker directly.
      - retry_jobs = True: Arq retries jobs that raise arq.Retry (up to max_tries).
        Only ingest_source raises it, and only for embedding saturation.
      - job_timeout: NO se documenta el número acá. Vive en el atributo, con su
        derivación al lado. Este docstring decía "300: 5-minute timeout" mucho
        después de que el valor pasara a 1800, y el 2026-08-16 esa cifra vieja
        mandó a diagnosticar un job en vuelo 25 minutos antes de que el timeout
        pudiera disparar. Un número copiado a prosa se despega del código sin que
        nada falle: citar el símbolo, no transcribir el valor.
      - keep_result = 3600: job results (success or failure) are queryable for 1h.
      - on_startup / on_shutdown: build/teardown shared resources in ctx.
      - after_job_end: no-op (dead-letter is handled by the job wrapper).

    DEAD-LETTER MECHANISM (design §4.2 / FIX 1):
      Each job function is wrapped by _make_job_wrapper(fn, max_tries=4). The
      wrapper detects the terminal attempt (job_try >= max_tries) and writes
      the dead-letter entry BEFORE re-raising. This works even when arq
      bypasses after_job_end on the finish_failed_job exhaustion path.

    ANTI-PATTERN PROHIBITED: DO NOT add try/except in job functions that return
    None on failure. The exception (including arq.Retry) MUST propagate.
    """

    functions = [
        _make_job_wrapper(ingest_source, _MAX_TRIES),
        _make_job_wrapper(generate_document_stub, _MAX_TRIES),
        # El wrapper usa `functools.wraps`, asi que `__qualname__` sobrevive y
        # arq registra esta funcion como `initial_sync` — exactamente el nombre
        # que `areas.py` encola. Si eso dejara de ser cierto el job se
        # encolaria a una cola que nadie consume, en silencio.
        _make_job_wrapper(initial_sync, _MAX_TRIES),
        _make_job_wrapper(extract_source_clients, _MAX_TRIES),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_tries: int = _MAX_TRIES
    retry_jobs: bool = True
    # job_timeout caps the WHOLE job. On CPU, embedding a 50+ chunk doc with bge-m3
    # takes ~7s/chunk → ~400s for the biggest local docs. 300s was too short. 1800s
    # (30 min) gives ample headroom for CPU ingestion of large BRDs. AWS/GPU is far faster.
    job_timeout: int = 1800
    # max_jobs=1: process documents ONE AT A TIME. Originally for CPU embedding (concurrent
    # jobs blew the per-request timeout); on Bedrock it is what keeps the worker a single
    # consumer of the embeddings quota it shares with the query path (values-aws.yaml
    # also runs ONE worker replica). Pinned by test_worker_processes_one_job_at_a_time.
    max_jobs: int = 1
    keep_result: int = 3600

    # Barrido de fuentes huerfanas, cada 15 minutos.
    #
    # `unique=True` es lo que importa si algun dia hay mas de una replica: arq
    # deja correr UNA sola instancia del cron por disparo. Sin eso, dos workers
    # barren en paralelo y se pisan escribiendo el mismo `failed`.
    #
    # `run_at_startup=False` a proposito: un deploy no deberia disparar un barrido
    # contra filas que quizas esten siendo procesadas por el worker que se acaba
    # de apagar. La primera corrida llega a los 15 minutos, y las huerfanas ya
    # llevan como minimo 2 horas ahi — 15 minutos mas no cambian nada.
    #
    # `max_tries=1`: si un barrido falla, el siguiente lo cubre. Reintentar un
    # janitor solo suma carga cuando la base ya esta teniendo un mal momento.
    #
    # `timeout` holgado pero acotado: el barrido esta limitado a 500 filas por
    # corrida, asi que 120s alcanza de sobra y evita que un lock lo deje colgado.
    # Sync de Google Drive, cada 15 minutos, DESFASADO del barrido de arriba.
    #
    # Los minutos viven en `application/services/drive_sync_schedule.py` y no
    # aca porque la API los publica en la bitacora, y la API no puede importar
    # este modulo: arrastra `arq` y la composicion del worker (import-linter).
    #
    # `minute={5,20,35,50}` y no `{0,15,30,45}` por `max_jobs = 1`: con los dos
    # crons en el mismo minuto uno espera al otro, y el que espera es siempre el
    # mismo. El desfase de 5 minutos no es una optimizacion de latencia, es lo
    # que evita que el sync herede la latencia del janitor todos los ticks.
    #
    # `unique=True` con el mismo motivo que arriba, y con una red debajo: el
    # lock de la fila del cursor (D21) refuta a la segunda corrida igual. Pero
    # gastar un tick entero en enterarse es un default peor.
    #
    # `max_tries=1`: reintentar un barrido que fallo solo suma carga cuando el
    # sistema ya esta teniendo un mal momento. El tick siguiente ES el reintento,
    # y el cursor no avanzo, asi que no se perdio nada.
    #
    # `timeout` ES LA COTA DE CUANTO SE PUEDE RETENER EL LOCK DEL CORPUS, y por
    # eso no es holgado por costumbre: mientras la corrida drena, la transaccion
    # del lock esta tomada. Sin techo, un `httpx` colgado la retendria
    # indefinidamente y la inicial de D24 —31 s de presupuesto— nunca entraria.
    # 600 s deja lugar de sobra para varias paginas de `changes.list` mas las
    # descargas del despacho, y sigue siendo dos ordenes de magnitud menos que
    # `reconcile_stale_after_seconds`.
    cron_jobs = [
        cron(
            reconcile_orphaned_sources,
            minute={0, 15, 30, 45},
            run_at_startup=False,
            unique=True,
            max_tries=1,
            timeout=120,
        ),
        cron(
            run_drive_sync,
            minute=set(DRIVE_SYNC_CRON_MINUTES),
            run_at_startup=False,
            unique=True,
            max_tries=1,
            timeout=600,
        ),
    ]

    on_startup = _worker_startup
    on_shutdown = _worker_shutdown
    after_job_end = _after_job_end
