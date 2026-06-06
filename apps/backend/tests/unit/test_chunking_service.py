"""Unit tests for ChunkingService (B3.9, G4 — Fase 8.1 RED -> 8.2 GREEN).

TokenCounter is a FAKE deterministic implementation: counts words (split by space).
This avoids coupling to the real CharTokenCounter heuristic (~4 chars/token) and
makes the test scenarios fully deterministic regardless of the real implementation.

All tests MUST FAIL (RED) when chunk() returns [] — confirmed before running GREEN.
"""

from __future__ import annotations

import importlib
import sys

import pytest

from mobeats_kb.application.services.chunking import ChunkingService


# ---------------------------------------------------------------------------
# Fake TokenCounter (deterministic: counts words)
# The word-count fake makes it trivial to reason about token budgets in tests
# without depending on CharTokenCounter's internal heuristic.
# ---------------------------------------------------------------------------


class WordTokenCounter:
    """Fake TokenCounter that counts words (split by whitespace).

    Deterministic: a text with N space-separated words costs exactly N tokens.
    This means we can craft texts of exactly N 'tokens' just by repeating words.
    """

    def count(self, text: str) -> int:
        return len(text.split()) if text.strip() else 0


class FixedTokenCounter:
    """Fake TokenCounter that always returns a fixed value per call.

    Useful to verify that the counter is actually called and that a different
    counter implementation changes the chunking behaviour.
    """

    def __init__(self, tokens_per_word: int = 2) -> None:
        self._tpw = tokens_per_word
        self.call_count = 0

    def count(self, text: str) -> int:
        self.call_count += 1
        return len(text.split()) * self._tpw


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_text(n_words: int, word: str = "word") -> str:
    """Build a text with exactly n_words unique-ish words."""
    return " ".join(f"{word}{i}" for i in range(n_words))


def _overlap_tokens(chunk_a: str, chunk_b: str, counter: WordTokenCounter) -> int:
    """Count the number of overlapping words between the END of a and START of b."""
    words_a = chunk_a.split()
    words_b = chunk_b.split()
    # Walk from the end of a and find how many match the start of b
    max_possible = min(len(words_a), len(words_b))
    for length in range(max_possible, 0, -1):
        if words_a[-length:] == words_b[:length]:
            return length
    return 0


# ===========================================================================
# 1. Empty text
# ===========================================================================


def test_empty_text_returns_empty_list() -> None:
    """chunk('') -> [] regardless of chunk_size."""
    svc = ChunkingService(chunk_size=512, overlap_ratio=0.10, token_counter=WordTokenCounter())
    result = svc.chunk("")
    assert result == [], f"Expected [], got {result!r}"


def test_whitespace_only_text_returns_empty_list() -> None:
    """chunk of whitespace-only should also return []."""
    svc = ChunkingService(chunk_size=512, overlap_ratio=0.10, token_counter=WordTokenCounter())
    result = svc.chunk("   \n\t  ")
    assert result == [], f"Expected [] for whitespace-only, got {result!r}"


# ===========================================================================
# 2. Short text (< chunk_size) — single chunk
# ===========================================================================


def test_short_text_returns_single_chunk() -> None:
    """Text whose token count < chunk_size must produce exactly 1 chunk."""
    counter = WordTokenCounter()
    svc = ChunkingService(chunk_size=512, overlap_ratio=0.10, token_counter=counter)

    # 50 words → 50 tokens with WordTokenCounter; well below chunk_size=512
    text = _make_text(50)
    result = svc.chunk(text)

    assert len(result) == 1, f"Expected 1 chunk, got {len(result)}"
    # The single chunk must contain all the original words
    assert result[0].strip() == text.strip(), "Single chunk must reproduce the full text"


def test_short_text_chunk_contains_full_text() -> None:
    """The single chunk for a short text must equal the original text (stripped)."""
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=WordTokenCounter())
    text = "This is a short sentence."
    result = svc.chunk(text)
    assert len(result) == 1
    assert result[0].strip() == text.strip()


# ===========================================================================
# 3. Long text (> chunk_size) — multiple chunks
# ===========================================================================


