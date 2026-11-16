"""Both composition roots inject their OWN bounded throttling retry policy.

The Bedrock embedding adapter is shared by two callers with opposite needs:

- the ingest worker can afford to wait (a job runs for minutes anyway), so it gets a
  patient policy of 5 retries whose waits add up to at most 150 s — far below
  ``WorkerSettings.job_timeout``;
- the API query path cannot: a user is waiting on the answer, so it gets a fail-fast
  policy of 2 retries whose waits add up to at most 2 s.

The bounds are checked against the WORST case — every wait scaled up by the maximum
jitter — because that is the wait a real throttling storm can actually produce.

Spec: bedrock-embedding-adapter §reintento-acotado-ante-throttling-con-politica-inyectada.
"""

from __future__ import annotations

import asyncio
import importlib
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from mobeats_kb.infrastructure.adapters.embedding.bedrock_embedding_adapter import (
    BedrockEmbeddingAdapter,
    ThrottlingRetryPolicy,
)


def _worst_case_total_wait(policy: ThrottlingRetryPolicy) -> float:
    return sum(w * (1.0 + policy.jitter_ratio) for w in policy.waits_s)


def _worker_adapter(monkeypatch: pytest.MonkeyPatch) -> BedrockEmbeddingAdapter:
    """Run the real `_worker_startup` with EMBEDDING_PROVIDER=bedrock (no AWS: lazy client)."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    monkeypatch.setenv("OTEL_ENABLED", "false")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()

    async def fake_arq_create_pool(*args: Any, **kwargs: Any) -> AsyncMock:
        pool = AsyncMock()
        pool.aclose = AsyncMock()
        return pool

    ctx: dict[str, Any] = {}
    try:
        with (
            patch("mobeats_kb.api.telemetry.configure_otel"),
            patch("arq.create_pool", side_effect=fake_arq_create_pool),
            patch("mobeats_kb.infrastructure.adapters.storage.s3_adapter.S3StorageAdapter"),
            patch("mobeats_kb.infrastructure.persistence.postgres.session.get_sessionmaker"),
            patch("mobeats_kb.infrastructure.tokenizers.bge_token_counter.BgeTokenCounter"),
            patch(
                "mobeats_kb.infrastructure.adapters.search.opensearch_adapter.OpenSearchSearchAdapter"
            ),
        ):
            from mobeats_kb.infrastructure.adapters.queue import worker_settings as ws_mod

            importlib.reload(ws_mod)
            asyncio.run(ws_mod._worker_startup(ctx))
    finally:
        get_settings.cache_clear()

    adapter = ctx["embedding_port"]
    assert isinstance(adapter, BedrockEmbeddingAdapter)
    return adapter


def _api_adapter(monkeypatch: pytest.MonkeyPatch) -> BedrockEmbeddingAdapter:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "bedrock")
    monkeypatch.setenv("BEDROCK_REGION", "us-east-1")
    from mobeats_kb.api import dependencies as deps
    from mobeats_kb.api import settings as sm

    sm.get_settings.cache_clear()
    deps.get_embedding_adapter.cache_clear()
    try:
        adapter = deps.get_embedding_adapter()
    finally:
        sm.get_settings.cache_clear()
        deps.get_embedding_adapter.cache_clear()
    assert isinstance(adapter, BedrockEmbeddingAdapter)
    return adapter


def test_worker_and_api_inject_distinct_bounded_retry_policies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker_policy = _worker_adapter(monkeypatch).retry_policy
    api_policy = _api_adapter(monkeypatch).retry_policy

    # Worker: patient, 5 retries, worst case at most 150 s.
    assert len(worker_policy.waits_s) == 5
    assert all(w > 0 for w in worker_policy.waits_s)
    assert list(worker_policy.waits_s) == sorted(worker_policy.waits_s), (
        "the worker backoff must be non-decreasing"
    )
    assert _worst_case_total_wait(worker_policy) <= 150.0

    # API: fail-fast, 2 retries, worst case at most 2 s — a query never waits minutes.
    assert len(api_policy.waits_s) == 2
    assert all(w > 0 for w in api_policy.waits_s)
    assert _worst_case_total_wait(api_policy) <= 2.0

    assert worker_policy != api_policy
