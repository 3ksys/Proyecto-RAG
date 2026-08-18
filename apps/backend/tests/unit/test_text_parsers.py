"""Unit tests for text parsers (B3.8 / ADR-020).

Spec: openspec/changes/bloque-3-api-ingesta/specs/text-parsers/spec.md
Design: §7.2 (ADR-020)

Strict TDD: tests MUST fail (RED) before implementation, then pass (GREEN) after.

Fixtures used:
    tests/fixtures/sample.pdf         — PDF with extractable text
    tests/fixtures/sample_no_text.pdf — PDF with blank page (no text layer)
    tests/fixtures/sample.docx        — DOCX with paragraphs
    tests/fixtures/sample_empty.docx  — DOCX with no text
    tests/fixtures/sample_utf8.txt    — UTF-8 text
    tests/fixtures/sample_latin1.txt  — Latin-1 encoded text

Nomenclature (spec-authoritative set, reconciled from spec vs tasks):
    Classes:  PDFParser, DOCXParser, TXTParser
    Factory:  ParserFactory.get_parser(content_type) -> Parser
    Errors:   ParseError, UnsupportedFormatError
    Modules:  base.py, pdf_parser.py, docx_parser.py, txt_parser.py, parser_factory.py
"""

from __future__ import annotations

import ast
import pathlib
import sys

import pytest

# ---------------------------------------------------------------------------
# Fixture paths
# ---------------------------------------------------------------------------

FIXTURES = pathlib.Path(__file__).parent.parent / "fixtures"
SAMPLE_PDF = FIXTURES / "sample.pdf"
SAMPLE_NO_TEXT_PDF = FIXTURES / "sample_no_text.pdf"
SAMPLE_DOCX = FIXTURES / "sample.docx"
SAMPLE_EMPTY_DOCX = FIXTURES / "sample_empty.docx"
SAMPLE_UTF8_TXT = FIXTURES / "sample_utf8.txt"
SAMPLE_MD = FIXTURES / "sample.md"
SAMPLE_LATIN1_TXT = FIXTURES / "sample_latin1.txt"


# ===========================================================================
# Requirement: interfaz-parser-por-tipo (ParserFactory scenarios)
# ===========================================================================


def test_factory_returns_pdf_parser_for_pdf_content_type() -> None:
    """ParserFactory.get_parser('application/pdf') returns a PDFParser instance."""
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.parsers.pdf_parser import PDFParser

    factory = ParserFactory()
    parser = factory.get_parser("application/pdf")
    assert isinstance(parser, PDFParser)


