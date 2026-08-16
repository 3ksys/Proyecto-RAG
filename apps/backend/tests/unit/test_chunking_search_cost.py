"""The chunk-boundary search must cost O(document), not O(document²).

WHY THIS FILE EXISTS
--------------------
On 2026-08-16 a 5.6 MiB JSON (legitimately under its 6 MiB cap) took **8 h 29 m**
to ingest in dev before arq's timeout killed it. The parser was not the problem:
`parse()` runs in 0.12 s and emits 4.63 MiB of text. The cost was here.

`_find_end_joined` binary-searched for the chunk boundary with `hi = len(words)`
— the end of the WHOLE DOCUMENT. Each chunk's first probe therefore joined and
tokenised roughly half of everything remaining, only to discard it and converge
on a ~512-token boundary a few hundred words away. Cost per chunk is O(remaining),
and there are O(n) chunks, so total tokeniser work is O(n²).

Measured amplification (characters handed to the counter ÷ characters of input):

    48 K chars ->  27.8x
    97 K chars ->  42.8x
   194 K chars ->  69.6x
   388 K chars -> 126.2x
   776 K chars -> 243.0x        <- doubles with every doubling of input

Extrapolated to the real 4.63 MiB document: ~7.4 BILLION characters tokenised.
At BGE-m3 throughput that is the observed ~8.5 hours.

This is NOT a JSON defect. Any format that produces a large enough text — a long
PDF, a big DOCX — hits the identical wall. JSON was merely the first input large
enough to make 243x visible.

WHAT THESE TESTS PIN
--------------------
Not "is it fast" (wall-clock is machine-dependent and would be a flaky gate) but
the structural property that makes it fast: **the work handed to the tokeniser is
bounded by the chunk being built, never by the document that contains it.**
"""

from __future__ import annotations

from mobeats_kb.application.services.chunking import ChunkingService

_CHUNK_SIZE = 512


class _SpyCounter:
    """A cheap counter that records every string the search asks it to measure."""

    def __init__(self) -> None:
        self.lengths: list[int] = []

    def count(self, text: str) -> int:
        self.lengths.append(len(text))
        return max(1, len(text) // 4)

    @property
    def total_chars(self) -> int:
        return sum(self.lengths)

    @property
    def longest_probe(self) -> int:
        return max(self.lengths) if self.lengths else 0


def _document(words: int) -> str:
    """Prose-shaped filler. Sentence stops every 12 words so the boundary-snapping
    path is exercised too, not just the raw search."""
    out = []
    for i in range(words):
        out.append(f"palabra{i}." if i % 12 == 11 else f"palabra{i}")
    return " ".join(out)


def test_longest_probe_is_bounded_by_the_chunk_not_the_document() -> None:
    """No single string handed to the tokeniser may scale with document length.

    This is the invariant that was violated: with `hi = len(words)` the first
    probe of every chunk was ~half the remaining document. Bounding the search
    window makes the largest probe a small multiple of the chunk it is building.

    The bound is expressed RELATIVE to the longest chunk actually emitted, so the
    test cannot be satisfied by simply shrinking chunk_size.
    """
    svc = ChunkingService(chunk_size=_CHUNK_SIZE, token_counter=(spy := _SpyCounter()))
    text = _document(40_000)

    chunks = svc.chunk(text)

    longest_chunk = max(len(c) for c in chunks)
    assert spy.longest_probe <= 4 * longest_chunk, (
        f"the search tokenised a {spy.longest_probe:,}-char string while building "
        f"chunks of at most {longest_chunk:,} chars — the probe is scaling with the "
        f"document ({len(text):,} chars), not with the chunk"
    )


def test_total_tokeniser_work_stays_linear_as_the_document_grows() -> None:
    """Doubling the document must not quadruple the work handed to the tokeniser.

    Amplification (chars counted ÷ chars in) must stay FLAT across sizes. Under
    the quadratic search it doubled at every step — that progression is what
    turned a 4.63 MiB document into ~7.4 GB of tokenisation.
    """
    amplifications: list[float] = []
    for word_count in (5_000, 10_000, 20_000):
        svc = ChunkingService(chunk_size=_CHUNK_SIZE, token_counter=(spy := _SpyCounter()))
        text = _document(word_count)
        svc.chunk(text)
        amplifications.append(spy.total_chars / len(text))

    first, last = amplifications[0], amplifications[-1]
    assert last <= 2 * first, (
        f"amplification grew from {first:.1f}x to {last:.1f}x across a 4x larger "
        f"document ({amplifications}) — the search is super-linear"
    )


def test_finds_exactly_the_same_boundary_as_a_brute_force_scan() -> None:
    """Correctness anchor, independent of BOTH implementations.

    A faster search is worthless if it picks a different boundary. This walks the
    words one at a time — the unarguable ground truth — and requires the real
    search to agree everywhere, including at the document's final partial chunk.
    """
    svc = ChunkingService(chunk_size=_CHUNK_SIZE, token_counter=_SpyCounter())
    words = _document(3_000).split()
    counter = _SpyCounter()

    for start in (0, 1, 17, 250, len(words) - 700, len(words) - 3):
        if start < 0:
            continue
        brute = start + 1
        while brute < len(words):
            if counter.count(" ".join(words[start : brute + 1])) > _CHUNK_SIZE:
                break
            brute += 1

        assert svc._find_end_joined(words, start) == brute, (
            f"search disagreed with a linear scan at start={start}"
        )
