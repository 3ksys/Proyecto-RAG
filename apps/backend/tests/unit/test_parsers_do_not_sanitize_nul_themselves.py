"""Regression guard: none of the three parsers (PDF, DOCX, TXT) sanitize
U+0000 (NUL) themselves — the choke point lives exclusively in
IngestDocumentUseCase (design.md D1, spec text-sanitization requirement
sanitize-nul-single-choke-point).

This is NOT PDF-only: txt_parser.py uses `raw.decode(encoding, errors="replace")`,
which replaces INVALID byte sequences but NOT U+0000 (NUL is valid UTF-8/Latin-1),
so a NUL-laden TXT file survives parsing untouched exactly like PDF.

DOCX is a documented EXCEPTION, discovered while writing this test (not assumed
by design.md): XML 1.0 forbids the NUL character as a literal codepoint
(https://www.w3.org/TR/xml/#charsets, "Char" production excludes 0x0). Neither
python-docx (write path, via lxml) nor DOCXParser (read path, also via lxml) can
produce or accept a `.docx` whose `word/document.xml` contains a raw NUL — both
raise before any text is extracted. A NUL therefore can never reach
IngestDocumentUseCase's sanitize_text() call FROM a well-formed DOCX; the
existing `ParseError` -> `parse_failed` path already covers a
manually-corrupted DOCX that tries to smuggle one in.

Fixtures are built in-memory (fpdf2 / python-docx, both existing dev-deps) rather
than committed as binary files, so the NUL byte is visibly injected right here.

Strict TDD: these tests pass against the UNMODIFIED parsers today (2.8) — they
exist to catch a FUTURE regression where someone "helpfully" sanitizes inside a
parser, which would violate the single-choke-point invariant.
"""

from __future__ import annotations

import io
import zipfile

import pytest

from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.docx_parser import DOCXParser
from mobeats_kb.infrastructure.parsers.pdf_parser import PDFParser
from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser

# Long enough, and ASCII-heavy enough, that charset_normalizer confidently
# detects utf-8/ascii instead of mis-detecting a short NUL-containing byte
# string as UTF-16 (a real charset_normalizer heuristic — embedded NULs at
# regular byte offsets are a strong UTF-16 signal for SHORT inputs).
_PROSE_BEFORE = "This is a longer plain text document with several words in it before the null."
_PROSE_AFTER = " And here is more prose after the null character to help detection settle on utf-8."


def _make_pdf_bytes_with_nul() -> bytes:
    """A real PDF whose extractable text layer contains a U+0000 codepoint."""
    from fpdf import FPDF  # type: ignore[import]

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    # fpdf2's Helvetica core font is Latin-1; NUL (0x00) is a valid Latin-1
    # codepoint, so it can be embedded directly in the text stream.
    pdf.multi_cell(0, 10, f"{_PROSE_BEFORE}\x00{_PROSE_AFTER}")
    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()


def _make_docx_bytes_with_nul_in_xml() -> bytes:
    """A DOCX zip whose word/document.xml has a raw NUL byte spliced into the
    text run — simulating a manually-corrupted/adversarial file, since neither
    python-docx nor Word itself can PRODUCE this through the normal API (lxml
    rejects NUL at write time too).
    """
    import docx  # type: ignore[import]

    doc = docx.Document()
    doc.add_paragraph("before PLACEHOLDER after")
    src = io.BytesIO()
    doc.save(src)
    src.seek(0)

    zin = zipfile.ZipFile(src)
    xml = zin.read("word/document.xml").replace(b"PLACEHOLDER", b"\x00")

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zout:
        for item in zin.infolist():
            data = xml if item.filename == "word/document.xml" else zin.read(item.filename)
            zout.writestr(item, data)
    return out.getvalue()


def _make_txt_bytes_with_nul() -> bytes:
    """UTF-8 TXT bytes containing a raw U+0000 codepoint.

    txt_parser.py:70,79 both call raw.decode(encoding, errors="replace"). NUL is
    a valid UTF-8 byte sequence (0x00), so `errors="replace"` never touches it —
    only genuinely INVALID byte sequences get replaced with U+FFFD.
    """
    return f"{_PROSE_BEFORE}\x00{_PROSE_AFTER}".encode()


def test_pdf_parser_does_not_sanitize_nul() -> None:
    """PDFParser.parse() returns text that STILL contains U+0000."""
    parser = PDFParser()
    text = parser.parse(_make_pdf_bytes_with_nul())
    assert "\x00" in text, f"Expected U+0000 to survive PDF parsing untouched, got: {text!r}"


def test_docx_with_nul_in_xml_raises_parse_error_not_silently_sanitized() -> None:
    """A DOCX whose XML was corrupted to smuggle in a raw NUL fails at the XML
    layer (lxml, XML 1.0 forbids the NUL codepoint) BEFORE DOCXParser could ever
    see extracted text — it raises ParseError, exactly like any other corrupt
    DOCX. It does NOT silently sanitize the NUL and return clean text: that
    would be a parser doing sanitization work, violating the single-choke-point
    invariant just as surely as if it stripped NUL from valid text.
    """
    parser = DOCXParser()
    with pytest.raises(ParseError):
        parser.parse(_make_docx_bytes_with_nul_in_xml())


def test_txt_parser_does_not_sanitize_nul() -> None:
    """TXTParser.parse() returns text that STILL contains U+0000 — errors="replace"
    only replaces INVALID byte sequences, and NUL is valid UTF-8.
    """
    parser = TXTParser()
    text = parser.parse(_make_txt_bytes_with_nul())
    assert "\x00" in text, f"Expected U+0000 to survive TXT parsing untouched, got: {text!r}"
