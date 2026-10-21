"""Deterministic per-turn metrics: retrieval ranking, citations and declination.

Spec: rag-evaluation §metricas-deterministicas-de-retrieval-citas-y-latencia.

These are NOT RAGAS metrics and no number here is comparable with an external RAGAS
benchmark. Every ranking metric is computed over the DISTINCT ``source_url`` values
of ``sources`` in order of first appearance: ``sources`` lists every reranked chunk
in order, and several chunks of one file would otherwise count as several ranks.

``k`` is ``--top-k``. A turn with no expected source scores ``None`` on the three
ranking metrics and is flagged ``excluded`` so the report can count it outside the
aggregates. Pure functions only: no I/O.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

# The SAME pattern history.py strips from prompts: every marker form the chat renders
# as a citation (``[source: X]``, ``[source_url: X]``, ``(source: X)``, ``(fuente: X)``).
# Reused, not re-written, so the two can never disagree on what a citation is.
from mobeats_kb.rag.history import _CITATION_MARKER


@dataclass(frozen=True)
class RetrievalMetrics:
    """Ranking metrics of one turn; all ``None`` (and ``excluded``) without expectations."""

    hit_at_k: float | None
    mrr: float | None
    recall_at_k: float | None
    excluded: bool


def distinct_source_urls(sources: Sequence[dict[str, Any]]) -> list[str]:
    """The ``source_url`` of each source, without repeats, in order of first appearance."""
    return list(dict.fromkeys(s["source_url"] for s in sources))


def retrieval_metrics(
    sources: Sequence[dict[str, Any]], *, expected_sources: Sequence[str], k: int
) -> RetrievalMetrics:
    """``hit_at_k``, ``mrr`` and ``recall_at_k`` of one turn (definitions: module docstring).

    - ``hit_at_k``: 1 if any expected source is among the first ``k`` distinct urls.
    - ``mrr``: 1/rank of the first distinct url that is expected, over the WHOLE ranking
      (not cut at ``k``); 0 if none.
    - ``recall_at_k``: |expected ∩ first k distinct| / |expected|.
    """
    expected = set(expected_sources)
    if not expected:
        return RetrievalMetrics(hit_at_k=None, mrr=None, recall_at_k=None, excluded=True)
    ranked = distinct_source_urls(sources)
    top_k = set(ranked[:k])
    found = expected & top_k
    first_rank = next((rank for rank, url in enumerate(ranked, start=1) if url in expected), None)
    return RetrievalMetrics(
        hit_at_k=1.0 if found else 0.0,
        mrr=1.0 / first_rank if first_rank is not None else 0.0,
        recall_at_k=len(found) / len(expected),
        excluded=False,
    )


def cited_sources(answer: str | None) -> list[str]:
    """The distinct X of every citation marker in ``answer``, in order of appearance."""
    if not answer:
        return []
    cited = (_marker_target(m.group(0)) for m in _CITATION_MARKER.finditer(answer))
    return list(dict.fromkeys(cited))


def citation_validity(answer: str | None, sources: Sequence[dict[str, Any]]) -> float | None:
    """Fraction of the DISTINCT cited X that are a retrieved ``source_url``; ``None``
    when the answer cites nothing."""
    cited = cited_sources(answer)
    if not cited:
        return None
    retrieved = set(distinct_source_urls(sources))
    return sum(1 for x in cited if x in retrieved) / len(cited)


def declined(answer: str | None, sources: Sequence[dict[str, Any]]) -> bool:
    """``True`` when nothing was retrieved or the answer is null/blank.

    A LOWER bound: a generator that says "not enough information" while having
    sources is not counted.
    """
    return not sources or answer is None or not answer.strip()


def _marker_target(marker: str) -> str:
    """X of one matched marker: ``" [source: X]"`` -> ``"X"`` (X may hold parentheses)."""
    inner = marker.strip()[1:-1]
    return inner.split(":", 1)[1].strip()
