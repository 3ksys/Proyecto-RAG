"""Tests for the deterministic per-turn metrics (``evaluate_answers.metrics``).

Spec: rag-evaluation §metricas-deterministicas-de-retrieval-citas-y-latencia.

These are NOT RAGAS metrics: they are defined in the spec and computed here, over
the distinct ``source_url`` values of ``sources`` in order of first appearance.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.infrastructure.ops.evaluate_answers.metrics import (
    citation_validity,
    declined,
    distinct_source_urls,
    retrieval_metrics,
)


def _sources(*urls: str) -> list[dict[str, Any]]:
    return [{"source_url": u, "chunk_index": i, "text": f"t{i}"} for i, u in enumerate(urls)]


def test_retrieval_metrics_rank_distinct_source_urls_in_order() -> None:
    sources = _sources("a", "a", "b", "c")

    assert distinct_source_urls(sources) == ["a", "b", "c"]
    m = retrieval_metrics(sources, expected_sources=("c",), k=2)
    assert m.hit_at_k == 0
    assert m.mrr == pytest.approx(1 / 3)
    assert m.recall_at_k == 0

    # Triangulation: k reaches c, two expected sources of which one is found.
    m = retrieval_metrics(sources, expected_sources=("c", "z"), k=3)
    assert m.hit_at_k == 1
    assert m.mrr == pytest.approx(1 / 3)
    assert m.recall_at_k == pytest.approx(0.5)

    # The FIRST expected source in rank order sets the MRR, not the first listed one.
    m = retrieval_metrics(sources, expected_sources=("c", "b"), k=1)
    assert m.mrr == pytest.approx(1 / 2)
    assert m.hit_at_k == 0
    assert m.recall_at_k == 0

    # None found at all.
    m = retrieval_metrics(sources, expected_sources=("z",), k=10)
    assert (m.hit_at_k, m.mrr, m.recall_at_k) == (0, 0, 0)


def test_citation_validity_counts_only_cited_sources_in_the_retrieved_set() -> None:
    sources = _sources("a", "b")

    assert citation_validity("Uno [source: a]. Dos [source: z].", sources) == pytest.approx(0.5)
    assert citation_validity("Sin citas.", sources) is None

    # Distinct markers: repeating a valid citation does not dilute an invalid one.
    assert citation_validity("[source: a] x [source: a] y [source: z]", sources) == 0.5
    # Every marker form the chat renders counts, with its X as written.
    assert citation_validity("(fuente: b) y [source_url: a]", sources) == 1.0
    assert citation_validity("ver (source: informe (1).pdf)", _sources("informe (1).pdf")) == 1.0
    assert citation_validity("[source: z]", sources) == 0.0
    assert citation_validity(None, sources) is None


def test_declined_and_unexpected_source_turns_are_handled() -> None:
    assert declined("Una respuesta.", []) is True
    assert declined(None, _sources("a")) is True
    assert declined("   ", _sources("a")) is True
    assert declined("Una respuesta [source: a].", _sources("a")) is False

    m = retrieval_metrics(_sources("a"), expected_sources=(), k=10)
    assert (m.hit_at_k, m.mrr, m.recall_at_k) == (None, None, None)
    assert m.excluded is True
    # Control: the same sources with an expected source are scored, not excluded.
    scored = retrieval_metrics(_sources("a"), expected_sources=("a",), k=10)
    assert (scored.hit_at_k, scored.mrr, scored.recall_at_k) == (1, 1, 1)
    assert scored.excluded is False
