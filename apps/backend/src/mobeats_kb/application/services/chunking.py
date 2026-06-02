"""ChunkingService — pure text chunking logic.

512 tokens per chunk, 10% overlap.
No external dependencies — pure stdlib logic.
"""

from __future__ import annotations


class ChunkingService:
    """Split text into overlapping chunks for embedding and indexing.

    Strategy:
    - Target chunk size: 512 tokens (approximated as ~4 chars/token).
    - Overlap: 10% of chunk size.
    - Preserve sentence boundaries when possible.
    """

    def __init__(
        self,
        chunk_size: int = 512,
        overlap_ratio: float = 0.10,
    ) -> None:
        """Initialize the chunking service.

        Args:
            chunk_size: Target size in tokens.
            overlap_ratio: Fraction of chunk_size to overlap between chunks.
        """
        self._chunk_size = chunk_size
        self._overlap = int(chunk_size * overlap_ratio)

    def chunk(self, text: str, language: str = "en") -> list[str]:
        """Split text into overlapping chunks.

        Args:
            text: Raw text to chunk.
            language: Language hint (for future sentence-boundary improvements).

        Returns:
            List of text chunks.
        """
        pass  # Implementation in B3 (when Chunk entity is fully wired)
        return []

    @property
    def chunk_size(self) -> int:
        """Target chunk size in tokens."""
        return self._chunk_size

    @property
    def overlap(self) -> int:
        """Overlap size in tokens."""
        return self._overlap
