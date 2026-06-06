"""BgeTokenCounter — real BGE-m3 tokenizer implementation of the TokenCounter Protocol.

Design: §6/§7 (D6) — B4.6 (chunking-bge-tokenizer capability)
ADR-025: BgeTokenCounter in infrastructure/tokenizers/ (NOT in application/).

Key decisions (from design.md):
- Uses `tokenizers` (HuggingFace, Rust-backed, standalone) — NOT `transformers`.
- Loads the tokenizer ONCE in __init__ via Tokenizer.from_pretrained("BAAI/bge-m3").
- count() returns len(encode(text).ids) — the real BPE token count for BGE-m3.
- Satisfies the TokenCounter Protocol (structural typing / runtime_checkable).
- Injected into ChunkingService from the composition root — chunking.py is unchanged.

The `tokenizers` import is confined to this module by import-linter (forbidden_modules).
Domain/application/ports remain pure (they depend only on the Protocol, not this class).

Network / cache:
  The tokenizer.json is fetched from HuggingFace Hub on first use and cached in
  ~/.cache/huggingface/hub (or HF_HOME if set). In production images the cache
  is pre-populated at build time to eliminate runtime network dependency.
"""

from __future__ import annotations

# `tokenizers` is a HuggingFace dependency confined to infrastructure by import-linter.
# The local import pattern is NOT used here (it would hide the dependency from linting);
# instead the module-level import is correct — import-linter enforces the boundary at
# the file level, not the call site level. The design.md §7 code snippet used a local
# import for illustration only; the authoritative rule is confinement to this module.
import tokenizers as _tok_lib


class BgeTokenCounter:
    """Real BGE-m3 tokenizer implementation of the TokenCounter Protocol.

    Loads the tokenizer once in __init__ and reuses it for all count() calls.
    This is the B4 replacement for CharTokenCounter (which approximates
    tokens as chars / 4). BgeTokenCounter produces the *actual* BPE token count
    that BGE-m3 will see, ensuring the 512-token chunk limit is respected.

    Usage::

        from mobeats_kb.infrastructure.tokenizers.bge_token_counter import BgeTokenCounter
        from mobeats_kb.application.services.chunking import ChunkingService

        chunking = ChunkingService(chunk_size=512, token_counter=BgeTokenCounter())

    The class satisfies the ``TokenCounter`` Protocol from
    ``mobeats_kb.application.services.chunking`` via duck typing.
    """

    def __init__(self, tokenizer_path_or_id: str = "BAAI/bge-m3") -> None:
        """Load the BGE-m3 tokenizer from HuggingFace Hub (or local cache).

        Args:
            tokenizer_path_or_id: HuggingFace Hub model ID or local path to
                the tokenizer.json.  Defaults to "BAAI/bge-m3".

        The tokenizer is loaded exactly once per instance.  Subsequent calls
        to ``count()`` reuse ``self._tok`` without reloading from disk or network.
        """
        self._tok: _tok_lib.Tokenizer = _tok_lib.Tokenizer.from_pretrained(
            tokenizer_path_or_id
        )

    def count(self, text: str) -> int:
        """Return the number of BGE-m3 BPE tokens in *text*.

        Args:
            text: Input text.  Empty string returns 0 (no special tokens
                  are added by default in the fast tokenizer's encode()).

        Returns:
            int: Number of tokens in the encoded output (len of token IDs).
        """
        encoding = self._tok.encode(text)
        return len(encoding.ids)
