"""Unit tests for BedrockEmbeddingAdapter (B8 — Strict TDD, RED first).

Cohere Embed Multilingual v3 on Amazon Bedrock, behind EmbeddingPort. The AWS-native
sibling of OllamaEmbeddingAdapter: same contract, same exception hierarchy, same 1024-dim
guard (D1) — only the transport changes (boto3 invoke_model via asyncio.to_thread).

- implements EmbeddingPort
- embed() → Embedding dim 1024, input_type="search_query" (a query)
- embed_batch() → list in order, input_type="search_document" (corpus chunks)
- dim != 1024 → EmbeddingDimensionError (defensive, like Ollama)
- missing "embeddings" key → EmbeddingResponseError
- botocore ClientError → EmbeddingAdapterError; EndpointConnectionError → EmbeddingConnectionError

NO real AWS, NO network: the bedrock-runtime client is injected as a mock.

Cohere Embed v3 on Bedrock contract (verified against AWS docs):
  request  = {"texts": [...], "input_type": "search_query"|"search_document", "truncate": "END"}
  response = {"embeddings": [[float, ...1024], ...]}
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import botocore.exceptions
import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.infrastructure.adapters.embedding.bedrock_embedding_adapter import (
    BedrockEmbeddingAdapter,
    ThrottlingRetryPolicy,
)
from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
    EmbeddingAdapterError,
    EmbeddingConnectionError,
    EmbeddingDimensionError,
    EmbeddingResponseError,
    EmbeddingThrottledError,
)
from mobeats_kb.ports.embedding_port import EmbeddingPort

_MODEL = "cohere.embed-multilingual-v3"
_DIM = 1024


def _vec(dim: int = _DIM, seed: float = 0.1) -> list[float]:
    """Return a list of *dim* floats (distinguishable via seed)."""
    return [seed + i * 0.0001 for i in range(dim)]


class _FakeBody:
    """Mimics botocore StreamingBody: .read() → bytes (the adapter calls resp['body'].read())."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._data = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._data


def _fake_client(payload: dict[str, Any]) -> MagicMock:
    """A mock bedrock-runtime client whose invoke_model returns the given Cohere payload."""
    client = MagicMock()
    client.invoke_model.return_value = {"body": _FakeBody(payload)}
    return client


def _adapter(client: MagicMock) -> BedrockEmbeddingAdapter:
    return BedrockEmbeddingAdapter(region="us-east-1", model=_MODEL, client=client)


class TestContract:
    """BedrockEmbeddingAdapter satisfies EmbeddingPort."""

    def test_implements_embedding_port(self) -> None:
        assert issubclass(BedrockEmbeddingAdapter, EmbeddingPort)

    def test_instance_is_embedding_port(self) -> None:
        assert isinstance(_adapter(_fake_client({"embeddings": [_vec()]})), EmbeddingPort)


class TestEmbed:
    """embed() — single text → query embedding."""

    @pytest.mark.anyio
    async def test_embed_returns_1024_dim(self) -> None:
        emb = await _adapter(_fake_client({"embeddings": [_vec()]})).embed("hola mundo")
        assert isinstance(emb, Embedding)
        assert emb.dimension == _DIM
        assert emb.model == _MODEL

    @pytest.mark.anyio
    async def test_embed_uses_search_query_input_type(self) -> None:
        client = _fake_client({"embeddings": [_vec()]})
        await _adapter(client).embed("una pregunta")
        body = json.loads(client.invoke_model.call_args.kwargs["body"])
        assert body["input_type"] == "search_query"
        assert body["texts"] == ["una pregunta"]
        assert client.invoke_model.call_args.kwargs["modelId"] == _MODEL


class TestEmbedBatch:
    """embed_batch() — corpus chunks → document embeddings, order preserved."""

    @pytest.mark.anyio
    async def test_embed_batch_order_and_dim(self) -> None:
        client = _fake_client({"embeddings": [_vec(seed=0.1), _vec(seed=0.2)]})
        embs = await _adapter(client).embed_batch(["a", "b"])
        assert len(embs) == 2
        assert all(e.dimension == _DIM for e in embs)
        assert embs[0].values[0] == pytest.approx(0.1)
        assert embs[1].values[0] == pytest.approx(0.2)

    @pytest.mark.anyio
    async def test_embed_batch_uses_search_document_input_type(self) -> None:
        client = _fake_client({"embeddings": [_vec(), _vec()]})
        await _adapter(client).embed_batch(["doc1", "doc2"])
        body = json.loads(client.invoke_model.call_args.kwargs["body"])
        assert body["input_type"] == "search_document"

    @pytest.mark.anyio
    async def test_embed_batch_empty_makes_no_call(self) -> None:
        client = _fake_client({"embeddings": []})
        out = await _adapter(client).embed_batch([])
        assert out == []
        client.invoke_model.assert_not_called()

    @pytest.mark.anyio
    async def test_long_text_truncated_to_2048_chars(self) -> None:
        """B8: un texto > 2048 chars se trunca a 2048 antes de mandarlo a Bedrock.

        Cohere Embed v3 en Bedrock valida maxLength=2048 chars por texto (rechaza el request con
        ValidationException ANTES de correr el modelo). Regresión del bug de ingesta de BRDs, donde
        chunks de 2000-3450 chars tumbaban todo el batch. El conteo de textos NO cambia.
        """
        big = "x" * 3000
        client = _fake_client({"embeddings": [_vec(), _vec()]})
        await _adapter(client).embed_batch([big, "corto"])
        body = json.loads(client.invoke_model.call_args.kwargs["body"])
        assert len(body["texts"]) == 2
        assert len(body["texts"][0]) == 2048
        assert body["texts"][1] == "corto"


