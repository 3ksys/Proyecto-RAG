"""TXT parser implementation using charset-normalizer (B3.8 / ADR-020).

Design §7.2 / G3: charset-normalizer is the chosen library for encoding detection
of plain-text files (pure Python, no system dependencies, handles common encodings
including UTF-8, Latin-1, cp1252, etc.).

Behaviour:
    - Detects the encoding via charset_normalizer.from_bytes(raw).
    - When multiple encodings tie on chaos+coherence scores, prefers
      cp1252 / latin-1 / iso8859_1 over cp1250 / cp1257 / etc. to preserve
      Western European characters correctly (e.g. ñ, é, ï).
    - Decodes the bytes with the chosen encoding.
    - If detection fails or decoding produces errors, falls back to UTF-8 with
      'replace' error mode (returns text with U+FFFD replacement chars).
    - NEVER raises an exception — always returns a str.

charset_normalizer is imported ONLY in this module (hexagonal boundary enforced
by import-linter contract 'Domain is pure (no external SDKs)').

TIE-BREAKING RATIONALE (ADR-020 / B3.8):
charset_normalizer assigns equal coherence scores to cp1250, cp1252, cp1257,
iso8859_4, iso8859_10, iso8859_16 for typical short Western European texts.
The library's .best() method resolves ties by alphabetical/internal order and
may return cp1250 (Central European) instead of cp1252 (Western European).
cp1250 maps byte 0xF1 to ń (U+0144, n-caron) instead of ñ (U+00F1, n-tilde),
corrupting Spanish text.  We resolve ties by preferring the Western European
encodings (cp1252, latin-1, iso8859_1) explicitly.
"""

from __future__ import annotations

# Encodings to prefer over other single-byte candidates when tie-breaking.
# Listed in preference order: cp1252 is the most common Windows Western European
# encoding; latin-1 and iso8859_1 are its strict subset (alias of each other).
_PREFERRED_WESTERN_ENCODINGS: tuple[str, ...] = ("cp1252", "latin-1", "iso8859_1", "iso-8859-1")

from mobeats_kb.infrastructure.parsers.base import Parser


class TXTParser(Parser):
    """Decodes plain-text files with automatic encoding detection."""

    def parse(self, raw: bytes) -> str:
        """Decode raw bytes to a string with automatic encoding detection.

        Detection is handled by charset_normalizer.  If the library cannot
        determine a confident encoding (returns None as best result), the
        parser falls back to UTF-8 with replacement characters.

        When multiple encodings score identically (tie), the parser prefers
        cp1252 / latin-1 over cp1250 / cp1257 to correctly decode Western
        European characters (e.g. Spanish ñ, French é, ï).

        Args:
            raw: Raw bytes of a plain-text file.

        Returns:
            Decoded string. May contain U+FFFD replacement characters if the
            encoding is ambiguous and the fallback UTF-8 decode encounters
            invalid bytes.  Never raises.
        """
        try:
            from charset_normalizer import from_bytes  # noqa: PLC0415

            results = from_bytes(raw)
            encoding = _pick_encoding(results)

            if encoding is not None:
                try:
                    return raw.decode(encoding, errors="replace")
                except (LookupError, UnicodeDecodeError):
                    pass  # fall through to UTF-8 fallback

        except Exception:  # noqa: BLE001 (best-effort — charset_normalizer should not raise)
            pass

        # UTF-8 fallback with replacement characters — guaranteed to return str
        return raw.decode("utf-8", errors="replace")


def _pick_encoding(results: object) -> str | None:
    """Choose the best encoding from charset_normalizer results.

    Applies tie-breaking logic: when a Western European encoding (cp1252,
    latin-1) is among the top-scoring candidates, prefer it over Central/
    Eastern European encodings (cp1250, cp1257, etc.) that share the same
    chaos and coherence scores.

    Args:
        results: Return value of charset_normalizer.from_bytes().

    Returns:
        Encoding name string, or None if no candidate was found.
    """
    # results is a charset_normalizer.Results object (iterable of NormalizedResult).
    # Each result has: .encoding, .chaos (lower is better), .coherence (higher is better).
    candidates = list(results)  # type: ignore[call-overload]
    if not candidates:
        return None

    # Find the best (minimum chaos, maximum coherence) scores.
    best_chaos = min(r.chaos for r in candidates)  # type: ignore[attr-defined]
    best_coherence = max(r.coherence for r in candidates)  # type: ignore[attr-defined]

    # All top-scoring candidates (tie group).
    top = [
        r for r in candidates
        if r.chaos == best_chaos and r.coherence == best_coherence  # type: ignore[attr-defined]
    ]

    # Among the top group, prefer a Western European encoding if present.
    for preferred in _PREFERRED_WESTERN_ENCODINGS:
        for r in top:
            if r.encoding == preferred:  # type: ignore[attr-defined]
                return preferred

    # No preferred encoding in the tie group — fall back to library's best().
    best = results.best()  # type: ignore[attr-defined]
    return best.encoding if best is not None else None  # type: ignore[attr-defined]
