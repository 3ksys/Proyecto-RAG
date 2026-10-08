"""Synthetic PDFs for the letter-spaced extraction defect (Engram #3099).

Test scaffolding, NOT production code. Shared by the parser tests and the reingest
ops tests, which must detect a letter-spaced FILE the same way the parser fixes it.

Built IN MEMORY (precedent: ``test_parsers_do_not_sanitize_nul_themselves.py``)
because the construction IS the specification of the defect: a ``TJ`` array with a
kerning adjustment after every glyph (pypdf inserts one space per adjustment,
``_page.py`` TJ handling) plus a literal space glyph at word boundaries (which adds
the second space). fpdf2 ``set_char_spacing`` does NOT reproduce it — pypdf extracts
that one as clean text — so the content stream is written by hand. Never a real
user PDF.
"""

from __future__ import annotations

import io

KERNING_PER_GLYPH = -400  # thousandths of text space; > half a space width


def _content_stream_with_per_glyph_kerning(text: str) -> bytes:
    """One ``TJ`` array: every glyph (spaces included) followed by a kerning gap."""
    parts = " ".join(f"({ch}) {KERNING_PER_GLYPH}" for ch in text)
    return f"BT /F1 12 Tf 72 720 Td [{parts}] TJ ET".encode("latin-1")


def _plain_content_stream(text: str) -> bytes:
    return f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")


def _single_page_pdf(content: bytes) -> bytes:
    """A minimal single-page PDF (Helvetica core font) around the content stream."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref_at = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref_at)
    )
    return out.getvalue()


def make_letter_spaced_pdf(text: str) -> bytes:
    """A PDF whose raw pypdf extraction is letter-spaced (letters 1 space, words 2)."""
    return _single_page_pdf(_content_stream_with_per_glyph_kerning(text))


def make_plain_pdf(text: str) -> bytes:
    """A PDF whose raw pypdf extraction is ordinary text."""
    return _single_page_pdf(_plain_content_stream(text))
