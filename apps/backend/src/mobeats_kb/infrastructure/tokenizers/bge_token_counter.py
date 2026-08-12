"""BgeTokenCounter — real BGE-m3 tokenizer implementation of the TokenCounter Protocol.

Design: §6/§7 (D6) — B4.6 (chunking-bge-tokenizer capability)
ADR-025: BgeTokenCounter in infrastructure/tokenizers/ (NOT in application/).

Key decisions (from design.md):
- Uses `tokenizers` (HuggingFace, Rust-backed, standalone) — NOT `transformers`.
- Loads the tokenizer ONCE in __init__, routing to Tokenizer.from_file for an
  existing local path (production image, sources-debt-paydown C2/D9) or
  Tokenizer.from_pretrained("BAAI/bge-m3") otherwise (dev/test default).
  [R2-007 review correction: this bullet used to name from_pretrained
  unconditionally, describing pre-C2 behaviour after C2 added the from_file
  routing branch below.]
- count() returns len(encode(text).ids) — the real BPE token count for BGE-m3.
- Satisfies the TokenCounter Protocol (structural typing / runtime_checkable).
- Injected into ChunkingService from the composition root — chunking.py is unchanged.

The `tokenizers` import is confined to this module by import-linter (forbidden_modules).
Domain/application/ports remain pure (they depend only on the Protocol, not this class).

Network / cache (sources-debt-paydown C2, design.md D9 — shipped, not aspirational):
  In the production image, ``tokenizer.json`` is downloaded at BUILD TIME by the
  Dockerfile's builder stage (pinned by a 40-char HuggingFace revision hash and
  verified by its sha256 checksum) to a fixed on-disk path, then copied into the
  runtime stage. ``KB_BGE_TOKENIZER_PATH`` (resolved at the composition root,
  ``worker_settings.py``) points at that path, so the worker loads the tokenizer
  via ``Tokenizer.from_file`` with ZERO outbound network requests at startup or
  ingestion time — see the ``chunking-bge-tokenizer-loads-without-outbound-network``
  spec.
  In local dev and the test suite, ``KB_BGE_TOKENIZER_PATH`` is unset, so the
  ``"BAAI/bge-m3"`` hub-id default is used instead: the tokenizer.json is fetched
  from HuggingFace Hub on first use and cached in ~/.cache/huggingface/hub (or
  HF_HOME if set) via ``Tokenizer.from_pretrained``. The startup log line "You are
  sending unauthenticated requests to the HF Hub" is EXPECTED in that path, not a
  regression — it never appears in the production image, where no such request is
  ever made.
"""

from __future__ import annotations

import logging
from pathlib import Path

# `tokenizers` is a HuggingFace dependency confined to infrastructure by import-linter.
# The local import pattern is NOT used here (it would hide the dependency from linting);
# instead the module-level import is correct — import-linter enforces the boundary at
# the file level, not the call site level. The design.md §7 code snippet used a local
# import for illustration only; the authoritative rule is confinement to this module.
import tokenizers as _tok_lib

# RESIL-005 (review correction): C2's own success property ("zero outbound HF
# requests" in the production image) was otherwise UNOBSERVABLE at runtime —
# if the Dockerfile COPY ever misses the baked-in tokenizer.json, the code
# silently falls back to `from_pretrained` (the network) with no error and
# no log. This logger records WHICH branch was actually taken, every time.
_logger = logging.getLogger(__name__)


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
        """Load the BGE-m3 tokenizer from a local file or HuggingFace Hub.

        Args:
            tokenizer_path_or_id: either a local filesystem path to an
                existing ``tokenizer.json`` (loaded via ``Tokenizer.from_file``,
                zero network access — the production-image path, C2/D9) or a
                HuggingFace Hub model ID (loaded via ``Tokenizer.from_pretrained``,
                the dev/test default, "BAAI/bge-m3").

        Routing is decided by ``Path(tokenizer_path_or_id).is_file()``: an
        existing REGULAR FILE routes to ``Tokenizer.from_file``. Anything
        else — a directory, a non-existent path, a typo, or a genuine
        HuggingFace Hub id — routes to ``Tokenizer.from_pretrained``, which
        treats the string as a Hub repo id and MAY attempt an outbound
        network call (or raise ``HFValidationError`` if the string cannot be
        parsed as one).

        R2-006 (review correction): a directory or a broken path is NOT
        specially detected or rejected here — it silently falls through to
        the SAME code path as any other non-file string. A caller relying on
        ``is_file()`` to reject bad input outright will be surprised: the
        observable failure mode is a Hub lookup attempt (or its validation
        error), not a clear "path not found" error. This routing does not
        prevent a directory from reaching ``from_pretrained``; it only
        decides WHICH of the two loaders receives the value.

        The tokenizer is loaded exactly once per instance.  Subsequent calls
        to ``count()`` reuse ``self._tok`` without reloading from disk or network.
        """
        self._tok: _tok_lib.Tokenizer
        if Path(tokenizer_path_or_id).is_file():
            _logger.info(
                "BgeTokenCounter: loading tokenizer via from_file (zero outbound network) from %s",
                tokenizer_path_or_id,
            )
            self._tok = _tok_lib.Tokenizer.from_file(tokenizer_path_or_id)
        else:
            _logger.info(
                "BgeTokenCounter: loading tokenizer via from_pretrained (may reach "
                "the HuggingFace Hub over the network) for %s",
                tokenizer_path_or_id,
            )
            self._tok = _tok_lib.Tokenizer.from_pretrained(tokenizer_path_or_id)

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
