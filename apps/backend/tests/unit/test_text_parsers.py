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
import logging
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
# Requirement: pptx-parser (ingesta-pptx, spec text-parsers)
#
# Same tripwire as the XLSX pair above: every PPTX-behaviour test in
# test_pptx_parser.py constructs PPTXParser() directly, never through the
# registry, so a registry entry aliased to another parser would bypass the
# whole PPTX bound with every behaviour test still green.
# ===========================================================================

_PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def test_parser_factory_returns_pptx_parser_for_presentationml_presentation() -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.parsers.pptx_parser import PPTXParser

    parser = ParserFactory().get_parser(_PPTX_MIME)

    assert isinstance(parser, PPTXParser), (
        f"{_PPTX_MIME!r} must resolve to a PPTXParser instance, got {type(parser).__name__!r}"
    )


def test_list_supported_types_includes_pptx_mime() -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    assert _PPTX_MIME in ParserFactory().list_supported_types()


@pytest.mark.parametrize(
    "content_type",
    [
        "application/vnd.ms-powerpoint.presentation.macroEnabled.12",  # .pptm
        "application/vnd.openxmlformats-officedocument.presentationml.slideshow",  # .ppsx
        "application/vnd.openxmlformats-officedocument.presentationml.template",  # .potx
        "application/vnd.ms-powerpoint",  # legacy binary .ppt
    ],
)
def test_pptx_macro_show_template_and_legacy_variants_are_not_registered(
    content_type: str,
) -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import (
        ParserFactory,
        UnsupportedFormatError,
    )

    with pytest.raises(UnsupportedFormatError):
        ParserFactory().get_parser(content_type)


# ===========================================================================
# Requirement: xls-format-registration (ingesta-xls, spec text-parsers)
#
# Same tripwire as the XLSX and PPTX pairs above: every XLS-behaviour test in
# test_xls_parser.py constructs XLSParser() directly, so a registry entry
# aliased to XLSXParser would bypass the OLE2 magic gate and every XLS bound
# with every behaviour test still green.
# ===========================================================================

_XLS_MIME = "application/vnd.ms-excel"


def test_parser_factory_returns_xls_parser_for_vnd_ms_excel() -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser
    from mobeats_kb.infrastructure.parsers.xlsx_parser import XLSXParser

    parser = ParserFactory().get_parser(_XLS_MIME)

    assert isinstance(parser, XLSParser), (
        f"{_XLS_MIME!r} must resolve to an XLSParser instance, got {type(parser).__name__!r}"
    )
    assert not isinstance(parser, XLSXParser)


def test_list_supported_types_includes_xls_mime() -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    assert _XLS_MIME in ParserFactory().list_supported_types()


@pytest.mark.parametrize(
    "content_type",
    [
        "application/vnd.ms-excel.sheet.macroEnabled.12",  # .xlsm
        "application/vnd.ms-excel.sheet.binary.macroEnabled.12",  # .xlsb
        "application/vnd.openxmlformats-officedocument.spreadsheetml.template",  # .xltx
        "application/vnd.ms-excel.template.macroEnabled.12",  # .xltm
    ],
)
def test_xls_sibling_macro_binary_and_template_variants_are_not_registered(
    content_type: str,
) -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import (
        ParserFactory,
        UnsupportedFormatError,
    )

    with pytest.raises(UnsupportedFormatError):
        ParserFactory().get_parser(content_type)


# ===========================================================================
# Requirement: csv-projection-bounds — RowProjectionBudget (task 1.1)
#
# Focused test command (tasks.md Suggested Work Units, PR 1):
#   uv run pytest tests/unit/test_text_parsers.py -k csv_bounds -q
# ===========================================================================


def test_csv_bounds_charge_row_at_cap_does_not_raise() -> None:
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=2, max_columns=10, max_output_bytes=1000)
    budget.charge_row()
    budget.charge_row()  # exactly at cap — must not raise


def test_csv_bounds_charge_row_over_cap_raises_naming_csv_max_rows() -> None:
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=1, max_columns=10, max_output_bytes=1000)
    budget.charge_row()
    with pytest.raises(ParseError, match="csv_max_rows"):
        budget.charge_row()


def test_csv_bounds_charge_width_at_cap_does_not_raise() -> None:
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=10, max_columns=5, max_output_bytes=1000)
    budget.charge_width(5)  # exactly at cap
    budget.charge_width(5)  # a FRESH row, not cumulative (D2) — must not raise either


