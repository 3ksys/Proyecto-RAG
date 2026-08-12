"""READ-003 + RELIABILITY-002 correction (web-source-upload-and-delete).

Before this fix, the leak-critical OpenSearch index name had TWO
independently-declared string literals: the DELETE route (via
``opensearch_adapter.DEFAULT_INDEX``) and the ingestion pipeline (via a
private ``ingest_document._OPENSEARCH_INDEX``). Nothing pinned their
equality, and both integration-test search fakes ignore ``index_name``
entirely — so a future edit to either literal would have shipped a silent
divergence: chunks indexed into one index name, DELETE purging another,
leaving content retrievable via BM25 behind a 204 (RISK-001's own failure
family).

The fix collapses both to ONE authority — ``ports.search_port.DEFAULT_INDEX``
— imported (not redeclared) by both call sites. This test pins that they are
now literally the SAME object, so a future edit cannot silently decouple them
again.
"""

from __future__ import annotations

from mobeats_kb.application.use_cases import ingest_document
from mobeats_kb.infrastructure.adapters.search import opensearch_adapter
from mobeats_kb.ports import search_port


def test_ingest_and_delete_import_the_same_default_index_object() -> None:
    assert ingest_document.DEFAULT_INDEX is search_port.DEFAULT_INDEX
    assert opensearch_adapter.DEFAULT_INDEX is search_port.DEFAULT_INDEX


def test_default_index_value_is_the_expected_shared_index_name() -> None:
    assert search_port.DEFAULT_INDEX == "mobeats-kb-chunks"
    assert ingest_document.DEFAULT_INDEX == opensearch_adapter.DEFAULT_INDEX == "mobeats-kb-chunks"
