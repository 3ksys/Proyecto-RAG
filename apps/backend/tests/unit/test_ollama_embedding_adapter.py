"""Unit tests for OllamaEmbeddingAdapter (B4.2 — Strict TDD, RED first).

Tests the Ollama HTTP adapter against a fake server via pytest-httpx:
- Implements EmbeddingPort
- embed() → Embedding dim 1024, model bge-m3
- Parses "embeddings" key (PLURAL, D3) — NOT "embedding" singular
- embed_batch() returns list in correct order
- Error hierarchy: EmbeddingAdapterError base, with specialised subclasses
- Missing key / malformed body → EmbeddingResponseError
- dim != 1024 → EmbeddingDimensionError
- timeout / connection failure → EmbeddingUnavailableError
- HTTP 5xx → EmbeddingUnavailableError

NO Ollama real, NO testcontainers, NO network. pytest-httpx only.

Traces to:
  spec  embedding-port-ollama-adapter (all Requirements)
  design §2 (D1 dim validation, D3 endpoint /api/embed, D7 timeout)
  tasks.md §2.1 / §2.2 (RED → GREEN)
"""

from __future__ import annotations

import pytest
import httpx

from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import (
    OllamaEmbeddingAdapter,
)
from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
    EmbeddingAdapterError,
    EmbeddingConnectionError,
    EmbeddingDimensionError,
    EmbeddingResponseError,
    EmbeddingTimeoutError,
)

_BASE_URL = "http://fake-ollama:11434"
_MODEL = "bge-m3"
_DIM = 1024


def _vec(dim: int = _DIM, seed: float = 0.1) -> list[float]:
    """Return a list of *dim* floats (distinguishable via seed)."""
    return [seed + i * 0.0001 for i in range(dim)]


# ---------------------------------------------------------------------------
# Hierarchy / contract tests
# ---------------------------------------------------------------------------


class TestErrorHierarchy:
    """EmbeddingAdapterError hierarchy is correct (spec §jerarquia-de-errores)."""

    def test_embedding_error_hierarchy(self) -> None:
        assert issubclass(EmbeddingTimeoutError, EmbeddingAdapterError)
        assert issubclass(EmbeddingConnectionError, EmbeddingAdapterError)
        assert issubclass(EmbeddingResponseError, EmbeddingAdapterError)
        assert issubclass(EmbeddingDimensionError, EmbeddingAdapterError)

    def test_embedding_adapter_error_is_independent_of_http_client(self) -> None:
        """EmbeddingAdapterError must NOT inherit from httpx exceptions."""
        assert not issubclass(EmbeddingAdapterError, httpx.HTTPError)
        assert not issubclass(EmbeddingAdapterError, httpx.TransportError)


class TestAdapterContract:
    """OllamaEmbeddingAdapter satisfies EmbeddingPort (spec §ollama-adapter-implementa-embedding-port)."""

    def test_adapter_implements_embedding_port(self) -> None:
        assert issubclass(OllamaEmbeddingAdapter, EmbeddingPort)

    def test_adapter_is_subclass_of_embedding_port(self) -> None:
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        assert isinstance(adapter, EmbeddingPort)


# ---------------------------------------------------------------------------
# embed() — happy path
# ---------------------------------------------------------------------------


class TestEmbedHappyPath:
    """embed() parses Ollama response correctly (spec §embed-texto-unico-retorna-embedding-1024)."""

    @pytest.mark.anyio
    async def test_embed_returns_embedding_with_correct_dimension(
        self, httpx_mock: object, ollama_embed_response: object
    ) -> None:
        """embed() → Embedding dim 1024 (canonical RED test from spec)."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json=ollama_embed_response(n_inputs=1, dim=_DIM),
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        result = await adapter.embed("texto de prueba")
        assert isinstance(result, Embedding)
        assert result.dimension == _DIM

    @pytest.mark.anyio
    async def test_embed_returns_correct_model(
        self, httpx_mock: object, ollama_embed_response: object
    ) -> None:
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json=ollama_embed_response(n_inputs=1, dim=_DIM),
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        result = await adapter.embed("texto de prueba")
        assert result.model == _MODEL

    @pytest.mark.anyio
    async def test_embed_uses_input_key_and_correct_endpoint(
        self, httpx_mock: object, ollama_embed_response: object
    ) -> None:
        """Request body uses 'input' key, NOT 'prompt'; URL ends in /api/embed (NOT /api/embeddings)."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json=ollama_embed_response(n_inputs=1, dim=_DIM),
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        await adapter.embed("hola mundo")
        requests = httpx_mock.get_requests()
        assert len(requests) == 1
        req = requests[0]
        assert req.url.path == "/api/embed"
        body = req.read()
        import json
        payload = json.loads(body)
        assert "input" in payload
        assert payload["input"] == "hola mundo"
        assert "prompt" not in payload
        assert payload["model"] == _MODEL

    @pytest.mark.anyio
    async def test_embed_parses_embeddings_plural_key(
        self, httpx_mock: object
    ) -> None:
        """The adapter reads 'embeddings' (plural), NOT 'embedding' singular (D3)."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json={"model": _MODEL, "embeddings": [_vec()]},  # explicit plural key
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        result = await adapter.embed("texto")
        assert result.dimension == _DIM


# ---------------------------------------------------------------------------
# embed() — error cases
# ---------------------------------------------------------------------------


class TestEmbedErrors:
    """embed() raises typed errors (spec §embed-parsea-clave-embeddings-plural + §timeout-y-errores-de-red-tipados)."""

    @pytest.mark.anyio
    async def test_embed_raises_on_missing_embeddings_key(
        self, httpx_mock: object
    ) -> None:
        """Response with singular 'embedding' key (legacy) → EmbeddingResponseError."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json={"embedding": [_vec()]},  # singular — legacy format
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingResponseError):
            await adapter.embed("texto")

    @pytest.mark.anyio
    async def test_embed_raises_on_empty_embeddings_list(
        self, httpx_mock: object
    ) -> None:
        """Response with empty 'embeddings' list → EmbeddingResponseError."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json={"embeddings": []},
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingResponseError):
            await adapter.embed("texto")

    @pytest.mark.anyio
    async def test_embed_raises_on_malformed_response_body(
        self, httpx_mock: object
    ) -> None:
        """Non-JSON body → EmbeddingResponseError (NOT raw json.JSONDecodeError)."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            content=b"texto plano no es JSON",
            headers={"Content-Type": "text/plain"},
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingResponseError):
            await adapter.embed("texto")

    @pytest.mark.anyio
    async def test_embed_raises_on_wrong_dimension(
        self, httpx_mock: object
    ) -> None:
        """dim != 1024 → EmbeddingDimensionError (D1 defensive validation)."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json={"embeddings": [[0.1, 0.2, 0.3]]},  # only 3 floats
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingDimensionError):
            await adapter.embed("texto")

    @pytest.mark.anyio
    async def test_embed_raises_timeout_error_when_ollama_does_not_respond(
        self, httpx_mock: object
    ) -> None:
        """Timeout → EmbeddingTimeoutError (NOT raw httpx.TimeoutException)."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_exception(
            httpx.ReadTimeout("timeout", request=None),
            url=f"{_BASE_URL}/api/embed",
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingTimeoutError):
            await adapter.embed("texto")

    @pytest.mark.anyio
    async def test_embed_raises_connection_error_when_ollama_is_down(
        self, httpx_mock: object
    ) -> None:
        """Connection refused → EmbeddingConnectionError (NOT raw httpx.ConnectError)."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_exception(
            httpx.ConnectError("connection refused"),
            url=f"{_BASE_URL}/api/embed",
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingConnectionError):
            await adapter.embed("texto")

    @pytest.mark.anyio
    async def test_embed_raises_on_http_500_from_ollama(
        self, httpx_mock: object
    ) -> None:
        """HTTP 500 from Ollama → EmbeddingAdapterError (or subclass), includes status code."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            status_code=500,
            content=b"Internal Server Error",
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingAdapterError) as exc_info:
            await adapter.embed("texto")
        assert "500" in str(exc_info.value)


