"""Unit tests for ArqQueueAdapter (Fase 6.1 — RED first, then GREEN in 6.2).

Uses fakeredis async to avoid needing a real Valkey.
Tests:
- test_enqueue_returns_job_id
- test_get_status_returns_dict_with_status
- test_ingestion_job_payload_has_tenant_context
- test_arq_not_imported_outside_adapter
- test_workers_main_re_exports_worker_settings (FIX 3)
- test_ingest_source_contract_matches_router_payload (FIX 2)
- test_generate_document_stub_contract_matches_router_payload (FIX 2)
- test_enqueue_rejects_reserved_arq_kwargs (FIX 5)

Traces to: spec queue-arq (capability completa), design §4.3, tasks.md 6.1
"""

from __future__ import annotations

import ast
import os
import uuid

import pytest

pytestmark = [pytest.mark.asyncio]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pool() -> "ArqRedis":  # noqa: F821
    """Create an ArqRedis-compatible pool backed by FakeRedis.

    ArqRedis accepts a connection_pool parameter. By passing a FakeRedis
    server's connection pool we get a real ArqRedis instance (with all its
    attributes like expires_extra_ms, enqueue_job, etc.) backed by an
    in-memory fake store — no real Valkey needed for unit tests.
    """
    from arq.connections import ArqRedis
    from fakeredis.aioredis import FakeRedis, FakeServer

    server = FakeServer()
    fake = FakeRedis(server=server)
    return ArqRedis(connection_pool=fake.connection_pool)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


