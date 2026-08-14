"""DOCX parser implementation using python-docx (B3.8 / ADR-020).

Design §7.2 / G3: python-docx is the chosen library for DOCX text extraction.

Behaviour:
    - Concatenates text from all Document.paragraphs, separated by newlines.
    - Skips empty paragraphs so the result has no leading/trailing blank lines.
    - DOCX with no text content -> returns "" (no exception).
    - Non-DOCX / corrupt bytes  -> raises ParseError.

python-docx is imported as 'docx' (its top-level package name).
It is imported ONLY in this module (hexagonal boundary enforced by
import-linter contract 'Domain is pure (no external SDKs)').

ingest-markdown-json-and-decompression-bound (design.md D1/D4, RISK-002-CAP):
before constructing ``docx.Document(...)``, the raw bytes are passed through
``assert_decompression_within_bounds`` — a governed read that sums bytes
ACTUALLY produced while inflating the zip container, never trusting any
header-declared size. This call sits OUTSIDE the ``try`` below (design.md's
Data Flow / Interfaces sections) so its diagnostic reaches the operator
verbatim instead of being relabelled "Invalid or corrupt DOCX".
"""

from __future__ import annotations

import io

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.parsers.archive_bounds import assert_decompression_within_bounds
from mobeats_kb.infrastructure.parsers.base import ParseError, Parser


class DOCXParser(Parser):
    """Extracts text from DOCX files using python-docx."""

    def parse(self, raw: bytes) -> str:
        """Extract text from DOCX bytes.

        Args:
            raw: Raw bytes of a DOCX (Office Open XML) file.

        Returns:
            Concatenated paragraph text. Empty string if no text paragraphs.

        Raises:
            ParseError: If the bytes are not a valid DOCX file, or if the
                decompression bound rejects them (RISK-002-CAP).
        """
        settings = get_settings()
        assert_decompression_within_bounds(
            raw,
            max_total_bytes=settings.ooxml_max_decompressed_bytes,
            max_members=settings.ooxml_max_members,
        )

        try:
            import docx  # noqa: PLC0415 (local import intentional — see module docstring)

            document = docx.Document(io.BytesIO(raw))
            lines = [para.text for para in document.paragraphs if para.text.strip()]
            return "\n".join(lines)
        except Exception as exc:
            # python-docx raises BadZipFile (from zipfile), PackageNotFoundError,
            # or various lxml exceptions for invalid / non-DOCX bytes.
            raise ParseError(f"Invalid or corrupt DOCX: {exc}") from exc
