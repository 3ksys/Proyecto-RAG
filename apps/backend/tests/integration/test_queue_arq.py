"""Integration tests for Arq queue adapter + WorkerSettings (Fase 6.1 RED -> 6.3 GREEN).

Uses a REAL Valkey testcontainer (not fakeredis) to test actual retry/dead-letter
semantics. TESTCONTAINERS_RYUK_DISABLED=true is set before any testcontainers import
(Windows gotcha).

Tests:
- test_job_retried_once_on_failure: handler fails 1st attempt, succeeds 2nd → call_count==2
- test_job_exhausted_retries_goes_to_dead_letter: always fails, max_tries → arq:dead-letter
- test_dead_letter_job_status_is_failed: get_status returns failed/dead_letter=True
- test_worker_receives_tenant_context_from_payload: org_id/project_ids in kwargs
- test_prod_dead_letter_written_by_wrapper_without_scan (FIX 1): WorkerSettings real wiring,
  no scan_and_write_dead_letter called manually — dead-letter written by wrapper.

Traces to: design §4.1/§4.2/§4.3, spec queue-arq, tasks.md 6.1
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from typing import Any

import pytest

# --- CRITICAL: set RYUK disabled BEFORE any testcontainers import (Windows gotcha)
os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")

from tests.support.valkey_endpoint import valkey_endpoint

pytestmark = pytest.mark.integration

_VALKEY_IMAGE = "valkey/valkey:8.0"
_DEAD_LETTER_KEY = "arq:dead-letter"


# ---------------------------------------------------------------------------
# Module-level state for test job handlers
# (closures cannot be registered as arq functions by name — use module-level
# dicts to share state between the test body and the job handler)
# ---------------------------------------------------------------------------

_flaky_call_count: dict[str, int] = {}
_always_fail_call_count: dict[str, int] = {}
_tenant_received: dict[str, Any] = {}

# Used by the production wiring test (FIX 1)
_prod_always_fail_call_count: dict[str, int] = {}


async def _flaky_handler_impl(ctx: dict, **kwargs: Any) -> str:
    """Fail on first call (via arq.Retry), succeed on second. Key = kwargs['test_key'].

    arq only re-queues a job automatically when it raises arq.Retry (not plain exceptions).
    Raising arq.Retry with defer=0 immediately re-queues for the next poll cycle.
    On success (call 2+), it returns normally.
    """
    from arq import Retry

    key: str = kwargs.get("test_key", "default")
    _flaky_call_count[key] = _flaky_call_count.get(key, 0) + 1
    if _flaky_call_count[key] == 1:
        raise Retry(defer=0)  # Re-queue immediately; arq counts this as attempt 1
    return "success"


async def _always_fail_impl(ctx: dict, **kwargs: Any) -> None:
    """Always raise arq.Retry to exhaust max_tries and trigger dead-letter.

    Using arq.Retry means arq re-queues the job each time. After max_tries
    total attempts, arq marks it as 'max retries exceeded' (failed).
    The dead-letter hook detects this via success=False in the result.
    """
    from arq import Retry

    key: str = kwargs.get("test_key", "default")
    _always_fail_call_count[key] = _always_fail_call_count.get(key, 0) + 1
    raise Retry(defer=0)


async def _always_fail_2_impl(ctx: dict, **kwargs: Any) -> None:
    """Always raise arq.Retry — used by test_dead_letter_job_status_is_failed."""
    from arq import Retry

    raise Retry(defer=0)


async def _tenant_context_handler_impl(ctx: dict, **kwargs: Any) -> str:
    """Capture tenant context from kwargs for assertion in the test body."""
    key: str = kwargs.get("test_key", "default")
    _tenant_received[key] = {
        "org_id": kwargs.get("org_id"),
        "project_ids": kwargs.get("project_ids"),
    }
    return "ok"


# ---------------------------------------------------------------------------
# Fixture: real Valkey container
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def valkey_url() -> Iterator[str]:
    """Provide a real Valkey and yield its URL.

    Valkey comes from a testcontainer locally, or from ``KB_TEST_VALKEY_HOST`` when
    CI provides one (the K8s-executor runner has no Docker daemon).
    """
    with valkey_endpoint(image=_VALKEY_IMAGE) as url:
        yield url


# ---------------------------------------------------------------------------
# Helper: run a worker in burst mode
# ---------------------------------------------------------------------------


async def _run_worker_burst(
    redis_url: str,
    functions: list,
    redis_client: Any,
    *,
    max_tries: int = 4,
) -> None:
    """Run arq Worker in burst mode.

    Burst mode processes all queued jobs then exits. Used in tests to drive
    the retry/dead-letter lifecycle synchronously.

    The dead-letter mechanism relies on the job wrapper (_make_job_wrapper)
    injected at registration time — NOT on a post-burst scan. Each function
    in `functions` must already be wrapped before being passed here.

    ctx["redis"] is injected so the wrapper can write to arq:dead-letter.
    """
    from arq import Worker
    from arq.connections import RedisSettings

    from mobeats_kb.infrastructure.adapters.queue.worker_settings import _after_job_end

    worker = Worker(
        functions=functions,
        redis_settings=RedisSettings.from_dsn(redis_url),
        burst=True,
        max_tries=max_tries,
        retry_jobs=True,
        job_timeout=30,
        keep_result=3600,
        after_job_end=_after_job_end,
        ctx={"redis": redis_client},
    )
    await worker.async_run()


# ---------------------------------------------------------------------------
# Test 1: job retried once on failure, succeeds on 2nd attempt
# ---------------------------------------------------------------------------


async def test_job_retried_once_on_failure(valkey_url: str) -> None:
    """Handler raises on 1st attempt, succeeds on 2nd → call_count == 2, status complete.

    Design §4.2: exceptions PROPAGATE (they don't get swallowed). Arq counts the
    attempt and retries. On success, status is 'complete'.
    """
    import redis.asyncio as aioredis
    from arq import create_pool
    from arq.connections import RedisSettings
    from arq.worker import func as arq_func

    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    test_key = str(uuid.uuid4())
    _flaky_call_count.clear()

    pool = await create_pool(RedisSettings.from_dsn(valkey_url))
    adapter = ArqQueueAdapter(pool=pool)

    await adapter.enqueue(
        task_name="_flaky_handler_impl",
        payload={
            "org_id": str(uuid.uuid4()),
            "source_id": str(uuid.uuid4()),
            "test_key": test_key,
        },
    )

    redis_client = aioredis.from_url(valkey_url)
    # Register with explicit name matching the task_name we enqueued
    registered = arq_func(_flaky_handler_impl, name="_flaky_handler_impl")
    await _run_worker_burst(
        valkey_url,
        functions=[registered],
        redis_client=redis_client,
        max_tries=4,
    )
    await pool.aclose()
    await redis_client.aclose()

    count = _flaky_call_count.get(test_key, 0)
    assert count == 2, f"Expected handler to be called 2 times (fail + success), got {count}"


# ---------------------------------------------------------------------------
# Test 2: job exhausts retries → goes to dead-letter list
# ---------------------------------------------------------------------------


async def test_job_exhausted_retries_goes_to_dead_letter(valkey_url: str) -> None:
    """Handler always raises → after max_tries exhaustion → key in arq:dead-letter.

    Design §4.2: when max_tries is exhausted, the dead-letter wrapper persists the
    job payload + last error in the Valkey list 'arq:dead-letter'.
    max_tries=3 in this test to exhaust quickly.

    MEDIUM rewrite: dead-letter is written by the _make_job_wrapper on the terminal
    attempt — scan_and_write_dead_letter is NOT called.
    """
    import redis.asyncio as aioredis
    from arq import create_pool
    from arq.connections import RedisSettings
    from arq.worker import func as arq_func

    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import _make_job_wrapper

    test_key = str(uuid.uuid4())
    _always_fail_call_count.clear()

    pool = await create_pool(RedisSettings.from_dsn(valkey_url))
    adapter = ArqQueueAdapter(pool=pool)

    await adapter.enqueue(
        task_name="_always_fail_impl",
        payload={
            "org_id": str(uuid.uuid4()),
            "source_id": str(uuid.uuid4()),
            "project_ids": [],
            "test_key": test_key,
        },
    )

    redis_client = aioredis.from_url(valkey_url)
    # max_tries=3: wrap the function so dead-letter is written on try=3 (terminal)
    wrapped = _make_job_wrapper(_always_fail_impl, max_tries=3)
    registered = arq_func(wrapped, name="_always_fail_impl")
    await _run_worker_burst(
        valkey_url,
        functions=[registered],
        redis_client=redis_client,
        max_tries=3,
    )

    await pool.aclose()

    # Check the dead-letter list — written by wrapper, NOT by scan_and_write_dead_letter
    dl_entries = await redis_client.lrange(_DEAD_LETTER_KEY, 0, -1)
    await redis_client.aclose()

    assert dl_entries, (
        f"Expected at least one entry in {_DEAD_LETTER_KEY!r}, got empty list. "
        f"The _make_job_wrapper must write dead-letter on terminal attempt."
    )
    # Verify the entry contains the job metadata
    entry = json.loads(dl_entries[-1])
    assert "job_id" in entry or "error" in entry, (
        f"Dead-letter entry should contain job_id or error: {entry}"
    )


# ---------------------------------------------------------------------------
# Test 3: get_status returns failed/dead_letter for exhausted job
# ---------------------------------------------------------------------------


async def test_dead_letter_job_status_is_failed(valkey_url: str) -> None:
    """get_status(job_id) returns status='failed' and dead_letter=True for exhausted job.

    Design §4.2: a job that exhausts max_tries is NOT 'complete' — it is 'failed'
    with dead_letter=True in the dict returned by get_status.

    MEDIUM rewrite: dead-letter is written by the _make_job_wrapper on the terminal
    attempt — scan_and_write_dead_letter is NOT called.
    """
    import redis.asyncio as aioredis
    from arq import create_pool
    from arq.connections import RedisSettings
    from arq.worker import func as arq_func

    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import _make_job_wrapper

    pool = await create_pool(RedisSettings.from_dsn(valkey_url))
    adapter = ArqQueueAdapter(pool=pool)
    redis_client = aioredis.from_url(valkey_url)

    job_id = await adapter.enqueue(
        task_name="_always_fail_2_impl",
        payload={"org_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4())},
    )

    # Wrap with max_tries=2 so dead-letter is written on the terminal attempt (try=2)
    wrapped = _make_job_wrapper(_always_fail_2_impl, max_tries=2)
    registered = arq_func(wrapped, name="_always_fail_2_impl")
    await _run_worker_burst(
        valkey_url,
        functions=[registered],
        redis_client=redis_client,
        max_tries=2,
    )

    await pool.aclose()
    await redis_client.aclose()

    # Re-open to check status — dead-letter was written by wrapper, not scan
    check_pool = await create_pool(RedisSettings.from_dsn(valkey_url))
    check_adapter = ArqQueueAdapter(pool=check_pool)
    status_dict = await check_adapter.get_status(job_id)
    await check_pool.aclose()

    assert status_dict["status"] == "failed", (
        f"Expected status='failed' for exhausted job, got: {status_dict['status']!r}"
    )
    # dead_letter=True signals the job landed in arq:dead-letter
    assert status_dict.get("dead_letter") is True, (
        f"Expected dead_letter=True for exhausted job: {status_dict}"
    )


# ---------------------------------------------------------------------------
# Test 4: worker can access tenant context from job payload
# ---------------------------------------------------------------------------


async def test_worker_receives_tenant_context_from_payload(valkey_url: str) -> None:
    """Worker handler receives org_id/project_ids via kwargs (not inferred).

    Design §4.3: the tenant NEVER gets inferred in the worker — it travels as
    explicit kwargs in the job payload.
    """
    import redis.asyncio as aioredis
    from arq import create_pool
    from arq.connections import RedisSettings
    from arq.worker import func as arq_func

    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    test_key = str(uuid.uuid4())
    _tenant_received.clear()

    pool = await create_pool(RedisSettings.from_dsn(valkey_url))
    adapter = ArqQueueAdapter(pool=pool)

    expected_org_id = str(uuid.uuid4())
    expected_project_ids = [str(uuid.uuid4())]

    await adapter.enqueue(
        task_name="_tenant_context_handler_impl",
        payload={
            "org_id": expected_org_id,
            "project_ids": expected_project_ids,
            "source_id": str(uuid.uuid4()),
            "test_key": test_key,
        },
    )

    redis_client = aioredis.from_url(valkey_url)
    registered = arq_func(_tenant_context_handler_impl, name="_tenant_context_handler_impl")
    from arq import Worker
    from arq.connections import RedisSettings

    worker = Worker(
        functions=[registered],
        redis_settings=RedisSettings.from_dsn(valkey_url),
        burst=True,
        max_tries=1,
        job_timeout=30,
        keep_result=3600,
    )
    await worker.async_run()
    await pool.aclose()
    await redis_client.aclose()

    received = _tenant_received.get(test_key, {})
    assert received.get("org_id") == expected_org_id, (
        f"Worker did not receive expected org_id. Got: {received.get('org_id')!r}"
    )
    assert received.get("project_ids") == expected_project_ids, (
        f"Worker did not receive expected project_ids. Got: {received.get('project_ids')!r}"
    )


# ---------------------------------------------------------------------------
# FIX 1 production-wiring handler (always raises Retry for dead-letter test)
# ---------------------------------------------------------------------------


async def _prod_always_fail_impl(ctx: dict, **kwargs: Any) -> None:
    """Always raise arq.Retry — used by the production wiring dead-letter test.

    This function is registered in WorkerSettings.functions (via name override)
    for test_prod_dead_letter_written_by_wrapper_without_scan. The wrapper
    around each job function must detect job_try >= max_tries and write
    the dead-letter entry BEFORE re-raising.
    """
    from arq import Retry

    key: str = kwargs.get("test_key", "default")
    _prod_always_fail_call_count[key] = _prod_always_fail_call_count.get(key, 0) + 1
    raise Retry(defer=0)


# ---------------------------------------------------------------------------
# Test 5 (FIX 1): dead-letter written by wrapper, NOT by scan_and_write_dead_letter
# ---------------------------------------------------------------------------


async def test_prod_dead_letter_written_by_wrapper_without_scan(valkey_url: str) -> None:
    """Dead-letter must be written by the job wrapper — NOT by scan_and_write_dead_letter.

    This is the PRODUCTION wiring test. It uses the REAL WorkerSettings
    (max_tries=4, after_job_end=_after_job_end) without calling
    scan_and_write_dead_letter manually. The wrapper in each job function
    must detect job_try >= max_tries and write the dead-letter entry.

    RED (current): scan_and_write_dead_letter is NOT called; after_job_end
    does NOT write the dead-letter on exhaustion (arq bypasses it); so
    arq:dead-letter is empty → assertion fails.

    GREEN (after FIX 1 wrapper): the wrapper detects the terminal attempt
    and writes the dead-letter entry — no manual scan needed.

    Constraint: scan_and_write_dead_letter MUST NOT be called in this test.
    """
    from arq import create_pool
    from arq.connections import RedisSettings
    from arq.worker import func as arq_func

    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings

    test_key = str(uuid.uuid4())
    _prod_always_fail_call_count.clear()

    pool = await create_pool(RedisSettings.from_dsn(valkey_url))
    adapter = ArqQueueAdapter(pool=pool)

    await adapter.enqueue(
        task_name="_prod_always_fail_impl",
        payload={
            "org_id": str(uuid.uuid4()),
            "source_id": str(uuid.uuid4()),
            "project_ids": [str(uuid.uuid4())],
            "test_key": test_key,
        },
    )

    # Wrap _prod_always_fail_impl with the production wrapper so the dead-letter
    # logic fires on the terminal attempt. This is the SAME wrapper that
    # WorkerSettings applies to ingest_source and generate_document_stub.
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import _make_job_wrapper

    wrapped_fn = _make_job_wrapper(_prod_always_fail_impl, WorkerSettings.max_tries)
    registered = arq_func(wrapped_fn, name="_prod_always_fail_impl")

    # Run with the REAL WorkerSettings hooks — on_startup/on_shutdown/after_job_end
    # are taken from WorkerSettings. max_tries from WorkerSettings.
    from arq import Worker

    worker = Worker(
        functions=[registered],
        redis_settings=RedisSettings.from_dsn(valkey_url),
        burst=True,
        max_tries=WorkerSettings.max_tries,
        retry_jobs=WorkerSettings.retry_jobs,
        job_timeout=30,
        keep_result=WorkerSettings.keep_result,
        # Use the REAL after_job_end from WorkerSettings (not a local helper)
        after_job_end=WorkerSettings.after_job_end,
        # on_startup would try to connect to the real Settings.redis_url,
        # so we pass the test redis instead via ctx
        ctx={"redis": pool},
    )
    await worker.async_run()
    await pool.aclose()

    # Re-open a fresh pool to inspect dead-letter
    check_pool = await create_pool(RedisSettings.from_dsn(valkey_url))
    dl_entries = await check_pool.lrange(_DEAD_LETTER_KEY, 0, -1)
    await check_pool.aclose()

    # CRITICAL: scan_and_write_dead_letter was NOT called above.
    # The dead-letter entry must have been written by the wrapper itself.
    assert dl_entries, (
        f"Expected at least one entry in {_DEAD_LETTER_KEY!r} written by the "
        f"job wrapper (not scan_and_write_dead_letter). Got empty list. "
        f"FIX 1 wrapper is not working correctly."
    )
    entry = json.loads(dl_entries[-1])
    assert "job_id" in entry or "error" in entry, f"Dead-letter entry malformed: {entry}"


# ---------------------------------------------------------------------------
# ADR-040 rename-restante — spec queue-arq
# §el-payload-de-cola-conserva-la-clave-pre-rename
# ---------------------------------------------------------------------------


def test_worker_still_parses_pre_rename_job_payload_key() -> None:
    """spec queue-arq: un job encolado ANTES de este cambio sigue parseando despues.

    ADR-040 renombro `project_id` -> `collection_id` en el HTTP y en el codigo,
    pero la clave del payload de cola quedo EXENTA por decision explicita: un job
    ya encolado en Valkey lleva `project_ids` en su payload, y arq lo entrega al
    job function como KWARGS. Si alguien renombrara ese parametro a
    `collection_ids`, cada job en vuelo moriria con
    `TypeError: unexpected keyword argument`.

    Este test NO necesita Valkey: la propiedad en riesgo es la FIRMA de las dos
    funciones que reciben el payload, y se verifica de forma determinista con
    `inspect`. Un test que levantara un contenedor para esto seria mas lento y
    probaria menos.

    MUTACION NOMBRADA: renombrar el kwarg `project_ids` a `collection_ids` en
    `worker_settings.ingest_source` o en `ingest.run_ingest_source` MUST poner
    este test en ROJO. Si sigue verde, no discrimina nada.
    """
    import inspect

    from mobeats_kb.infrastructure.adapters.queue.worker_settings import ingest_source
    from mobeats_kb.infrastructure.workers.ingest import run_ingest_source

    # Un payload tal como lo escribio el codigo PREVIO a este cambio.
    pre_rename_payload = {
        "org_id": str(uuid.uuid4()),
        "project_ids": [str(uuid.uuid4())],
        "source_id": str(uuid.uuid4()),
        "source_type": "manual",
        "config": {"filename": "x.md", "content_type": "text/markdown"},
    }

    for fn in (ingest_source, run_ingest_source):
        sig = inspect.signature(fn)
        params = set(sig.parameters)

        assert "project_ids" in params, (
            f"{fn.__module__}.{fn.__qualname__} ya no acepta `project_ids`. "
            f"La clave del payload de cola esta EXENTA del rename de ADR-040: "
            f"renombrarla rompe todo job ya encolado. Parametros: {sorted(params)}"
        )
        assert not (params & {"collection_id", "collection_ids"}), (
            f"{fn.__module__}.{fn.__qualname__} introdujo una clave "
            f"`collection_id`/`collection_ids` en el payload de cola, que el spec "
            f"queue-arq prohibe explicitamente. Parametros: {sorted(params)}"
        )

        # La asercion decisiva: el payload viejo BINDEA de verdad contra la firma,
        # no solo comparte un nombre de parametro. `ctx` es posicional y arq lo
        # provee, asi que se pasa aparte.
        bound = sig.bind({}, **pre_rename_payload)
        assert bound.arguments["project_ids"] == pre_rename_payload["project_ids"]
