"""OllamaEmbeddingAdapter — EmbeddingPort implementation via Ollama HTTP API (B4.2).

Design decisions (closed, authoritative — design.md §2):
  D1: vector dimension MUST be 1024 (BGE-m3). Enforced defensively here; also
      enforced at the DB layer (column vector(1024)).
  D3: endpoint POST /api/embed (NOT /api/embeddings — that is the legacy OpenAI-compat
      endpoint, deprecated in official Ollama docs). Request key "input" (NOT "prompt").
      Response key "embeddings" (PLURAL, array-of-arrays). embed() → embeddings[0];
      embed_batch() → embeddings (full list, in order).
  D7: embed runs inside the worker transaction with an aggressive timeout (default 30s,
      configurable). Timeout wraps immediately into EmbeddingTimeoutError so the txn
      is not left hanging (idle-in-transaction risk R5).

httpx is imported ONLY in this module (import-linter barrier enforced by the
"Only adapters touch infrastructure SDKs" contract in pyproject.toml).
"""

from __future__ import annotations

import json
from typing import Any

import httpx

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


class OllamaEmbeddingAdapter(EmbeddingPort):
    """HTTP adapter for Ollama embedding API.

    Uses httpx.AsyncClient (mockeable with pytest-httpx in unit tests — no real
    Ollama needed). A single instance can be reused across calls (the client is
    created fresh per request to avoid lifecycle management complexity with the
    worker; if performance becomes a concern, the client can be injected or reused).

    Args:
        base_url: Base URL of the Ollama server (e.g. "http://mobeats-kb-ollama:11434").
        model: Embedding model name (default "bge-m3").
        timeout_s: HTTP timeout in seconds (D7 — aggressive default 30s). Configurable
            via settings.ollama_timeout_seconds at the composition root.
        http_client: Optional injected httpx.AsyncClient (used in tests to inject the
            httpx_mock transport). If None, a new client is created per call.
    """

    def __init__(
        self,
        *,
        base_url: str,
        model: str = "bge-m3",
        timeout_s: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
        batch_size: int = 64,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_s = timeout_s
        self._http_client = http_client
        # Max texts per HTTP request. On CPU, bge-m3 is ~8s/chunk; a large doc sent
        # in ONE request blows past timeout_s. Splitting into sub-batches keeps each
        # request under the timeout. Default 64 (test inputs are tiny → one request);
        # the worker passes a smaller value tuned to timeout_s for CPU ingestion.
        self._batch_size = max(1, batch_size)

    async def embed(self, text: str, model: str | None = None) -> Embedding:
        """Generate an embedding for a single text fragment (D3 — /api/embed).

        Args:
            text: The text to embed.
            model: Override the model configured at construction time.

        Returns:
            Embedding with dim=1024 and the model name.

        Raises:
            EmbeddingTimeoutError: Ollama did not respond within timeout_s.
            EmbeddingConnectionError: Could not connect to Ollama.
            EmbeddingResponseError: Response body is malformed or missing 'embeddings'.
            EmbeddingDimensionError: Returned vector has dim != 1024.
            EmbeddingAdapterError: Other HTTP errors (5xx, etc.).
        """
        effective_model = model if model is not None else self._model
        vecs = await self._post_embed([text], effective_model)
        return Embedding(values=tuple(vecs[0]), model=effective_model)

    async def embed_batch(self, texts: list[str], model: str | None = None) -> list[Embedding]:
        """Generate embeddings for a list of texts in one HTTP call (D3).

        Short-circuits for an empty list (no HTTP call). Order is preserved:
        result[i] corresponds to texts[i].

        Args:
            texts: List of text fragments to embed.
            model: Override the model configured at construction time.

        Returns:
            List of Embedding objects in the same order as texts.

        Raises:
            EmbeddingTimeoutError, EmbeddingConnectionError, EmbeddingResponseError,
            EmbeddingDimensionError, EmbeddingAdapterError — same as embed().
        """
        if not texts:
            return []
        effective_model = model if model is not None else self._model
        # Split into sub-batches so each HTTP request stays under timeout_s.
        # Order is preserved: sub-batches are processed sequentially and concatenated.
        vecs: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            sub = texts[start : start + self._batch_size]
            vecs.extend(await self._post_embed(sub, effective_model))
        return [Embedding(values=tuple(v), model=effective_model) for v in vecs]

    # ---------------------------------------------------------------------- #
    # Internal                                                                 #
    # ---------------------------------------------------------------------- #

    async def _post_embed(self, inputs: list[str], model: str) -> list[list[float]]:
        """POST /api/embed and return the validated list-of-vectors.

        Validates:
          1. Response is parseable JSON.
          2. Response contains the key "embeddings" (plural, D3).
          3. len(embeddings) == len(inputs).
          4. Each vector has exactly 1024 elements (D1).

        Returns:
            List of float lists, one per input, in order.

        Raises:
            EmbeddingTimeoutError / EmbeddingConnectionError / EmbeddingAdapterError
            / EmbeddingResponseError / EmbeddingDimensionError.
        """
        url = f"{self._base_url}/api/embed"
        body = {"model": model, "input": inputs if len(inputs) > 1 else inputs[0]}
        # Note: when len(inputs)==1 we pass a plain string as "input" which is what
        # Ollama expects for single-text embed. For batches we pass a list.
        # Re-align: the spec says embed() sends input=text (str), embed_batch sends
        # input=list. So for _post_embed we always pass the original inputs; the
        # single-item case passes a string naturally via inputs[0] above.

        response = await self._request(url, body)
        return self._parse_and_validate(response, expected_count=len(inputs))

    async def _request(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        """Execute the HTTP POST and translate httpx errors to adapter errors."""
        timeout = httpx.Timeout(self._timeout_s)
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(url, json=body, timeout=timeout)
            else:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(url, json=body, timeout=timeout)
        except (
            httpx.TimeoutException,
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.PoolTimeout,
        ) as exc:
            raise EmbeddingTimeoutError(
                f"Ollama did not respond within {self._timeout_s}s: {exc}"
            ) from exc
        except httpx.ConnectError as exc:
            raise EmbeddingConnectionError(
                f"Could not connect to Ollama at {self._base_url}: {exc}"
            ) from exc
        except httpx.TransportError as exc:
            # Covers other network errors not matched above
            raise EmbeddingConnectionError(
                f"Network error communicating with Ollama: {exc}"
            ) from exc

        if resp.status_code >= 500:
            raise EmbeddingAdapterError(
                f"Ollama returned HTTP {resp.status_code}: {resp.text[:200]}"
            )
        if resp.status_code >= 400:
            raise EmbeddingAdapterError(
                f"Ollama returned HTTP {resp.status_code}: {resp.text[:200]}"
            )

        try:
            data: dict[str, Any] = resp.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise EmbeddingResponseError(f"Ollama response is not valid JSON: {exc}") from exc

        if not isinstance(data, dict):
            raise EmbeddingResponseError(
                f"Ollama response is not a JSON object, got {type(data).__name__}"
            )

        return data

    @staticmethod
    def _parse_and_validate(data: dict[str, Any], expected_count: int) -> list[list[float]]:
        """Validate and extract the 'embeddings' list from the parsed response.

        Args:
            data: Parsed JSON response dict.
            expected_count: Expected number of vectors (== len(inputs)).

        Returns:
            List of float lists.

        Raises:
            EmbeddingResponseError: Missing key, empty list, count mismatch, bad shape.
            EmbeddingDimensionError: Any vector has dim != 1024.
        """
        if "embeddings" not in data:
            raise EmbeddingResponseError(
                "Ollama response missing required key 'embeddings' (plural). "
                f"Got keys: {list(data.keys())}"
            )

        embeddings = data["embeddings"]

        if not isinstance(embeddings, list) or len(embeddings) == 0:
            raise EmbeddingResponseError(
                f"'embeddings' must be a non-empty list, got: {type(embeddings).__name__} "
                f"with value {embeddings!r:.80}"
            )

        if len(embeddings) != expected_count:
            raise EmbeddingResponseError(
                f"Expected {expected_count} embedding(s), got {len(embeddings)} "
                f"from Ollama response."
            )

        result: list[list[float]] = []
        for i, vec in enumerate(embeddings):
            if not isinstance(vec, list):
                raise EmbeddingResponseError(
                    f"embeddings[{i}] is not a list, got {type(vec).__name__}"
                )
            if len(vec) != _EXPECTED_DIM:
                raise EmbeddingDimensionError(
                    f"embeddings[{i}] has dim={len(vec)}, expected {_EXPECTED_DIM}. "
                    f"Check that the Ollama model is BAAI/bge-m3 (D1)."
                )
            result.append(vec)

        return result
