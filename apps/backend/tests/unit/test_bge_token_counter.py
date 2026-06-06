"""Unit tests for BgeTokenCounter (B4.6 — Fase 5.1 RED -> 5.2 GREEN).

Spec: chunking-bge-tokenizer
Design: §6/§7 (D6) — BgeTokenCounter in infrastructure/tokenizers/, implements
        Protocol TokenCounter from application/services/chunking.py.

These tests exercise:
- Protocol satisfaction (structural typing, isinstance check)
- count() returns a positive int for non-empty text
- count() handles empty string without raising
- count() differs from CharTokenCounter (justifies D6)
- BPE subword tokenisation (technical terms, multilingual)
- Tokenizer is loaded once in __init__ (not per call)
- Multiple calls to count() do not reload the tokenizer

Note on network: the tokenizer.json for BAAI/bge-m3 is downloaded from
HuggingFace Hub on first use and cached in HF_HOME. If there is no network
access in the environment these tests will fail with a network error — in that
case mark them xfail/skip externally. The tests are written to run green when
the cache is warm (normal CI with pre-pulled HF cache).
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from mobeats_kb.application.services.chunking import CharTokenCounter, TokenCounter
from mobeats_kb.infrastructure.tokenizers.bge_token_counter import BgeTokenCounter


# ===========================================================================
# 1. Protocol conformance
# ===========================================================================


class TestBgeTokenCounterProtocol:
    def test_bge_counter_satisfies_token_counter_protocol(self) -> None:
        """BgeTokenCounter must satisfy the TokenCounter Protocol (isinstance check).

        Spec: bge-token-counter-implementa-protocol §Scenario: BgeTokenCounter satisface el Protocol TokenCounter
        """
        counter = BgeTokenCounter()
        assert isinstance(counter, TokenCounter)


# ===========================================================================
# 2. Basic counting behaviour
# ===========================================================================


class TestBgeTokenCounterCounting:
    def test_bge_counter_returns_positive_int_for_nonempty_text(self) -> None:
        """count() must return a positive int for a non-empty string.

        Spec: bge-token-counter-implementa-protocol §Scenario: count() retorna un entero positivo para texto no vacío
        """
        counter = BgeTokenCounter()
        result = counter.count("Hello world this is a test sentence")
        assert isinstance(result, int)
        assert result > 0

    def test_bge_counter_handles_empty_string(self) -> None:
        """count() must not raise for empty string; result >= 0.

        Spec: bge-token-counter-implementa-protocol §Scenario: count() retorna 0 o 1 para texto vacío
        """
        counter = BgeTokenCounter()
        result = counter.count("")
        assert isinstance(result, int)
        assert result >= 0


# ===========================================================================
# 3. BPE divergence from CharTokenCounter
# ===========================================================================


class TestBgeTokenCounterDivergence:
    def test_bge_counter_count_differs_from_char_proxy(self) -> None:
        """BgeTokenCounter must differ from CharTokenCounter for the same text.

        Justifies D6: the char proxy (~4 chars/token) is an approximation;
        the real BGE-m3 tokenizer produces a different (more accurate) count.

        Spec: bge-token-counter-diverge-del-proxy-char §Scenario: BgeTokenCounter difiere del proxy CharTokenCounter en texto representativo
        """
        # Use a long technical text that will expose the difference between
        # a character proxy (4 chars/token) and a real BPE tokenizer.
        text = (
            "The BgeTokenCounter uses the BAAI/bge-m3 tokenizer which applies "
            "byte-pair encoding to tokenize text. Unlike the CharTokenCounter proxy "
            "which approximates tokens as characters divided by four, the real tokenizer "
            "correctly handles subword units, multilingual characters, and technical terms. "
            "This makes a measurable difference in token counts for representative texts. "
            "For example: hyperparametrization, microarchitecture, anthropomorphization, "
            "supercalifragilisticexpialidocious, electromagnetic, pseudorandomness."
        )
        bge_count = BgeTokenCounter().count(text)
        char_count = CharTokenCounter().count(text)
        # The counts must differ — any difference (positive or negative) confirms D6.
        assert bge_count != char_count, (
            f"Expected BgeTokenCounter ({bge_count}) to differ from "
            f"CharTokenCounter ({char_count}) for technical text"
        )

    def test_bge_counter_handles_bpe_subword_tokens(self) -> None:
        """BgeTokenCounter correctly tokenizes BPE subword-heavy text.

        Technical terms and multilingual text cause the char proxy to produce
        a different (usually underestimated) count vs. the real BPE tokenizer.

        Spec: bge-token-counter-diverge-del-proxy-char §Scenario: BgeTokenCounter cuenta subcadenas de alto-BPE correctamente
        """
        # Technical + multilingual text where BPE tokeniser splits into more subwords
        # than a naive char/4 proxy would predict.
        text = "tokenización BPE: supercalifragilisticexpialidocious, überraschung, привет"
        counter = BgeTokenCounter()
        result = counter.count(text)
        # We know this text has multiple subword splits; the count must be > 1.
        # We do not assert an exact value (model updates may shift the exact count)
        # but we do assert it is a positive integer reflecting BPE structure.
        assert isinstance(result, int)
        assert result > 1


# ===========================================================================
# 4. Single load — tokenizer cargado una sola vez en __init__
# ===========================================================================


class TestBgeTokenCounterSingleLoad:
    def test_bge_counter_tokenizer_loaded_once_at_init(self) -> None:
        """The tokenizer object must be stored as self._tok and not None after __init__.

        Spec: tokenizer-carga-una-sola-vez §Scenario: el tokenizer se inicializa una sola vez en __init__
        """
        counter = BgeTokenCounter()
        # The internal tokenizer must be set after construction.
        assert counter._tok is not None
        # Calling count() multiple times must reuse the same object.
        tok_before = counter._tok
        counter.count("hello")
        counter.count("world")
        assert counter._tok is tok_before, (
            "counter._tok changed between calls — tokenizer was reloaded"
        )

    def test_bge_counter_count_does_not_reload_tokenizer(self) -> None:
        """Calling count() ten times must not reload the tokenizer (1 load only).

        We spy on tokenizers.Tokenizer.from_pretrained to count how many times
        it is invoked over the lifetime of the BgeTokenCounter instance.

        Spec: tokenizer-carga-una-sola-vez §Scenario: múltiples llamadas a count() no recargan el tokenizer
        """
        import tokenizers as _tokenizers_mod

        original_from_pretrained = _tokenizers_mod.Tokenizer.from_pretrained
        call_count: list[int] = [0]

        def counting_from_pretrained(*args: object, **kwargs: object) -> object:
            call_count[0] += 1
            return original_from_pretrained(*args, **kwargs)

        with patch.object(
            _tokenizers_mod.Tokenizer,
            "from_pretrained",
            side_effect=counting_from_pretrained,
        ):
            counter = BgeTokenCounter()  # 1 load expected here
            for _ in range(10):
                counter.count("sample text for counting test")

        assert call_count[0] == 1, (
            f"Expected from_pretrained to be called exactly once, got {call_count[0]}"
        )