async def test_enqueue_returns_job_id() -> None:
    """enqueue() must return a non-empty string job_id."""
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    pool = _make_pool()
    adapter = ArqQueueAdapter(pool=pool)

    job_id = await adapter.enqueue(
        task_name="ingest_source",
        payload={"org_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4())},
        queue="default",
    )
    assert isinstance(job_id, str), f"Expected str, got {type(job_id)}"
    assert job_id, "job_id must be non-empty"


async def test_get_status_returns_dict_with_status() -> None:
    """get_status(job_id) must return a dict containing at least {'status': ...}."""
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    pool = _make_pool()
    adapter = ArqQueueAdapter(pool=pool)

    job_id = await adapter.enqueue(
        task_name="ingest_source",
        payload={"org_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4())},
    )
    result = await adapter.get_status(job_id)
    assert isinstance(result, dict), f"Expected dict, got {type(result)}"
    assert "status" in result, f"'status' key missing from result: {result}"


async def test_ingestion_job_payload_has_tenant_context() -> None:
    """Enqueued payload must include org_id and project_ids (tenant context).

    design §4.3: the tenant NEVER gets inferred in the worker — it must travel
    in the job payload, taken from verified claims at the endpoint.
    """
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    pool = _make_pool()
    adapter = ArqQueueAdapter(pool=pool)

    org_id = str(uuid.uuid4())
    project_ids = [str(uuid.uuid4()), str(uuid.uuid4())]

    job_id = await adapter.enqueue(
        task_name="ingest_source",
        payload={
            "org_id": org_id,
            "project_ids": project_ids,
            "source_id": str(uuid.uuid4()),
            "source_type": "manual",
            "config": {},
            "storage_key": None,
        },
    )

    # Inspect the raw job data stored in arq's Valkey key (using the pool itself)
    from arq.constants import job_key_prefix
    raw = await pool.get(job_key_prefix + job_id)
    assert raw is not None, "Job key not found in redis — enqueue did not persist"

    from arq.jobs import deserialize_job_raw
    fn_name, args, kwargs, _try, _enqueue_ms = deserialize_job_raw(raw)

    assert "org_id" in kwargs, f"org_id missing from job kwargs: {kwargs}"
    assert "project_ids" in kwargs, f"project_ids missing from job kwargs: {kwargs}"
    assert kwargs["org_id"] == org_id, "org_id mismatch in job payload"
    assert kwargs["project_ids"] == project_ids, "project_ids mismatch in job payload"


def test_arq_not_imported_outside_adapter() -> None:
    """arq must ONLY be imported inside infrastructure/adapters/queue/.

    This is the import-linter boundary enforcement test.
    Uses AST analysis to verify no other Python file imports arq.
    """
    src_root = os.path.join(
        os.path.dirname(__file__),
        "..", "..",
        "src", "mobeats_kb",
    )
    src_root = os.path.normpath(src_root)
    allowed_prefix = os.path.normpath(
        os.path.join(src_root, "infrastructure", "adapters", "queue")
    )
    violations: list[str] = []

    for dirpath, _dirnames, filenames in os.walk(src_root):
        for fname in filenames:
            if not fname.endswith(".py"):
                continue
            fpath = os.path.join(dirpath, fname)
            # Skip files in the allowed directory
            if fpath.startswith(allowed_prefix):
                continue
            try:
                source = open(fpath, encoding="utf-8").read()
                tree = ast.parse(source, filename=fpath)
            except (SyntaxError, OSError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    # Check all imported module names
                    if isinstance(node, ast.Import):
                        names = [alias.name for alias in node.names]
                    else:
                        # ImportFrom: check the module attribute
                        names = [node.module or ""]
                    for name in names:
                        if name == "arq" or name.startswith("arq."):
                            violations.append(
                                f"{fpath}: imports '{name}'"
                            )

    assert not violations, (
        "arq is imported OUTSIDE infrastructure/adapters/queue/:\n"
        + "\n".join(violations)
    )


# ---------------------------------------------------------------------------
# FIX 3: workers.main re-exports WorkerSettings (chart entrypoint)
# ---------------------------------------------------------------------------


def test_workers_main_re_exports_worker_settings() -> None:
    """mobeats_kb.infrastructure.workers.main must expose WorkerSettings.

    The Helm chart (worker-deployment.yaml:25) points to this module path.
    Without it the worker pod crashes on startup.
    """
    import importlib

    mod = importlib.import_module("mobeats_kb.infrastructure.workers.main")
    assert hasattr(mod, "WorkerSettings"), (
        "mobeats_kb.infrastructure.workers.main must expose WorkerSettings"
    )
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import (
        WorkerSettings as _Original,
    )
    assert mod.WorkerSettings is _Original, (
        "workers.main.WorkerSettings must be the same object as adapters.queue.WorkerSettings"
    )


# ---------------------------------------------------------------------------
# FIX 2: payload contract — router payload must match worker function signature
# ---------------------------------------------------------------------------


async def test_ingest_source_contract_matches_router_payload() -> None:
    """The payload built by sources.py router must not cause TypeError in ingest_source.

    RED: currently sources.py sends 'name' (not in signature) and is missing
    'source_type' (required kwarg), causing TypeError when arq calls
    ingest_source(**payload). This test uses the CORRECT (fixed) payload
    to assert the contract: after FIX 2 the router produces this payload
    and the call succeeds without TypeError.

    Contract (design §4.3): {org_id, project_ids, source_id, source_type, config, storage_key}.
    """
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import ingest_source

    org_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    project_ids = [str(uuid.uuid4())]

    # This is the CORRECT payload per design §4.3 — what the router MUST send after fix.
    # 'name' is absent (name is Source entity field, persisted in Fase 9 — NOT a job kwarg).
    # 'source_type' is present (discriminator from body.config.type).
    correct_payload = {
        "org_id": org_id,
        "project_ids": project_ids,
        "source_id": source_id,
        "source_type": "manual",
        "config": {"type": "manual", "filename": "test.pdf", "content_type": "application/pdf"},
        "storage_key": None,
    }

    # ctx minimal mock — empty ctx (no sessionmaker/storage) is intentional here:
    # the contract test only checks the SIGNATURE (no TypeError) — the real pipeline
    # requires sessionmaker+storage in ctx (tested in test_ingestion_pipeline.py).
    # With an empty ctx the function raises RuntimeError (missing sessionmaker), NOT TypeError.
    # If it raises TypeError it means the function signature does not match the payload.
    ctx: dict = {}

    # MUST NOT raise TypeError (signature mismatch). RuntimeError (missing ctx) is expected
    # because the real Fase 10 implementation requires ctx["sessionmaker"] and ctx["storage"].
    try:
        await ingest_source(ctx, **correct_payload)
    except TypeError:
        raise  # signature mismatch = contract broken
    except Exception:
        pass  # RuntimeError/other from missing ctx resources = signature is correct (GREEN)


async def test_ingest_source_rejects_broken_router_payload() -> None:
    """Current (pre-fix) sources.py payload causes TypeError in ingest_source.

    RED test: demonstrates the current bug. The router sends 'name' and is missing
    'source_type', causing TypeError. This test should FAIL after FIX 2 applied
    to the router because the router will no longer produce this broken payload —
    but it documents the root cause.

    This test asserts the BROKEN payload raises TypeError (or is missing required fields).
    """
    import pytest
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import ingest_source

    org_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())
    project_ids = [str(uuid.uuid4())]

    # This is what sources.py CURRENTLY sends (before FIX 2):
    # - includes 'name' (not in ingest_source signature)
    # - includes 'project_id' (singular, not accepted)
    # - MISSING 'source_type' (required)
    broken_payload = {
        "source_id": source_id,
        "project_id": str(uuid.uuid4()),  # wrong: singular, not in signature
        "org_id": org_id,
        "project_ids": project_ids,
        "name": "My Source",  # wrong: not in ingest_source signature
        "config": {"type": "manual", "filename": "test.pdf", "content_type": "application/pdf"},
        # 'source_type' is MISSING
    }

    ctx: dict = {}

    # The broken payload triggers TypeError because 'name' and 'project_id' are
    # unexpected kwargs and 'source_type' is missing.
    with pytest.raises(TypeError):
        await ingest_source(ctx, **broken_payload)


async def test_generate_document_stub_contract_matches_router_payload() -> None:
    """The payload built by generate.py router must not cause TypeError in generate_document_stub.

    RED: currently generate.py sends no 'project_ids' (plural, required kwarg),
    causing TypeError when arq calls generate_document_stub(**payload).
    GREEN: after FIX 2, generate.py adds project_ids to the payload.
    """
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import (
        generate_document_stub,
    )

    org_id = str(uuid.uuid4())
    project_ids = [str(uuid.uuid4())]

    # This is the CORRECT payload after FIX 2: project_ids added.
    correct_payload = {
        "org_id": org_id,
        "project_ids": project_ids,
        "template": "weekly_report",
        "parameters": {"period": "2026-W01"},
    }

    ctx: dict = {}

    # Must not raise TypeError
    result = await generate_document_stub(ctx, **correct_payload)
    assert result["status"] == "stub_accepted"
    assert result["org_id"] == org_id
    assert result["template"] == "weekly_report"


async def test_generate_document_stub_rejects_broken_router_payload() -> None:
    """Current (pre-fix) generate.py payload causes TypeError in generate_document_stub.

    RED test: generate.py currently sends no 'project_ids', which is a required kwarg.
    """
    import pytest
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import (
        generate_document_stub,
    )

    # What generate.py CURRENTLY sends (before FIX 2): missing project_ids
    broken_payload = {
        "project_id": str(uuid.uuid4()),  # singular — not accepted
        "org_id": str(uuid.uuid4()),
        "template": "weekly_report",
        "parameters": {"period": "2026-W01"},
        # 'project_ids' is MISSING
    }

    ctx: dict = {}

    with pytest.raises(TypeError):
        await generate_document_stub(ctx, **broken_payload)


# ---------------------------------------------------------------------------
# FIX 5: enqueue rejects payload keys starting with '_' (arq reserved kwargs)
# ---------------------------------------------------------------------------


async def test_enqueue_rejects_reserved_arq_kwargs() -> None:
    """ArqQueueAdapter.enqueue must raise ValueError if any payload key starts with '_'.

    arq uses '_queue_name', '_job_id', '_defer_by', etc. as internal kwargs.
    Spreading a payload that contains these would silently override arq internals
    or raise a confusing TypeError.

    RED: currently ArqQueueAdapter does not validate this.
    GREEN: after fix, ValueError is raised with a clear message.
    """
    import pytest
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

    pool = _make_pool()
    adapter = ArqQueueAdapter(pool=pool)

    with pytest.raises(ValueError, match="reserved"):
        await adapter.enqueue(
            task_name="ingest_source",
            payload={
                "org_id": str(uuid.uuid4()),
                "source_id": str(uuid.uuid4()),
                "_job_id": "attacker-controlled-id",  # Reserved arq kwarg
            },
        )
