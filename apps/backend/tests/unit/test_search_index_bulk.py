"""Bulk indexing: fewer round-trips, and NEVER a silent partial success.

WHY THIS FILE EXISTS
--------------------
On 2026-08-16 a 5.6 MiB JSON produced 8,485 chunks and the ingestion pipeline
issued 8,485 sequential HTTP PUTs to OpenSearch — one per chunk. Measured in
dev, per-request latency degraded 0.011 s -> 0.624 s -> a 10.1 s
`ConnectionTimeout` that aborted indexing part way through. Because the
OpenSearch write is best-effort, the source still reported `completed`: the user
saw a fully ingested document whose BM25 half was silently and PARTIALLY
missing.

Two properties are pinned here, and the second is the one with teeth:

  1. The pipeline issues a bounded number of round-trips, not one per chunk.
  2. A `_bulk` response that says HTTP 200 but carries per-item errors is a
     FAILURE. OpenSearch answers 200 for a batch where individual items were
     rejected (bad mapping, read-only shard, full disk); treating that as
     success re-creates the exact silent-partial-index defect, just faster.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.ports.search_port import SearchPort


class _RecordingPort(SearchPort):
    """A SearchPort that does NOT override index_bulk — exercises the fallback."""

    def __init__(self) -> None:
        self.indexed: list[tuple[str, dict[str, Any]]] = []

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        self.indexed.append((doc_id, document))

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []

    async def delete(self, index_name: str, doc_id: str) -> None:
        return None

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        return 0


async def test_default_index_bulk_falls_back_to_per_document_index() -> None:
    """`index_bulk` is NOT abstract, so existing implementations keep working.

    Making it abstract would have broken every SearchPort fake in the test suite
    at once, which is a strong incentive to skip the port and special-case the
    adapter — the sort of shortcut that puts infrastructure knowledge in the
    application layer. The default loop keeps the contract honest instead: slow,
    but correct everywhere.
    """
    port = _RecordingPort()

    await port.index_bulk("idx", [("a", {"text": "one"}), ("b", {"text": "two"})])

    assert port.indexed == [("a", {"text": "one"}), ("b", {"text": "two"})]


# ---------------------------------------------------------------------------
# The OpenSearch adapter's real `_bulk` path.
# ---------------------------------------------------------------------------


class _FakeBulkClient:
    """Stands in for AsyncOpenSearch, recording each `bulk` call it receives."""

    def __init__(self, response: dict[str, Any] | None = None) -> None:
        self.bulk_calls: list[list[dict[str, Any]]] = []
        self._response = response if response is not None else {"errors": False, "items": []}

    async def bulk(self, body: list[dict[str, Any]], **_: Any) -> dict[str, Any]:
        self.bulk_calls.append(body)
        return self._response


def _adapter_with(client: _FakeBulkClient) -> Any:
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
        OpenSearchSearchAdapter,
    )

    adapter = OpenSearchSearchAdapter.__new__(OpenSearchSearchAdapter)
    adapter._client = client  # type: ignore[attr-defined]
    adapter._ensured_indices = {"idx"}  # type: ignore[attr-defined]
    return adapter


async def test_bulk_collapses_many_documents_into_few_round_trips() -> None:
    """1,200 documents must NOT become 1,200 requests.

    The exact batch count is derived from the module's own `_BULK_BATCH_SIZE`
    rather than hardcoded, so tuning that constant cannot silently invalidate
    this test — the property is "batched", not "batched into exactly 3".
    """
    from mobeats_kb.infrastructure.adapters.search import opensearch_adapter as mod

    client = _FakeBulkClient()
    adapter = _adapter_with(client)
    documents = [(f"id-{i}", {"text": f"chunk {i}"}) for i in range(1_200)]

    await adapter.index_bulk("idx", documents)

    size = mod._BULK_BATCH_SIZE
    expected_requests = -(-len(documents) // size)  # ceil division
    assert len(client.bulk_calls) == expected_requests, (
        f"{len(documents)} documents must go out in {expected_requests} bulk requests "
        f"at batch size {size}, got {len(client.bulk_calls)}"
    )
    # Each document contributes an action line PLUS a source line.
    total_lines = sum(len(call) for call in client.bulk_calls)
    assert total_lines == 2 * len(documents), (
        f"every document needs an action line and a source line: expected "
        f"{2 * len(documents)} lines, got {total_lines}"
    )


async def test_bulk_body_pairs_each_action_line_with_its_document() -> None:
    """A misaligned action/source pairing would index documents under wrong ids.

    The NDJSON protocol is positional: line 2n is the action, line 2n+1 is the
    source. Nothing in the response would reveal a swap — every item would come
    back 201.
    """
    client = _FakeBulkClient()
    adapter = _adapter_with(client)

    await adapter.index_bulk("idx", [("first", {"text": "uno"}), ("second", {"text": "dos"})])

    body = client.bulk_calls[0]
    assert body[0] == {"index": {"_index": "idx", "_id": "first"}}
    assert body[1] == {"text": "uno"}
    assert body[2] == {"index": {"_index": "idx", "_id": "second"}}
    assert body[3] == {"text": "dos"}


async def test_bulk_raises_when_the_response_reports_per_item_errors() -> None:
    """HTTP 200 with `errors: true` is a FAILURE, not a success.

    This is the assertion that matters. `_bulk` returns 200 for a batch in which
    individual items were rejected; returning normally would report a fully
    indexed document while part of it never landed — the same silent partial
    index that motivated this whole change, only reached faster.
    """
    client = _FakeBulkClient(
        response={
            "errors": True,
            "items": [
                {"index": {"_id": "ok-1", "status": 201}},
                {
                    "index": {
                        "_id": "bad-1",
                        "status": 400,
                        "error": {"type": "mapper_parsing_exception", "reason": "boom"},
                    }
                },
            ],
        }
    )
    adapter = _adapter_with(client)

    with pytest.raises(RuntimeError, match="failed item"):
        await adapter.index_bulk("idx", [("ok-1", {"text": "a"}), ("bad-1", {"text": "b"})])


async def test_empty_document_list_issues_no_request_at_all() -> None:
    """A source that produced zero chunks must not send an empty bulk body.

    OpenSearch rejects an empty `_bulk` payload, which would surface as a
    spurious indexing failure on a document that simply had nothing to index.
    """
    client = _FakeBulkClient()
    adapter = _adapter_with(client)

    await adapter.index_bulk("idx", [])

    assert client.bulk_calls == []
