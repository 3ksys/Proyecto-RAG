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

# areas-niveles-proyectos-mvp1 PR3, design D2: the indexed field that carries a
# chunk's collection (folder). Lives HERE for exactly the reason DEFAULT_INDEX
# does — the ingestion pipeline and the backfill use case build the document
# from application/, which import-linter forbids from importing infrastructure,
# while the adapter builds the mapping and the query. One name, three consumers.
#
# A divergence here does NOT raise: a `terms` filter on a field the mapping does
# not carry matches NOTHING, so the lexical branch would return 0 hits and the
# retriever would degrade to semantic-only in silence. That is why the name is
# a shared constant rather than a literal repeated in four files.
COLLECTION_FILTER_FIELD = "collection_id"


class StaleSearchIndexError(RuntimeError):
    """The index cannot answer a collection-filtered query — its mapping predates the field.

    WHY THIS IS ITS OWN TYPE AND NOT A BARE ``RuntimeError``
    -------------------------------------------------------
    A caller degrading on a search failure has to answer one question that the
    two failure families answer differently: *will retrying help?*

    - "OpenSearch is unreachable / the signature was rejected / the shard is
      busy" is transient or infra-level. Retrying, or waiting, can fix it.
    - "This index has no ``collection_id`` in its mapping" is neither. It is a
      DATA-MIGRATION debt: ``indices.create(..., ignore=400)`` is a no-op on an
      existing index, so a mapping change is never applied to one that already
      exists. No amount of retrying re-maps a field. Somebody has to recreate
      the index and re-index its content.

    Collapsing the two under ``RuntimeError`` would leave the retriever logging
    the same "degrading to semantic-only" line for both, and an operator reading
    it would wait for a transient failure that never clears.

    Lives in ``ports/`` rather than in the OpenSearch adapter for the same reason
    ``COLLECTION_FILTER_FIELD`` does: ``rag/nodes/retriever.py`` is the consumer
    that has to tell the two apart, and import-linter forbids it from importing
    ``infrastructure``.

    Subclasses ``RuntimeError`` so every existing ``except Exception`` /
    ``except RuntimeError`` degradation path keeps catching it unchanged — this
    type ADDS a distinction, it does not remove a catch.
    """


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

    async def index_bulk(
        self,
        index_name: str,
        documents: list[tuple[str, dict[str, Any]]],
    ) -> None:
        """Index many ``(doc_id, document)`` pairs in as few round-trips as possible.

        DELIBERATELY NOT ABSTRACT. The default below loops over ``index()``, so
        every existing implementation — including the test fakes — keeps working
        untouched. Adapters backed by a real batch API SHOULD override it: this
        fallback is correct, not fast.

        WHY IT EXISTS. Ingesting one 5.6 MiB JSON produced 8,485 chunks, and the
        pipeline issued 8,485 sequential HTTP PUTs. Measured in dev on
        2026-08-16, per-request latency degraded from 0.011 s to 0.624 s and then
        to a 10.1 s ``ConnectionTimeout`` that aborted indexing PART WAY THROUGH.
        Because the OpenSearch write is best-effort, the source still reported
        ``completed`` — leaving a document whose BM25 half is silently and
        partially missing, which is harder to notice than a total failure.

        IMPLEMENTERS MUST NOT REPORT SUCCESS ON PARTIAL FAILURE. A batch API that
        returns HTTP 200 with per-item errors (OpenSearch ``_bulk`` does exactly
        that) has NOT indexed everything. Raise instead of returning, so the
        caller's degradation path runs and says so.
        """
        for doc_id, document in documents:
            await self.index(index_name, doc_id, document)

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
