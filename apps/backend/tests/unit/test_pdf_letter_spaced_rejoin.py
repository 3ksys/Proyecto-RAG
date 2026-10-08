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


def test_rejoin_ratio_threshold_is_strict() -> None:
    # 10 tokens, exactly 7 single letters (and 7 single characters) -> 0.7, NOT > 0.7.
    seven_of_ten = "a b c d e f g hola mundo bien"

    assert _rejoin_letter_spaced_lines(seven_of_ten) == seven_of_ten


def test_rejoin_token_floor_is_strict_for_lines_with_five_letters() -> None:
    # Five letters never pass the letters floor, so only the alphabetic-ratio
    # branch can decide these two lines, and it is the token floor that does.
    five_tokens = "a b c d e"

    assert _rejoin_letter_spaced_lines(five_tokens) == five_tokens
    # 6 tokens, 5 letters: 5/6 = 0.83 > 0.7.
    assert _rejoin_letter_spaced_lines("a b c d e :") == "abcde:"
    assert _rejoin_letter_spaced_lines("a b c d e f") == "abcdef"


def test_rejoin_keeps_rejoining_five_letter_labels_of_the_alphabetic_ratio_rule() -> None:
    # Rejoined before this change (5 letters / 6 or 7 tokens > 0.7); the letters
    # floor alone (> 5) would leave them letter-spaced, and the reingest run
    # detector (> 5 letters in a row) never sees a 5-letter run: a silent loss.
    assert _rejoin_letter_spaced_lines("F e c h a :") == "Fecha:"
    assert _rejoin_letter_spaced_lines("F i r m a :") == "Firma:"
    assert _rejoin_letter_spaced_lines("T o t a l :  $1.500") == "Total: $1.500"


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


# Template date header, shape measured on the real dev files (SCOPED-001): 16 tokens,
# all single-character, 11 of them letters. The old alphabetic-only ratio gave
# 11/16 = 0.6875, so it was never rejoined and the source stayed STILL_SPACED.
_DATE_HEADER = "F e c h a :  A g o s t o  2 0 2 6"


def test_rejoin_counts_digits_and_punctuation_as_single_characters() -> None:
    # 12/12 single-character tokens, 9 letters.
    assert _rejoin_letter_spaced_lines("R e s u l t a d o  9 9 %") == "Resultado 99%"
    # 16/16, 11 letters; the colon stays attached to its word.
    assert _rejoin_letter_spaced_lines(_DATE_HEADER) == "Fecha: Agosto 2026"
    # 19/19, 8 letters (old alphabetic-only ratio: 8/19 = 0.42).
    phone = "T e l é f o n o :  5 5 1 2 3 4 5 6 7 8"
    assert _rejoin_letter_spaced_lines(phone) == "Teléfono: 5512345678"


def test_rejoin_requires_more_than_five_single_letters() -> None:
    # All single-character, but too few letters: a table row, an enumeration.
    digit_row = "1 2 3 4 5 6 7 8"
    five_letter_enumeration = "a ) b ) c ) d ) e )"
    five_letters_and_digits = "a b c d e 1 2 %"

    assert _rejoin_letter_spaced_lines(digit_row) == digit_row
    assert _rejoin_letter_spaced_lines(five_letter_enumeration) == five_letter_enumeration
    assert _rejoin_letter_spaced_lines(five_letters_and_digits) == five_letters_and_digits
    # Six letters is more than five: accepted cost, the enumeration is fused.
    assert _rejoin_letter_spaced_lines("a ) b ) c ) d ) e ) f )") == "a)b)c)d)e)f)"


def test_rejoin_leaves_healthy_prose_with_low_single_character_ratio_untouched() -> None:
    # 8 tokens, 1 single-character -> 0.125, the order of a healthy PDF.
    line = "El informe trimestral se entrega a fin"

    assert _rejoin_letter_spaced_lines(line) == line


def test_rejoin_counts_accented_letters_as_letters() -> None:
    line = "y  r e a l i z ó  e l  a n á l i s i s"

    assert _rejoin_letter_spaced_lines(line) == "y realizó el análisis"


def test_rejoin_is_idempotent() -> None:
    once = _rejoin_letter_spaced_lines(_MIXED_PAGE)

    assert _rejoin_letter_spaced_lines(once) == once
