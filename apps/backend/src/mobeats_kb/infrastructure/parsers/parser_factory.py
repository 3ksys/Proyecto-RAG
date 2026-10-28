"""Parser factory — maps content_type to the correct Parser implementation.

Design §7.2 / spec text-parsers §interfaz-parser-por-tipo.

Usage:
    factory = ParserFactory()
    parser = factory.get_parser("application/pdf")
    text = parser.parse(raw_bytes)

Supported content types: see the module-level ``_REGISTRY`` dict below — this
docstring intentionally does NOT enumerate them as a second, independently
maintained copy (the same principle ``UnsupportedFormatError`` below states
for its own error message: the registry's keys are the single source of
truth for membership). Call ``ParserFactory().list_supported_types()`` for
the current list at runtime.

Unsupported types (e.g. audio/mpeg, video/mp4) raise UnsupportedFormatError.
Audio/video ingestion is deferred to B4+ (G7 decision).

Nomenclature note (spec-authoritative — reconciled from spec vs tasks):
    The spec uses: ParserFactory, UnsupportedFormatError
    The tasks.md sketch used: ParserRegistry, UnsupportedContentTypeError
    CHOSEN: spec names (ParserFactory / UnsupportedFormatError) because the
    spec contains the actual test scenario names that pytest asserts against.
"""

from __future__ import annotations

from mobeats_kb.infrastructure.parsers.base import Parser
from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser
from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser
from mobeats_kb.infrastructure.parsers.json_parser import JSONParser
from mobeats_kb.infrastructure.parsers.pdf_parser import PDFParser
from mobeats_kb.infrastructure.parsers.pptx_parser import PPTXParser
from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser
from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser
from mobeats_kb.infrastructure.parsers.xlsx_parser import XLSXParser


class UnsupportedFormatError(Exception):
    """Raised when no parser exists for the requested content_type.

    The ingestion worker MUST catch this and mark the Source as status="failed"
    with a clear message rather than letting it propagate up.

    Attributes:
        content_type: The MIME type string that was not supported.
    """

    def __init__(self, content_type: str) -> None:
        self.content_type = content_type
        # web-source-upload-and-delete (registry-enumeration-is-the-single-source-of-truth):
        # the message is REBUILT from the registry's own keys (sorted) instead of a
        # hardcoded 3-MIME prose list, so a new registered format (e.g. XLSX, frozen
        # decision 10) never needs a second, independently-maintained copy here.
        supported = ", ".join(sorted(_REGISTRY))
        super().__init__(
            f"No parser registered for content type {content_type!r}. Supported types: {supported}."
        )


# Map of MIME content-type strings to their singleton Parser instances.
# Singletons are safe here because all parsers are stateless.
_TXT_PARSER = TXTParser()