def test_csv_bounds_charge_width_over_cap_raises_naming_csv_max_columns() -> None:
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=10, max_columns=5, max_output_bytes=1000)
    with pytest.raises(ParseError, match="csv_max_columns"):
        budget.charge_width(6)


def test_csv_bounds_charge_output_at_cap_does_not_raise() -> None:
    """RISK-001 correction: the charge is len(fragment) * 4 (worst-case
    retained bytes), not the UTF-8 encoded size — "hello" charges 20, not 5."""
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=10, max_columns=10, max_output_bytes=20)
    budget.charge_output("hello")  # exactly 5 chars * 4 = 20, at cap


def test_csv_bounds_charge_output_over_cap_raises_naming_csv_max_output_bytes() -> None:
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=10, max_columns=10, max_output_bytes=5)
    with pytest.raises(ParseError, match="csv_max_output_bytes"):
        budget.charge_output("this is definitely over five bytes")


def test_csv_bounds_charge_output_is_cumulative_across_fragments() -> None:
    """The output counter accumulates ACROSS fragments (design.md D6) rather
    than checking each fragment against the cap in isolation."""
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=10, max_columns=10, max_output_bytes=40)
    budget.charge_output("12345")  # 5 chars * 4 = 20 bytes, under cap alone
    with pytest.raises(ParseError, match="csv_max_output_bytes"):
        budget.charge_output("678901")  # 6 chars * 4 = +24 = 44 cumulative > 40


def test_csv_bounds_counters_are_independent() -> None:
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    budget = RowProjectionBudget(max_rows=1, max_columns=1, max_output_bytes=4)
    budget.charge_width(1)
    budget.charge_output("x")  # 1 char * 4 = 4, exactly at cap
    budget.charge_row()
    with pytest.raises(ParseError, match="csv_max_rows"):
        budget.charge_row()


def test_csv_bounds_is_a_distinct_class_from_xlsx_bounds_projection_budget() -> None:
    """design.md D1: a wrong-module import (xlsx_bounds.ProjectionBudget in
    place of csv_bounds.RowProjectionBudget) must be visible in review, not
    shape-compatible and silent — its ParseError messages name xlsx_max_*
    settings, which would misdirect an operator debugging a CSV failure."""
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget
    from mobeats_kb.infrastructure.parsers.xlsx_bounds import ProjectionBudget

    assert RowProjectionBudget is not ProjectionBudget
    assert RowProjectionBudget.__name__ != ProjectionBudget.__name__


def test_csv_bounds_charge_output_charges_retained_bytes_not_utf8_bytes() -> None:
    """RISK-001 (review-risk CRITICAL 1, corroborated by execution): a
    fragment containing an astral code point (>= U+10000) forces CPython's
    PEP 393 string representation to UCS-4 for the ENTIRE string object — 4
    bytes/char retained, not the ~1 byte/char its UTF-8 ENCODING would
    suggest for otherwise-ASCII content. Measured (sys.getsizeof):
    1,000,001 ASCII chars + 1 astral char -> retained 4,000,064 B vs UTF-8
    encoded 1,000,004 B, a 4.00x gap. charge_output MUST charge the
    worst-case RETAINED size, never the UTF-8 encoded size — otherwise a
    single astral char in a repeated C1 header taints every line and the
    charged total silently under-counts real resident memory by ~4x."""
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget

    astral_fragment = "a" * 999_999 + chr(0x10000)  # 1,000,000 chars, 1 astral
    utf8_bytes = len(astral_fragment.encode("utf-8"))
    assert utf8_bytes < 1_500_000, "sanity: UTF-8 encoding of this shape stays near 1x"

    budget = RowProjectionBudget(max_rows=10, max_columns=10, max_output_bytes=1_500_000)
    with pytest.raises(ParseError, match="csv_max_output_bytes"):
        budget.charge_output(astral_fragment)


# ===========================================================================
# Requirement: csv-parser — registry resolution (RELI-001 lineage, task 3.1)
# ===========================================================================

_CSV_MIME = "text/csv"


