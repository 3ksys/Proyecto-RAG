"""OpenSearchSearchAdapter — implements SearchPort via opensearch-py AsyncOpenSearch.

Design decisions (bloque-4-embeddings):
  D5  — write-only scope in B4; lexical_search is implemented but not called until B5.
  D8  — dual-write: embed → persist_chunks → index (idempotent, doc_id = chunk.id).
  §3  — shared index "mobeats-kb-chunks", multi-tenant isolation via keyword filters.
  §10 — opensearch-py MUST stay confined to this module (import-linter enforced).

Mapping (per design §3):
  text        → type: text   (BM25 / standard analyzer)
  org_id      → type: keyword  (tenant isolation, exact filter)
  project_id  → type: keyword
  source_id   → type: keyword
  language    → type: keyword
  chunk_index → type: integer

Index idempotency: ensure_index() uses indices.create() with ignore=400 so it is safe
to call multiple times; an existing index (409/400 ResourceAlreadyExistsException) is
silently ignored.
"""

from __future__ import annotations

from typing import Any

from opensearchpy import AsyncOpenSearch, NotFoundError  # type: ignore[import-untyped]

from mobeats_kb.ports.search_port import SearchPort

# The single shared index name used by the ingestion pipeline (D8 / design §3).
DEFAULT_INDEX = "mobeats-kb-chunks"

# Explicit mapping applied at index creation time (design §3).
_MAPPING: dict[str, Any] = {
    "mappings": {
        "properties": {
            "text": {"type": "text"},
            "org_id": {"type": "keyword"},
            "project_id": {"type": "keyword"},
            "source_id": {"type": "keyword"},
            # source_url is stored (not analyzed) so retrieval can cite lexical-only
            # hits (D-citas: source_url + chunk_index). B5 F3: the reranker reconstructs
            # a RetrievedChunk for chunks that hit ONLY in BM25 — without source_url in
            # the index those citations would be blank. keyword = exact, not tokenized.
            "source_url": {"type": "keyword"},
            "language": {"type": "keyword"},
            "chunk_index": {"type": "integer"},
        }
    }
}


class OpenSearchSearchAdapter(SearchPort):
    """Async OpenSearch adapter for BM25 full-text indexing.

    Args:
        base_url: The full URL of the OpenSearch node, e.g.
            "http://opensearch-master:9200".  Injected by the worker composition
            root from ``settings.opensearch_url`` — NEVER hardcoded.
    """

    def __init__(self, *, base_url: str) -> None:
        self._base_url = base_url
        self._client = AsyncOpenSearch(
            hosts=[base_url],
            # Security is disabled in local/test environments (chart:
            # plugins.security.disabled=true); in production the URL itself
            # carries auth (HTTPS + credentials via env) — no hardcoded creds here.
            http_auth=None,
            use_ssl=False,
            verify_certs=False,
            ssl_assert_hostname=False,
            ssl_show_warn=False,
        )
        # Cache of already-ensured index names for this adapter instance.
        # Avoids a round-trip on every index() call for known-good indices.
        self._ensured_indices: set[str] = set()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def ensure_index(self, index_name: str) -> None:
        """Create the index with the BM25 + keyword mapping if it does not exist.

        Idempotent: if the index already exists the call is a no-op (no exception).
        Uses ``ignore=400`` so the ``ResourceAlreadyExistsException`` (HTTP 400) that
        OpenSearch returns on a duplicate create is silently swallowed.
        """
        if index_name in self._ensured_indices:
            return
        await self._client.indices.create(index=index_name, body=_MAPPING, ignore=400)
        self._ensured_indices.add(index_name)

    # ------------------------------------------------------------------
    # SearchPort implementation
    # ------------------------------------------------------------------

    async def index(
        self,
        index_name: str,
        doc_id: str,
        document: dict[str, Any],
    ) -> None:
        """Index a document with the given doc_id.

        Ensures the index exists (idempotent) before writing.  The document is stored
        verbatim — no extra fields are injected by the adapter (spec §metadata-multi-
        tenant-en-cada-documento: "SHOULD NOT add fields outside the contract").
        """
        await self.ensure_index(index_name)
        await self._client.index(
            index=index_name,
            id=doc_id,
            body=document,
        )

    async def delete(self, index_name: str, doc_id: str) -> None:
        """Delete a document by id.

        Idempotent: if the document does not exist no exception is raised.
        ``NotFoundError`` (404) is silently ignored per spec
        §delete-elimina-documento-del-indice.
        """
        try:
            await self._client.delete(index=index_name, id=doc_id)
        except NotFoundError:
            # Document does not exist — that is fine; the operation is idempotent.
            pass

    async def delete_by_term(
        self,
        index_name: str,
        field: str,
        value: Any,
    ) -> int:
        """Delete every document where ``field == value`` (exact keyword match).

        Uses OpenSearch ``delete_by_query`` with ``refresh=True`` so the deletion is
        immediately visible to subsequent searches/indexing, and ``conflicts="proceed"``
        to tolerate concurrent version conflicts. Returns the number of docs deleted.

        This is what keeps OpenSearch consistent with PG across re-ingestion: chunk ids
        are fresh per version, so the pipeline clears a source's docs (by source_id)
        before re-indexing the new tanda — otherwise old-version docs would orphan.
        """
        await self.ensure_index(index_name)
        # Refresh FIRST so docs indexed moments ago (e.g. the previous version in a
        # back-to-back re-ingestion) are visible to delete_by_query. Without this, very
        # recent docs sit in the in-memory buffer and SURVIVE the delete (orphans) —
        # delete_by_query(refresh=True) only refreshes AFTER deleting, not before.
        await self._client.indices.refresh(index=index_name)
        resp = await self._client.delete_by_query(
            index=index_name,
            body={"query": {"term": {field: value}}},
            refresh=True,
            conflicts="proceed",
        )
        return int(resp.get("deleted", 0))

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """BM25 full-text search over the given index.

        In B4 this method is implemented but NOT invoked by the ingestion pipeline
        (D5 — write-only scope; its use is deferred to B5 retrieval).

        Returns a list of ``_source`` dicts for the top-``size`` hits, optionally
        narrowed by ``filters`` (each key→value pair becomes a ``term`` clause in a
        ``bool.filter`` context for exact keyword matching — the multi-tenant pattern).
        """
        must: list[dict[str, Any]] = [{"match": {"text": query}}]
        filter_clauses: list[dict[str, Any]] = []

        if filters:
            for field, value in filters.items():
                filter_clauses.append({"term": {field: value}})

        body: dict[str, Any] = {
            "query": {
                "bool": {
                    "must": must,
                    **({"filter": filter_clauses} if filter_clauses else {}),
                }
            },
            "size": size,
        }

        resp = await self._client.search(index=index_name, body=body)
        # B5 F3: include "_id" as "id" key so the reranker can map lexical hits back to
        # chunk_id. This is additive — existing callers that ignore extra keys are unaffected.
        return [{**hit["_source"], "id": hit["_id"]} for hit in resp["hits"]["hits"]]
