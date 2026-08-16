"""ChunkingService — pure text chunking logic.

512 tokens per chunk (default), 10% overlap.
No external dependencies — pure stdlib only.

Design §7.3 (B3.9, G4): TokenCounter is a Protocol, injectable via the constructor.
- B3 default: CharTokenCounter (~4 chars/token proxy).
- B4: inject BgeTokenCounter (real BGE-m3 tokenizer) without changing this file.

chunk() returns list[str] (text segments).
Materialisation of Chunk objects + metadata (org_id, source_id, language detection,
embedding) is the responsibility of the ingestion worker (Fase 10 / B3.7).

RECONCILIATION NOTE (spec vs design):
The chunking spec originally described chunk(text, source, token_counter) -> list[Chunk]
with full multi-tenant metadata and language detection. The design §7.3 + tasks 8.2
are the source of truth: chunk() -> list[str], TokenCounter injected in the constructor,
language is an INPUT parameter (not detected here). Chunk materialisation + metadata
population + language detection is Fase 10 (worker), not this service.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

# ---------------------------------------------------------------------------
# TokenCounter Protocol (G4 — injectable strategy)
# ---------------------------------------------------------------------------


@runtime_checkable
class TokenCounter(Protocol):
    """Protocol for token counting strategies.

    Any object with a ``count(text: str) -> int`` method satisfies this protocol.
    Implementations:
    - B3: ``CharTokenCounter`` (proxy ~4 chars/token, stdlib only)
    - B4: ``BgeTokenCounter`` (real BGE-m3 tokenizer, injected without changing this file)
    """

    def count(self, text: str) -> int:
        """Return the number of tokens in *text*."""
        ...


# ---------------------------------------------------------------------------
# Default B3 implementation
# ---------------------------------------------------------------------------


class CharTokenCounter:
    """Default B3 TokenCounter: approximate tokens as len(text) // chars_per_token.

    Uses ~4 chars/token as a proxy. Good enough for chunking in B3 where
    the real BGE-m3 tokenizer is not yet wired. The approximation is replaced
    by injecting BgeTokenCounter in B4 — zero changes to ChunkingService.
    """

    def __init__(self, chars_per_token: int = 4) -> None:
        self._cpt = chars_per_token

    def count(self, text: str) -> int:
        return max(1, len(text) // self._cpt)


# ---------------------------------------------------------------------------
# ChunkingService
# ---------------------------------------------------------------------------

# Sentence-boundary characters used to find a better split point.
_SENTENCE_ENDS = frozenset(".!?\n")


class ChunkingService:
    """Split text into overlapping chunks for embedding and indexing.

    Strategy:
    - Target chunk size: ``chunk_size`` tokens (measured by ``self._counter``).
    - Overlap: ``overlap_ratio * chunk_size`` tokens shared between consecutive chunks.
    - Sentence-boundary preservation: when possible, break at ``.``, ``!``, ``?``
      or newline characters to avoid cutting mid-sentence.

    The service is PURE (application layer, no I/O, no infra imports).
    The ``TokenCounter`` is injected — the default (``CharTokenCounter``) is a
    stdlib-only proxy that requires no extra dependencies.
    """

    def __init__(
        self,
        chunk_size: int = 512,
        overlap_ratio: float = 0.10,
        token_counter: TokenCounter | None = None,
    ) -> None:
        """Initialise ChunkingService.

        Args:
            chunk_size: Target chunk size in tokens.
            overlap_ratio: Fraction of ``chunk_size`` to overlap between consecutive chunks.
                           Default 0.10 → 10% overlap (spec tolerance ±2%).
            token_counter: Injectable ``TokenCounter`` implementation.
                           Defaults to ``CharTokenCounter()`` when ``None``.
        """
        self._chunk_size = chunk_size
        self._overlap = int(chunk_size * overlap_ratio)
        self._counter: TokenCounter = (
            token_counter if token_counter is not None else CharTokenCounter()
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chunk(self, text: str, language: str = "en") -> list[str]:
        """Divide *text* into overlapping chunks.

        Args:
            text: Raw text to chunk.  Empty / whitespace-only → ``[]``.
            language: Language hint (passed through; B3 does NOT detect language —
                      that is the worker's responsibility in Fase 10).

        Returns:
            ``list[str]``: Ordered text segments. Each segment is a non-empty string.
            Consecutive segments share approximately ``overlap`` tokens at their boundary.

        Implementation notes:
        - Token counts are measured on the JOINED chunk text (``" ".join(words[start:end])``),
          not by summing per-word counts.  This guarantees that the real token budget is
          respected for any ``TokenCounter`` implementation, including those that account for
          inter-word characters (BPE tokenisers, ``CharTokenCounter``).  Per-word summation
          would underestimate tokens for such counters, causing chunks to exceed chunk_size.
        - The ``new_start`` for each subsequent chunk is derived from ``boundary_end`` (the
          effective end of the current chunk after sentence-boundary snapping), not from the
          original ``start``.  This keeps the overlap stable when snapping moves ``boundary_end``
          backwards — previously, the gap between ``start`` and ``boundary_end`` could eat most
          of the overlap budget.
        - When ``boundary_end`` reaches ``len(words)`` the last chunk has been emitted and the
          loop breaks immediately, preventing a spurious residual chunk that would be a pure
          suffix (100 % overlap) of the preceding chunk.
        """
        if not text or not text.strip():
            return []

        # --- tokenise into words (greedy, preserves whitespace-delimited units) ---
        words = text.split()
        # Note: the `not text.strip()` guard above already ensures words is non-empty
        # here, so no second guard is needed.

        chunks: list[str] = []
        start = 0  # word index for the start of the current chunk

        while start < len(words):
            # ------------------------------------------------------------------
            # FIX 3: Find end via binary search on joined text.
            # counter.count(' '.join(words[start:end])) is the ground-truth
            # token count the way the real tokeniser will see the chunk string.
            # ------------------------------------------------------------------
            end = self._find_end_joined(words, start)

            # Try to align `end` to a sentence boundary to avoid splitting mid-sentence.
            # Look within the last 20% of the chunk for a better break point.
            boundary_end = self._find_sentence_boundary(words, start, end)

            chunk_words = words[start:boundary_end]
            if chunk_words:
                chunks.append(" ".join(chunk_words))

            # ------------------------------------------------------------------
            # FIX 1: If the chunk consumed the rest of the text, stop now.
            # Continuing would re-enter the loop with start < len(words) only
            # because start advanced by step_tokens < boundary_end, which would
            # emit a chunk that is 100 % overlap (pure suffix) of the last chunk.
            # ------------------------------------------------------------------
            if boundary_end >= len(words):
                break

            # ------------------------------------------------------------------
            # FIX 2: Derive new_start from boundary_end (the EFFECTIVE chunk end
            # after sentence snapping), not from the original start.
            # This keeps the overlap stable regardless of how much snapping
            # moved boundary_end backwards.
            # ------------------------------------------------------------------
            new_start = self._find_new_start_from_end(words, boundary_end)

            # Safety: always advance by at least 1 word to avoid infinite loop
            if new_start <= start:
                new_start = start + 1

            start = new_start

        return chunks

    # ------------------------------------------------------------------
    # Properties (backward-compatible with B2 placeholder)
    # ------------------------------------------------------------------

    @property
    def chunk_size(self) -> int:
        """Target chunk size in tokens."""
        return self._chunk_size

    @property
    def overlap(self) -> int:
        """Overlap size in tokens."""
        return self._overlap

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _find_end_joined(self, words: list[str], start: int) -> int:
        """Return the word-exclusive end index for a chunk starting at *start*.

        Finds the largest ``end`` such that
        ``self._counter.count(' '.join(words[start:end])) <= self._chunk_size``.
        Measuring on the joined text (not by summing per-word counts) is critical
        for counters that account for inter-word characters (Fix 3).

        Guarantees ``end >= start + 1`` so the loop always advances.

        WHY GALLOPING AND NOT A PLAIN BINARY SEARCH
        -------------------------------------------
        This used to binary-search with ``hi = len(words)`` — the end of the whole
        document. Every chunk's first probe therefore joined and tokenised roughly
        half of everything remaining, only to throw it away and converge on a
        ~512-token boundary a few hundred words later. Cost per chunk was
        O(remaining) and, with O(n) chunks, total tokeniser work was O(n²).

        Measured amplification (characters given to the counter ÷ characters in)
        climbed with size — 27.8x at 48 K chars, 243.0x at 776 K — which for a real
        4.63 MiB document extrapolates to ~7.4 BILLION characters tokenised. In dev
        on 2026-08-16 that was 8 h 29 m of frozen event loop for one 5.6 MiB JSON.
        It was never a JSON defect: any format producing enough text hit it.

        Galloping grows the window from the bottom instead, so the largest string
        ever tokenised is at most ~2x the chunk actually emitted. Work per chunk
        becomes proportional to the chunk: O(n log chunk_size) overall.

        A fixed ``hi = start + chunk_size`` would NOT be correct: a token is not a
        word. ``CharTokenCounter`` returns ``len(text) // 4`` over the JOINED
        string, so a thousand short words can measure well under a thousand tokens,
        and a fixed word-window would silently emit under-budget chunks for such
        counters. Galloping assumes nothing about the token-to-word ratio — only
        the monotonicity the previous binary search already relied on.
        """
        if start >= len(words):
            return start

        # Edge case: single word already exceeds chunk_size → force it out.
        if self._counter.count(words[start]) > self._chunk_size:
            return start + 1

        # --- phase 1: gallop up until a probe overshoots the budget -------------
        # `lo` stays the largest KNOWN-VALID end; `hi` the upper bound of the
        # remaining candidate range. `hi` only shrinks below len(words) once a
        # probe is proven invalid — monotonicity then rules out everything above.
        lo: int = start + 1
        span: int = 1
        hi: int = len(words)
        while True:
            probe = start + span * 2
            if probe > len(words):
                # Cannot probe further; the tail is already within one doubling of
                # `lo`, so the range left for phase 2 is bounded by `span`.
                break
            if self._counter.count(" ".join(words[start:probe])) <= self._chunk_size:
                lo = probe
                span *= 2
            else:
                hi = probe - 1
                break

        # --- phase 2: binary search inside the bracket --------------------------
        while lo < hi:
            mid = (lo + hi + 1) // 2  # upper-biased to converge towards hi
            if self._counter.count(" ".join(words[start:mid])) <= self._chunk_size:
                lo = mid
            else:
                hi = mid - 1

        return lo  # guaranteed lo >= start + 1

    def _find_new_start_from_end(self, words: list[str], boundary_end: int) -> int:
        """Return the word index for the start of the NEXT chunk.

        Computes ``new_start`` as the LARGEST index in ``[0, boundary_end)`` such
        that ``self._counter.count(' '.join(words[new_start:boundary_end])) >= self._overlap``.

        This derives the overlap window from *boundary_end* (the effective end of the
        current chunk after sentence-boundary snapping), NOT from the original ``start``.
        The old approach—advancing ``step_tokens`` forward from ``start``—ignored the
        backwards snap, causing the real overlap to drop toward 0 (Fix 2).

        When ``self._overlap == 0`` returns ``boundary_end`` (no overlap required).
        """
        if self._overlap <= 0:
            return boundary_end
        if boundary_end <= 0:
            return 0

        # Search window: start well before boundary_end.
        # 10 * overlap is a generous upper bound on the number of words that
        # might span overlap tokens even for very short per-word token counts.
        lo: int = max(0, boundary_end - 10 * self._overlap)
        hi: int = boundary_end - 1

        # Expand lo leftward if the initial window does not cover overlap tokens yet.
        while lo > 0 and self._counter.count(" ".join(words[lo:boundary_end])) < self._overlap:
            lo = max(0, lo - self._overlap)

        # Binary search: find the LARGEST new_start where tail_tokens >= self._overlap.
        # Monotone property: as new_start increases (fewer words), tail_tokens decreases.
        while lo < hi:
            mid = (lo + hi + 1) // 2  # upper-biased
            tail_tokens = self._counter.count(" ".join(words[mid:boundary_end]))
            if tail_tokens >= self._overlap:
                lo = mid  # mid is valid; try a larger (closer-to-end) index
            else:
                hi = mid - 1  # mid has too few tokens; need more words

        return max(0, lo)

    def _find_sentence_boundary(self, words: list[str], start: int, proposed_end: int) -> int:
        """Try to snap ``proposed_end`` to a nearby sentence boundary.

        Searches backward from ``proposed_end`` for a word ending with a
        sentence-terminator (``.``, ``!``, ``?``, ``\\n``).  The search window
        is limited to the last 20% of the chunk to avoid shrinking chunks too much.

        Returns the adjusted end index (word-exclusive).  Falls back to
        ``proposed_end`` if no better boundary is found.
        """
        if proposed_end <= start + 1:
            return proposed_end

        window_size = max(1, (proposed_end - start) // 5)  # 20% of chunk
        search_start = max(start + 1, proposed_end - window_size)

        for i in range(proposed_end - 1, search_start - 1, -1):
            if words[i] and words[i][-1] in _SENTENCE_ENDS:
                return i + 1  # include the sentence-ending word

        return proposed_end
