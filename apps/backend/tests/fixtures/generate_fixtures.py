# -*- coding: utf-8 -*-
"""Generate test fixtures for apps/backend/tests/fixtures/.

Run from apps/backend/:
    uv run python tests/fixtures/generate_fixtures.py

Dev-deps used (must be in [dependency-groups].dev in pyproject.toml):
    - fpdf2       -- generates PDF files (pure Python, no Ghostscript required)
    - python-docx -- generates DOCX files

Produced files (all in the same directory as this script):
    sample.pdf          PDF with 3 paragraphs of extractable text (>= 100 chars)
    sample_no_text.pdf  PDF with a blank page (no text layer -> extract_text() == "")
    sample.docx         DOCX with 3 paragraphs and 1 table row
    sample_empty.docx   DOCX with no text paragraphs
    sample_utf8.txt     UTF-8 plain text file
    sample_latin1.txt   Latin-1 encoded file with special chars (n-tilde, e-acute)

Reproducibility: re-run this script at any time to regenerate all fixtures from
scratch.  The output is deterministic given the same fpdf2 and python-docx
versions recorded in uv.lock.
"""

from __future__ import annotations

import pathlib

FIXTURES_DIR = pathlib.Path(__file__).parent


# ---------------------------------------------------------------------------
# PDF fixtures -- generated with fpdf2
# NOTE: fpdf2 Helvetica core font is Latin-1 (ISO 8859-1). All text passed
# to pdf.cell / pdf.multi_cell MUST be ASCII-safe to avoid FPDFUnicodeEncodingException.
# ---------------------------------------------------------------------------

def _make_sample_pdf() -> None:
    """PDF with 3 paragraphs of extractable text (>= 100 chars total)."""
    from fpdf import FPDF  # type: ignore[import]

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)

    paragraphs = [
        (
            "Mobeats Knowledge Platform - Sample Document Paragraph One. "
            "This paragraph contains enough text for the parser tests to verify "
            "that the PDF parser extracts readable content correctly."
        ),
        (
            "Paragraph Two: The platform supports ingestion of PDF, DOCX, and TXT files. "
            "Each parser returns clean UTF-8 text suitable for downstream chunking and "
            "embedding workflows."
        ),
        (
            "Paragraph Three: charset-normalizer detects encodings automatically. "
            "pypdf extracts text from embedded text layers. python-docx reads OOXML "
            "paragraph nodes. All parsers implement the same Parser ABC interface."
        ),
    ]

    for para in paragraphs:
        pdf.multi_cell(0, 10, para)
        pdf.ln(4)

    out = FIXTURES_DIR / "sample.pdf"
    pdf.output(str(out))
    print(f"  wrote {out}  ({out.stat().st_size} bytes)")


def _make_sample_no_text_pdf() -> None:
    """PDF with a single blank white page -- no text layer.

    Strategy: create a PDF page with no text calls so pypdf.page.extract_text()
    returns an empty string ("").  fpdf2 emits a valid PDF structure but with an
    empty content stream when no text or drawing calls are made.
    """
    from fpdf import FPDF  # type: ignore[import]

    pdf = FPDF()
    pdf.add_page()
    # Intentionally write NO text -- blank page only.
    out = FIXTURES_DIR / "sample_no_text.pdf"
    pdf.output(str(out))
    print(f"  wrote {out}  ({out.stat().st_size} bytes)")


# ---------------------------------------------------------------------------
# DOCX fixtures -- generated with python-docx
# ---------------------------------------------------------------------------

def _make_sample_docx() -> None:
    """DOCX with 3 paragraphs and 1 single-row table."""
    import docx  # type: ignore[import]  # python-docx

    doc = docx.Document()
    doc.add_paragraph("Mobeats Knowledge Platform -- DOCX fixture paragraph one.")
    doc.add_paragraph(
        "This DOCX fixture verifies that DOCXParser correctly extracts "
        "text from paragraph nodes via python-docx."
    )
    doc.add_paragraph("Third paragraph: testing charset and encoding edge cases.")

    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Column A"
    table.cell(0, 1).text = "Column B"

    out = FIXTURES_DIR / "sample.docx"
    doc.save(str(out))
    print(f"  wrote {out}  ({out.stat().st_size} bytes)")


