"""SearchPort - abstract interface for full-text and vector search.

Adapter: OpenSearch. AWS: AWS OpenSearch Service (same API).
"""

from __future__ import annotations

import abc
from typing import Any

# web-source-upload-and-delete (READ-003 + RELIABILITY-002 correction): the
# SOLE authority for the shared OpenSearch/BM25 index name. Lives HERE — not
# in infrastructure/adapters/search/opensearch_adapter.py — because
# application/ (application/use_cases/ingest_document.py, which indexes each
# chunk) is forbidden by import-linter from importing infrastructure; ports/
# is the shared, dependency-free layer both the ingestion pipeline and the
# adapter may import. Both re-export/import this SAME constant, so the two
# can never independently diverge again (a divergence would silently leave
# purged content retrievable via BM25 — RISK-001's own failure family).
DEFAULT_INDEX = "mobeats-kb-chunks"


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

    @abc.abstractmethod
    async def delete_by_term(
        self,
        index_name: str,
        field: str,
        value: Any,
    ) -> int:
        """Delete all documents where ``field == value``; return the count deleted.

        Keeps the index consistent with the source of truth (Postgres): before
        (re-)indexing a source's chunks, all prior docs for that source are removed.
        Chunk ids change across re-ingestion versions, so per-doc_id idempotency is
        NOT enough. Idempotent: 0 matches -> 0 deleted, no error.
        """
        ...
