"""Unit tests: a stale index must not be able to degrade the lexical branch in silence.

Spec: hybrid-search-fusion
      §la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion
      (areas-niveles-proyectos-mvp1 PR3, read-path half)

THE DEFECT THESE TESTS PIN, AND WHY A GREEN SUITE COULD NOT SEE IT
------------------------------------------------------------------
``indices.create(..., ignore=400)`` is a NO-OP on an index that already exists,
so the ``project_id`` -> ``collection_id`` rename never reaches the mapping of an
index created before it. On such an index ``collection_id`` is UNMAPPED, and a
``terms`` clause on an unmapped field is not an error: OpenSearch answers HTTP
200 with zero hits.

So every ``/query`` in that deployment runs BM25 against a field that does not
exist, gets ``lexical_hits == []``, and the hybrid RRF fusion silently serves
semantic-only results. Nothing raises, so:

- ``rag.lexical_degraded`` is never set — the retriever only sets it in its
  ``except`` branch;
- ``rag.lexical_hits_count == 0`` is INDISTINGUISHABLE from "BM25 genuinely
  matched nothing";
- no log line is emitted at any level.

The write path already fails loudly (``ensure_index`` asserts the mapping), but
``ensure_index`` is never called on the read path — and until somebody INGESTS a
document, nothing calls the write path at all. A deployment can therefore serve
degraded answers indefinitely without ever touching the code that would notice.

WHY THE CHECK IS ATTACHED TO THE EMPTY RESULT, NOT TO EVERY CALL
-----------------------------------------------------------------
A non-empty result PROVES the mapping is fine: a hit can only come back if the
collection clause matched, and it cannot match on an unmapped field. Zero hits is
therefore the ONLY ambiguous outcome, so it is the only one that needs
disambiguating — which is also exactly what the requirement asks for ("index
cannot answer" and "BM25 found nothing" must not collapse).

That keeps the hot path at zero extra round-trips and never puts an index CREATE
on a user request.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    COLLECTION_FILTER_FIELD,
    OpenSearchSearchAdapter,
)
from mobeats_kb.ports.search_port import StaleSearchIndexError

_INDEX = "idx"
_SCOPE: dict[str, Any] = {"org_id": "org-1", COLLECTION_FILTER_FIELD: ["col-1"]}

#: What ``indices.get_mapping`` answers for an index created BEFORE the rename.
#: Note it is a perfectly valid mapping — it simply names the old axis.
_PRE_RENAME_MAPPING: dict[str, Any] = {
    _INDEX: {
        "mappings": {
            "properties": {
                "text": {"type": "text"},
                "org_id": {"type": "keyword"},
                "project_id": {"type": "keyword"},
                "source_id": {"type": "keyword"},
            }
        }
    }
}

_CURRENT_MAPPING: dict[str, Any] = {
    _INDEX: {
        "mappings": {
            "properties": {
                "text": {"type": "text"},
                "org_id": {"type": "keyword"},
                COLLECTION_FILTER_FIELD: {"type": "keyword"},
                "source_id": {"type": "keyword"},
            }
        }
    }
}

_A_HIT: dict[str, Any] = {
    "_id": "chunk-1",
    "_source": {"text": "algo", "org_id": "org-1", COLLECTION_FILTER_FIELD: "col-1"},
}


def _adapter(
    *,
    hits: list[dict[str, Any]] | None = None,
    mapping: dict[str, Any] | None = None,
) -> tuple[OpenSearchSearchAdapter, MagicMock]:
    """Adapter wired to a mock client. ``hits`` defaults to the SILENT empty answer.

    The default is deliberate: an empty ``hits`` list with NO exception is the
    exact shape a stale index produces, and it is the shape every one of these
    tests has to start from.
    """
    client = MagicMock()
    client.search = AsyncMock(return_value={"hits": {"hits": hits if hits is not None else []}})
    client.indices = MagicMock()
    client.indices.get_mapping = AsyncMock(return_value=mapping or _CURRENT_MAPPING)
    client.indices.create = AsyncMock()

    adapter = OpenSearchSearchAdapter.__new__(OpenSearchSearchAdapter)
    adapter._client = client  # noqa: SLF001 - deliberate: no network in a unit test
    adapter._ensured_indices = set()  # noqa: SLF001
    adapter._read_path_verified_indices = set()  # noqa: SLF001
    return adapter, client


# ---------------------------------------------------------------------------
# 1. The silent degradation becomes loud
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_zero_hits_on_an_unmapped_collection_field_raises_instead_of_looking_empty() -> None:
    """A pre-rename index MUST raise, not answer ``[]``.

    Note what the client mock does NOT do: it does not raise. ``search`` returns
    a normal HTTP-200-shaped response with zero hits, because that is what
    OpenSearch really answers for a ``terms`` clause on an unmapped field. If the
    test made the client raise it would be exercising the path that ALREADY
    worked (the retriever's ``except``), and would prove nothing about the
    defect.
    """
    adapter, client = _adapter(mapping=_PRE_RENAME_MAPPING)

    with pytest.raises(StaleSearchIndexError) as excinfo:
        await adapter.lexical_search(_INDEX, "q", filters=_SCOPE)

    client.search.assert_awaited_once()
    message = str(excinfo.value)
    assert COLLECTION_FILTER_FIELD in message, f"the message must name the field; got {message!r}"
    assert "backfill_search_index" in message, (
        "the message must carry the REMEDIATION, not just the diagnosis — an "
        f"operator reads this line and nothing else; got {message!r}"
    )


@pytest.mark.asyncio
async def test_zero_hits_with_a_healthy_mapping_returns_empty_without_raising() -> None:
    """ "BM25 found nothing" MUST stay a normal, silent, successful outcome.

    This is the control for the test above, and it is the assertion that keeps
    the fix from being a regression: turning every empty result into an error
    would break the ordinary "no document matches this question" case, which is
    common and correct.
    """
    adapter, _ = _adapter(mapping=_CURRENT_MAPPING)

    assert await adapter.lexical_search(_INDEX, "q", filters=_SCOPE) == []


# ---------------------------------------------------------------------------
# 2. What the disambiguation is NOT allowed to cost
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_result_with_hits_never_costs_a_mapping_round_trip() -> None:
    """Hits PROVE the mapping, so the check MUST NOT run — the hot path stays free.

    A hit can only come back if the collection clause matched, and it cannot
    match on an unmapped field. Verifying anyway would put an unconditional extra
    round-trip on every user query for information already in hand.
    """
    adapter, client = _adapter(hits=[_A_HIT], mapping=_CURRENT_MAPPING)

    hits = await adapter.lexical_search(_INDEX, "q", filters=_SCOPE)

    assert len(hits) == 1
    client.indices.get_mapping.assert_not_called()


@pytest.mark.asyncio
async def test_an_empty_collection_scope_is_not_ambiguous_so_it_is_not_checked() -> None:
    """An empty scope explains its own zero hits — no round-trip, no error.

    ``terms: []`` matches nothing BY CONSTRUCTION (the §5.3 member with no folder
    enabled). That zero is already fully explained, so it is not the ambiguous
    zero this check exists to resolve. Raising here would turn a legitimate,
    fail-closed authorization outcome into an infrastructure error.
    """
    adapter, client = _adapter(mapping=_PRE_RENAME_MAPPING)

    results = await adapter.lexical_search(
        _INDEX, "q", filters={"org_id": "org-1", COLLECTION_FILTER_FIELD: []}
    )

    assert results == []
    client.indices.get_mapping.assert_not_called()


@pytest.mark.asyncio
async def test_the_read_path_never_creates_the_index() -> None:
    """The disambiguation MUST NOT be an ``ensure_index`` call.

    ``ensure_index`` CREATES. On the read path that would let an ordinary user
    query bring the shared multi-tenant index into existence, and would populate
    ``_ensured_indices`` — the cache the WRITE path consults to decide whether it
    still needs to create anything. A read poisoning that cache is how a later
    ``index()`` would skip its own creation step.

    So the check reads the mapping and nothing else, and it keeps its own cache.
    """
    adapter, client = _adapter(mapping=_CURRENT_MAPPING)

    await adapter.lexical_search(_INDEX, "q", filters=_SCOPE)

    client.indices.create.assert_not_called()
    assert adapter._ensured_indices == set(), (  # noqa: SLF001
        "the read path MUST NOT write to the write path's ensure-cache"
    )


@pytest.mark.asyncio
async def test_the_mapping_is_verified_once_per_index_per_process() -> None:
    """A healthy verification is cached, so a quiet index costs ONE round-trip ever.

    Without the cache, a deployment whose users mostly ask questions with no
    lexical match would pay an extra round-trip on every single query.
    """
    adapter, client = _adapter(mapping=_CURRENT_MAPPING)

    await adapter.lexical_search(_INDEX, "q", filters=_SCOPE)
    await adapter.lexical_search(_INDEX, "otra", filters=_SCOPE)

    assert client.indices.get_mapping.await_count == 1


@pytest.mark.asyncio
async def test_a_stale_index_is_reported_on_every_query_not_only_the_first() -> None:
    """The FAILING verdict MUST NOT be cached — only the healthy one is.

    Caching the failure would make the second query silently empty again, which
    is the defect. Caching it the other way round also matters operationally: an
    operator who reindexes wants the next query to succeed without a restart.
    """
    adapter, _ = _adapter(mapping=_PRE_RENAME_MAPPING)

    for _ in range(2):
        with pytest.raises(StaleSearchIndexError):
            await adapter.lexical_search(_INDEX, "q", filters=_SCOPE)


# ---------------------------------------------------------------------------
# 3. The write path raises the SAME type (it had no test at all until now)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ensure_index_raises_the_same_stale_type_on_a_pre_rename_index() -> None:
    """``ensure_index``'s existing guard MUST raise ``StaleSearchIndexError`` too.

    The guard shipped with unit 3.2 and had no test. Pinning the TYPE (not just
    "it raises") is what lets a caller tell "migrate the index" apart from
    "OpenSearch is down" on BOTH paths with one ``except``.
    """
    adapter, _ = _adapter(mapping=_PRE_RENAME_MAPPING)

    with pytest.raises(StaleSearchIndexError):
        await adapter.ensure_index(_INDEX)