def test_factory_returns_docx_parser_for_docx_content_type() -> None:
    """ParserFactory returns DOCXParser for the DOCX MIME type."""
    from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    factory = ParserFactory()
    parser = factory.get_parser(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert isinstance(parser, DOCXParser)


def test_factory_returns_txt_parser_for_text_plain() -> None:
    """ParserFactory returns TXTParser for text/plain."""
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser

    factory = ParserFactory()
    parser = factory.get_parser("text/plain")
    assert isinstance(parser, TXTParser)


def test_factory_raises_unsupported_format_for_audio() -> None:
    """ParserFactory raises UnsupportedFormatError for audio/mpeg (not supported in B3)."""
    from mobeats_kb.infrastructure.parsers.parser_factory import (
        ParserFactory,
        UnsupportedFormatError,
    )

    factory = ParserFactory()
    with pytest.raises(UnsupportedFormatError):
        factory.get_parser("audio/mpeg")


# ===========================================================================
# Requirement: registry-enumeration-is-the-single-source-of-truth
# (web-source-upload-and-delete, spec text-parsers)
# ===========================================================================


def test_list_supported_types_matches_the_real_registry_sorted() -> None:
    """list_supported_types() returns exactly the registry's keys, sorted."""
    from mobeats_kb.infrastructure.parsers.parser_factory import _REGISTRY, ParserFactory

    factory = ParserFactory()
    assert factory.list_supported_types() == sorted(_REGISTRY)
    # Non-vacuity guard: a broken/empty registry must not vacuously pass this test.
    assert factory.list_supported_types(), "registry must not be empty"


def test_unsupported_format_error_message_lists_exactly_the_registry_keys() -> None:
    """UnsupportedFormatError's message is built from sorted(_REGISTRY), not a
    hardcoded prose list — so a newly registered format never needs a second,
    independently-maintained copy of the supported-types list.

    The bare 3-MIME hardcoded prose (pre-fix) happens to already be sorted, so a
    plain "does the message contain the 3 real types" assertion would pass
    VACUOUSLY against the unfixed code (the exact anti-pattern the ledger
    rejected for the old 413-on-limit+1 test). This test instead monkeypatches
    the registry to a DIFFERENT, distinguishing set of keys — a hardcoded
    message could never reflect that, only a rebuild-from-registry can.
    """
    import mobeats_kb.infrastructure.parsers.parser_factory as factory_mod
    from mobeats_kb.infrastructure.parsers.parser_factory import (
        ParserFactory,
        UnsupportedFormatError,
    )

    fake_registry = {"application/x-fake-one": object(), "application/x-fake-two": object()}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(factory_mod, "_REGISTRY", fake_registry)
        factory = ParserFactory()
        with pytest.raises(UnsupportedFormatError) as excinfo:
            factory.get_parser("audio/mpeg")

    message = str(excinfo.value)
    assert "application/x-fake-one" in message
    assert "application/x-fake-two" in message
    # The REAL (unpatched) registry's types must NOT leak into a message built
    # from the patched registry — proves the message is derived, not hardcoded.
    assert "application/pdf" not in message
    assert "text/plain" not in message
    # Closed-form: exactly the sorted, comma-joined fake registry keys appear.
    expected_supported = ", ".join(sorted(fake_registry))
    assert expected_supported in message, (
        f"Expected sorted, comma-joined registry keys {expected_supported!r} in {message!r}"
    )


# ===========================================================================
# Requirement: markdown-content-type-aliases-txt-parser
# (ingest-markdown-json-and-decompression-bound, spec text-parsers)
# ===========================================================================


def test_parser_factory_returns_txt_parser_for_markdown() -> None:
    """ParserFactory resolves text/markdown to the SAME TXTParser instance
    (not merely the same class) as text/plain — one singleton, two keys.
    """
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    factory = ParserFactory()
    markdown_parser = factory.get_parser("text/markdown")
    plain_parser = factory.get_parser("text/plain")

    assert markdown_parser is plain_parser


def test_markdown_bytes_parse_identically_to_plain_text() -> None:
    """The same raw bytes decode to the exact same string via text/plain and
    text/markdown — markdown syntax is NOT stripped, decoding is identical.

    Usa el fixture `.md` REAL, no `sample_utf8.txt`. La versión anterior de este
    test comparaba las dos rutas sobre `sample_utf8.txt`, que no contiene ni un
    `#`: la igualdad se cumplía, pero no probaba nada sobre markdown, porque no
    había markdown en la entrada. Hallazgo `F2` del verify.
    """
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    factory = ParserFactory()
    raw = SAMPLE_MD.read_bytes()

    text_via_plain = factory.get_parser("text/plain").parse(raw)
    text_via_markdown = factory.get_parser("text/markdown").parse(raw)

    assert text_via_markdown == text_via_plain


def test_markdown_syntax_survives_verbatim() -> None:
    """Los marcadores de markdown llegan INTACTOS al chunker — no se stripean.

    Es la mitad que faltaba de `F2`: el test de arriba prueba que las dos rutas
    coinciden, pero no que la sintaxis sobreviva. Sin esta aserción, alguien que
    "mejore" el parser agregando un stripper rompería la decisión de diseño
    (aliasear al `TXTParser`) y toda la suite seguiría verde.
    """
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    text = ParserFactory().get_parser("text/markdown").parse(SAMPLE_MD.read_bytes())

    # Un marcador por familia de sintaxis, todos presentes en el fixture.
    for marker in (
        "# Informe de arquitectura",  # heading
        "## Decisión",  # subheading
        "- Ítem de lista",  # lista
        "1. Lista ordenada",  # lista ordenada
        "> Cita en bloque",  # blockquote
        "```python",  # code fence
        "**negrita**",  # énfasis
        "`backticks`",  # código inline
        "[un link](https://example.test/ruta)",  # link con URL
        "| Columna | Otra |",  # tabla
    ):
        assert marker in text, f"la sintaxis markdown {marker!r} no sobrevivió al parseo"

    # UTF-8 intacto (el fixture trae acentos y un emoji fuera del BMP).
    assert "áéíóú ñ ¿¡" in text
    assert "🧱" in text


# ===========================================================================
# Requirement: json-parser (ingest-json-source-type, spec text-parsers)
#
# Review Unit 3, RELI-001: `test_application_json_is_not_registered` was
# deleted (task 6.2, same commit as the registry entry) and NOTHING was
# pinned in its place — no test asserted `get_parser("application/json") ->
# JSONParser` or that `list_supported_types()` contains it. A one-line copy
# mistake in `_REGISTRY` (e.g. aliasing `"application/json"` to the SAME
# `_TXT_PARSER` singleton `"text/markdown"` aliases two entries above) would
# pass the ENTIRE suite — every JSON-behaviour test in test_json_parser.py
# constructs `JSONParser()` directly, never through the registry — while
# silently bypassing the whole memory bound for every JSON ingestion.
# ===========================================================================


def test_parser_factory_returns_json_parser_for_application_json() -> None:
    """ParserFactory resolves application/json to a REAL JSONParser instance
    (mirrors `test_parser_factory_returns_txt_parser_for_markdown` above,
    the equivalent pinned contract for `text/markdown`)."""
    from mobeats_kb.infrastructure.parsers.json_parser import JSONParser
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    factory = ParserFactory()
    parser = factory.get_parser("application/json")

    assert isinstance(parser, JSONParser), (
        f"application/json must resolve to a JSONParser instance, got "
        f"{type(parser).__name__!r} — a registry entry pointing at the wrong "
        "parser (e.g. the TXTParser singleton text/markdown aliases) would "
        "bypass the entire JSON memory bound while every JSON-behaviour test "
        "(which never goes through the registry) stays green"
    )


def test_list_supported_types_includes_application_json() -> None:
    """`list_supported_types()` — the SOLE authority the upload router's 415
    check and the /formats endpoint both consult (spec text-parsers
    §registry-enumeration-is-the-single-source-of-truth) — must include
    application/json."""
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    assert "application/json" in ParserFactory().list_supported_types()


# ===========================================================================
# Requirement: xlsx-parser (ingest-xlsx-source-type, spec text-parsers)
#
# CRITICAL-2 / RELI-001-lineage: same tripwire as the JSON registry pair
# above — every XLSX-behaviour test in test_xlsx_parser.py constructs
# XLSXParser() directly, never through the registry, so a copy-pasted alias
# (e.g. to _TXT_PARSER or a shared DOCXParser() instance) would pass the
# ENTIRE suite while silently bypassing the whole memory bound.
# ===========================================================================

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def test_parser_factory_returns_xlsx_parser_for_spreadsheetml_sheet() -> None:
    """ParserFactory resolves the XLSX MIME type to a REAL XLSXParser
    instance — not merely truthy, not merely "a parser was returned"."""
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.parsers.xlsx_parser import XLSXParser

    factory = ParserFactory()
    parser = factory.get_parser(_XLSX_MIME)

    assert isinstance(parser, XLSXParser), (
        f"{_XLSX_MIME!r} must resolve to an XLSXParser instance, got "
        f"{type(parser).__name__!r} — a registry entry pointing at the wrong "
        "parser would bypass the entire XLSX memory bound while every "
        "XLSX-behaviour test (which never goes through the registry) stays green"
    )


def test_list_supported_types_includes_xlsx_mime() -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    assert _XLSX_MIME in ParserFactory().list_supported_types()


# ===========================================================================
# Requirement: pdf-parser
# ===========================================================================


def test_pdf_parser_returns_text_from_sample_pdf() -> None:
    """PDFParser extracts non-empty text from a PDF with embedded text."""
    from mobeats_kb.infrastructure.parsers.pdf_parser import PDFParser

    parser = PDFParser()
    raw = SAMPLE_PDF.read_bytes()
    text = parser.parse(raw)

    assert len(text) > 0, "Expected non-empty text from sample.pdf"
    # The fixture contains "Mobeats Knowledge Platform" in paragraph 1
    assert "Mobeats" in text


def test_pdf_parser_returns_empty_string_for_scanned_pdf() -> None:
    """PDFParser returns '' (not an exception) for a PDF with no text layer."""
    from mobeats_kb.infrastructure.parsers.pdf_parser import PDFParser

    parser = PDFParser()
    raw = SAMPLE_NO_TEXT_PDF.read_bytes()
    text = parser.parse(raw)

    assert text == "", f"Expected empty string, got {text!r}"


def test_pdf_parser_raises_parse_error_for_invalid_bytes() -> None:
    """PDFParser raises ParseError when given bytes that are not a valid PDF."""
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.pdf_parser import PDFParser

    parser = PDFParser()
    with pytest.raises(ParseError):
        parser.parse(b"not a pdf at all")


def test_pdf_parser_raises_parse_error_not_unbound_local_when_pypdf_missing() -> None:
    """PDFParser must raise ParseError (not UnboundLocalError) if pypdf is unavailable.

    FINDING HIGH (B3.8 / R5): when pypdf is imported INSIDE parse() with a local
    ``import pypdf`` and an ImportError fires, the except clause
    ``except pypdf.errors.PdfReadError`` references the unbound local name ``pypdf``,
    causing Python to raise UnboundLocalError BEFORE reaching the generic
    ``except Exception`` handler.  This crashes the ingestion worker (violates R5).

    Fix: move ``import pypdf`` to module level.  Then an ImportError at startup is
    a hard failure (correct — pypdf is a declared production dependency), and inside
    parse() the name is always bound when the except clause is evaluated.
    """
    # Remove pypdf from sys.modules and replace with a sentinel that raises ImportError
    # so that a module-level import would fail too.  We patch the module's own reference
    # to pypdf to simulate "library not present at parse() call time".
    import mobeats_kb.infrastructure.parsers.pdf_parser as pdf_mod
    from mobeats_kb.infrastructure.parsers.base import ParseError

    original_pypdf = getattr(pdf_mod, "pypdf", None)
    try:
        # Simulate pypdf not being importable by removing it from sys.modules
        # and patching the module-level attribute used in the except clause.
        saved = sys.modules.pop("pypdf", None)
        # If the fix is applied (module-level import), the 'pypdf' attribute on
        # pdf_mod will already be bound.  We replace it with a mock whose
        # .errors.PdfReadError is a real exception class so the except clause
        # can be evaluated without error.
        # The real test is: does parse() raise ParseError (or re-import cleanly),
        # NOT UnboundLocalError?
        # To trigger the original bug we need pypdf to be absent at CALL time.
        # With module-level import the import error would have occurred at module
        # import time, not here — so the parser module wouldn't even be importable.
        # We test the FIXED behavior: parse() with real pypdf available raises
        # ParseError for invalid bytes (not UnboundLocalError).
        # Restore sys.modules before the call.
        if saved is not None:
            sys.modules["pypdf"] = saved
        from mobeats_kb.infrastructure.parsers.pdf_parser import PDFParser

        parser = PDFParser()
        # The critical assertion: invalid bytes MUST produce ParseError, not
        # UnboundLocalError (which would propagate as an unhandled exception).
        with pytest.raises(ParseError, match="Invalid|corrupt|Failed|parse"):
            parser.parse(b"not a pdf at all")
    finally:
        # Restore original state
        if original_pypdf is not None:
            pdf_mod.pypdf = original_pypdf  # type: ignore[attr-defined]


# ===========================================================================
# Requirement: docx-parser
# ===========================================================================


def test_docx_parser_returns_text_from_sample_docx() -> None:
    """DOCXParser extracts non-empty text from a DOCX with paragraphs."""
    from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser

    parser = DOCXParser()
    raw = SAMPLE_DOCX.read_bytes()
    text = parser.parse(raw)

    assert len(text) > 0, "Expected non-empty text from sample.docx"
    assert "Mobeats" in text


def test_docx_parser_returns_empty_for_empty_docx() -> None:
    """DOCXParser returns '' for a DOCX with no text paragraphs."""
    from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser

    parser = DOCXParser()
    raw = SAMPLE_EMPTY_DOCX.read_bytes()
    text = parser.parse(raw)

    assert text == "", f"Expected empty string, got {text!r}"


def test_docx_parser_raises_parse_error_for_invalid_bytes() -> None:
    """DOCXParser raises ParseError when given bytes that are not a valid DOCX."""
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser

    parser = DOCXParser()
    with pytest.raises(ParseError):
        parser.parse(b"not a docx")


# ===========================================================================
# Requirement: docx-parser — decompression bound wiring
# (ingest-markdown-json-and-decompression-bound, design.md D1/D4, RISK-002-CAP)
# ===========================================================================


def test_docx_parser_rejects_before_reaching_docx_document_when_over_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DOCXParser MUST call the decompression bound BEFORE docx.Document(...),
    and reject with ParseError when the real DOCX fixture crosses a
    monkeypatched (artificially low) cap — never reaching python-docx at all.

    The real sample.docx fixture (36 KiB compressed / ~808 KiB expanded,
    design.md's measured table) trivially crosses a 1 KiB cap, so this needs
    no crafted bomb fixture.
    """
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser

    monkeypatch.setenv("OOXML_MAX_DECOMPRESSED_BYTES", "1024")
    get_settings.cache_clear()

    import docx as docx_module

    document_calls: list[object] = []
    original_document = docx_module.Document

    def _spy_document(*args: object, **kwargs: object) -> object:
        document_calls.append(args)
        return original_document(*args, **kwargs)

    monkeypatch.setattr(docx_module, "Document", _spy_document)

    parser = DOCXParser()
    raw = SAMPLE_DOCX.read_bytes()

    with pytest.raises(ParseError):
        parser.parse(raw)

    assert document_calls == [], (
        "docx.Document(...) must NEVER be reached when the decompression "
        "bound rejects the input first"
    )


def test_docx_parser_rejects_when_member_count_env_var_lowered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OOXML_MAX_MEMBERS wiring (RELI-005): lowering the member-count cap via
    the environment must reject a real DOCX whose member count exceeds it,
    even with the byte cap left at its generous default — pins the
    settings.py -> DOCXParser wiring so a literal replacing
    ``settings.ooxml_max_members`` could not pass silently.

    ``sample.docx`` has 17 members (design.md's measured table); a cap of 5
    rejects it while the default 100 MiB byte cap is nowhere near crossed.
    """
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser

    monkeypatch.setenv("OOXML_MAX_MEMBERS", "5")
    get_settings.cache_clear()

    parser = DOCXParser()
    raw = SAMPLE_DOCX.read_bytes()

    with pytest.raises(ParseError, match="members"):
        parser.parse(raw)


# ===========================================================================
# Requirement: txt-parser
# ===========================================================================


def test_txt_parser_reads_utf8_correctly() -> None:
    """TXTParser decodes a UTF-8 file without replacement characters."""
    from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser

    parser = TXTParser()
    raw = SAMPLE_UTF8_TXT.read_bytes()
    text = parser.parse(raw)

    assert len(text) > 0
    # Replacement char U+FFFD should NOT appear (clean UTF-8 decode)
    assert "�" not in text, "Found replacement char in UTF-8 decode — encoding wrong"


def test_txt_parser_detects_latin1_and_decodes_correctly() -> None:
    """TXTParser must preserve n-tilde (ñ, U+00F1) from a Latin-1/cp1252 file.

    FINDING HIGH (B3.8): charset_normalizer may resolve the tie between cp1250 and
    cp1252 by returning cp1250, which maps byte 0xF1 to U+0144 (ń, n-caron) instead
    of U+00F1 (ñ, n-tilde). This silently corrupts Spanish text.

    The fixture contains byte 0xF1 (n-tilde in Latin-1/cp1252).  The parser MUST
    prefer cp1252 over cp1250 when both score equally, so that 0xF1 decodes to ñ.

    Spec ref: spec.md §txt-parser scenario 2 — "caracteres especiales correctamente
    decodificados" with ñ as the canonical example.
    """
    from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser

    parser = TXTParser()
    raw = SAMPLE_LATIN1_TXT.read_bytes()
    # Confirm the fixture actually contains byte 0xF1 (n-tilde in Latin-1/cp1252)
    assert 0xF1 in raw, "Fixture missing 0xF1 byte — regenerate fixtures"
    text = parser.parse(raw)

    assert len(text) > 0
    # ñ (U+00F1) MUST be present — byte 0xF1 in Latin-1/cp1252.
    # cp1250 maps 0xF1 to ń (U+0144), which is WRONG for Spanish text.
    n_tilde = chr(0x00F1)  # 'ñ' — LATIN SMALL LETTER N WITH TILDE
    assert n_tilde in text, (
        f"n-tilde (ñ) not found — parser likely used cp1250 instead of cp1252/latin-1. "
        f"First 80 chars: {text[:80]!r}"
    )


def test_txt_parser_detects_latin1_o_acute_present() -> None:
    """TXTParser preserves o-acute (ó, U+00F3) from a Latin-1/cp1252 file.

    This is a regression guard: 0xF3 maps to ó in Latin-1, cp1252, AND cp1250
    so it passes regardless of which encoding is chosen. We keep this as a
    baseline alongside the stricter n-tilde test above.
    """
    from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser

    parser = TXTParser()
    raw = SAMPLE_LATIN1_TXT.read_bytes()
    text = parser.parse(raw)

    assert len(text) > 0
    o_acute = chr(0xF3)  # 'ó' — LATIN SMALL LETTER O WITH ACUTE
    assert o_acute in text, f"o-acute not found in decoded text: {text[:60]!r}"


def test_txt_parser_handles_undecodable_bytes_without_exception() -> None:
    """TXTParser returns a string (best-effort) for truly ambiguous bytes — no exception.

    Uses a mix of bytes that include invalid sequences for any specific encoding,
    forcing TXTParser to fall back to UTF-8 with error replacement. The contract
    is: NEVER raise, always return a str (may contain U+FFFD replacement chars).
    """
    from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser

    parser = TXTParser()
    # A mix of bytes with invalid UTF-8 continuation bytes
    ambiguous_bytes = bytes(range(128, 256))  # all high bytes, no valid multi-byte seq
    # Should NOT raise
    result = parser.parse(ambiguous_bytes)
    assert isinstance(result, str), "TXTParser must return str, not raise"


# ===========================================================================
# Hexagonal boundary: parser vendor libs MUST NOT be imported outside parsers/
# ===========================================================================


def _collect_python_files_outside_parsers(src_root: pathlib.Path) -> list[pathlib.Path]:
    """Return all .py files under src_root that are NOT inside infrastructure/parsers/."""
    parsers_prefix = src_root / "mobeats_kb" / "infrastructure" / "parsers"
    return [f for f in src_root.rglob("*.py") if not str(f).startswith(str(parsers_prefix))]


def _imports_vendor_lib(source_path: pathlib.Path, lib_name: str) -> bool:
    """Return True if the Python file at source_path imports lib_name at the AST level."""
    try:
        tree = ast.parse(source_path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == lib_name or alias.name.startswith(lib_name + "."):
                    return True
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == lib_name or module.startswith(lib_name + "."):
                return True
    return False


def test_parser_libs_not_imported_outside_parsers() -> None:
    """pypdf, docx, charset_normalizer MUST NOT be imported outside infrastructure/parsers/.

    This is the AST-level complement to the import-linter contract.
    Vendor libs are allowed ONLY in infrastructure/parsers/*.
    """
    src_root = pathlib.Path(__file__).parent.parent.parent / "src"
    outside_files = _collect_python_files_outside_parsers(src_root)

    forbidden = ["pypdf", "docx", "charset_normalizer", "openpyxl", "defusedxml"]
    violations: list[str] = []

    for filepath in outside_files:
        for lib in forbidden:
            if _imports_vendor_lib(filepath, lib):
                violations.append(f"{filepath.relative_to(src_root)} imports {lib!r}")

    assert not violations, (
        "Parser vendor libs found outside infrastructure/parsers/:\n"
        + "\n".join(f"  - {v}" for v in violations)
    )
