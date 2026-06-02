"""SearchPort - abstract interface for full-text and vector search.

Adapter: OpenSearch. AWS: AWS OpenSearch Service (same API).
"""

from __future__ import annotations

import abc
from typing import Any


class SearchPort(abc.ABC):
    """Abstract interface for document indexing and retrieval."""

    @abc.abstractmethod
    async def index(
        self,
        index_name: str,
        doc_id: str,
        document: dict[str, Any],
    ) -> None:
        """Index a document."""
        ...

    @abc.abstractmethod
    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Perform a BM25 full-text search."""
        ...

    @abc.abstractmethod
    async def delete(self, index_name: str, doc_id: str) -> None:
        """Delete a document from the index."""
        ...
