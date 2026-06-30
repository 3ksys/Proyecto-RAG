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
)
from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
    EmbeddingAdapterError,
    EmbeddingConnectionError,
    EmbeddingDimensionError,
    EmbeddingResponseError,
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
