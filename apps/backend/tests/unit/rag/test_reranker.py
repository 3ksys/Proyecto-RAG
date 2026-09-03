"""Unit tests for the RRF reranker — pure rerank() function + reranker node.

Strict TDD RED cycle: written BEFORE reranker.py exists.

Coverage:
  - rerank() pure function: accumulation, single-term, top_n, empty, determinism,
    public signature, stable sort for ties.
  - make_reranker() node: ordering, confidence normalization (0, 0.5, 1.0),
    reconstruction of lexical-only chunks.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.nodes.reranker import make_reranker, rerank

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _chunk(chunk_id: str, score: float = 0.9) -> RetrievedChunk:
    """Build a minimal RetrievedChunk for testing."""
    return RetrievedChunk(
        chunk_id=chunk_id,
        text=f"text for {chunk_id}",
        source_url=f"https://example.com/{chunk_id}",
        chunk_index=0,
        score=score,
    )


def _lex_hit(chunk_id: str, chunk_index: int = 0) -> dict[str, Any]:
    """Build a lexical hit dict matching the REAL shape lexical_search returns.

    lexical_search returns {**_source, "id": _id} where _source is the OpenSearch doc
    indexed by ingest_document: text/org_id/project_id/source_id/chunk_index/language/
    source_url. This fixture mirrors that exactly (source_url is indexed as of B5 F3),
    so the unit test is honest about the producer's contract — not a fictional shape.
    """
    return {
        "id": chunk_id,
        "text": f"text for {chunk_id}",
        "org_id": "org-1",
        "collection_ids": ("proj-1",),
        "source_id": "src-1",
        "chunk_index": chunk_index,
        "language": "en",
        "source_url": f"https://example.com/{chunk_id}",
    }


# ---------------------------------------------------------------------------
# rerank() pure function tests
# ---------------------------------------------------------------------------


def test_rerank_chunk_in_both_lists_accumulates_both_rrf_terms() -> None:
    """Chunks in both lists accumulate two RRF terms; ties are stable."""
    # sem=[A,B,C], lex=[B,A,D], k=60, top_n=4
    # A: sem rank=1 -> 1/61, lex rank=2 -> 1/62   total = 1/61 + 1/62
    # B: sem rank=2 -> 1/62, lex rank=1 -> 1/61   total = 1/62 + 1/61 (same as A)
    # C: sem rank=3 -> 1/63                        total = 1/63
    # D:             lex rank=3 -> 1/63            total = 1/63
    result = rerank(["A", "B", "C"], ["B", "A", "D"], k=60, top_n=4)

    assert len(result) == 4
    ids = [r[0] for r in result]
    scores = {r[0]: r[1] for r in result}

    # Both A and B have the same total score (commutative addition)
    assert abs(scores["A"] - scores["B"]) < 1e-12
    assert abs(scores["C"] - scores["D"]) < 1e-12

    # A and B appear before C and D
    assert ids.index("A") < ids.index("C")
    assert ids.index("B") < ids.index("D")

    # A appears before B (stable insertion order: A was inserted first in sem loop)
    assert ids.index("A") < ids.index("B")

    # Verify numeric values
    expected_ab = 1 / 61 + 1 / 62
    assert abs(scores["A"] - expected_ab) < 1e-12


def test_rerank_chunk_only_in_semantic_gets_single_term() -> None:
    """X is rank-1 in sem (1/61); Z is rank-1 in lex (1/61); Y is rank-2 in sem (1/62).
    X before Z (stable: X inserted via sem first), both before Y.
    """
    result = rerank(["X", "Y"], ["Z"], k=60, top_n=3)

    assert len(result) == 3
    ids = [r[0] for r in result]
    scores = {r[0]: r[1] for r in result}

    assert abs(scores["X"] - 1 / 61) < 1e-12
    assert abs(scores["Z"] - 1 / 61) < 1e-12
    assert abs(scores["Y"] - 1 / 62) < 1e-12

    # X and Z tie — X was inserted first (sem loop runs before lex loop)
    assert ids.index("X") < ids.index("Z")
    # Both X and Z before Y
    assert ids.index("X") < ids.index("Y")
    assert ids.index("Z") < ids.index("Y")


def test_rerank_respects_top_n() -> None:
    """rerank() returns at most top_n entries."""
    result = rerank(["A", "B", "C", "D", "E"], [], k=60, top_n=3)
    assert len(result) == 3
    # Should be A, B, C (highest-ranked in sem)
    assert [r[0] for r in result] == ["A", "B", "C"]


def test_rerank_empty_inputs_returns_empty_list() -> None:
    """Both empty lists -> empty result."""
    result = rerank([], [], k=60, top_n=10)
    assert result == []


def test_rerank_is_deterministic() -> None:
    """Same inputs always produce the same output."""
    sem = ["A", "B", "C", "D"]
    lex = ["C", "A", "E"]
    r1 = rerank(sem, lex, k=60, top_n=5)
    r2 = rerank(sem, lex, k=60, top_n=5)
    assert r1 == r2


def test_rerank_has_stable_public_signature() -> None:
    """rerank() public API matches the spec exactly via typing.get_type_hints().

    ``from __future__ import annotations`` turns all annotations into strings,
    so we use ``typing.get_type_hints()`` to evaluate them back to real types.
    """
    import typing

    hints = typing.get_type_hints(rerank)
    # Parameters
    assert hints.get("semantic_ids") == list[str]
    assert hints.get("lexical_ids") == list[str]
    assert hints.get("k") is int
    assert hints.get("top_n") is int
    # Return type
    assert hints.get("return") == list[tuple[str, float]]


# ---------------------------------------------------------------------------
# make_reranker() node tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reranker_node_orders_chunks_by_rrf_score() -> None:
    """Node returns reranked_chunks ordered by rrf_score (highest first).

    sem_hits=[A,B], lex_hits=[{id:B},{id:C}], top_k=3.
    B appears in both lists -> highest RRF score -> first.
    A appears in sem only (rank 1) -> second.
    C appears in lex only (rank 2) -> third.
    """
    chunk_a = _chunk("A", score=0.95)
    chunk_b = _chunk("B", score=0.85)
    lex_b = _lex_hit("B")
    lex_c = _lex_hit("C", chunk_index=2)

    state: dict[str, Any] = {
        "question": "test query",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 3,
        "semantic_hits": [chunk_a, chunk_b],
        "lexical_hits": [lex_b, lex_c],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    assert "reranked_chunks" in result
    assert "confidence" in result
    chunks = result["reranked_chunks"]
    assert len(chunks) == 3

    ids = [c.chunk_id for c in chunks]
    assert ids[0] == "B", f"Expected B first, got {ids}"
    assert ids[1] == "A", f"Expected A second, got {ids}"
    assert ids[2] == "C", f"Expected C third, got {ids}"

    # The "keep ORIGINAL score" invariant is load-bearing — F4 citations rely on the
    # cosine score surviving the rerank; the rrf_score is used ONLY for ordering. A
    # regression overwriting .score with rrf_score would pass every other assertion in
    # this test, so pin it explicitly (adversarial review MEDIUM).
    assert chunks[0].score == 0.85, "B must retain its cosine score, not rrf_score"
    assert chunks[1].score == 0.95, "A must retain its cosine score, not rrf_score"
    assert chunks[2].score == 0.0, "C is lexical-only -> score 0.0"

    # confidence is in [0, 1]
    assert 0.0 <= result["confidence"] <= 1.0


@pytest.mark.asyncio
async def test_reranker_confidence_is_one_when_top1_in_both_lists() -> None:
    """Confidence == 1.0 when the top-ranked chunk appears in both lists at rank 1."""
    # k=60, NORM = 2/61
    # A at rank 1 in sem (1/61) + rank 1 in lex (1/61) = 2/61 == NORM -> confidence = 1.0
    chunk_a = _chunk("A")
    lex_a = _lex_hit("A")

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("p",),
        "org_id": "o",
        "top_k": 1,
        "semantic_hits": [chunk_a],
        "lexical_hits": [lex_a],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    assert result["confidence"] == pytest.approx(1.0, abs=1e-9)


@pytest.mark.asyncio
async def test_reranker_confidence_zero_when_no_hits() -> None:
    """Confidence == 0.0 and reranked_chunks == [] when both lists are empty."""
    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("p",),
        "org_id": "o",
        "top_k": 10,
        "semantic_hits": [],
        "lexical_hits": [],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    assert result["confidence"] == 0.0
    assert result["reranked_chunks"] == []


@pytest.mark.asyncio
async def test_reranker_confidence_half_when_top1_in_single_list() -> None:
    """Confidence == 0.5 when top-1 chunk appears in only one list at rank 1.

    k=60, NORM = 2/61.
    A rank-1 sem-only -> score = 1/61 -> confidence = (1/61) / (2/61) = 0.5.
    """
    chunk_a = _chunk("A")

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("p",),
        "org_id": "o",
        "top_k": 1,
        "semantic_hits": [chunk_a],
        "lexical_hits": [],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    assert result["confidence"] == pytest.approx(0.5, abs=1e-9)


@pytest.mark.asyncio
async def test_reranker_builds_chunk_from_lexical_only_hit() -> None:
    """Lexical-only chunks are reconstructed with score=0.0.

    sem=[], lex=[{id:chunk-lex-1, text:..., source_url:..., chunk_index:3}], top_k=1.
    """
    lex_hit = {
        "id": "chunk-lex-1",
        "text": "some text content",
        "source_url": "https://example.com/doc",
        "chunk_index": 3,
        "org_id": "org-x",
        "collection_ids": ("proj-x",),
    }

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-x",),
        "org_id": "org-x",
        "top_k": 1,
        "semantic_hits": [],
        "lexical_hits": [lex_hit],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    assert len(result["reranked_chunks"]) == 1
    chunk = result["reranked_chunks"][0]
    assert chunk.chunk_id == "chunk-lex-1"
    assert chunk.text == "some text content"
    assert chunk.source_url == "https://example.com/doc"
    assert chunk.chunk_index == 3
    assert chunk.score == 0.0  # lexical-only -> score=0.0 (cosine not available)


@pytest.mark.asyncio
async def test_reranker_carries_source_id_from_lexical_only_hit() -> None:
    """A lexical-only hit's source_id is carried onto the reconstructed RetrievedChunk.

    tabular-aggregation-guard D2: source_id is required for the aggregate guard's
    format lookup — the reranker must not drop it on the lexical-only reconstruction
    path (mirrors the existing defensive .get() pattern used for source_url).
    """
    lex_hit = _lex_hit("chunk-lex-2")
    lex_hit["source_id"] = "src-lex-42"

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 1,
        "semantic_hits": [],
        "lexical_hits": [lex_hit],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    chunk = result["reranked_chunks"][0]
    assert chunk.source_id == "src-lex-42"


@pytest.mark.asyncio
async def test_reranker_lexical_only_hit_without_source_id_does_not_crash() -> None:
    """A lexical-only hit missing source_id reconstructs with source_id='' (no crash).

    Mirrors the existing source_url defensive-.get() precedent — a legacy document
    indexed before source_id was populated must degrade, not raise KeyError.
    """
    lex_hit = _lex_hit("chunk-legacy-2")
    del lex_hit["source_id"]

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-1",),
        "org_id": "org-1",
        "top_k": 1,
        "semantic_hits": [],
        "lexical_hits": [lex_hit],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    chunk = result["reranked_chunks"][0]
    assert chunk.source_id == ""


@pytest.mark.asyncio
async def test_reranker_lexical_only_hit_without_source_url_does_not_crash() -> None:
    """A lexical-only hit missing source_url reconstructs with source_url='' (no crash).

    source_url is indexed as of B5 F3, so the happy path carries a real citation. But a
    legacy doc indexed BEFORE that mapping landed would lack the key. The reranker must
    degrade to a blank citation, NOT raise KeyError and 500 the whole /query request.
    This locks in the defensive .get("source_url", "") (adversarial review CRITICAL).
    """
    lex_hit = {
        "id": "chunk-legacy",
        "text": "legacy text without source_url",
        "org_id": "org-x",
        "collection_ids": ("proj-x",),
        "source_id": "src-x",
        "chunk_index": 0,
        "language": "en",
        # NOTE: deliberately NO "source_url" key — simulates a pre-fix legacy document.
    }

    state: dict[str, Any] = {
        "question": "q",
        "collection_ids": ("proj-x",),
        "org_id": "org-x",
        "top_k": 1,
        "semantic_hits": [],
        "lexical_hits": [lex_hit],
    }

    reranker = make_reranker()
    result = await reranker(state)  # type: ignore[arg-type]

    assert len(result["reranked_chunks"]) == 1
    chunk = result["reranked_chunks"][0]
    assert chunk.chunk_id == "chunk-legacy"
    assert chunk.source_url == ""  # graceful blank citation — no KeyError
    assert chunk.score == 0.0
