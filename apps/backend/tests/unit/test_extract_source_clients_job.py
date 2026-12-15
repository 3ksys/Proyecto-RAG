"""Unit: the ``extract_source_clients`` arq job, exactly as ``WorkerSettings`` registers it.

Spec: client-catalog-extraction §fallas-de-extraccion-reintentables-y-terminales
      queue-arq §worker-base-con-retry (the second user of the opt-in retry)
      client-catalog-extraction §la-ingesta-exitosa-encola-la-extraccion... (the switch)

The job wrapper, the translation of the worker's retry signal into ``arq.Retry``, the use
case, the guard and the status writes are production code. Only the catalog repository and
the LLM are doubles, so a regression in any layer between ``arq`` and the status shows up.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from mobeats_kb.ports.llm_port import LLMResponseError, LLMUnavailableError
from tests.support.client_catalog_doubles import FakeClientCatalog, ScriptedLLM, source_input

_ORG_ID = "11111111-1111-1111-1111-111111111111"
_SOURCE_ID = "src-1"
_MAX_TRIES = 4
_JOB_KWARGS: dict[str, Any] = {"org_id": _ORG_ID, "source_id": _SOURCE_ID}


def _wrapped_job() -> Any:
    """The production job exactly as `WorkerSettings.functions` registers it."""
    from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

    return ws_mod._make_job_wrapper(ws_mod.extract_source_clients, _MAX_TRIES)


def _ctx(llm: ScriptedLLM, catalog: FakeClientCatalog, job_try: int = 1) -> dict[str, Any]:
    redis = AsyncMock()
    redis.lrange = AsyncMock(return_value=[])
    return {
        "fast_llm": llm,
        "client_catalog": catalog,
        "redis": redis,
        "job_id": "job-extract",
        "job_try": job_try,
    }


@pytest.mark.parametrize(("job_try", "expected_defer_s"), [(1, 30), (2, 90), (3, 270)])
async def test_non_final_llm_unavailable_asks_for_a_deferred_retry(
    job_try: int, expected_defer_s: int
) -> None:
    from arq import Retry

    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(error=LLMUnavailableError("throttled"))

    with pytest.raises(Retry) as excinfo:
        await _wrapped_job()(_ctx(llm, catalog, job_try), **_JOB_KWARGS)

    assert excinfo.value.defer_score == expected_defer_s * 1000
    assert len(llm.calls) == 1
    assert catalog.statuses == [(_SOURCE_ID, 1, "retryable", "llm_unavailable", "v2")]


async def test_extraction_retries_llm_unavailable_then_fails() -> None:
    """Four tries, three of them retried; the fourth leaves ``failed`` / ``llm_unavailable``."""
    from arq import Retry

    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(error=LLMUnavailableError("throttled"))
    job = _wrapped_job()
    results: list[Any] = []

    for job_try in range(1, _MAX_TRIES + 1):
        try:
            results.append(await job(_ctx(llm, catalog, job_try), **_JOB_KWARGS))
        except Retry:
            results.append("retry")

    assert len(llm.calls) == _MAX_TRIES, "the LLM must run on every one of the four tries"
    assert results[:3] == ["retry", "retry", "retry"]
    assert results[3]["status"] == "failed"
    assert [(s[2], s[3]) for s in catalog.statuses] == [
        ("retryable", "llm_unavailable"),
        ("retryable", "llm_unavailable"),
        ("retryable", "llm_unavailable"),
        ("failed", "llm_unavailable"),
    ]
    # The extraction owns no write path to ``sources``: its status cannot move.
    assert catalog.links == {}


async def test_extraction_fails_once_on_llm_response_error() -> None:
    from arq import Retry

    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(error=LLMResponseError("no tool_use"))
    ctx = _ctx(llm, catalog, job_try=1)

    try:
        result = await _wrapped_job()(ctx, **_JOB_KWARGS)
    except Retry:  # pragma: no cover - the assertion below explains the failure
        pytest.fail("an invalid LLM response must not be retried")

    assert result["status"] == "failed"
    assert len(llm.calls) == 1
    assert catalog.statuses == [(_SOURCE_ID, 1, "failed", "llm_response", "v2")]
    ctx["redis"].rpush.assert_not_awaited()


async def test_client_extraction_retries_only_on_llm_unavailable() -> None:
    from arq import Retry

    # LLM unavailable: the retry signal.
    unavailable_llm = ScriptedLLM(error=LLMUnavailableError("throttled"))
    with pytest.raises(Retry):
        await _wrapped_job()(
            _ctx(unavailable_llm, FakeClientCatalog(source=source_input())), **_JOB_KWARGS
        )

    # Anything else: ONE attempt, and it is not the retry signal.
    broken_llm = ScriptedLLM(error=RuntimeError("bug in the adapter"))
    with pytest.raises(RuntimeError) as excinfo:
        await _wrapped_job()(
            _ctx(broken_llm, FakeClientCatalog(source=source_input())), **_JOB_KWARGS
        )
    assert not isinstance(excinfo.value, Retry)
    assert len(broken_llm.calls) == 1


async def test_a_successful_extraction_returns_the_counts() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(
        {
            "clients": [
                {
                    "mention": "Ripio",
                    "evidence": "Contrato con Ripio para la conciliacion bancaria",
                    "location": "content",
                    "role": "main_subject",
                }
            ]
        }
    )

    result = await _wrapped_job()(_ctx(llm, catalog), **_JOB_KWARGS)

    assert result == {
        "status": "done",
        "source_id": _SOURCE_ID,
        "org_id": _ORG_ID,
        "accepted": 1,
        "rejected": 0,
    }


async def test_the_job_is_a_noop_when_the_switch_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLIENT_EXTRACTION_ENABLED", "false")
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM({"clients": []})

    result = await _wrapped_job()(_ctx(llm, catalog), **_JOB_KWARGS)

    assert result["status"] == "skipped"
    assert llm.calls == [] and catalog.events == []


async def test_the_job_fails_loudly_when_the_worker_has_no_fast_llm() -> None:
    ctx = _ctx(ScriptedLLM(), FakeClientCatalog(source=source_input()))
    ctx["fast_llm"] = None

    with pytest.raises(RuntimeError, match="fast_llm"):
        await _wrapped_job()(ctx, **_JOB_KWARGS)


def test_worker_settings_register_extract_source_clients() -> None:
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings

    names = [fn.__name__ for fn in WorkerSettings.functions]

    # arq resolves jobs BY NAME: this literal is the contract with the ingest hook.
    assert "extract_source_clients" in names
    assert names.count("extract_source_clients") == 1
    # The new job must not widen the worker: still one job at a time (embeddings quota).
    assert WorkerSettings.max_jobs == 1


def test_the_task_name_the_hook_enqueues_is_the_one_the_worker_registers() -> None:
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings
    from mobeats_kb.infrastructure.workers.extract_clients import EXTRACT_CLIENTS_TASK

    assert EXTRACT_CLIENTS_TASK in [fn.__name__ for fn in WorkerSettings.functions]


async def test_a_hung_llm_is_cut_by_the_configured_timeout_and_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End to end through the job: ``CLIENT_EXTRACTION_LLM_TIMEOUT_S`` reaches the use case."""
    import asyncio
    from types import SimpleNamespace

    from arq import Retry

    from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

    monkeypatch.setattr(
        ws_mod,
        "get_settings",
        lambda: SimpleNamespace(
            client_extraction_enabled=True, client_extraction_llm_timeout_s=0.05
        ),
    )

    async def never() -> None:
        await asyncio.Event().wait()

    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(before=never)

    with pytest.raises(Retry):
        await asyncio.wait_for(_wrapped_job()(_ctx(llm, catalog, 1), **_JOB_KWARGS), timeout=5)

    assert catalog.statuses == [(_SOURCE_ID, 1, "retryable", "llm_unavailable", "v2")]
