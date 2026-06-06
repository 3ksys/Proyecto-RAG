"""embedding adapter — OllamaEmbeddingAdapter + exception hierarchy (B4.2).

Public exports:
  OllamaEmbeddingAdapter — implements EmbeddingPort via Ollama HTTP /api/embed
  EmbeddingAdapterError  — base exception (use case catches this)
  EmbeddingTimeoutError, EmbeddingConnectionError, EmbeddingResponseError,
  EmbeddingDimensionError — specific subclasses for precise error handling.
"""

from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
    EmbeddingAdapterError,
    EmbeddingConnectionError,
    EmbeddingDimensionError,
    EmbeddingResponseError,
    EmbeddingTimeoutError,
)
from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import (
    OllamaEmbeddingAdapter,
)

__all__ = [
    "OllamaEmbeddingAdapter",
    "EmbeddingAdapterError",
    "EmbeddingTimeoutError",
    "EmbeddingConnectionError",
    "EmbeddingResponseError",
    "EmbeddingDimensionError",
]
