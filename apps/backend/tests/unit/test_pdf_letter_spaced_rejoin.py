"""Letter-spaced PDF lines are rejoined by PDFParser (spec text-parsers §pdf-parser).

Root cause (Engram #3099): pypdf 6.13.0 ``extract_text()`` on Canva-style PDFs
that position every glyph individually emits "letter-spaced" lines — letters
separated by ONE space, words by TWO or more. Word boundaries survive, so the
parser rejoins those lines and leaves every other line byte-identical.

The PDF fixture is built in memory by ``tests/support/letter_spaced_pdf.py``, whose
docstring explains why its construction IS the specification of the defect. It
lives there because the reingest ops tests need the same file. Never a real user PDF.
"""

from __future__ import annotations

import io

from mobeats_kb.infrastructure.parsers import pdf_parser
from tests.support.letter_spaced_pdf import make_letter_spaced_pdf


def _rejoin_letter_spaced_lines(text: str) -> str:
    # Attribute access at call time (not a module-level import) so a missing
    # helper fails the test, never the collection of the whole file.
    return pdf_parser.rejoin_letter_spaced_lines(text)


# ---------------------------------------------------------------------------
# Fixture: synthetic per-glyph-kerned PDF
# ---------------------------------------------------------------------------

_LETTER_SPACED_SOURCE = "y realizo el analisis"


def test_fixture_reproduces_letter_spacing_with_raw_pypdf() -> None:
    """Guard on the fixture itself: raw pypdf extraction IS letter-spaced.

    Without this, a pypdf upgrade that stopped emitting the spacing would turn
    the parser test below into a test that cannot fail.
    """
    import pypdf

    raw = make_letter_spaced_pdf(_LETTER_SPACED_SOURCE)
    extracted = pypdf.PdfReader(io.BytesIO(raw)).pages[0].extract_text()

    assert "y  r e a l i z o  e l  a n a l i s i s" in extracted


def test_pdf_parser_rejoins_letter_spaced_line_keeping_word_boundaries() -> None:
    raw = make_letter_spaced_pdf(_LETTER_SPACED_SOURCE)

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
