"""Embedding value object for the domain layer.

Only stdlib imports. No external SDKs.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Embedding:
    """A vector embedding produced by an EmbeddingPort implementation.

    The domain does not know *how* embeddings are produced — that lives
    behind the EmbeddingPort interface in ports/embedding_port.py.
    """

    values: tuple[float, ...]
    model: str = ""

    def __post_init__(self) -> None:
        if not self.values:
            raise ValueError("Embedding.values cannot be empty")

    @classmethod
    def from_list(cls, values: list[float], model: str = "") -> Embedding:
        """Construct an Embedding from a plain list of floats."""
        return cls(values=tuple(values), model=model)

    @property
    def dimension(self) -> int:
        """Return the dimensionality of the embedding vector."""
        return len(self.values)
