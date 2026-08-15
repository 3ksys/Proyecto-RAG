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
- Local-path routing: an existing file path loads via from_file, a hub id
  still loads via from_pretrained (sources-debt-paydown C2, design.md D9)

Note on network: the tokenizer.json for BAAI/bge-m3 is downloaded from
HuggingFace Hub on first use and cached in HF_HOME. If there is no network
access in the environment these tests will fail with a network error — in that
case mark them xfail/skip externally. The tests are written to run green when
the cache is warm (normal CI with pre-pulled HF cache). The local-path routing
tests below use `huggingface_hub.hf_hub_download` to obtain the SAME cached
file (not a separately vendored fixture) and so share this same dependency.

Perf note: the ``bge_token_counter`` fixture (tests/unit/conftest.py) is a
single session-scoped BgeTokenCounter shared by the Protocol/Counting/
Divergence tests below, since they only USE the tokenizer to count text.
``TestBgeTokenCounterSingleLoad``, ``TestBgeTokenCounterLocalPathRouting`` and
``TestBgeTokenCounterBranchLogging`` verify tokenizer LOADING/ROUTING/LOGGING
itself, so they deliberately keep constructing their own instance — sharing
would make them pass regardless of whether that behaviour still holds.
"""

from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import patch

import pytest

from mobeats_kb.application.services.chunking import CharTokenCounter, TokenCounter
from mobeats_kb.infrastructure.tokenizers.bge_token_counter import BgeTokenCounter

# ===========================================================================
# 1. Protocol conformance
# ===========================================================================


class TestBgeTokenCounterProtocol:
    def test_bge_counter_satisfies_token_counter_protocol(
        self, bge_token_counter: BgeTokenCounter
    ) -> None:
        """BgeTokenCounter must satisfy the TokenCounter Protocol (isinstance check).

        Spec: bge-token-counter-implementa-protocol §Scenario: BgeTokenCounter satisface el Protocol TokenCounter
        """
        assert isinstance(bge_token_counter, TokenCounter)


# ===========================================================================
# 2. Basic counting behaviour
# ===========================================================================


class TestBgeTokenCounterCounting:
    def test_bge_counter_returns_positive_int_for_nonempty_text(
        self, bge_token_counter: BgeTokenCounter
    ) -> None:
        """count() must return a positive int for a non-empty string.

        Spec: bge-token-counter-implementa-protocol §Scenario: count() retorna un entero positivo para texto no vacío
        """
        result = bge_token_counter.count("Hello world this is a test sentence")
        assert isinstance(result, int)
        assert result > 0

    def test_bge_counter_handles_empty_string(self, bge_token_counter: BgeTokenCounter) -> None:
        """count() must not raise for empty string; result >= 0.

        Spec: bge-token-counter-implementa-protocol §Scenario: count() retorna 0 o 1 para texto vacío
        """
        result = bge_token_counter.count("")
        assert isinstance(result, int)
        assert result >= 0


# ===========================================================================
# 3. BPE divergence from CharTokenCounter
# ===========================================================================


class TestBgeTokenCounterDivergence:
    def test_bge_counter_count_differs_from_char_proxy(
        self, bge_token_counter: BgeTokenCounter
    ) -> None:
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
        bge_count = bge_token_counter.count(text)
        char_count = CharTokenCounter().count(text)
        # The counts must differ — any difference (positive or negative) confirms D6.
        assert bge_count != char_count, (
            f"Expected BgeTokenCounter ({bge_count}) to differ from "
            f"CharTokenCounter ({char_count}) for technical text"
        )

    def test_bge_counter_handles_bpe_subword_tokens(
        self, bge_token_counter: BgeTokenCounter
    ) -> None:
        """BgeTokenCounter correctly tokenizes BPE subword-heavy text.

        Technical terms and multilingual text cause the char proxy to produce
        a different (usually underestimated) count vs. the real BPE tokenizer.

        Spec: bge-token-counter-diverge-del-proxy-char §Scenario: BgeTokenCounter cuenta subcadenas de alto-BPE correctamente
        """
        # Technical + multilingual text where BPE tokeniser splits into more subwords
        # than a naive char/4 proxy would predict.
        text = "tokenización BPE: supercalifragilisticexpialidocious, überraschung, привет"
        result = bge_token_counter.count(text)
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


# ===========================================================================
# 5. Local-path routing (sources-debt-paydown C2, design.md D9/D-latent) —
#    the constructor's docstring has always claimed "local path to the
#    tokenizer.json" is accepted, but until this fix only from_pretrained
#    (hub-id-only) was ever called, so passing a real path failed at runtime.
# ===========================================================================


class TestBgeTokenCounterLocalPathRouting:
    def test_bge_counter_with_existing_file_path_loads_via_from_file(self) -> None:
        """A tokenizer_path_or_id that resolves to an existing file must load via
        Tokenizer.from_file, not from_pretrained, and the resulting counter must
        actually work (this is the production-image path: KB_BGE_TOKENIZER_PATH
        baked in at build time, zero outbound network at load time).

        Spec: chunking-bge-tokenizer-loads-without-outbound-network
        """
        from huggingface_hub import hf_hub_download

        # Same file the hub-id default resolves to — obtained through the local
        # HF cache (or downloaded once), never re-uploaded/vendored by this test.
        local_path = hf_hub_download(repo_id="BAAI/bge-m3", filename="tokenizer.json")
        assert Path(local_path).is_file()

        counter = BgeTokenCounter(local_path)
        result = counter.count("hello world")
        assert isinstance(result, int)
        assert result > 0

    def test_bge_counter_with_existing_file_path_calls_from_file_not_from_pretrained(
        self,
    ) -> None:
        """Spies on both classmethods to prove the ROUTING decision, not merely the
        outcome — this is the test that fails today: :61 calls from_pretrained
        unconditionally regardless of tokenizer_path_or_id.
        """
        import tokenizers as _tokenizers_mod
        from huggingface_hub import hf_hub_download

        local_path = hf_hub_download(repo_id="BAAI/bge-m3", filename="tokenizer.json")

        original_from_file = _tokenizers_mod.Tokenizer.from_file
        original_from_pretrained = _tokenizers_mod.Tokenizer.from_pretrained
        from_file_calls: list[object] = []
        from_pretrained_calls: list[object] = []

        def spy_from_file(*args: object, **kwargs: object) -> object:
            from_file_calls.append((args, kwargs))
            return original_from_file(*args, **kwargs)

        def spy_from_pretrained(*args: object, **kwargs: object) -> object:
            from_pretrained_calls.append((args, kwargs))
            return original_from_pretrained(*args, **kwargs)

        with (
            patch.object(_tokenizers_mod.Tokenizer, "from_file", side_effect=spy_from_file),
            patch.object(
                _tokenizers_mod.Tokenizer, "from_pretrained", side_effect=spy_from_pretrained
            ),
        ):
            BgeTokenCounter(local_path)

        assert len(from_file_calls) == 1, (
            f"Expected from_file called exactly once, got {len(from_file_calls)}"
        )
        assert len(from_pretrained_calls) == 0, (
            "from_pretrained must NOT be called when tokenizer_path_or_id is an existing local file"
        )

    def test_bge_counter_with_hub_id_still_calls_from_pretrained_not_from_file(self) -> None:
        """A hub-id string (the dev/test default) must keep routing to
        from_pretrained — the local-path fix must not regress the existing,
        unchanged default behaviour.
        """
        import tokenizers as _tokenizers_mod

        original_from_file = _tokenizers_mod.Tokenizer.from_file
        original_from_pretrained = _tokenizers_mod.Tokenizer.from_pretrained
        from_file_calls: list[object] = []
        from_pretrained_calls: list[object] = []

        def spy_from_file(*args: object, **kwargs: object) -> object:
            from_file_calls.append((args, kwargs))
            return original_from_file(*args, **kwargs)

        def spy_from_pretrained(*args: object, **kwargs: object) -> object:
            from_pretrained_calls.append((args, kwargs))
            return original_from_pretrained(*args, **kwargs)

        with (
            patch.object(_tokenizers_mod.Tokenizer, "from_file", side_effect=spy_from_file),
            patch.object(
                _tokenizers_mod.Tokenizer, "from_pretrained", side_effect=spy_from_pretrained
            ),
        ):
            BgeTokenCounter("BAAI/bge-m3")

        assert len(from_pretrained_calls) == 1, (
            f"Expected from_pretrained called exactly once, got {len(from_pretrained_calls)}"
        )
        assert len(from_file_calls) == 0, (
            "from_file must NOT be called for a hub-id string that is not an existing local path"
        )


# ===========================================================================
# 5. RESIL-005 (review correction): the branch actually taken (from_file vs
#    from_pretrained) MUST be observable at runtime — otherwise a Dockerfile
#    COPY that misses the baked-in tokenizer.json silently falls back to the
#    network with no error and no log, defeating C2's whole point.
# ===========================================================================


class TestBgeTokenCounterBranchLogging:
    def test_local_path_routing_logs_the_from_file_branch(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        from huggingface_hub import hf_hub_download

        local_path = hf_hub_download(repo_id="BAAI/bge-m3", filename="tokenizer.json")

        with caplog.at_level(
            logging.INFO, logger="mobeats_kb.infrastructure.tokenizers.bge_token_counter"
        ):
            BgeTokenCounter(local_path)

        messages = [record.getMessage() for record in caplog.records]
        assert any("from_file" in m and "zero" in m.lower() for m in messages), (
            f"Expected a from_file branch log line, got: {messages}"
        )

    def test_hub_id_routing_logs_the_from_pretrained_branch(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(
            logging.INFO, logger="mobeats_kb.infrastructure.tokenizers.bge_token_counter"
        ):
            BgeTokenCounter("BAAI/bge-m3")

        messages = [record.getMessage() for record in caplog.records]
        assert any("from_pretrained" in m for m in messages), (
            f"Expected a from_pretrained branch log line, got: {messages}"
        )
