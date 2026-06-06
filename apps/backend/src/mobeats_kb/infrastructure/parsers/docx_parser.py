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
"""

from __future__ import annotations

import io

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
            ParseError: If the bytes are not a valid DOCX file.
        """
        try:
            import docx  # noqa: PLC0415 (local import intentional — see module docstring)

            document = docx.Document(io.BytesIO(raw))
            lines = [para.text for para in document.paragraphs if para.text.strip()]
            return "\n".join(lines)
        except Exception as exc:
            # python-docx raises BadZipFile (from zipfile), PackageNotFoundError,
            # or various lxml exceptions for invalid / non-DOCX bytes.
            raise ParseError(f"Invalid or corrupt DOCX: {exc}") from exc
