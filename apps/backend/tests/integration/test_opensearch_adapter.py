"""Integration tests for OpenSearchSearchAdapter — capability opensearch-bm25-indexing.

Uses the ``opensearch_container`` fixture (testcontainer OpenSearch single-node,
security disabled) from conftest.py.  DO NOT run with the global addopts (coverage
global taint); use:

    TESTCONTAINERS_RYUK_DISABLED=true uv run pytest \\
        tests/integration/test_opensearch_adapter.py -v -o addopts=""

Strict TDD: these tests were written BEFORE the adapter implementation.
All scenarios from spec opensearch-bm25-indexing are covered.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    COLLECTION_FILTER_FIELD,
    OpenSearchSearchAdapter,
)
from mobeats_kb.ports.search_port import SearchPort, StaleSearchIndexError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_INDEX = "mobeats-kb-chunks-test"

_FULL_DOC: dict[str, Any] = {
    "text": "inteligencia artificial para todos",
    "org_id": "uuid-org-A",
    COLLECTION_FILTER_FIELD: "uuid-proj-1",
    "source_id": "uuid-src-1",
    "chunk_index": 0,
    "language": "es",
    # B5 F3: source_url is indexed so lexical-only hits carry a citation.
    "source_url": "https://example.com/docs/ia.pdf",
}


def _make_adapter(opensearch_container: dict[str, Any]) -> OpenSearchSearchAdapter:
    return OpenSearchSearchAdapter(base_url=opensearch_container["url"])


async def _get_doc(
    adapter: OpenSearchSearchAdapter,
    index_name: str,
    doc_id: str,
) -> dict[str, Any] | None:
    """Retrieve a document directly via the underlying client (test helper)."""
    try:
        resp = await adapter._client.get(index=index_name, id=doc_id)
        return resp["_source"]  # type: ignore[index]
    except Exception:  # noqa: BLE001 - 404 or connection error
        return None


# ---------------------------------------------------------------------------
# Requirement: adaptador-opensearch-implementa-searchport
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_opensearch_adapter_implements_search_port(
    opensearch_container: dict[str, Any],
) -> None:
    """OpenSearchSearchAdapter is a valid SearchPort implementation."""
    adapter = _make_adapter(opensearch_container)
    assert isinstance(adapter, SearchPort)
    assert hasattr(adapter, "index")
    assert hasattr(adapter, "delete")
    assert hasattr(adapter, "lexical_search")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_adapter_indexes_document_in_opensearch(
    opensearch_container: dict[str, Any],
) -> None:
    """index() persists a document to OpenSearch with the given doc_id."""
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-index-basic"
    doc_id = "chunk-uuid-basic-1"

    await adapter.index(index_name, doc_id, _FULL_DOC.copy())

    # Refresh so the document is immediately searchable / retrievable
    await adapter._client.indices.refresh(index=index_name)
    doc = await _get_doc(adapter, index_name, doc_id)
    assert doc is not None
    assert doc["org_id"] == "uuid-org-A"
    assert doc["text"] == "inteligencia artificial para todos"


# ---------------------------------------------------------------------------
# Requirement: mapping-indice-bm25-con-metadata-multi-tenant
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_index_creates_mapping_with_bm25_text_and_tenant_metadata(
    opensearch_container: dict[str, Any],
) -> None:
    """ensure_index() creates an index with the correct BM25 + keyword mapping."""
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-mapping"

    await adapter.ensure_index(index_name)

    mapping_resp = await adapter._client.indices.get_mapping(index=index_name)
    props = mapping_resp[index_name]["mappings"]["properties"]

    # text field must be analysed (type=text, not keyword)
    assert props["text"]["type"] == "text"
    # tenant metadata fields must be keywords (exact filter, not analysed)
    for field in ("org_id", COLLECTION_FILTER_FIELD, "source_id", "language"):
        assert props[field]["type"] == "keyword", f"{field} must be keyword"
    # PR3: the field the retrieval filter names MUST exist in the mapping. A
    # `terms` clause on an unmapped field matches NOTHING, so the mismatch would
    # be fail-closed and MUTE — every lexical search returning 0 hits with no
    # error. `ensure_index` now verifies this too; the assertion is repeated here
    # because a guard and its own test failing together is how a stale mapping
    # gets waved through.
    assert COLLECTION_FILTER_FIELD in props, (
        f"{COLLECTION_FILTER_FIELD!r} missing from the mapping; got {sorted(props)!r}"
    )
    assert props["chunk_index"]["type"] == "integer"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ensure_index_is_idempotent(
    opensearch_container: dict[str, Any],
) -> None:
    """Calling ensure_index() twice on the same index does NOT raise an exception."""
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-idempotent"

    await adapter.ensure_index(index_name)
    # Second call must not raise
    await adapter.ensure_index(index_name)

    # Index still exists after the second call
    exists = await adapter._client.indices.exists(index=index_name)
    assert exists


# ---------------------------------------------------------------------------
# Requirement: metadata-multi-tenant-en-cada-documento
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_indexed_document_preserves_all_tenant_metadata(
    opensearch_container: dict[str, Any],
) -> None:
    """index() stores all tenant metadata fields verbatim."""
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-mt-meta"
    doc_id = "doc-id-xyz"
    doc = {
        "text": "hello world",
        "org_id": "uuid-org-A",
        COLLECTION_FILTER_FIELD: "uuid-proj-1",
        "source_id": "uuid-src-99",
        "chunk_index": 3,
        "language": "en",
    }

    await adapter.index(index_name, doc_id, doc)
    await adapter._client.indices.refresh(index=index_name)

    stored = await _get_doc(adapter, index_name, doc_id)
    assert stored is not None
    for key, value in doc.items():
        assert stored[key] == value, f"field {key!r} mismatch: {stored[key]!r} != {value!r}"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_keyword_filter_by_org_id_isolates_tenant_documents(
    opensearch_container: dict[str, Any],
) -> None:
    """A term query on org_id returns only documents for that tenant.

    This test validates the CAPABILITY of the keyword field to filter — it does NOT
    call lexical_search (that is B5).  It queries OpenSearch directly via the client.
    """
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-isolation"

    doc_a = {**_FULL_DOC, "org_id": "uuid-org-A", "text": "doc for org A"}
    doc_b = {**_FULL_DOC, "org_id": "uuid-org-B", "text": "doc for org B"}

    await adapter.index(index_name, "doc-A", doc_a)
    await adapter.index(index_name, "doc-B", doc_b)
    await adapter._client.indices.refresh(index=index_name)

    # Direct term query — NOT via lexical_search (which is B5)
    resp = await adapter._client.search(
        index=index_name,
        body={"query": {"term": {"org_id": "uuid-org-A"}}},
    )
    hits = resp["hits"]["hits"]
    assert len(hits) == 1
    assert hits[0]["_id"] == "doc-A"


# ---------------------------------------------------------------------------
# Requirement: delete-elimina-documento-del-indice
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_adapter_deletes_document_by_id(
    opensearch_container: dict[str, Any],
) -> None:
    """delete() removes an existing document from the index."""
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-delete-existing"
    doc_id = "chunk-to-delete"

    await adapter.index(index_name, doc_id, _FULL_DOC.copy())
    await adapter._client.indices.refresh(index=index_name)

    # Confirm the document exists before delete
    pre_delete = await _get_doc(adapter, index_name, doc_id)
    assert pre_delete is not None

    await adapter.delete(index_name, doc_id)
    await adapter._client.indices.refresh(index=index_name)

    post_delete = await _get_doc(adapter, index_name, doc_id)
    assert post_delete is None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_delete_nonexistent_document_does_not_raise(
    opensearch_container: dict[str, Any],
) -> None:
    """delete() on a non-existent document does NOT raise any exception."""
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-delete-missing"

    await adapter.ensure_index(index_name)

    # Must not raise — idempotent
    await adapter.delete(index_name, "non-existent-doc-xyz")


# ---------------------------------------------------------------------------
# Requirement: lexical-search-implementado-pero-uso-diferido-a-b5
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_lexical_search_method_exists_and_is_not_stub(
    opensearch_container: dict[str, Any],
) -> None:
    """lexical_search() exists, is async, is compatible with the SearchPort ABC,
    and does NOT raise NotImplementedError."""
    import inspect

    adapter = _make_adapter(opensearch_container)
    assert hasattr(adapter, "lexical_search")
    assert inspect.iscoroutinefunction(adapter.lexical_search)

    # Calling it against an empty index must return a list (not raise NotImplementedError)
    index_name = f"{_INDEX}-lex-stub-check"
    await adapter.ensure_index(index_name)

    # Un filtro de coleccion es OBLIGATORIO desde PR3. Esta llamada pasaba SIN
    # filtros hasta ahora, o sea que recorria el indice compartido completo — el
    # test que documentaba "no es un stub" era tambien el que demostraba que la
    # guarda hacia falta.
    results = await adapter.lexical_search(
        index_name, "anything", filters={COLLECTION_FILTER_FIELD: ["uuid-proj-1"]}
    )
    assert isinstance(results, list)


# ---------------------------------------------------------------------------
# Requirement: adaptador-acepta-url-base-por-constructor-desde-settings
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_adapter_uses_injected_base_url(
    opensearch_container: dict[str, Any],
) -> None:
    """Adapter constructed with testcontainer URL can index documents successfully.

    This test is implicitly validated by ALL other tests in this module
    (they all use the testcontainer URL via _make_adapter).  This explicit test
    double-checks the base_url is actually used by the client (no hardcoded URL).
    """
    url = opensearch_container["url"]
    assert "9200" in url or "localhost" in url or "127.0.0.1" in url

    adapter = OpenSearchSearchAdapter(base_url=url)
    index_name = f"{_INDEX}-url-inject"
    doc_id = "url-check-doc"

    await adapter.index(index_name, doc_id, _FULL_DOC.copy())
    await adapter._client.indices.refresh(index=index_name)

    doc = await _get_doc(adapter, index_name, doc_id)
    assert doc is not None


# ---------------------------------------------------------------------------
# Requirement: lexical-search-returns-id-in-hits (B5 F3 — hybrid retriever)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_lexical_search_includes_chunk_id_in_hits(
    opensearch_container: dict[str, Any],
) -> None:
    """lexical_search() results include an 'id' key equal to the document _id.

    B5 F3: the reranker maps lexical hits back to chunk_id via hit['id']. This
    test verifies that the additive change to lexical_search() (returning
    {**_source, 'id': _id}) works correctly for real OpenSearch responses.
    """
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-lex-id-check"

    doc1_id = "chunk-id-aaa"
    doc2_id = "chunk-id-bbb"
    doc1 = {**_FULL_DOC, "text": "neural networks and deep learning", "chunk_index": 0}
    doc2 = {**_FULL_DOC, "text": "neural networks for classification tasks", "chunk_index": 1}

    await adapter.index(index_name, doc1_id, doc1)
    await adapter.index(index_name, doc2_id, doc2)
    await adapter._client.indices.refresh(index=index_name)

    hits = await adapter.lexical_search(
        index_name,
        "neural networks",
        size=2,
        filters={COLLECTION_FILTER_FIELD: ["uuid-proj-1"]},
    )

    assert len(hits) >= 1, "Expected at least 1 hit for 'neural networks'"
    for hit in hits:
        # Each hit must have the 'id' key (the document _id from OpenSearch)
        assert "id" in hit, f"Hit missing 'id' key: {hit}"
        assert hit["id"] in (doc1_id, doc2_id), (
            f"Unexpected id {hit['id']!r} — expected one of {doc1_id!r} or {doc2_id!r}"
        )
        # _source fields must still be present (additive change, not destructive)
        assert "text" in hit
        assert "org_id" in hit
        assert COLLECTION_FILTER_FIELD in hit
        # B5 F3: source_url must round-trip so the reranker can cite lexical-only hits.
        assert hit["source_url"] == "https://example.com/docs/ia.pdf"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_lexical_search_returns_empty_list_on_no_results(
    opensearch_container: dict[str, Any],
) -> None:
    """lexical_search() returns [] (not an exception) when no documents match the query."""
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-lex-empty"

    await adapter.ensure_index(index_name)
    # Index a document that will NOT match the query below
    await adapter.index(
        index_name,
        "doc-unrelated",
        {**_FULL_DOC, "text": "completamente diferente"},
    )
    await adapter._client.indices.refresh(index=index_name)

    # Query that matches nothing in this index
    results = await adapter.lexical_search(
        index_name,
        "zxqwerty1234nonexistentterm",
        size=10,
        filters={COLLECTION_FILTER_FIELD: ["uuid-proj-1"]},
    )
    assert results == []


# ---------------------------------------------------------------------------
# Requirement: la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion
# (read-path half — areas-niveles-proyectos-mvp1 PR3)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_terms_clause_on_an_unmapped_field_matches_nothing_without_raising(
    opensearch_container: dict[str, Any],
) -> None:
    """MEASURE the premise the whole fix rests on, instead of assuming it.

    Everything downstream — the adapter guard, the retriever's degradation
    reason, the runbook — is built on one claim about OpenSearch: a ``terms``
    filter on a field the mapping does not declare is NOT an error, it simply
    matches nothing. If that claim were false (say it answered 400) the existing
    ``except`` in the retriever would already have caught the condition and none
    of this work would be needed.

    So this test asserts the DEFECT, not the fix: raw client, old mapping,
    HTTP 200, zero hits, no exception.
    """
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-premise-unmapped-terms"

    # An index created BEFORE the project_id -> collection_id rename.
    await adapter._client.indices.create(
        index=index_name,
        body={
            "mappings": {
                "properties": {
                    "text": {"type": "text"},
                    "org_id": {"type": "keyword"},
                    "project_id": {"type": "keyword"},
                }
            }
        },
    )
    await adapter._client.index(
        index=index_name,
        id="doc-pre-rename",
        body={"text": "inteligencia artificial", "org_id": "uuid-org-A", "project_id": "p-1"},
    )
    await adapter._client.indices.refresh(index=index_name)

    body = {
        "query": {
            "bool": {
                "must": [{"match": {"text": "inteligencia"}}],
                "filter": [{"terms": {COLLECTION_FILTER_FIELD: ["p-1"]}}],
            }
        },
        "size": 10,
    }
    resp = await adapter._client.search(index=index_name, body=body)

    assert resp["hits"]["hits"] == [], (
        "PREMISE BROKEN: a terms clause on an unmapped field returned hits. "
        "If OpenSearch ever starts matching here, the stale-index guard is "
        "solving a problem that no longer exists."
    )
    # And the control: the SAME document IS reachable through the mapped field,
    # so the empty result above is caused by the unmapped field and not by the
    # document, the analyzer or the refresh.
    control = await adapter._client.search(
        index=index_name,
        body={
            "query": {
                "bool": {
                    "must": [{"match": {"text": "inteligencia"}}],
                    "filter": [{"terms": {"project_id": ["p-1"]}}],
                }
            },
            "size": 10,
        },
    )
    assert len(control["hits"]["hits"]) == 1, (
        "the control MUST find the document through the OLD field; without it "
        "this test would pass on an empty index and prove nothing"
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_lexical_search_on_a_pre_rename_index_raises_instead_of_answering_empty(
    opensearch_container: dict[str, Any],
) -> None:
    """The adapter MUST turn that silent empty answer into ``StaleSearchIndexError``.

    Same index shape as the test above, now through ``lexical_search``. Note the
    index is created directly with the old mapping and ``ensure_index`` is never
    called: that is precisely the deployment this defect describes — one whose
    index predates the rename and where nothing has been ingested since, so the
    write-path guard has never run.
    """
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-stale-read-path"

    await adapter._client.indices.create(
        index=index_name,
        body={
            "mappings": {
                "properties": {
                    "text": {"type": "text"},
                    "org_id": {"type": "keyword"},
                    "project_id": {"type": "keyword"},
                }
            }
        },
    )
    await adapter._client.index(
        index=index_name,
        id="doc-pre-rename",
        body={"text": "inteligencia artificial", "org_id": "uuid-org-A", "project_id": "p-1"},
    )
    await adapter._client.indices.refresh(index=index_name)

    with pytest.raises(StaleSearchIndexError) as excinfo:
        await adapter.lexical_search(
            index_name,
            "inteligencia",
            size=10,
            filters={"org_id": "uuid-org-A", COLLECTION_FILTER_FIELD: ["p-1"]},
        )

    assert "backfill_search_index" in str(excinfo.value)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_lexical_search_on_a_current_index_still_answers_empty_quietly(
    opensearch_container: dict[str, Any],
) -> None:
    """The control against a real cluster: a healthy index keeps returning ``[]``.

    ``test_lexical_search_returns_empty_list_on_no_results`` above covers the
    same contract, but this one exists next to the stale case on purpose: the two
    differ ONLY in the index mapping, which is what makes the pair evidence that
    the guard keys on staleness and not on emptiness.
    """
    adapter = _make_adapter(opensearch_container)
    index_name = f"{_INDEX}-healthy-quiet"

    await adapter.ensure_index(index_name)
    await adapter.index(index_name, "doc-1", {**_FULL_DOC, "text": "completamente diferente"})
    await adapter._client.indices.refresh(index=index_name)

    results = await adapter.lexical_search(
        index_name,
        "zxqwerty1234nonexistentterm",
        size=10,
        filters={"org_id": "uuid-org-A", COLLECTION_FILTER_FIELD: ["uuid-proj-1"]},
    )
    assert results == []
