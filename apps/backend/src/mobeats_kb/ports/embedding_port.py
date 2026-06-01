"""EmbeddingPort — abstract interface for text embedding generation.

Adapter: Ollama HTTP API (BGE-m3 model).
Protocol: HTTP (Ollama API) — no GPU/model-specific SDK.
"""

from __future__ import annotations

import abc

from mobeats_kb.domain.value_objects.embedding import Embedding


class EmbeddingPort(abc.ABC):
    """Abstract interface for generating text embeddings.

    Protocol: Ollama HTTP API.
    Local: Ollama + BGE-m3 (in-cluster or standalone).
    AWS: Ollama on a dedicated node group.
    """

    @abc.abstractmethod
    async def embed(self, text: str, model: str = "bge-m3") -> Embedding:
        """Generate an embedding vector for a text fragment.

        Args:
            text: The text to embed (typically a single chunk).
            model: The embedding model to use.

        Returns:
            Embedding value object with the vector and model name.
        """
        ...

    @abc.abstractmethod
    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Embedding]:
        """Generate embeddings for a list of texts in one call.

        Args:
            texts: List of text fragments to embed.
            model: The embedding model to use.

        Returns:
            List of Embedding value objects, same order as input.
        """
        ...