class TestValidation:
    """Defensive validation (mirrors Ollama D1 / response-shape checks)."""

    @pytest.mark.anyio
    async def test_wrong_dimension_raises(self) -> None:
        client = _fake_client({"embeddings": [_vec(dim=768)]})
        with pytest.raises(EmbeddingDimensionError):
            await _adapter(client).embed("x")

    @pytest.mark.anyio
    async def test_missing_embeddings_key_raises(self) -> None:
        client = _fake_client({"wrong_key": []})
        with pytest.raises(EmbeddingResponseError):
            await _adapter(client).embed("x")

    @pytest.mark.anyio
    async def test_count_mismatch_raises(self) -> None:
        # Asked for 2, Bedrock returns 1 → response contract violation.
        client = _fake_client({"embeddings": [_vec()]})
        with pytest.raises(EmbeddingResponseError):
            await _adapter(client).embed_batch(["a", "b"])


class TestErrorMapping:
    """botocore errors are wrapped — never leak to the caller (decoupled hierarchy)."""

    @pytest.mark.anyio
    async def test_client_error_maps_to_adapter_error(self) -> None:
        client = MagicMock()
        client.invoke_model.side_effect = botocore.exceptions.ClientError(
            {"Error": {"Code": "AccessDeniedException", "Message": "no access"}},
            "InvokeModel",
        )
        with pytest.raises(EmbeddingAdapterError):
            await _adapter(client).embed("x")

    @pytest.mark.anyio
    async def test_endpoint_connection_error_maps_to_connection_error(self) -> None:
        client = MagicMock()
        client.invoke_model.side_effect = botocore.exceptions.EndpointConnectionError(
            endpoint_url="https://bedrock-runtime.us-east-1.amazonaws.com"
        )
        with pytest.raises(EmbeddingConnectionError):
            await _adapter(client).embed("x")


# ---------------------------------------------------------------------------
# Throttling: bounded, injected retry policy (resiliencia-throttling-embeddings).
#
# On 2026-11-12 eight ingest jobs died on a Bedrock ThrottlingException raised by
# back-to-back 96-text sub-batches. The adapter now retries throttling ONLY, with a
# policy injected per composition root, and maps an exhausted policy to its own
# EmbeddingThrottledError (still an EmbeddingAdapterError for every existing caller).
# ---------------------------------------------------------------------------


def _client_error(code: str) -> botocore.exceptions.ClientError:
    return botocore.exceptions.ClientError(
        {"Error": {"Code": code, "Message": "Too many tokens, please wait"}},
        "InvokeModel",
    )


class _RecordingSleep:
    """Injected sleep: records the requested waits and returns at once (no real waiting)."""

    def __init__(self) -> None:
        self.waits: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def _no_jitter(low: float, high: float) -> float:
    return 0.0


def _throttling_adapter(
    client: MagicMock,
    *,
    waits: tuple[float, ...],
    sleep: Any | None = None,
) -> BedrockEmbeddingAdapter:
    return BedrockEmbeddingAdapter(
        region="us-east-1",
        model=_MODEL,
        client=client,
        retry_policy=ThrottlingRetryPolicy(waits_s=waits),
        sleep=sleep if sleep is not None else _RecordingSleep(),
        jitter=_no_jitter,
    )


