"""Unit tests for ChunkingService with BgeTokenCounter injection (B4.6 — Fase 5.1 RED -> 5.2 GREEN).

Spec: chunking-bge-tokenizer
Design: §6/§7 (D6) — BgeTokenCounter injected into ChunkingService via constructor.
        chunking.py is NOT modified (the Protocol TokenCounter stays pure).

Tests:
- ChunkingService accepts BgeTokenCounter without modifying chunking.py
- No chunk produced exceeds 512 real BGE-m3 tokens
- Default (no token_counter) still uses CharTokenCounter (regression B3)

Note on text fixtures: we generate texts by repeating tokens in a way that
BgeTokenCounter will count them consistently. The easiest approach is to
repeat a single short word (e.g. "word") many times — BPE encodes common
single-syllable words as a single token, so N repetitions of "word " tend to
produce N tokens. We never assume the exact count without verifying it at
runtime: the 512-exact-token text is built once, at session scope, by the
``bge_512_exact_text`` fixture (tests/unit/conftest.py), which binary-searches
the repetition count and asserts it lands on exactly 512 — if the pinned
tokenizer ever produced something else, that fixture fails loudly instead of
this module silently skipping the boundary test.

Perf note: ``bge_token_counter`` (same conftest) is a single session-scoped
BgeTokenCounter shared by every test in this module, since none of them test
tokenizer LOADING/ROUTING (those live in test_bge_token_counter.py and keep
constructing their own instances).
"""

from __future__ import annotations

from mobeats_kb.application.services.chunking import CharTokenCounter, ChunkingService
from mobeats_kb.infrastructure.tokenizers.bge_token_counter import BgeTokenCounter

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_text_with_approx_tokens(n: int, word: str = "word") -> str:
    """Build a text with approximately n BGE-m3 tokens.

    Uses a common English word that BGE-m3 encodes as 1 token each.
    Returns a string of n repetitions joined by spaces.
    """
    return " ".join([word] * n)


# ===========================================================================
# 1. Injection — ChunkingService accepts BgeTokenCounter
# ===========================================================================


class TestChunkingServiceAcceptsBgeTokenCounter:
    def test_chunking_service_accepts_bge_token_counter(
        self, bge_token_counter: BgeTokenCounter
    ) -> None:
        """ChunkingService must accept a BgeTokenCounter via the token_counter param.

        The internal _counter attribute must be the exact instance passed in.
        chunking.py is NOT modified — this exercises the existing injectable constructor.

        Spec: chunking-service-inyecta-bge-token-counter §Scenario: ChunkingService acepta BgeTokenCounter sin modificar chunking.py
        """
        service = ChunkingService(chunk_size=512, token_counter=bge_token_counter)
        # The service must store the injected counter.
        assert service._counter is bge_token_counter


# ===========================================================================
# 2. 512-token boundary — no chunk exceeds 512 real tokens
# ===========================================================================


class TestChunkingServiceBgeTokenLimit:
    def test_chunking_service_bge_no_chunk_exceeds_512_real_tokens(
        self, bge_token_counter: BgeTokenCounter
    ) -> None:
        """Every chunk produced must have <= 512 real BGE-m3 tokens.

        Spec: chunking-service-inyecta-bge-token-counter §Scenario: ningún chunk excede 512 tokens BGE-m3 reales
        """
        service = ChunkingService(chunk_size=512, token_counter=bge_token_counter)

        # Build a text with ~1500 single-word tokens.  BGE-m3 encodes "word" as
        # one token, so 1500 repetitions should produce ~3 chunks.
        text = _build_text_with_approx_tokens(1500)
        chunks = service.chunk(text)

        assert len(chunks) >= 2, "Expected at least 2 chunks for ~1500-token text"

        for i, chunk in enumerate(chunks):
            token_count = bge_token_counter.count(chunk)
            assert token_count <= 512, f"Chunk {i} has {token_count} tokens — exceeds limit of 512"

    def test_chunking_service_bge_exact_512_tokens_is_single_chunk(
        self, bge_token_counter: BgeTokenCounter, bge_512_exact_text: str
    ) -> None:
        """Text of exactly 512 BGE-m3 tokens must produce exactly one chunk.

        ``bge_512_exact_text`` (session fixture, tests/unit/conftest.py) already
        guarantees exactly 512 real tokens — if the pinned tokenizer could not
        produce that, the fixture itself fails loudly instead of this test
        silently skipping.

        Spec: chunking-service-inyecta-bge-token-counter §Scenario: texto de exactamente 512 tokens reales produce un único chunk
        """
        service = ChunkingService(chunk_size=512, token_counter=bge_token_counter)
        chunks = service.chunk(bge_512_exact_text)
        assert len(chunks) == 1, f"Expected 1 chunk for 512-token text, got {len(chunks)}"

    def test_chunking_service_bge_513_tokens_splits_into_two_chunks(
        self, bge_token_counter: BgeTokenCounter
    ) -> None:
        """Text of 513 BGE-m3 tokens must split into at least 2 chunks, first <= 512.

        Spec: chunking-service-inyecta-bge-token-counter §Scenario: texto de 513 tokens reales produce dos chunks
        """
        service = ChunkingService(chunk_size=512, token_counter=bge_token_counter)

        # Build a text that has 513 tokens (just over the limit).
        text = _build_text_with_approx_tokens(513)
        actual_tokens = bge_token_counter.count(text)

        chunks = service.chunk(text)

        # With 10% overlap (default), a 513-token text must produce >= 2 chunks.
        assert len(chunks) >= 2, (
            f"Expected >= 2 chunks for {actual_tokens}-token text, got {len(chunks)}"
        )

        # The first chunk must not exceed 512 tokens.
        first_count = bge_token_counter.count(chunks[0])
        assert first_count <= 512, f"First chunk has {first_count} tokens — exceeds limit of 512"


# ===========================================================================
# 3. Regression B3 — default counter is CharTokenCounter
# ===========================================================================


class TestChunkingServiceDefaultRegression:
    def test_chunking_service_default_uses_char_token_counter(self) -> None:
        """ChunkingService() without token_counter must use CharTokenCounter (B3 regression).

        Spec: regresion-b3-char-token-counter-default §Scenario: ChunkingService sin token_counter usa CharTokenCounter por defecto
        """
        service = ChunkingService()
        assert isinstance(service._counter, CharTokenCounter), (
            f"Expected CharTokenCounter by default, got {type(service._counter)}"
        )

    def test_char_token_counter_unchanged_behavior(self) -> None:
        """CharTokenCounter(chars_per_token=4).count('abcd') must return 1 (B3 regression).

        Spec: regresion-b3-char-token-counter-default §Scenario: CharTokenCounter sigue funcionando con su comportamiento aproximado
        """
        counter = CharTokenCounter(chars_per_token=4)
        result = counter.count("abcd")
        assert result == 1, f"Expected 1 token for 'abcd' with chars_per_token=4, got {result}"
