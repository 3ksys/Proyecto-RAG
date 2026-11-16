"""Embedding adapter exceptions — INFRASTRUCTURE layer (design §2, B4.2).

Hierarchy (independent of httpx — design §10 / spec §jerarquia-de-errores):

    EmbeddingAdapterError(Exception)          # base — use case catches this
      EmbeddingTimeoutError                   # Ollama did not respond in time (D7)
      EmbeddingConnectionError                # ECONNREFUSED / network failure
      EmbeddingResponseError                  # body malformed / key missing / bad shape
      EmbeddingThrottledError                 # provider throttling outlived the retry policy
      EmbeddingDimensionError                 # dim != 1024 (D1 defensive validation)

These classes MUST NOT inherit from any httpx exception — the adapter wraps those
internally so the caller (use case / worker) is decoupled from the HTTP client choice.
"""

from __future__ import annotations


class EmbeddingAdapterError(Exception):
    """Base class for all OllamaEmbeddingAdapter failures.

    The use case / worker catches this base class to avoid coupling to subclasses.
    httpx is NOT in this hierarchy — the adapter wraps httpx exceptions.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class EmbeddingTimeoutError(EmbeddingAdapterError):
    """Ollama did not respond within the configured timeout (D7).

    Raised when the HTTP call to /api/embed times out. Wraps httpx.TimeoutException
    family internally — never leaks the httpx exception to the caller.
    """


class EmbeddingConnectionError(EmbeddingAdapterError):
    """Network connection to Ollama failed (ECONNREFUSED, DNS failure, etc.).

    Raised when the HTTP client cannot reach the Ollama endpoint at all.
    Wraps httpx.ConnectError and similar internally.
    """


class EmbeddingResponseError(EmbeddingAdapterError):
    """Ollama returned a response that does not match the expected contract (D3).

    Covers:
    - Missing 'embeddings' key (plural) in the JSON response
    - Empty 'embeddings' list (no vector returned)
    - Non-JSON body / malformed response
    - Count mismatch (len(embeddings) != len(inputs))
    """


class EmbeddingThrottledError(EmbeddingAdapterError):
    """The embeddings provider kept throttling after the adapter's retry policy ran out.

    Raised by ``BedrockEmbeddingAdapter`` once a ``ThrottlingException`` /
    ``TooManyRequestsException`` survives every retry of the injected
    ``ThrottlingRetryPolicy``. A subclass of the base on purpose: every caller that
    catches ``EmbeddingAdapterError`` today (the API's RFC 7807 -> 503 handler
    included) keeps catching it unchanged, while the ingest worker can single it
    out to re-enqueue the job instead of failing the source.
    """


class EmbeddingDimensionError(EmbeddingAdapterError):
    """Embedding vector dimension does not match the expected 1024 (D1).

    Raised when any vector in the response has len != 1024. This is a defensive
    validation: the pgvector column vector(1024) would reject it anyway, but we
    catch it early at the adapter boundary with a clear diagnostic message.
    """