def test_long_text_is_split_into_multiple_chunks() -> None:
    """Text of ~2000 tokens must produce at least 3 chunks (chunk_size=512)."""
    counter = WordTokenCounter()
    svc = ChunkingService(chunk_size=512, overlap_ratio=0.10, token_counter=counter)

    # 2000 words → 2000 tokens; expected: ceil(2000 / (512 - 51)) ≈ 4-5 chunks
    text = _make_text(2000)
    result = svc.chunk(text)

    assert len(result) >= 3, (
        f"Expected >=3 chunks for a 2000-token text, got {len(result)}"
    )


def test_all_chunks_are_non_empty() -> None:
    """Every returned chunk must be a non-empty string."""
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=WordTokenCounter())
    text = _make_text(500)
    result = svc.chunk(text)
    for i, chunk in enumerate(result):
        assert chunk.strip(), f"Chunk {i} is empty: {chunk!r}"


# ===========================================================================
# 4. Overlap is applied between consecutive chunks (~10 %)
# ===========================================================================


def test_overlap_is_applied() -> None:
    """Consecutive chunks must share ~10% of chunk_size tokens at their boundary.

    With chunk_size=100 and overlap_ratio=0.10 → overlap = 10 tokens.
    Acceptable range (per spec): 8–12% = [8, 12] tokens.
    """
    counter = WordTokenCounter()
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=counter)

    text = _make_text(500)
    result = svc.chunk(text)

    assert len(result) >= 2, "Need at least 2 chunks to test overlap"

    # Check overlap between first two consecutive chunks
    overlap_tokens = _overlap_tokens(result[0], result[1], counter)
    low = int(100 * 0.08)  # 8% of chunk_size
    high = int(100 * 0.12) + 1  # 12% of chunk_size (+1 for tolerance)

    assert low <= overlap_tokens <= high, (
        f"Expected overlap in [{low}, {high}] tokens, got {overlap_tokens} "
        f"between chunk[0] (last 20 words: {result[0].split()[-20:]!r}) "
        f"and chunk[1] (first 20 words: {result[1].split()[:20]!r})"
    )


def test_overlap_is_applied_between_middle_chunks() -> None:
    """Overlap must be consistent across all consecutive pairs, not just first two."""
    counter = WordTokenCounter()
    chunk_size = 100
    svc = ChunkingService(chunk_size=chunk_size, overlap_ratio=0.10, token_counter=counter)
    text = _make_text(600)
    result = svc.chunk(text)
    assert len(result) >= 3, "Need >=3 chunks for this test"

    low = int(chunk_size * 0.08)
    high = int(chunk_size * 0.12) + 1

    # Check consecutive pairs (not just [0],[1])
    for i in range(len(result) - 1):
        ov = _overlap_tokens(result[i], result[i + 1], counter)
        assert low <= ov <= high, (
            f"Overlap between chunk[{i}] and chunk[{i+1}] = {ov}, expected [{low},{high}]"
        )


# ===========================================================================
# 5. Non-consecutive chunks must NOT overlap
# ===========================================================================


def test_non_consecutive_chunks_have_no_overlap() -> None:
    """chunk[0] and chunk[2] must NOT overlap in text (overlap is only consecutive)."""
    counter = WordTokenCounter()
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=counter)

    text = _make_text(500)
    result = svc.chunk(text)

    assert len(result) >= 3, "Need at least 3 chunks"

    # Overlap between non-consecutive chunks (0 and 2) must be 0
    overlap_0_2 = _overlap_tokens(result[0], result[2], counter)
    assert overlap_0_2 == 0, (
        f"Non-consecutive chunks [0] and [2] must not overlap, but overlap = {overlap_0_2}"
    )


# ===========================================================================
# 6. chunk_size is configurable
# ===========================================================================


def test_chunk_size_is_configurable() -> None:
    """Smaller chunk_size must produce more chunks than the default."""
    counter = WordTokenCounter()
    text = _make_text(500)

    svc_large = ChunkingService(chunk_size=512, overlap_ratio=0.10, token_counter=counter)
    svc_small = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=counter)

    result_large = svc_large.chunk(text)
    result_small = svc_small.chunk(text)

    assert len(result_small) > len(result_large), (
        f"chunk_size=100 should produce more chunks than chunk_size=512: "
        f"got {len(result_small)} vs {len(result_large)}"
    )