# READ-008 (post-apply-review, tabular-aggregation-guard): a SECOND drift gate now
# depends on this registry, in addition to test_formats_contract.py's. rag/tabular_formats.py
# (rag/ MUST NOT import infrastructure, so it is a hand-maintained pure frozenset, not a
# live reference to _REGISTRY) classifies every entry here as TABULAR or NON-TABULAR for the
# aggregate-query guard. tests/unit/rag/test_tabular_formats.py imports THIS registry and
# fails if a new entry is in neither set. CSV is registered below (ingest-csv-source-type)
# with its own tabularity decision (product decision P1, NOT user-confirmed) already recorded
# in rag/tabular_formats.py. PPTX is registered below (ingesta-pptx), and legacy
# Excel `.xls` (ingesta-xls). Next on the roadmap: OCR; `.doc` stays deferred.
_REGISTRY: dict[str, Parser] = {
    "application/pdf": PDFParser(),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DOCXParser(),
    "text/plain": _TXT_PARSER,
    # ingest-markdown-json-and-decompression-bound (spec text-parsers
    # §markdown-content-type-aliases-txt-parser): text/markdown reuses the
    # SAME TXTParser singleton as text/plain — no dedicated Markdown class,
    # decoding/encoding-detection/output are identical (markdown syntax is
    # NOT stripped).
    "text/markdown": _TXT_PARSER,
    # ingest-json-source-type: registered in the SAME commit as this format's
    # api/schemas/formats.py _FORMAT_META entry (test_formats_contract.py's
    # drift gate) and the removal of test_text_parsers.py's
    # test_application_json_is_not_registered tripwire — see design.md's
    # File Changes table. The four-part memory bound (json_bounds.py +
    # json_parser.py) that made this registration safe is what the rest of
    # this change delivers.
    "application/json": JSONParser(),
    # ingest-xlsx-source-type: registered in the SAME commit as this format's
    # api/schemas/formats.py _FORMAT_META + _FORMAT_MAX_BYTES entries
    # (test_formats_contract.py's drift gate) — see design.md's File Changes
    # table. The three-layer memory bound (xlsx_bounds.py + xlsx_parser.py)
    # that made this registration safe is what the rest of this change
    # delivers (CRITICAL-2 / RELI-001-lineage: test_text_parsers.py's
    # isinstance-pinned registry pair guards this exact entry).
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": XLSXParser(),
    # ingest-csv-source-type: registered in the SAME commit as this format's
    # api/schemas/formats.py _FORMAT_META + _FORMAT_MAX_BYTES entries
    # (test_formats_contract.py's drift gate) AND rag/tabular_formats.py's
    # TABULAR_CONTENT_TYPES entry (tests/unit/rag/test_tabular_formats.py's
    # drift gate) — see design.md's File Changes table. No MIME aliases:
    # a `.tsv` upload is out of scope (product decision P3, NOT
    # user-confirmed) and stays unselectable in the frontend picker.
    "text/csv": CSVParser(),
    # ingesta-pptx: registered in the SAME commit as this format's
    # api/schemas/formats.py _FORMAT_META entry (test_formats_contract.py's
    # drift gate) and its NON-tabular classification in
    # tests/unit/rag/test_tabular_formats.py. Only `.pptx` — the macro-enabled
    # (.pptm), slideshow (.ppsx) and template (.potx) MIME types are NOT
    # registered. No per-format upload cap (global upload_max_bytes).
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": PPTXParser(),
    # ingesta-xls: registered in the SAME commit as this format's
    # api/schemas/formats.py _FORMAT_META + _FORMAT_MAX_BYTES entries
    # (test_formats_contract.py's drift gate) AND rag/tabular_formats.py's
    # TABULAR_CONTENT_TYPES entry (tests/unit/rag/test_tabular_formats.py's
    # drift gate). A genuine XLSParser, never an alias of XLSXParser: its OLE2
    # magic gate keeps a renamed `.xlsx` off every XLSX code path. The OOXML
    # siblings (.xlsm, .xlsb, .xltx, .xltm) are NOT registered.
    "application/vnd.ms-excel": XLSParser(),
}


class ParserFactory:
    """Returns the correct Parser instance for a given MIME content type.

    The factory is intentionally stateless and thin — it wraps the module-level
    registry dict so callers have a single, dependency-injectable entry point.
    """

    def get_parser(self, content_type: str) -> Parser:
        """Return the Parser registered for the given content_type.

        Args:
            content_type: MIME type string (e.g. "application/pdf").

        Returns:
            Parser instance that can handle this content type.

        Raises:
            UnsupportedFormatError: If no parser is registered for content_type.
        """
        parser = _REGISTRY.get(content_type)
        if parser is None:
            raise UnsupportedFormatError(content_type)
        return parser

    def list_supported_types(self) -> list[str]:
        """Return every registered content_type, sorted.

        This is the SOLE authority for MEMBERSHIP — the formats endpoint
        (GET .../sources/formats) and the upload endpoint's 415 check both
        derive from it, never a hardcoded list (web-source-upload-and-delete,
        spec text-parsers §registry-enumeration-is-the-single-source-of-truth).

        READ-005 correction: ``api/schemas/formats.py``'s ``_FORMAT_META`` IS a
        second, hand-maintained dict keyed by these SAME content_type strings —
        it is not membership data, only display metadata (human label + file
        extensions) for a UI, and it degrades gracefully (never blocks or
        mismatches a registered type: an unlisted key falls back to
        ``label=content_type, extensions=()``). ``tests/unit/
        test_formats_contract.py`` is the drift gate that keeps that degrade
        path from silently hiding a real metadata gap.
        """
        return sorted(_REGISTRY)
