"""PDF parser implementation using pypdf (B3.8 / ADR-020).

Design §7.2 / G3: pypdf is the chosen library for PDF text extraction
(pure Python, no system dependencies, lightweight).

Behaviour:
    - Concatenates text from all pages, separated by newlines.
    - PDF with no text layer (e.g. scanned image) -> returns "" (no exception).
    - Corrupt / invalid bytes                     -> raises ParseError.
    - Letter-spaced lines are rejoined per page (spec text-parsers §pdf-parser):
      pypdf emits ``y  r e a l i z o`` for PDFs that position every glyph
      individually (Engram #3099). Every other line stays byte-identical.

pypdf is imported at MODULE LEVEL (not inside parse()) to prevent an
UnboundLocalError bug: if pypdf were imported locally and the import
failed with ImportError, the ``except pypdf.errors.PdfReadError`` clause
would try to evaluate ``pypdf.errors.PdfReadError`` — raising
UnboundLocalError BEFORE any except handler could catch it, crashing the
ingestion worker (violates R5).

Module-level import makes the failure hard (ImportError at startup) which
is correct because pypdf is a declared production dependency in pyproject.toml.

The hexagonal boundary (pypdf confined to infrastructure/parsers/) is still
enforced by import-linter contract 'Domain is pure (no external SDKs)'.
"""

from __future__ import annotations

import io
import re

import pypdf

from mobeats_kb.infrastructure.parsers.base import ParseError, Parser

# A line is letter-spaced when it has MORE than this many tokens AND either rule
# holds; each rule compares a share of ALL its tokens against this ratio:
#   alphabetic rule: single-letter tokens > ratio;
#   character rule:  single-character tokens > ratio AND MORE than the minimum
#                    letters below are single letters (keeps a row of digits or
#                    punctuation, which is single-character too, from being rejoined).
LETTER_SPACED_MIN_TOKENS_EXCLUSIVE = 5
LETTER_SPACED_RATIO_EXCLUSIVE = 0.7
LETTER_SPACED_MIN_LETTERS_EXCLUSIVE = 5

_WORD_GAP = re.compile(r" {2,}")


def is_letter_spaced_line(line: str) -> bool:
    """Single definition of "letter-spaced line" (also used by the reingest ops).

    A token is a non-empty segment of the line split on U+0020. A single-character
    token is any 1-character token: letter, digit or punctuation, because a
    letter-spaced template spaces ``Fecha: Agosto 2026`` glyph by glyph too. A
    single-letter token is a single-character token that is Unicode-alphabetic
    (``ó`` counts; ``9``, ``%``, ``-`` do not). All three thresholds are strict.

    The predicate is the UNION of the alphabetic rule (the original one, kept
    whole so no line it rejoined is lost: ``F e c h a :`` has only 5 letters)
    and the character rule (rejoins letter-spaced lines with digits).
    """
    tokens = [token for token in line.split(" ") if token]
    if len(tokens) <= LETTER_SPACED_MIN_TOKENS_EXCLUSIVE:
        return False
    single_characters = [token for token in tokens if len(token) == 1]
    single_letters = sum(1 for token in single_characters if token.isalpha())
    alphabetic_rule = single_letters / len(tokens) > LETTER_SPACED_RATIO_EXCLUSIVE
    character_rule = (
        len(single_characters) / len(tokens) > LETTER_SPACED_RATIO_EXCLUSIVE
        and single_letters > LETTER_SPACED_MIN_LETTERS_EXCLUSIVE
    )
    return alphabetic_rule or character_rule


def _rejoin_line(line: str) -> str:
    """Runs of 2+ spaces are word gaps; single spaces inside a word are dropped."""
    words = (segment.replace(" ", "") for segment in _WORD_GAP.split(line))
    return " ".join(word for word in words if word)


def rejoin_letter_spaced_lines(text: str) -> str:
    """Rejoin only the letter-spaced lines of ``text``; leave the rest untouched.

    Public because the reingest ops detect an affected FILE with it: a page needs
    reingesting exactly when this function would change its raw extraction.
    """
    return "\n".join(
        _rejoin_line(line) if is_letter_spaced_line(line) else line for line in text.split("\n")
    )


def extract_page_texts(raw: bytes) -> list[str]:
    """Raw pypdf text of each page that has any, BEFORE the letter-spaced rejoin.

    One definition of the extraction, shared with the reingest ops so that what they
    re-extract to decide is exactly what this parser sees. Raises what pypdf raises.
    """
    reader = pypdf.PdfReader(io.BytesIO(raw))
    texts = (page.extract_text() or "" for page in reader.pages)
    return [text for text in texts if text]


class PDFParser(Parser):
    """Extracts text from PDF files using pypdf."""

    def parse(self, raw: bytes) -> str:
        """Extract text from PDF bytes.

        Args:
            raw: Raw bytes of a PDF file.

        Returns:
            Concatenated text of all pages. Empty string if no text layer.

        Raises:
            ParseError: If the bytes are not a valid PDF.
        """
        try:
            pages = extract_page_texts(raw)
            return "\n".join(rejoin_letter_spaced_lines(page) for page in pages)
        except pypdf.errors.PdfReadError as exc:
            raise ParseError(f"Invalid or corrupt PDF: {exc}") from exc
        except Exception as exc:
            # pypdf may raise various exceptions for malformed files
            # (e.g. PdfStreamError, ValueError) — translate them all to ParseError.
            raise ParseError(f"Failed to parse PDF: {exc}") from exc