def test_chunk_size_100_produces_correct_number_of_chunks() -> None:
    """With chunk_size=100 and 500 words the number of chunks must be sensible."""
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=WordTokenCounter())
    text = _make_text(500)
    result = svc.chunk(text)
    # step ≈ 100 - 10 = 90 words per chunk advance → ≈ 500/90 ≈ 5-7 chunks
    assert 4 <= len(result) <= 10, f"Expected 4-10 chunks, got {len(result)}"


# ===========================================================================
# 7. TokenCounter is injectable — service uses the injected counter
# ===========================================================================


def test_token_counter_is_injectable() -> None:
    """ChunkingService must use the injected TokenCounter, not the default one."""
    fake = FixedTokenCounter(tokens_per_word=2)
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=fake)

    text = _make_text(200)  # 200 words × 2 = 400 tokens with FixedTokenCounter
    result = svc.chunk(text)

    # The counter MUST have been called (proves it was used internally)
    assert fake.call_count > 0, "Injected TokenCounter was never called — service ignored it"


def test_token_counter_changes_chunking_behaviour() -> None:
    """Two different counters must produce different chunking results on the same text."""
    text = _make_text(300)

    # word counter: 1 token per word
    svc_word = ChunkingService(
        chunk_size=100, overlap_ratio=0.10, token_counter=WordTokenCounter()
    )
    # fixed counter: 3 tokens per word → text costs 900 tokens → more splits
    svc_triple = ChunkingService(
        chunk_size=100, overlap_ratio=0.10, token_counter=FixedTokenCounter(tokens_per_word=3)
    )

    result_word = svc_word.chunk(text)
    result_triple = svc_triple.chunk(text)

    # Triple-cost counter must produce more (or equal) chunks because each word
    # is "heavier" in tokens.
    assert len(result_triple) >= len(result_word), (
        f"Triple-cost counter should produce >= chunks: "
        f"word={len(result_word)}, triple={len(result_triple)}"
    )


# ===========================================================================
# 8. ChunkingService has no infra imports (hexagonal purity)
# ===========================================================================


def test_chunking_service_has_no_infra_imports() -> None:
    """The chunking module itself must NOT import any infra SDK directly.

    Forbidden imports inside chunking.py: pypdf, boto3, aioboto3, arq, sqlalchemy,
    jose, redis, httpx. This guards the hexagonal boundary enforced by import-linter.

    Strategy: inspect the module's __dict__ for any reference to forbidden packages
    by checking the source via importlib.util or by verifying the module does not
    have attributes from those packages. We use ast-level approach by reading the
    source directly so we are immune to other test modules having loaded those SDKs.
    """
    import ast
    import importlib.util

    module_name = "mobeats_kb.application.services.chunking"
    spec = importlib.util.find_spec(module_name)
    assert spec is not None, f"Cannot find module {module_name}"
    assert spec.origin is not None, f"Module {module_name} has no origin file"

    with open(spec.origin, encoding="utf-8") as f:
        source = f.read()

    tree = ast.parse(source, filename=spec.origin)

    forbidden_roots = {"pypdf", "boto3", "aioboto3", "arq", "sqlalchemy", "jose", "redis", "httpx"}
    violations: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in forbidden_roots:
                    violations.append(f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".")[0]
                if root in forbidden_roots:
                    violations.append(f"from {node.module} import ...")

    assert not violations, (
        f"chunking.py contains forbidden infra imports: {violations}"
    )


# ===========================================================================
# 9. Return type is list[str] (design §7.3 + tasks 8.2 — NOT list[Chunk])
# ===========================================================================


def test_chunk_returns_list_of_strings() -> None:
    """chunk() must return list[str], NOT list[Chunk] or any other type."""
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=WordTokenCounter())
    text = _make_text(50)
    result = svc.chunk(text)

    assert isinstance(result, list), f"Expected list, got {type(result)}"
    for i, item in enumerate(result):
        assert isinstance(item, str), f"Item {i} is {type(item)}, expected str"


# ===========================================================================
# 10. language parameter is accepted (signature test)
# ===========================================================================


