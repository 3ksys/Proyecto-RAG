"""Base types for text parsers (B3.8 / ADR-020).

Defines:
    Parser    — abstract base class; concrete parsers implement parse(raw: bytes) -> str
    ParseError — raised when a parser cannot process the given bytes (corrupt/invalid file)

Design §7.2: Parser ABC lives in infrastructure/parsers/ because all concrete
implementations depend on vendor libs (pypdf, python-docx, charset-normalizer).
"""

from __future__ import annotations

import abc


class ParseError(Exception):
    """Raised when a parser cannot process the given raw bytes.

    Indicates that the bytes are corrupt, truncated, or not a valid instance
    of the expected format (e.g. b"not a pdf" passed to PDFParser).

    Callers (e.g. the ingestion worker) MUST catch this and mark the Source
    as status="failed" rather than letting it crash the worker process.
    """


class Parser(abc.ABC):
    """Abstract base class for text parsers.

    Each concrete parser handles one file format and is responsible for
    extracting clean, decoded text from the raw bytes of a file.

    Contract:
        - Returns a str (never raises for "empty but valid" files — returns "").
        - Raises ParseError for corrupt or structurally invalid bytes.
        - NEVER imports vendor libs at module level in modules outside this package.
    """

    @abc.abstractmethod
    def parse(self, raw: bytes) -> str:
        """Extract text from raw file bytes.

        Args:
            raw: The raw bytes of the file to parse.

        Returns:
            Decoded text content of the file. May be an empty string if the
            file is valid but contains no extractable text.

        Raises:
            ParseError: If the bytes are corrupt or not a valid file of the
                expected format.
        """
