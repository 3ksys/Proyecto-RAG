"""BedrockEmbeddingAdapter — EmbeddingPort via Cohere Embed Multilingual v3 on Amazon Bedrock (B8).

AWS-native sibling of ``OllamaEmbeddingAdapter``. Same contract (``embed`` / ``embed_batch`` →
``Embedding``), same 1024-dim guard (D1), same exception hierarchy — only the transport changes:
instead of an Ollama HTTP server, it calls Bedrock ``invoke_model`` (Cohere Embed Multilingual v3)
per request. Pay-per-use, NO server running 24/7 (B8 decision: embeddings on-demand — the team's
call, since embedding is bursty: ingestion in batches + one short query per request).

Auth: the AWS credential chain (IRSA on EKS / instance profile / ``AWS_PROFILE`` locally) — NO key.
The pod's IAM role needs ``bedrock:InvokeModel`` (already granted in the iam/ module).

boto3 is synchronous; ``invoke_model`` runs in a worker thread via ``asyncio.to_thread`` so the
event loop is never blocked. boto3/botocore are imported ONLY in AWS-facing adapters
(infrastructure/adapters/{storage,search,embedding}/) — enforced by the import-linter guardrail.

Cohere Embed v3 on Bedrock (AWS docs):
  request  = {"texts": [...], "input_type": "search_query" | "search_document", "truncate": "END"}
  response = {"embeddings": [[float, ...1024], ...]}
  ``input_type``: "search_query" for the user's question (``embed``), "search_document" for corpus
  chunks (``embed_batch``) — Cohere improves retrieval when query vs document are distinguished.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import boto3
import botocore.exceptions

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
    EmbeddingAdapterError,
    EmbeddingConnectionError,
    EmbeddingDimensionError,
    EmbeddingResponseError,
    EmbeddingTimeoutError,
)
from mobeats_kb.ports.embedding_port import EmbeddingPort

_EXPECTED_DIM = 1024
# Cohere Embed v3 accepts at most 96 texts per invoke_model call.
_COHERE_MAX_TEXTS = 96
# Cohere Embed v3 en Bedrock valida maxLength=2048 CARACTERES por texto en el schema de entrada:
# rechaza el request (ValidationException) ANTES de correr el modelo si algún texto se pasa. El
# param truncate:"END" es a nivel modelo/tokens y NO salva esta validación de schema. Por eso
# truncamos a 2048 chars como red de seguridad (el chunking ya debería entrar, pero un chunk
# outlier no debe tumbar todo el batch).
_COHERE_MAX_CHARS = 2048


class BedrockEmbeddingAdapter(EmbeddingPort):
    """Cohere Embed Multilingual v3 on Amazon Bedrock, behind EmbeddingPort.

    Args:
        region: AWS region serving Bedrock (e.g. ``"us-east-1"``).
        model: Bedrock embedding model id (default ``"cohere.embed-multilingual-v3"``).
        client: Optional injected bedrock-runtime client (tests inject a mock). If ``None``,
            a boto3 client is created lazily on first use (AWS creds via the standard chain).
        batch_size: Max texts per invoke_model call (clamped to Cohere's cap of 96).
    """

    def __init__(
        self,
        *,
        region: str,
        model: str = "cohere.embed-multilingual-v3",
        client: Any | None = None,
        batch_size: int = _COHERE_MAX_TEXTS,
    ) -> None:
        self._region = region
        self._model = model
        self._client = client
        self._batch_size = max(1, min(batch_size, _COHERE_MAX_TEXTS))

    def _get_client(self) -> Any:
        """Lazily build the bedrock-runtime client (or return the injected one)."""
        if self._client is None:
            self._client = boto3.client("bedrock-runtime", region_name=self._region)
        return self._client

    async def embed(self, text: str, model: str | None = None) -> Embedding:
        """Embed a single text (a query). input_type=search_query → Embedding dim 1024."""
        effective = model if model is not None else self._model
        vecs = await self._invoke([text], effective, input_type="search_query")
        return Embedding(values=tuple(vecs[0]), model=effective)

    async def embed_batch(self, texts: list[str], model: str | None = None) -> list[Embedding]:
        """Embed corpus chunks. input_type=search_document; order preserved across sub-batches.

        Empty input short-circuits (no call). Splits into sub-batches of ≤96 (Cohere's cap).
        """
        if not texts:
            return []
        effective = model if model is not None else self._model
        vecs: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            sub = texts[start : start + self._batch_size]
            vecs.extend(await self._invoke(sub, effective, input_type="search_document"))
        return [Embedding(values=tuple(v), model=effective) for v in vecs]

    # ------------------------------------------------------------------ #
    # Internal                                                            #
    # ------------------------------------------------------------------ #

    async def _invoke(self, texts: list[str], model: str, *, input_type: str) -> list[list[float]]:
        """Run Bedrock invoke_model (Cohere) off the event loop; validate the response."""
        # Red de seguridad: truncar a 2048 chars por texto (límite de schema de Cohere/Bedrock).
        # No cambia la cantidad de textos → expected_count sigue siendo len(texts).
        safe_texts = [t[:_COHERE_MAX_CHARS] for t in texts]
        body = json.dumps({"texts": safe_texts, "input_type": input_type, "truncate": "END"})
        client = self._get_client()
        try:
            resp = await asyncio.to_thread(
                client.invoke_model,
                modelId=model,
                body=body,
                accept="application/json",
                contentType="application/json",
            )
        except botocore.exceptions.ClientError as exc:
            # API-level error (AccessDenied, ValidationException, Throttling, ...).
            raise EmbeddingAdapterError(f"Bedrock InvokeModel failed for {model}: {exc}") from exc
        except (
            botocore.exceptions.ConnectTimeoutError,
            botocore.exceptions.ReadTimeoutError,
        ) as exc:
            raise EmbeddingTimeoutError(f"Bedrock did not respond in time: {exc}") from exc
        except botocore.exceptions.EndpointConnectionError as exc:
            raise EmbeddingConnectionError(
                f"Could not reach the Bedrock endpoint in {self._region}: {exc}"
            ) from exc
        except botocore.exceptions.BotoCoreError as exc:
            # Any other boto core failure (credentials, config, transport).
            raise EmbeddingConnectionError(f"Bedrock client error: {exc}") from exc

        return self._parse_and_validate(resp, expected_count=len(texts))

    @staticmethod
    def _parse_and_validate(resp: Any, expected_count: int) -> list[list[float]]:
        """Read ``resp['body']``, parse JSON, validate 'embeddings' shape + 1024 dims (D1)."""
        try:
            raw = resp["body"].read()
            data = json.loads(raw)
        except (KeyError, AttributeError, ValueError, TypeError) as exc:
            raise EmbeddingResponseError(f"Bedrock response body is not valid JSON: {exc}") from exc

        if not isinstance(data, dict) or "embeddings" not in data:
            keys = list(data.keys()) if isinstance(data, dict) else type(data).__name__
            raise EmbeddingResponseError(f"Bedrock response missing 'embeddings'. Got: {keys}")

        embeddings = data["embeddings"]
        if not isinstance(embeddings, list) or len(embeddings) != expected_count:
            got = len(embeddings) if isinstance(embeddings, list) else type(embeddings).__name__
            raise EmbeddingResponseError(f"Expected {expected_count} embedding(s), got {got}.")

        result: list[list[float]] = []
        for i, vec in enumerate(embeddings):
            if not isinstance(vec, list):
                raise EmbeddingResponseError(f"embeddings[{i}] is not a list.")
            if len(vec) != _EXPECTED_DIM:
                raise EmbeddingDimensionError(
                    f"embeddings[{i}] has dim={len(vec)}, expected {_EXPECTED_DIM} "
                    f"(Cohere embed-multilingual-v3 is 1024-dim, same as bge-m3)."
                )
            result.append(vec)
        return result