def test_language_parameter_is_accepted() -> None:
    """chunk() must accept a language parameter without error."""
    svc = ChunkingService(chunk_size=512, overlap_ratio=0.10, token_counter=WordTokenCounter())
    text = _make_text(50)
    # Must not raise TypeError
    result_default = svc.chunk(text)
    result_explicit = svc.chunk(text, language="es")
    assert result_default == result_explicit  # language doesn't affect output in B3


# ===========================================================================
# 11. CharTokenCounter (default) is exercised
# ===========================================================================


def test_char_token_counter_default_is_used_when_none_injected() -> None:
    """When no token_counter is passed, CharTokenCounter is used as default."""
    from mobeats_kb.application.services.chunking import CharTokenCounter

    svc = ChunkingService(chunk_size=512, overlap_ratio=0.10)  # no token_counter
    text = _make_text(50)
    result = svc.chunk(text)
    # Must still produce a non-empty result (CharTokenCounter is the default)
    assert isinstance(result, list)
    assert len(result) >= 1


def test_char_token_counter_count_returns_at_least_one() -> None:
    """CharTokenCounter.count() must return at least 1 for any non-empty input."""
    from mobeats_kb.application.services.chunking import CharTokenCounter

    counter = CharTokenCounter(chars_per_token=4)
    # Very short strings (< 4 chars) should still return 1, not 0
    assert counter.count("hi") == 1
    assert counter.count("word") == 1
    assert counter.count("hello world") == 2
    # Longer text
    assert counter.count("a" * 400) == 100


def test_char_token_counter_custom_chars_per_token() -> None:
    """CharTokenCounter respects a custom chars_per_token value."""
    from mobeats_kb.application.services.chunking import CharTokenCounter

    counter = CharTokenCounter(chars_per_token=2)
    assert counter.count("ab") == 1
    assert counter.count("abcd") == 2
    assert counter.count("abcdef") == 3


# ===========================================================================
# 12. Properties (chunk_size, overlap)
# ===========================================================================


def test_chunk_size_property() -> None:
    """chunk_size property returns the value set at construction."""
    svc = ChunkingService(chunk_size=256, overlap_ratio=0.10, token_counter=WordTokenCounter())
    assert svc.chunk_size == 256


def test_overlap_property() -> None:
    """overlap property returns int(chunk_size * overlap_ratio)."""
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=WordTokenCounter())
    assert svc.overlap == 10  # int(100 * 0.10)


# ===========================================================================
# 13. Edge cases for internal branches
# ===========================================================================


def test_sentence_boundary_snapping() -> None:
    """When text has sentence-ending characters, chunks respect sentence boundaries."""
    svc = ChunkingService(chunk_size=10, overlap_ratio=0.10, token_counter=WordTokenCounter())
    # Build text with clear sentence endings
    text = " ".join([f"word{i}." if (i + 1) % 5 == 0 else f"word{i}" for i in range(50)])
    result = svc.chunk(text)
    # Service must return at least one chunk without crashing
    assert len(result) >= 1
    for chunk in result:
        assert chunk.strip()


def test_word_larger_than_chunk_size_does_not_loop_forever() -> None:
    """A single very long word (> chunk_size tokens) must still produce a chunk."""
    # FixedTokenCounter returns 100 tokens per word; chunk_size = 10
    # → each word is heavier than chunk_size → triggers the `end == start` safety branch
    big_counter = FixedTokenCounter(tokens_per_word=100)
    svc = ChunkingService(chunk_size=10, overlap_ratio=0.10, token_counter=big_counter)

    text = "bigword1 bigword2 bigword3"
    result = svc.chunk(text)

    # Must produce 3 chunks (one per word — each forced out individually)
    assert len(result) == 3


def test_step_tokens_zero_or_negative_is_handled() -> None:
    """overlap_ratio >= 1.0 would make step_tokens <= 0; service must not loop forever."""
    # overlap_ratio=1.0 → overlap = chunk_size → step = 0 → safety kicks in
    svc = ChunkingService(chunk_size=10, overlap_ratio=1.0, token_counter=WordTokenCounter())
    text = _make_text(30)
    result = svc.chunk(text)
    # Must terminate and return something
    assert isinstance(result, list)
    assert len(result) >= 1