class TestThrottlingRetry:
    """reintento-acotado-ante-throttling-con-politica-inyectada."""

    @pytest.mark.parametrize("code", ["ThrottlingException", "TooManyRequestsException"])
    async def test_exhausted_throttling_raises_embedding_throttled_error(self, code: str) -> None:
        client = MagicMock()
        client.invoke_model.side_effect = _client_error(code)
        adapter = _throttling_adapter(client, waits=(0.0, 0.0))

        with pytest.raises(EmbeddingThrottledError) as excinfo:
            await adapter.embed_batch(["a"])

        assert isinstance(excinfo.value, EmbeddingAdapterError)
        assert not isinstance(excinfo.value, botocore.exceptions.ClientError)
        # 1 initial attempt + 2 retries of the policy.
        assert client.invoke_model.call_count == 3

    async def test_non_throttling_client_error_is_not_retried(self) -> None:
        client = MagicMock()
        client.invoke_model.side_effect = _client_error("ValidationException")
        adapter = _throttling_adapter(client, waits=(0.0, 0.0))

        with pytest.raises(EmbeddingAdapterError) as excinfo:
            await adapter.embed_batch(["a"])

        assert not isinstance(excinfo.value, EmbeddingThrottledError)
        assert client.invoke_model.call_count == 1

    async def test_transient_throttling_recovers_within_policy(self) -> None:
        client = MagicMock()
        client.invoke_model.side_effect = [
            _client_error("ThrottlingException"),
            _client_error("ThrottlingException"),
            {"body": _FakeBody({"embeddings": [_vec(seed=0.1), _vec(seed=0.2)]})},
        ]
        sleep = _RecordingSleep()
        adapter = _throttling_adapter(client, waits=(5.0, 10.0, 20.0), sleep=sleep)

        embs = await adapter.embed_batch(["a", "b"])

        assert len(embs) == 2
        assert all(e.dimension == _DIM for e in embs)
        assert embs[0].values[0] == pytest.approx(0.1)
        assert embs[1].values[0] == pytest.approx(0.2)
        assert client.invoke_model.call_count == 3
        # The waits follow the policy in order, one per retry actually taken.
        assert sleep.waits == [5.0, 10.0]

    async def test_lazy_client_uses_standard_retries_with_two_attempts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """botocore's own retries are bounded so they do not multiply the adapter's."""
        captured: dict[str, Any] = {}

        def _fake_boto3_client(service: str, **kwargs: Any) -> MagicMock:
            captured["service"] = service
            captured.update(kwargs)
            return _fake_client({"embeddings": [_vec()]})

        monkeypatch.setattr(
            "mobeats_kb.infrastructure.adapters.embedding.bedrock_embedding_adapter.boto3.client",
            _fake_boto3_client,
        )
        adapter = BedrockEmbeddingAdapter(region="us-east-1", model=_MODEL)
        assert captured == {}, "Constructing the adapter must stay I/O-free (lazy client)"

        await adapter.embed_batch(["a"])

        assert captured["service"] == "bedrock-runtime"
        assert captured["region_name"] == "us-east-1"
        assert captured["config"].retries == {"mode": "standard", "max_attempts": 2}

    async def test_backoff_wait_is_scaled_by_the_injected_jitter(self) -> None:
        client = MagicMock()
        client.invoke_model.side_effect = _client_error("ThrottlingException")
        sleep = _RecordingSleep()
        bounds: list[tuple[float, float]] = []

        def _max_jitter(low: float, high: float) -> float:
            bounds.append((low, high))
            return high

        adapter = BedrockEmbeddingAdapter(
            region="us-east-1",
            model=_MODEL,
            client=client,
            retry_policy=ThrottlingRetryPolicy(waits_s=(10.0, 20.0), jitter_ratio=0.25),
            sleep=sleep,
            jitter=_max_jitter,
        )

        with pytest.raises(EmbeddingThrottledError):
            await adapter.embed_batch(["a"])

        assert bounds == [(-0.25, 0.25), (-0.25, 0.25)]
        assert sleep.waits == [pytest.approx(12.5), pytest.approx(25.0)]

    async def test_each_throttling_retry_logs_a_warning_without_texts(self) -> None:
        """Asserted on the REAL root logger, not caplog: caplog installs its own handler
        and would survive a mutation that demotes the record below WARNING."""
        import logging

        secret_texts = ["confidential chunk alpha", "confidential chunk beta"]
        client = MagicMock()
        client.invoke_model.side_effect = [
            _client_error("ThrottlingException"),
            _client_error("TooManyRequestsException"),
            {"body": _FakeBody({"embeddings": [_vec(), _vec()]})},
        ]
        adapter = _throttling_adapter(client, waits=(5.0, 10.0))

        records: list[logging.LogRecord] = []

        class _ListHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                records.append(record)

        root = logging.getLogger()
        handler = _ListHandler(level=logging.WARNING)
        root.addHandler(handler)
        try:
            await adapter.embed_batch(secret_texts)
        finally:
            root.removeHandler(handler)

        retry_records = [
            r
            for r in records
            if r.levelno == logging.WARNING and "throttl" in r.getMessage().lower()
        ]
        assert len(retry_records) == 2, [r.getMessage() for r in records]
        for attempt, (record, wait) in enumerate(zip(retry_records, (5.0, 10.0), strict=True), 1):
            message = record.getMessage()
            assert f"retry {attempt}/2" in message
            assert f"{wait:.2f}s" in message
            assert _MODEL in message
            for text in secret_texts:
                assert text not in message

    async def test_throttling_backoff_wait_is_cancellable(self) -> None:
        import asyncio
        import time

        client = MagicMock()
        client.invoke_model.side_effect = _client_error("ThrottlingException")
        # Real asyncio.sleep: the property under test is that the wait is cancellable.
        adapter = _throttling_adapter(client, waits=(60.0,), sleep=asyncio.sleep)

        task = asyncio.ensure_future(adapter.embed_batch(["a"]))
        for _ in range(200):
            if client.invoke_model.call_count >= 1:
                break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)  # let the coroutine reach the 60 s backoff wait

        started = time.monotonic()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert time.monotonic() - started < 1.0
        assert client.invoke_model.call_count == 1