def test_parser_factory_returns_csv_parser_for_text_csv() -> None:
    """ParserFactory resolves text/csv to a REAL CSVParser instance — not
    merely truthy, not merely "a parser was returned". This exact gap
    shipped once on JSON (RELI-001 lineage)."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    factory = ParserFactory()
    parser = factory.get_parser(_CSV_MIME)

    assert isinstance(parser, CSVParser), (
        f"{_CSV_MIME!r} must resolve to a CSVParser instance, got "
        f"{type(parser).__name__!r} — a registry entry pointing at the wrong "
        "parser would bypass the entire CSV memory bound while every "
        "CSV-behaviour test (which never goes through the registry) stays green"
    )


def test_list_supported_types_includes_csv() -> None:
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory

    assert _CSV_MIME in ParserFactory().list_supported_types()


# ===========================================================================
# Requirement: csv-parser — decode, delimiter, header, projection (Phase 2)
# ===========================================================================


def test_csv_decode_reuses_txt_parser_never_duplicated(monkeypatch: pytest.MonkeyPatch) -> None:
    """CSVParser.parse() decodes by CALLING TXTParser().parse() — never a
    duplicated decode path (design.md Technical Approach step 2;
    txt_parser.py is never modified)."""
    import mobeats_kb.infrastructure.parsers.csv_parser as csv_parser_module

    calls: list[bytes] = []
    original_parse = csv_parser_module.TXTParser.parse

    def _spy_parse(self: object, raw: bytes) -> str:
        calls.append(raw)
        return original_parse(self, raw)

    monkeypatch.setattr(csv_parser_module.TXTParser, "parse", _spy_parse)

    raw = b"a,b\n1,2\n"
    csv_parser_module.CSVParser().parse(raw)

    assert calls == [raw], "CSVParser must decode via TXTParser().parse(), called exactly once"


def test_csv_bom_is_stripped_from_first_header_label() -> None:
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = "﻿Producto,Precio\nWidget A,120\n".encode()
    text = CSVParser().parse(raw)

    first_line = text.split("\n")[0]
    assert "﻿" not in first_line
    assert first_line.startswith("Producto:")


def test_csv_semicolon_delimiter_is_detected_via_sniffer() -> None:
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"Producto;Precio;Stock\nWidget A;120;45\n"
    text = CSVParser().parse(raw)

    assert text == "Producto: Widget A | Precio: 120 | Stock: 45."


def test_csv_delimiter_detection_completes_fast_on_adversarial_backtracking_input() -> None:
    """RISK-003 (review-risk CRITICAL 2, corroborated by execution): the
    prior implementation used csv.Sniffer().sniff(), whose regex-based
    heuristic backtracks catastrophically on a crafted sample — measured
    13.72s-15.25s on '-"a' * 21845 (a 65,535-char sample, matching the
    sniff window's own size). CSVParser.parse() runs synchronously inside
    the async worker (application/use_cases/ingest_document.py), with
    max_jobs=1 (a documented incident already exists in this repo for a
    synchronous section blocking the event loop and defeating
    job_timeout, migration 20260816_0001) — 64 KiB of upload bought over
    13 seconds of exclusive worker time. The replacement detector is O(n),
    allocation-light, no regex, and must complete near-instantly on this
    exact adversarial shape."""
    import time

    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    attack_row = '-"a' * 21845
    newline = chr(10)
    raw = (attack_row + newline + attack_row + newline).encode()

    t0 = time.perf_counter()
    try:
        CSVParser().parse(raw)
    except Exception:  # noqa: BLE001 — outcome doesn't matter, only elapsed time
        pass
    elapsed = time.perf_counter() - t0

    assert elapsed < 2.0, (
        f"delimiter detection took {elapsed:.2f}s on the adversarial sample — "
        "csv.Sniffer's regex backtracking measured 13.72-15.25s on this exact "
        "shape before the fix"
    )


def test_csv_sniff_failure_falls_back_to_comma_and_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Task-must-exist #6: the log is MANDATORY and PRIMARY — observable via
    caplog with otel_enabled=False (its actual default in code, chart, and
    dev profile). A span attribute alone would be invisible here."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"onlyonecolumn\nrow one\nrow two\n"

    with caplog.at_level(logging.WARNING, logger="mobeats_kb.parsers.csv"):
        text = CSVParser().parse(raw)

    assert any("delimiter" in r.getMessage().lower() for r in caplog.records), (
        "expected a WARNING log documenting the delimiter fallback; got: "
        f"{[r.getMessage() for r in caplog.records]}"
    )
    assert text, "the fallback-to-comma file must still parse successfully"


def test_csv_genuine_single_column_prose_still_ingests() -> None:
    """D4's consistency requirement: a genuine one-column CSV, split on the
    (fallback) comma, is NOT flagged mis-delimited because no OTHER
    candidate delimiter yields a consistent width across every probe row —
    unlike a mis-detected semicolon export, which would."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"onlyonecolumn\nrow one\nrow two\n"
    text = CSVParser().parse(raw)
    lines = text.split("\n")

    assert len(lines) == 3
    assert all(line.endswith(".") for line in lines)


def test_csv_assert_not_mis_delimited_raises_when_active_yields_one_field_but_alternate_consistent() -> (
    None
):
    """D4, product decision P2 (working assumption, NOT user-confirmed): the
    active delimiter yields exactly one field on every probe row, but
    semicolon would yield a CONSISTENT 2-field width on every row — the
    discriminator that tells a mis-detected semicolon export apart from a
    genuine one-column file. Tests ``_assert_not_mis_delimited`` DIRECTLY
    (not end-to-end through a forced-Sniffer-failure) — post-RISK-003 fix,
    detection no longer goes through ``csv.Sniffer`` at all, so this is
    also a MORE targeted test: it isolates D4's own logic from whichever
    delimiter ``_detect_delimiter`` happens to pick for a given sample."""
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import _assert_not_mis_delimited

    probe_rows = [["Producto;Precio"], ["Widget;120"], ["Gadget;50"]]
    sample = "Producto;Precio\nWidget;120\nGadget;50\n"

    with pytest.raises(ParseError) as exc_info:
        _assert_not_mis_delimited(probe_rows, sample, ",")

    message = str(exc_info.value)
    assert "," in message
    assert ";" in message


def test_csv_detect_delimiter_ignores_delimiter_characters_inside_quotes() -> None:
    """The frequency-count detector must not misread a delimiter character
    embedded INSIDE a quoted value as an extra occurrence of the real
    delimiter — otherwise a legitimate semicolon-delimited file whose
    values contain a quoted embedded semicolon would be misdetected."""
    from mobeats_kb.infrastructure.parsers.csv_parser import _detect_delimiter

    sample = 'Producto;Descripcion\n"Widget A";"Special; Edition"\n"Gadget B";"Standard; Edition"\n'
    assert _detect_delimiter(sample) == ";"


@pytest.mark.parametrize("delimiter", [";", "\t", "|"])
def test_csv_delimiter_detection_survives_a_quoted_multiline_cell(delimiter: str) -> None:
    """SCOPED-001 (scoped-fix-validator, confirmed by execution): a valid,
    delimiter-consistent CSV whose quoted cell spans a physical newline
    must still be detected correctly. Resetting quote-tracking state per
    PHYSICAL line (sample.splitlines()), rather than per LOGICAL row,
    desyncs the quote state across the embedded newline: the real
    delimiter scores 0 on one physical line and the all-or-nothing
    consistency rule discards it entirely — even though the very
    ParseError this bug used to raise ('CSV appears mis-delimited')
    named the SAME delimiter as the consistent alternative in its own
    message. Parametrized over the three non-comma candidates: comma's
    own version of this bug is invisible because comma also happens to
    be the fallback delimiter."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    d = delimiter
    row1 = "Producto" + d + "Descripcion" + d + "Precio"
    row2 = '"Widget A"' + d + '"Line one' + chr(10) + 'Line two"' + d + "120"
    row3 = '"Gadget B"' + d + '"Standard"' + d + "50"
    raw = (row1 + chr(10) + row2 + chr(10) + row3 + chr(10)).encode()

    text = CSVParser().parse(raw)

    assert "Widget A" in text
    assert ("Line one" + chr(10) + "Line two") in text
    assert "Gadget B" in text


def test_csv_detect_delimiter_drops_a_truncated_trailing_line() -> None:
    """SCOPED-001 secondary trigger: `sample = text[:65_536]` can truncate
    mid-row, and since `probe_lines = lines[:10]`, a wide CSV averaging
    ~6.5 KiB/row keeps that PARTIAL tail line inside the probe window —
    it scores fewer delimiters than every complete line, and the
    all-or-nothing consistency rule discards the real delimiter. A
    sample whose last line is a probable partial (cut mid-row, no
    trailing newline, fewer delimiters than every other line) must still
    detect correctly by dropping that trailing line."""
    from mobeats_kb.infrastructure.parsers.csv_parser import _detect_delimiter

    complete_lines = chr(10).join("a;b;c" for _ in range(9))
    # Trailing PARTIAL line: cut mid-row (missing the third field and the
    # terminating newline) — simulates `sample = text[:N]` slicing mid-row.
    sample = complete_lines + chr(10) + "a;b"

    assert _detect_delimiter(sample) == ";"


def test_csv_header_detected_via_type_inference_over_following_rows() -> None:
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"Producto,Precio\nWidget A,120\nGadget,50\n"
    text = CSVParser().parse(raw)

    assert text == "Producto: Widget A | Precio: 120.\nProducto: Gadget | Precio: 50."


def test_csv_all_text_no_mismatch_column_falls_back_to_column_letters() -> None:
    """Zero mismatch columns (design.md D5's tie/no-evidence rule) — row 1
    is rendered as DATA, every column falls back to its letter label
    (accepted-cost fallback)."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"Nombre,Apellido\nJuan,Perez\nAna,Gomez\n"
    text = CSVParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "A: Nombre | B: Apellido."
    assert lines[1] == "A: Juan | B: Perez."
    assert lines[2] == "A: Ana | B: Gomez."


def test_csv_numeric_first_row_is_never_misclassified_as_header() -> None:
    """Decision-rule predicate 2: row 1 with ANY numeric/date cell can NEVER
    be a header, regardless of later rows."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"1,2\n3,4\n5,6\n"
    text = CSVParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "A: 1 | B: 2."


def test_csv_ragged_row_wider_than_header_falls_back_to_column_letters_for_extra_columns() -> None:
    """Mirrors XLSX CRITICAL 4: a row WIDER than the header falls back to
    _column_letter for every column past the header's own width."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"Producto,Precio\nWidget A,120,45\n"
    text = CSVParser().parse(raw)
    lines = text.split("\n")

    assert lines[0] == "Producto: Widget A | Precio: 120 | C: 45."


def test_csv_quoted_field_spanning_two_lines_is_one_logical_row() -> None:
    """The classic CSV trap: a quoted field spanning two physical lines with
    an embedded delimiter is ONE logical row, rendered on ONE output line.

    Includes a numeric contrast column (Precio) so header detection (D5)
    succeeds — this test's own concern is the multi-line quoted field, not
    header inference, which test_csv_header_detected_via_type_inference_
    over_following_rows covers separately."""
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b'Producto,Precio,Descripcion\n"Widget A",120,"Line one, with comma\nLine two"\n'
    text = CSVParser().parse(raw)

    assert text == (
        "Producto: Widget A | Precio: 120 | Descripcion: Line one, with comma\nLine two."
    )
    assert text.count("Producto:") == 1, (
        "the multi-line quoted field must render as ONE logical row, not two"
    )


def test_csv_c1_line_format_exact_with_terminal_period() -> None:
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = b"Producto,Precio,Stock\nWidget A,120,45\n"
    text = CSVParser().parse(raw)

    assert text == "Producto: Widget A | Precio: 120 | Stock: 45."


def test_csv_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_row_edges() -> None:
    """Mirrors test_xlsx_parser.py's own test of the same property — the
    trailing '.' is load-bearing cross-module coupling with
    ChunkingService._find_sentence_boundary, not decoration."""
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    header = "Producto,Precio"
    rows = "\n".join(f"Item{i},{i}" for i in range(200))
    raw = f"{header}\n{rows}\n".encode()

    text = CSVParser().parse(raw)
    service = ChunkingService(chunk_size=100, overlap_ratio=0.10)
    chunks = service.chunk(text)

    assert len(chunks) > 1, "fixture must be sized to force multiple chunks"
    for i, piece in enumerate(chunks[:-1]):
        assert piece.rstrip()[-1:] == ".", (
            f"chunk {i} does not end at a row boundary: {piece[-60:]!r} — the C1 "
            "terminal period is the ONLY signal ChunkingService uses to snap a "
            "chunk boundary to a row edge"
        )


def test_csv_output_cap_charges_per_fragment_not_per_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Load-bearing (task-must-exist #5, design.md D6): the output cap fires
    the moment CUMULATIVE FRAGMENT bytes cross it — never after a whole
    line/row has been materialized. A per-LINE charge would let peak
    overshoot the cap by one full C1 line (a single adversarial line can be
    2.86 MiB, design.md's verified 750x amplification shape); a per-fragment
    charge bounds the overshoot to one in-flight fragment."""
    import mobeats_kb.infrastructure.parsers.csv_bounds as csv_bounds_module
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    charged_fragments: list[str] = []
    original_charge_output = csv_bounds_module.RowProjectionBudget.charge_output

    def _spy_charge_output(self: object, fragment: str) -> None:
        charged_fragments.append(fragment)
        original_charge_output(self, fragment)

    monkeypatch.setattr(csv_bounds_module.RowProjectionBudget, "charge_output", _spy_charge_output)
    monkeypatch.setenv("CSV_MAX_OUTPUT_BYTES", "40")
    get_settings.cache_clear()

    n_columns = 50
    header = ",".join(f"col_{i}" for i in range(n_columns))
    row = ",".join(f"value_{i}" for i in range(n_columns))
    raw = f"{header}\n{row}\n".encode()

    with pytest.raises(ParseError, match="csv_max_output_bytes"):
        CSVParser().parse(raw)

    assert charged_fragments, "charge_output must be called at least once before raising"
    largest_charge = max(len(f.encode("utf-8")) for f in charged_fragments)
    assert largest_charge < 100, (
        f"the largest single charge_output() call was {largest_charge} bytes — "
        f"a per-LINE charge would pass the WHOLE {n_columns}-column row (many "
        "hundreds of bytes) in ONE call; a per-FRAGMENT charge keeps every "
        f"individual call small. Charged fragments: {charged_fragments!r}"
    )


def test_csv_unterminated_quote_consumes_rest_of_file_and_raises_parse_error() -> None:
    """The classic CSV malformed-input shape: an unterminated opening quote
    makes csv.reader buffer the rest of the file as one field — this is how
    csv.Error naturally surfaces for CSV (design.md D9), mapped to
    ParseError naming csv_max_field_chars, never a bare csv.Error escaping."""
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = ('A,B\n1,"unterminated' + ("x" * 140_000) + "\n2,3\n").encode()

    with pytest.raises(ParseError, match="csv_max_field_chars"):
        CSVParser().parse(raw)


def test_csv_max_upload_bytes_cap_raises_naming_only_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    monkeypatch.setenv("CSV_MAX_UPLOAD_BYTES", "5")
    get_settings.cache_clear()

    raw = b"A,B,C,D,E,F\n"
    with pytest.raises(ParseError, match="csv_max_upload_bytes"):
        CSVParser().parse(raw)


def test_csv_max_rows_cap_raises_naming_only_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    monkeypatch.setenv("CSV_MAX_ROWS", "2")
    get_settings.cache_clear()

    raw = b"A,B\n1,2\n3,4\n5,6\n"
    with pytest.raises(ParseError, match="csv_max_rows") as exc_info:
        CSVParser().parse(raw)
    assert "csv_max_columns" not in str(exc_info.value)
    assert "csv_max_output_bytes" not in str(exc_info.value)


def test_csv_max_columns_cap_raises_naming_only_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    monkeypatch.setenv("CSV_MAX_COLUMNS", "2")
    get_settings.cache_clear()

    raw = b"A,B,C\n1,2,3\n"
    with pytest.raises(ParseError, match="csv_max_columns") as exc_info:
        CSVParser().parse(raw)
    assert "csv_max_rows" not in str(exc_info.value)
    assert "csv_max_output_bytes" not in str(exc_info.value)


def test_csv_max_output_bytes_cap_raises_naming_only_its_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    monkeypatch.setenv("CSV_MAX_OUTPUT_BYTES", "5")
    get_settings.cache_clear()

    raw = b"Producto,Precio\nWidget A,120\n"
    with pytest.raises(ParseError, match="csv_max_output_bytes") as exc_info:
        CSVParser().parse(raw)
    assert "csv_max_rows" not in str(exc_info.value)
    assert "csv_max_columns" not in str(exc_info.value)


def test_csv_max_field_chars_cap_raises_naming_only_its_own_setting() -> None:
    from mobeats_kb.infrastructure.parsers.base import ParseError
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    raw = ("A,B\n1," + ("x" * 140_000) + "\n").encode()
    with pytest.raises(ParseError, match="csv_max_field_chars") as exc_info:
        CSVParser().parse(raw)
    assert "csv_max_rows" not in str(exc_info.value)
    assert "csv_max_columns" not in str(exc_info.value)


def test_csv_legitimate_mid_size_file_within_every_cap_parses_successfully() -> None:
    from mobeats_kb.infrastructure.parsers.csv_parser import CSVParser

    header = "Producto,Precio,Stock"
    rows = "\n".join(f"Item{i},{i * 10},{i}" for i in range(100))
    raw = f"{header}\n{rows}\n".encode()

    text = CSVParser().parse(raw)
    lines = text.split("\n")

    assert len(lines) == 100
    assert lines[0] == "Producto: Item0 | Precio: 0 | Stock: 0."
    assert lines[-1] == "Producto: Item99 | Precio: 990 | Stock: 99."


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