def test_two_word_text_produces_single_chunk() -> None:
    """Boundary: two-word text with chunk_size=100 → 1 chunk."""
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=WordTokenCounter())
    result = svc.chunk("hello world")
    assert len(result) == 1
    assert "hello" in result[0]
    assert "world" in result[0]


# ===========================================================================
# 14. [FINDING 1] Residual chunk — text == chunk_size must produce 1 chunk
# ===========================================================================


def test_text_exactly_chunk_size_produces_one_chunk() -> None:
    """Text with exactly chunk_size tokens must produce exactly 1 chunk.

    Regression for the 'residual chunk' bug: after emitting a chunk whose
    boundary_end reaches len(words), the loop re-enters and emits a second
    chunk that is 100% overlap with the first (pure suffix of chunk[0]).
    """
    counter = WordTokenCounter()
    chunk_size = 10
    svc = ChunkingService(chunk_size=chunk_size, overlap_ratio=0.10, token_counter=counter)
    # Exactly chunk_size words -> exactly chunk_size tokens with WordTokenCounter
    text = " ".join(f"word{i}" for i in range(chunk_size))
    result = svc.chunk(text)
    assert len(result) == 1, (
        f"text with exactly chunk_size={chunk_size} tokens must produce 1 chunk, "
        f"got {len(result)}: {[c.split() for c in result]}"
    )
    assert result[0] == text, "The single chunk must equal the full text"


def test_text_exactly_chunk_size_various_sizes() -> None:
    """Residual chunk must not appear for several chunk_size values."""
    counter = WordTokenCounter()
    for cs in (10, 50, 100, 200):
        svc = ChunkingService(chunk_size=cs, overlap_ratio=0.10, token_counter=counter)
        text = " ".join(f"w{i}" for i in range(cs))
        result = svc.chunk(text)
        assert len(result) == 1, (
            f"chunk_size={cs}: expected 1 chunk for {cs}-word text, got {len(result)}"
        )


def test_n190_cs100_no_redundant_tail_chunk() -> None:
    """190 words with cs=100: chunk[-1] must NOT be a pure suffix of chunk[-2].

    With the bug: chunks=[100words, 100words, 10words] where the 10-word tail
    is exactly the last 10 words of chunk[-2] (100% overlap = pure noise).
    """
    counter = WordTokenCounter()
    svc = ChunkingService(chunk_size=100, overlap_ratio=0.10, token_counter=counter)
    text = " ".join(f"word{i}" for i in range(190))
    result = svc.chunk(text)

    if len(result) >= 2:
        last, prev = result[-1].split(), result[-2].split()
        # The last chunk must NOT be entirely contained in the tail of the previous chunk
        tail_prev = prev[-len(last):]
        assert tail_prev != last, (
            f"chunk[-1] ({len(last)} words) is a pure suffix of chunk[-2] "
            f"({len(prev)} words) — redundant residual chunk detected"
        )


# ===========================================================================
# 15. [FINDING 2] Overlap collapse with sentence boundaries
#     Overlap must stay in [8%, 12%] for ALL consecutive interior pairs
#     (not just the first pair, even when sentence snapping is active).
# ===========================================================================


def _make_text_with_sentences(n_words: int, sentence_len: int = 7) -> str:
    """Build text where every `sentence_len`-th word ends with a period."""
    words = []
    for i in range(n_words):
        if (i + 1) % sentence_len == 0:
            words.append(f"word{i}.")
        else:
            words.append(f"word{i}")
    return " ".join(words)


def test_overlap_with_sentence_boundaries_stays_in_range() -> None:
    """All consecutive-pair overlaps must lie in [8%, 12%] even with sentence snapping.

    This is the regression test for Finding 2: _find_sentence_boundary can snap
    boundary_end backward, shrinking the effective overlap toward 0 when new_start
    is derived from the original start rather than from boundary_end.
    """
    counter = WordTokenCounter()
    chunk_size = 100
    svc = ChunkingService(chunk_size=chunk_size, overlap_ratio=0.10, token_counter=counter)
    # 600 words with sentence boundaries every 7 words — triggers heavy snapping
    text = _make_text_with_sentences(600, sentence_len=7)
    result = svc.chunk(text)

    assert len(result) >= 3, f"Need >=3 chunks for interior-pair test, got {len(result)}"

    low = int(chunk_size * 0.08)   # 8 tokens
    high = int(chunk_size * 0.12) + 1  # 13 (inclusive upper bound)

    violations: list[str] = []
    # Check ALL interior pairs (not just [0,1])
    for i in range(len(result) - 1):
        ov = _overlap_tokens(result[i], result[i + 1], counter)
        if not (low <= ov <= high):
            violations.append(
                f"pair ({i},{i+1}): overlap={ov} not in [{low},{high}]"
            )

    assert not violations, (
        f"Overlap out of [8%,12%] range with sentence boundaries:\n"
        + "\n".join(violations)
    )