def _make_sample_empty_docx() -> None:
    """DOCX with no text paragraphs (empty document)."""
    import docx  # type: ignore[import]  # python-docx

    doc = docx.Document()
    # python-docx always adds one empty paragraph by default.
    # Clear it so there is no text content.
    for para in doc.paragraphs:
        para.clear()

    out = FIXTURES_DIR / "sample_empty.docx"
    doc.save(str(out))
    print(f"  wrote {out}  ({out.stat().st_size} bytes)")


# ---------------------------------------------------------------------------
# TXT fixtures -- written directly (no external lib needed)
# ---------------------------------------------------------------------------

def _make_sample_utf8_txt() -> None:
    """UTF-8 plain text with a mix of ASCII and non-ASCII characters.

    The em-dash, euro sign, and curly quotes are all valid UTF-8 sequences
    but illegal in Latin-1. charset_normalizer should detect UTF-8 here.
    """
    # Build text via byte escapes to avoid source-file encoding issues.
    text = (
        "Mobeats Knowledge Platform \xe2\x80\x94 UTF-8 fixture.\n"
        "This file contains standard ASCII text and a few multi-byte characters: "
        "euro sign \xe2\x82\xac, em dash \xe2\x80\x94, and curly quotes.\n"
        "The TXTParser should decode this without any replacement characters.\n"
    )
    out = FIXTURES_DIR / "sample_utf8.txt"
    out.write_bytes(text.encode("latin-1"))
    # Actually encode as UTF-8 raw bytes (the string contains unicode escapes)
    # Re-encode properly:
    text_proper = (
        "Mobeats Knowledge Platform — UTF-8 fixture.\n"
        "This file contains standard ASCII text and a few multi-byte characters: "
        "euro sign €, em dash —, and curly quotes.\n"
        "The TXTParser should decode this without any replacement characters.\n"
    )
    out.write_bytes(text_proper.encode("utf-8"))
    print(f"  wrote {out}  ({out.stat().st_size} bytes)")


def _make_sample_latin1_txt() -> None:
    """Latin-1 encoded file containing characters that are illegal in UTF-8.

    Includes: n-tilde (0xF1), o-acute (0xF3), e-acute (0xE9), u-acute (0xFA),
    i-diaeresis (0xEF), and other Latin-1 specific bytes.
    charset_normalizer should detect Latin-1 (or windows-1252) and decode these
    correctly so that the decoded text contains the expected accented characters.
    """
    # Build as Latin-1 byte string using explicit byte values for special chars.
    # 0xF3 = o-acute (o with accent)
    # 0xFA = u-acute
    # 0xE9 = e-acute
    # 0xEF = i-diaeresis
    # 0xE1 = a-acute
    lines = [
        b"Canci\xf3n de prueba para Mobeats.\n",
        b"El m\xfasico toca el piano con pasi\xf3n.\n",
        b"Tambi\xe9n hay notas en franc\xe9s: caf\xe9 et na\xefvet\xe9.\n",
        b"Y en espa\xf1ol: gu\xedn, ma\xeds, ra\xedz.\n",
    ]
    out = FIXTURES_DIR / "sample_latin1.txt"
    out.write_bytes(b"".join(lines))
    print(f"  wrote {out}  ({out.stat().st_size} bytes)")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    print(f"Generating fixtures in: {FIXTURES_DIR}")
    _make_sample_pdf()
    _make_sample_no_text_pdf()
    _make_sample_docx()
    _make_sample_empty_docx()
    _make_sample_utf8_txt()
    _make_sample_latin1_txt()
    print("Done. All fixtures generated.")


if __name__ == "__main__":
    main()
