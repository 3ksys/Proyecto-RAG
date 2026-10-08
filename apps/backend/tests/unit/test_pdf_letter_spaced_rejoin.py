"""Letter-spaced PDF lines are rejoined by PDFParser (spec text-parsers §pdf-parser).

Root cause (Engram #3099): pypdf 6.13.0 ``extract_text()`` on Canva-style PDFs
that position every glyph individually emits "letter-spaced" lines — letters
separated by ONE space, words by TWO or more. Word boundaries survive, so the
parser rejoins those lines and leaves every other line byte-identical.

The PDF fixture is built IN MEMORY (precedent:
``test_parsers_do_not_sanitize_nul_themselves.py``) because its construction IS
the specification of the defect: a ``TJ`` array with a kerning adjustment after
every glyph (pypdf inserts one space per adjustment, ``_page.py`` TJ handling)
plus a literal space glyph at word boundaries (which adds the second space).
fpdf2 ``set_char_spacing`` does NOT reproduce it — pypdf extracts that one as
clean text — so the content stream is written by hand. Never a real user PDF.
"""

from __future__ import annotations

import io

from mobeats_kb.infrastructure.parsers import pdf_parser


def _rejoin_letter_spaced_lines(text: str) -> str:
    # Attribute access at call time (not a module-level import) so a missing
    # helper fails the test, never the collection of the whole file.
    return pdf_parser._rejoin_letter_spaced_lines(text)


# ---------------------------------------------------------------------------
# Fixture: synthetic per-glyph-kerned PDF
# ---------------------------------------------------------------------------

_LETTER_SPACED_SOURCE = "y realizo el analisis"
_KERNING_PER_GLYPH = -400  # thousandths of text space; > half a space width


def _content_stream_with_per_glyph_kerning(text: str) -> bytes:
    """One ``TJ`` array: every glyph (spaces included) followed by a kerning gap."""
    parts = " ".join(f"({ch}) {_KERNING_PER_GLYPH}" for ch in text)
    return f"BT /F1 12 Tf 72 720 Td [{parts}] TJ ET".encode("latin-1")


def _make_letter_spaced_pdf(text: str) -> bytes:
    """A minimal single-page PDF (Helvetica core font) around the content stream."""
    content = _content_stream_with_per_glyph_kerning(text)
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


def test_fixture_reproduces_letter_spacing_with_raw_pypdf() -> None:
    """Guard on the fixture itself: raw pypdf extraction IS letter-spaced.

    Without this, a pypdf upgrade that stopped emitting the spacing would turn
    the parser test below into a test that cannot fail.
    """
    import pypdf

    raw = _make_letter_spaced_pdf(_LETTER_SPACED_SOURCE)
    extracted = pypdf.PdfReader(io.BytesIO(raw)).pages[0].extract_text()

    assert "y  r e a l i z o  e l  a n a l i s i s" in extracted


def test_pdf_parser_rejoins_letter_spaced_line_keeping_word_boundaries() -> None:
    raw = _make_letter_spaced_pdf(_LETTER_SPACED_SOURCE)

    text = pdf_parser.PDFParser().parse(raw)

    assert "y realizo el analisis" in text


# ---------------------------------------------------------------------------
# Pure helper
# ---------------------------------------------------------------------------


def test_rejoin_leaves_normal_spanish_line_with_single_letter_words_untouched() -> None:
    line = "Juan y a veces Ana o Luis van a la oficina"

    assert _rejoin_letter_spaced_lines(line) == line


def test_rejoin_thresholds_are_strict() -> None:
    five_tokens = "a b c d e"
    # 10 tokens, exactly 7 single letters -> ratio 0.7, NOT > 0.7.
    seven_of_ten = "a b c d e f g hola mundo bien"

    assert _rejoin_letter_spaced_lines(five_tokens) == five_tokens
    assert _rejoin_letter_spaced_lines(seven_of_ten) == seven_of_ten
    assert _rejoin_letter_spaced_lines("a b c d e f") == "abcdef"


_MIXED_PAGE = (
    "Informe de resultados del laboratorio\n"
    "y  r e a l i z o  e l  a n a l i s i s\n"
    "Juan y a veces Ana o Luis van a la oficina"
)


def test_rejoin_changes_only_letter_spaced_lines_in_mixed_page() -> None:
    result = _rejoin_letter_spaced_lines(_MIXED_PAGE)

    assert result == (
        "Informe de resultados del laboratorio\n"
        "y realizo el analisis\n"
        "Juan y a veces Ana o Luis van a la oficina"
    )


def test_rejoin_counts_digits_and_punctuation_in_denominator_only() -> None:
    # 12 tokens, 9 single letters -> 0.75 > 0.7.
    assert _rejoin_letter_spaced_lines("R e s u l t a d o  9 9 %") == "Resultado 99%"
    # 8 tokens, 5 single letters + 3 digit/punct tokens -> 0.625: untouched.
    # (If digits counted as letters it would be 1.0 and get rejoined.)
    digits_heavy = "a b c d e 1 2 %"
    assert _rejoin_letter_spaced_lines(digits_heavy) == digits_heavy


def test_rejoin_counts_accented_letters_as_letters() -> None:
    line = "y  r e a l i z ó  e l  a n á l i s i s"

    assert _rejoin_letter_spaced_lines(line) == "y realizó el análisis"


def test_rejoin_is_idempotent() -> None:
    once = _rejoin_letter_spaced_lines(_MIXED_PAGE)

    assert _rejoin_letter_spaced_lines(once) == once