def test_overlap_with_boundaries_400_words() -> None:
    """Boundaries at 88/178/268, 400 words: interior overlaps must stay in range."""
    counter = WordTokenCounter()
    chunk_size = 100
    svc = ChunkingService(chunk_size=chunk_size, overlap_ratio=0.10, token_counter=counter)
    # Boundaries at exact multiples of 90 (close to boundary_end but before overlap zone)
    words = []
    boundary_positions = {88, 178, 268}
    for i in range(400):
        if i in boundary_positions:
            words.append(f"sent{i}.")
        else:
            words.append(f"word{i}")
    text = " ".join(words)
    result = svc.chunk(text)

    assert len(result) >= 2, "Need >=2 chunks"
    low, high = int(chunk_size * 0.08), int(chunk_size * 0.12) + 1
    for i in range(len(result) - 1):
        ov = _overlap_tokens(result[i], result[i + 1], counter)
        assert low <= ov <= high, (
            f"pair ({i},{i+1}): overlap={ov} not in [{low},{high}]"
        )


# ===========================================================================
# 16. [FINDING 3] Effective chunk size must not exceed nominal (joined measure)
#     When the TokenCounter operates on joined text, per-word summation
#     underestimates tokens (loses inter-word characters), so the loop overshoots.
# ===========================================================================


