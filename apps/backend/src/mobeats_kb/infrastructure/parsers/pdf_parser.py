"""PDF parser implementation using pypdf (B3.8 / ADR-020).

Design §7.2 / G3: pypdf is the chosen library for PDF text extraction
(pure Python, no system dependencies, lightweight).

Behaviour:
    - Concatenates text from all pages, separated by newlines.
    - PDF with no text layer (e.g. scanned image) -> returns "" (no exception).
    - Corrupt / invalid bytes                     -> raises ParseError.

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

import pypdf

from mobeats_kb.infrastructure.parsers.base import ParseError, Parser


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
            reader = pypdf.PdfReader(io.BytesIO(raw))
            pages: list[str] = []
            for page in reader.pages:
                page_text = page.extract_text() or ""
                if page_text:
                    pages.append(page_text)
            return "\n".join(pages)
        except pypdf.errors.PdfReadError as exc:
            raise ParseError(f"Invalid or corrupt PDF: {exc}") from exc
        except Exception as exc:
            # pypdf may raise various exceptions for malformed files
            # (e.g. PdfStreamError, ValueError) — translate them all to ParseError.
            raise ParseError(f"Failed to parse PDF: {exc}") from exc