# ---------------------------------------------------------------------------
# embed_batch() — happy path
# ---------------------------------------------------------------------------


class TestEmbedBatchHappyPath:
    """embed_batch() returns list in same order as input (spec §embed-batch-retorna-lista-en-orden)."""

    @pytest.mark.anyio
    async def test_embed_batch_preserves_order(
        self, httpx_mock: object
    ) -> None:
        """3 texts → 3 Embedding in the same order; values match the respective vector."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        vec_a = _vec(seed=0.1)
        vec_b = _vec(seed=0.2)
        vec_c = _vec(seed=0.3)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json={"embeddings": [vec_a, vec_b, vec_c]},
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        results = await adapter.embed_batch(["texto-A", "texto-B", "texto-C"])
        assert len(results) == 3
        assert results[0].dimension == _DIM
        assert results[1].dimension == _DIM
        assert results[2].dimension == _DIM
        # Order preserved — first value of each vector is distinct
        assert results[0].values[0] == pytest.approx(vec_a[0])
        assert results[1].values[0] == pytest.approx(vec_b[0])
        assert results[2].values[0] == pytest.approx(vec_c[0])

    @pytest.mark.anyio
    async def test_embed_batch_empty_list_returns_empty_without_http_call(
        self, httpx_mock: object
    ) -> None:
        """embed_batch([]) → [] without any HTTP call to Ollama."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        results = await adapter.embed_batch([])
        assert results == []
        # No requests should have been made
        assert httpx_mock.get_requests() == []

    @pytest.mark.anyio
    async def test_embed_batch_returns_list_in_order(
        self, httpx_mock: object, ollama_embed_response: object
    ) -> None:
        """General: N inputs → N Embedding objects, each with dim 1024."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        n = 4
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json=ollama_embed_response(n_inputs=n, dim=_DIM),
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        results = await adapter.embed_batch(["t1", "t2", "t3", "t4"])
        assert len(results) == n
        for emb in results:
            assert isinstance(emb, Embedding)
            assert emb.dimension == _DIM


# ---------------------------------------------------------------------------
# embed_batch() — error cases
# ---------------------------------------------------------------------------


class TestEmbedBatchErrors:
    """embed_batch() raises typed errors for bad responses (spec §embed-batch-retorna-lista-en-orden)."""

    @pytest.mark.anyio
    async def test_embed_batch_raises_on_wrong_dimension(
        self, httpx_mock: object
    ) -> None:
        """Batch response with wrong dim → EmbeddingDimensionError."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json={"embeddings": [[0.1, 0.2]]},  # dim=2, not 1024
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingDimensionError):
            await adapter.embed_batch(["texto"])

    @pytest.mark.anyio
    async def test_response_missing_key_raises_response_error(
        self, httpx_mock: object
    ) -> None:
        """Batch response without 'embeddings' key → EmbeddingResponseError."""
        from pytest_httpx import HTTPXMock  # type: ignore[import]

        assert isinstance(httpx_mock, HTTPXMock)
        httpx_mock.add_response(
            method="POST",
            url=f"{_BASE_URL}/api/embed",
            json={"embedding": [_vec()]},  # singular key — wrong
        )
        adapter = OllamaEmbeddingAdapter(base_url=_BASE_URL, model=_MODEL)
        with pytest.raises(EmbeddingResponseError):
            await adapter.embed_batch(["texto"])