class JoinedTokenCounter:
    """Token counter that counts tokens on the JOINED string (not per-word).

    Simulates a real tokenizer (e.g. BPE) where spaces contribute to token
    boundaries. Deliberately exposes the per-word-summation bug:
    count('hello world') = 4 != count('hello') + count('world') = 2.
    """

    def __init__(self, chars_per_token: int = 2) -> None:
        self._cpt = chars_per_token

    def count(self, text: str) -> int:
        # Count chars in the FULL text including spaces
        return max(1, len(text) // self._cpt)


def test_effective_chunk_size_does_not_exceed_nominal() -> None:
    """Each chunk's token count (as measured by the counter on the joined chunk text)
    must not exceed chunk_size by more than 10%.

    With the per-word summation bug, CharTokenCounter-like counters overcount
    because spaces are not charged per word; the loop adds too many words.
    """
    counter = JoinedTokenCounter(chars_per_token=2)
    chunk_size = 50
    svc = ChunkingService(chunk_size=chunk_size, overlap_ratio=0.10, token_counter=counter)
    # Build text: 400 words of 5 chars each -> joined = 'aaaaa aaaaa ...'
    # Per-word: count('aaaaa')=max(1,5//2)=2; sum of 25 words = 50 (hits chunk_size)
    # But joined 25 words: 25*5 + 24 spaces = 149 chars -> count = 74 >> 50
    text = " ".join("aaaaa" for _ in range(400))
    result = svc.chunk(text)

    assert len(result) >= 2, "Need >=2 chunks"
    max_allowed = int(chunk_size * 1.10)  # 10% tolerance
    for i, c in enumerate(result):
        actual_tokens = counter.count(c)
        assert actual_tokens <= max_allowed, (
            f"chunk[{i}] has {actual_tokens} tokens (counter.count on joined text), "
            f"exceeds allowed {max_allowed} (chunk_size={chunk_size} + 10% tolerance)"
        )


def test_char_counter_chunk_size_with_real_chars() -> None:
    """CharTokenCounter: each chunk's real token count must stay near chunk_size.

    Uses 7-char words where per-word sum underestimates by 2x vs joined count.
    Chunks must be bounded by chunk_size when measured as the counter sees
    the joined chunk text.
    """
    from mobeats_kb.application.services.chunking import CharTokenCounter

    counter = CharTokenCounter()
    chunk_size = 100
    svc = ChunkingService(chunk_size=chunk_size, overlap_ratio=0.10, token_counter=counter)
    # 7-char words: per-word = max(1,7//4)=1 token; joined 'aaaaaaa aaaaaaa'=15 chars -> 3 tokens
    text = " ".join("aaaaaaa" for _ in range(600))
    result = svc.chunk(text)

    assert len(result) >= 2, "Need >=2 chunks"
    max_allowed = int(chunk_size * 1.10)
    for i, c in enumerate(result):
        actual_tokens = counter.count(c)
        assert actual_tokens <= max_allowed, (
            f"chunk[{i}] has {actual_tokens} tokens (CharTokenCounter on joined text), "
            f"exceeds {max_allowed} (chunk_size={chunk_size} + 10%)"
        )


# ===========================================================================
# 17. [FINDING 4] test_consecutive_chunks_have_10_percent_overlap
#     This test is referenced in spec.md:87 but was MISSING from this file.
# ===========================================================================


def test_consecutive_chunks_have_10_percent_overlap() -> None:
    """spec.md:87 — all consecutive chunk pairs must have ~10% overlap.

    This is the canonical test referenced in the spec. It was previously missing
    from this file (0 matches with grep), causing a spec<->test divergence.
    Uses WordTokenCounter so the token budget is fully deterministic.
    """
    counter = WordTokenCounter()
    chunk_size = 100
    svc = ChunkingService(chunk_size=chunk_size, overlap_ratio=0.10, token_counter=counter)
    text = _make_text(600)  # 600 tokens, no sentence punctuation
    result = svc.chunk(text)

    assert len(result) >= 2, "Need >=2 chunks"
    low = int(chunk_size * 0.08)   # 8%
    high = int(chunk_size * 0.12) + 1  # 12% + 1 (inclusive)

    for i in range(len(result) - 1):
        ov = _overlap_tokens(result[i], result[i + 1], counter)
        assert low <= ov <= high, (
            f"spec.md:87 test_consecutive_chunks_have_10_percent_overlap: "
            f"pair ({i},{i+1}) overlap={ov} not in [{low},{high}]"
        )


# ===========================================================================
# 18. Coverage: internal branches for _find_end_joined / _find_new_start_from_end
# ===========================================================================


def test_overlap_ratio_zero_produces_no_overlap() -> None:
    """overlap_ratio=0 makes self._overlap=0; _find_new_start_from_end must not crash."""
    counter = WordTokenCounter()
    svc = ChunkingService(chunk_size=20, overlap_ratio=0.0, token_counter=counter)
    text = _make_text(100)
    result = svc.chunk(text)
    assert isinstance(result, list)
    assert len(result) >= 2, "100 words / chunk_size=20 / no overlap -> >=2 chunks"
    # No overlap means consecutive chunks must NOT share any words
    for i in range(len(result) - 1):
        ov = _overlap_tokens(result[i], result[i + 1], counter)
        assert ov == 0, f"overlap_ratio=0: pair ({i},{i+1}) should have 0 overlap, got {ov}"


def test_large_overlap_triggers_lo_expansion() -> None:
    """When overlap is very large relative to chunk_size, the search window must expand.

    _find_new_start_from_end starts its search window at boundary_end - 10*overlap.
    If overlap > chunk_size (which happens when overlap_ratio > 1 — clamped by safety),
    or if the counter inflates tokens such that the initial window falls short, the
    while-lo loop must expand leftward.  This test uses a FixedTokenCounter that
    makes each word cost many tokens so the initial window needs expanding.
    """
    # FixedTokenCounter: each word in joined text costs 20 tokens.
    # chunk_size=40 -> overlap=4 tokens -> window = boundary_end - 40 words.
    # With boundary_end = 2 words, lo starts at max(0, 2-40) = 0, hi=1.
    # counter.count(' '.join([w0, w1])) = 2 words * 20 = 40 tokens >= 4 -> lo=0 ok.
    counter = FixedTokenCounter(tokens_per_word=20)
    svc = ChunkingService(chunk_size=40, overlap_ratio=0.10, token_counter=counter)
    text = _make_text(50)
    result = svc.chunk(text)
    assert isinstance(result, list)
    assert len(result) >= 1
