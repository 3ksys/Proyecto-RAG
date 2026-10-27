"""Unit tests for PPTXParser (ingesta-pptx).

Spec: openspec/changes/ingesta-pptx/specs/text-parsers/spec.md (requirements
pptx-parser and pptx-projection-bounds) and
specs/archive-decompression-bound/spec.md (PPTX reuse of the bound).

Every fixture is hand-built by ``tests/support/pptx_corpus.py`` and its shape
is verified with ``verify_package_shape`` before it is trusted.

Strict TDD: this file MUST fail (RED, ModuleNotFoundError) before
``pptx_parser.py`` exists, then pass (GREEN) after.
"""

from __future__ import annotations

import builtins
import io
import pathlib
import zipfile
from typing import Any

import pytest
from defusedxml.common import DefusedXmlException

import mobeats_kb.infrastructure.parsers.pptx_parser as pptx_parser_module
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.pptx_parser import PPTXParser
from tests.support import pptx_corpus as c

# ===========================================================================
# Requirement: pptx-parser — projection
# ===========================================================================


def test_pptx_title_and_body_render_as_one_self_describing_line_per_slide() -> None:
    raw = c.build_deck(
        [
            c.Slide(shapes=c.title("Resultados Q3") + c.text_box("Ventas +12%", "Margen estable")),
            c.Slide(shapes=c.title("Próximos pasos") + c.text_box("Contratar dos analistas")),
        ]
    )
    shape = c.verify_package_shape(raw)
    assert shape["slides"] == 2 and shape["sldId"] == 2 and shape["sp"] == 4

    text = PPTXParser().parse(raw)

    assert text.split("\n") == [
        "Diapositiva 1 | Título: Resultados Q3 | Ventas +12% | Margen estable.",
        "Diapositiva 2 | Título: Próximos pasos | Contratar dos analistas.",
    ]


def test_pptx_ctrtitle_placeholder_counts_as_title() -> None:
    raw = c.build_deck([c.Slide(shapes=c.title("Portada", ph_type="ctrTitle"))])

    assert PPTXParser().parse(raw) == "Diapositiva 1 | Título: Portada."


def test_pptx_line_already_ending_in_sentence_punctuation_gets_no_extra_period() -> None:
    raw = c.build_deck([c.Slide(shapes=c.text_box("¿Preguntas?"))])

    assert PPTXParser().parse(raw) == "Diapositiva 1 | ¿Preguntas?"


def test_pptx_slides_follow_sldidlst_order_not_file_names() -> None:
    """Storage file names say A, B, C; the presentation order (sldIdLst) says
    C, A, B. The number in each line is the position in sldIdLst."""
    raw = c.build_deck(
        [
            c.Slide(shapes=c.title("Alfa")),
            c.Slide(shapes=c.title("Beta")),
            c.Slide(shapes=c.title("Gamma")),
        ],
        order=[2, 0, 1],
    )
    assert c.verify_package_shape(raw)["sldId"] == 3

    assert PPTXParser().parse(raw).split("\n") == [
        "Diapositiva 1 | Título: Gamma.",
        "Diapositiva 2 | Título: Alfa.",
        "Diapositiva 3 | Título: Beta.",
    ]


def test_pptx_slide_order_ignores_misleading_part_file_names() -> None:
    """The part named ``slide1.xml`` is the SECOND slide in sldIdLst."""
    raw = c.build_deck(
        [c.Slide(shapes=c.title("Primera")), c.Slide(shapes=c.title("Segunda"))],
        file_names=["slide2.xml", "slide1.xml"],
    )

    assert PPTXParser().parse(raw).split("\n") == [
        "Diapositiva 1 | Título: Primera.",
        "Diapositiva 2 | Título: Segunda.",
    ]


def test_pptx_grouped_shapes_are_extracted_in_document_order() -> None:
    shapes = (
        c.title("Mapa")
        + c.text_box("Antes del grupo", shape_id=3)
        + c.group(
            c.text_box("Dentro A", shape_id=11),
            c.group(c.text_box("Dentro B anidado", shape_id=13), shape_id=12),
            shape_id=10,
        )
        + c.text_box("Después del grupo", shape_id=5)
    )
    raw = c.build_deck([c.Slide(shapes=shapes)])
    shape = c.verify_package_shape(raw)
    assert shape["grpSp"] == 2 and shape["max_group_depth"] == 2

    assert PPTXParser().parse(raw) == (
        "Diapositiva 1 | Título: Mapa | Antes del grupo | Dentro A | Dentro B anidado"
        " | Después del grupo."
    )


def test_pptx_table_renders_one_line_per_row_with_cells_joined() -> None:
    shapes = c.title("Precios") + c.table(
        [["Producto", "Precio", "Stock"], ["Widget A", "120", "45"], ["", "", ""]]
    )
    raw = c.build_deck([c.Slide(shapes=shapes)])
    assert c.verify_package_shape(raw)["tr"] == 3

    assert PPTXParser().parse(raw).split("\n") == [
        "Diapositiva 1 | Título: Precios.",
        "Diapositiva 1 | Tabla: Producto | Precio | Stock.",
        "Diapositiva 1 | Tabla: Widget A | 120 | 45.",
    ]


def test_pptx_speaker_notes_render_from_body_placeholder_only() -> None:
    """The notes part also carries a slide-image placeholder and a
    slide-number placeholder with text "7" — neither reaches the output."""
    raw = c.build_deck(
        [c.Slide(shapes=c.title("Demo"), notes="Recordar el caso Tekiio\nCerrar con preguntas")]
    )
    assert c.verify_package_shape(raw)["notes"] == 1

    assert PPTXParser().parse(raw).split("\n") == [
        "Diapositiva 1 | Título: Demo.",
        "Diapositiva 1 | Notas: Recordar el caso Tekiio | Cerrar con preguntas.",
    ]


def test_pptx_hidden_slide_is_included() -> None:
    raw = c.build_deck(
        [c.Slide(shapes=c.title("Visible")), c.Slide(shapes=c.title("Oculta"), hidden=True)]
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        assert b'show="0"' in zf.read("ppt/slides/slide2.xml")

    assert PPTXParser().parse(raw).split("\n") == [
        "Diapositiva 1 | Título: Visible.",
        "Diapositiva 2 | Título: Oculta.",
    ]


def test_pptx_slide_number_date_and_footer_placeholders_are_skipped() -> None:
    shapes = (
        c.title("Contenido")
        + c.placeholder("sldNum", "12", shape_id=5)
        + c.placeholder("dt", "27/10/2026", shape_id=6)
        + c.placeholder("ftr", "Confidencial", shape_id=7)
        + c.placeholder("body", "Cuerpo real", shape_id=8)
    )
    raw = c.build_deck([c.Slide(shapes=shapes)])

    assert PPTXParser().parse(raw) == "Diapositiva 1 | Título: Contenido | Cuerpo real."


def test_pptx_pictures_and_external_hyperlinks_are_ignored_without_error() -> None:
    raw = c.build_deck(
        [
            c.Slide(
                shapes=c.title("Con imagen") + c.picture(),
                extra_rels=[
                    c.Rel("rIdImg", c.REL_IMAGE, "../media/image1.png"),
                    c.Rel("rIdLink", c.REL_HYPERLINK, "https://example.com", external=True),
                ],
            )
        ],
        extra_parts={"ppt/media/image1.png": b"\x89PNG not really"},
    )

    assert PPTXParser().parse(raw) == "Diapositiva 1 | Título: Con imagen."


def test_pptx_empty_deck_returns_empty_string_for_no_text_extracted() -> None:
    """Same contract as DOCX/XLSX: a valid deck with no text is ``""`` (the
    worker turns it into ``no_text_extracted``), never a ParseError."""
    raw = c.build_deck([c.Slide(shapes=c.picture()), c.Slide(shapes=c.text_box(""))])

    assert PPTXParser().parse(raw) == ""


def test_pptx_corrupt_bytes_raise_parse_error() -> None:
    with pytest.raises(ParseError):
        PPTXParser().parse(b"this is not a zip archive")


def test_pptx_zip_without_presentation_part_raises_parse_error() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", "<w:document/>")

    with pytest.raises(ParseError, match="ppt/presentation.xml"):
        PPTXParser().parse(buf.getvalue())


def test_pptx_malformed_slide_xml_raises_parse_error() -> None:
    raw = c.build_deck([c.Slide(raw_xml=b"<p:sld><unclosed>")])

    with pytest.raises(ParseError, match="Invalid or corrupt PPTX"):
        PPTXParser().parse(raw)


def test_pptx_c1_terminal_punctuation_lets_chunking_service_snap_boundaries_to_line_edges() -> None:
    """Mirrors the XLSX test of the same property: ChunkingService tokenises
    with ``text.split()`` (newlines are lost), so the terminal period is the
    only signal that lets a chunk boundary land at a slide/row edge."""
    raw = c.build_deck(
        [c.Slide(shapes=c.title(f"Tema {i}") + c.text_box("una frase corta")) for i in range(60)]
    )
    text = PPTXParser().parse(raw)
    chunks = ChunkingService(chunk_size=100, overlap_ratio=0.10).chunk(text)

    assert len(chunks) > 3, "fixture must be sized to force multiple chunks"
    for piece in chunks[:-1]:
        assert piece.rstrip().endswith("."), piece[-60:]


# ===========================================================================
# Requirement: pptx-projection-bounds — attack corpus
# ===========================================================================


def test_pptx_reuses_the_ooxml_decompression_bound_unmodified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    real = pptx_parser_module.assert_decompression_within_bounds

    def spy(raw: bytes, **kwargs: Any) -> None:
        calls.append(kwargs)
        real(raw, **kwargs)

    monkeypatch.setattr(pptx_parser_module, "assert_decompression_within_bounds", spy)
    monkeypatch.setenv("OOXML_MAX_DECOMPRESSED_BYTES", "999999")
    monkeypatch.setenv("OOXML_MAX_MEMBERS", "77")

    PPTXParser().parse(c.build_deck([c.Slide(shapes=c.title("Hola"))]))

    assert calls == [{"max_total_bytes": 999_999, "max_members": 77}]


def test_pptx_zip_bomb_is_rejected_by_the_decompression_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = c.zip_bomb_deck(decompressed_bytes=2_000_000)
    assert len(raw) < 50_000  # it really is a bomb: tiny compressed size
    monkeypatch.setenv("OOXML_MAX_DECOMPRESSED_BYTES", "1000000")

    with pytest.raises(ParseError, match="decompresses beyond"):
        PPTXParser().parse(raw)


def test_pptx_too_many_members_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = c.many_members_deck(member_count=60)
    assert c.verify_package_shape(raw)["members"] == 60
    monkeypatch.setenv("OOXML_MAX_MEMBERS", "50")

    with pytest.raises(ParseError, match="members"):
        PPTXParser().parse(raw)


def test_pptx_dtd_entity_in_slide_is_rejected_by_defusedxml() -> None:
    """A stdlib parser would silently expand ``&secreto;`` into the output;
    defusedxml (forbid_dtd) rejects the part."""
    raw = c.deck_with_entity_in_slide(c.DTD_ENTITY_PROLOGUE, "&secreto;")

    with pytest.raises(ParseError) as excinfo:
        PPTXParser().parse(raw)

    assert isinstance(excinfo.value.__cause__, DefusedXmlException)


def test_pptx_billion_laughs_in_slide_is_rejected() -> None:
    raw = c.deck_with_entity_in_slide(c.BILLION_LAUGHS_PROLOGUE, "&lol9;")

    with pytest.raises(ParseError) as excinfo:
        PPTXParser().parse(raw)

    assert isinstance(excinfo.value.__cause__, DefusedXmlException)


def test_pptx_xxe_in_slide_is_rejected() -> None:
    raw = c.deck_with_entity_in_slide(c.XXE_PROLOGUE, "&xxe;")

    with pytest.raises(ParseError) as excinfo:
        PPTXParser().parse(raw)

    assert isinstance(excinfo.value.__cause__, DefusedXmlException)


def test_pptx_external_relationships_are_never_followed(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two external notesSlide relationships: one pointing at a real file on
    disk, one whose Target would resolve to a real member INSIDE the package
    (a decoy notes part). Neither is followed: no file is opened and the
    decoy's text never reaches the output."""
    secret_file = tmp_path / "secret.xml"
    secret_file.write_bytes(c.notes_xml("FUGA DE DISCO"))
    opened: list[str] = []
    real_open = builtins.open

    def spying_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    raw = c.build_deck(
        [
            c.Slide(
                shapes=c.title("Externa"),
                extra_rels=[
                    c.Rel("rIdExt1", c.REL_NOTES_SLIDE, secret_file.as_uri(), external=True),
                    c.Rel("rIdExt2", c.REL_NOTES_SLIDE, "../notesSlides/decoy.xml", external=True),
                ],
            )
        ],
        extra_parts={"ppt/notesSlides/decoy.xml": c.notes_xml("FUGA INTERNA")},
    )
    monkeypatch.setattr(builtins, "open", spying_open)

    text = PPTXParser().parse(raw)

    assert text == "Diapositiva 1 | Título: Externa."
    assert not any("secret" in path for path in opened)


def test_pptx_relationship_target_escaping_the_package_raises_parse_error() -> None:
    raw = c.build_deck(
        [c.Slide(shapes=c.title("x"))],
        presentation_rels_override=[c.Rel("rId100", c.REL_SLIDE, "../../../etc/passwd")],
    )

    with pytest.raises(ParseError, match="outside the package"):
        PPTXParser().parse(raw)


def test_pptx_external_slide_relationship_raises_parse_error() -> None:
    raw = c.build_deck(
        [c.Slide(shapes=c.title("x"))],
        presentation_rels_override=[
            c.Rel("rId100", c.REL_SLIDE, "https://example.com/slide.xml", external=True)
        ],
    )

    with pytest.raises(ParseError, match="external"):
        PPTXParser().parse(raw)


def test_pptx_group_nesting_beyond_depth_cap_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PPTX_MAX_GROUP_DEPTH", "5")
    ok = c.build_deck([c.Slide(shapes=c.nested_groups(5, c.text_box("hondo")))])
    too_deep = c.build_deck([c.Slide(shapes=c.nested_groups(6, c.text_box("hondo")))])
    assert c.verify_package_shape(ok)["max_group_depth"] == 5
    assert c.verify_package_shape(too_deep)["max_group_depth"] == 6

    assert PPTXParser().parse(ok) == "Diapositiva 1 | hondo."
    with pytest.raises(ParseError, match="pptx_max_group_depth"):
        PPTXParser().parse(too_deep)


def test_pptx_default_group_depth_cap_rejects_a_deep_nesting_attack() -> None:
    raw = c.build_deck([c.Slide(shapes=c.nested_groups(500, c.text_box("hondo")))])
    assert c.verify_package_shape(raw)["max_group_depth"] == 500

    with pytest.raises(ParseError, match="pptx_max_group_depth"):
        PPTXParser().parse(raw)


def test_pptx_shape_budget_counts_shapes_inside_groups(monkeypatch: pytest.MonkeyPatch) -> None:
    """3 top-level shapes + 1 group holding 2 = 6 shapes visited."""
    shapes = (
        c.title("t")
        + c.text_box("a", shape_id=3)
        + c.group(c.text_box("b", shape_id=11), c.text_box("c", shape_id=12))
        + c.text_box("d", shape_id=4)
    )
    raw = c.build_deck([c.Slide(shapes=shapes)])
    shape = c.verify_package_shape(raw)
    assert shape["sp"] + shape["grpSp"] == 6

    monkeypatch.setenv("PPTX_MAX_SHAPES", "6")
    assert PPTXParser().parse(raw) == "Diapositiva 1 | Título: t | a | b | c | d."
    monkeypatch.setenv("PPTX_MAX_SHAPES", "5")
    get_settings.cache_clear()
    with pytest.raises(ParseError, match="pptx_max_shapes"):
        PPTXParser().parse(raw)


def test_pptx_shape_budget_is_cumulative_across_slides(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = c.build_deck([c.Slide(shapes=c.many_empty_shapes(40)) for _ in range(3)])
    assert c.verify_package_shape(raw)["sp"] == 120
    monkeypatch.setenv("PPTX_MAX_SHAPES", "100")

    with pytest.raises(ParseError, match="pptx_max_shapes"):
        PPTXParser().parse(raw)


def test_pptx_slide_budget_counts_sldid_entries_not_distinct_parts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One slide part listed 30 times in sldIdLst: the cap counts entries,
    so re-reading the same part cannot multiply work past it."""
    raw = c.build_deck([c.Slide(shapes=c.title("Repetida"))], presentation_rel_ids=["rId100"] * 30)
    shape = c.verify_package_shape(raw)
    assert shape["slides"] == 1 and shape["sldId"] == 30
    monkeypatch.setenv("PPTX_MAX_SLIDES", "29")

    with pytest.raises(ParseError, match="pptx_max_slides"):
        PPTXParser().parse(raw)


def test_pptx_output_budget_fails_closed_never_truncates(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = c.build_deck([c.Slide(shapes=c.title(f"Diapo {i}")) for i in range(10)])
    full = PPTXParser().parse(raw)
    monkeypatch.setenv("PPTX_MAX_OUTPUT_BYTES", str(len(full.encode()) - 20))
    get_settings.cache_clear()

    with pytest.raises(ParseError, match="pptx_max_output_bytes"):
        PPTXParser().parse(raw)


def test_pptx_part_bytes_cap_rejects_an_oversized_xml_part(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = c.build_deck([c.text_heavy_slide(text_bytes=200_000)])
    monkeypatch.setenv("PPTX_MAX_PART_BYTES", "100000")

    with pytest.raises(ParseError, match="pptx_max_part_bytes"):
        PPTXParser().parse(raw)


def test_pptx_part_elements_cap_rejects_an_element_flood(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = c.build_deck([c.element_heavy_slide(elements=5_000)])
    monkeypatch.setenv("PPTX_MAX_PART_ELEMENTS", "1000")

    with pytest.raises(ParseError, match="pptx_max_part_elements"):
        PPTXParser().parse(raw)


def test_pptx_cumulative_xml_bytes_cap_bounds_repeated_slide_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each read of a ~10 KB part fits the per-part cap, but 30 re-reads of
    the same part (sldIdLst duplicates) cross the cumulative cap."""
    raw = c.build_deck(
        [c.element_heavy_slide(elements=1_500)], presentation_rel_ids=["rId100"] * 30
    )
    monkeypatch.setenv("PPTX_MAX_PART_BYTES", "20000")
    monkeypatch.setenv("PPTX_MAX_XML_BYTES", "100000")

    with pytest.raises(ParseError, match="pptx_max_xml_bytes"):
        PPTXParser().parse(raw)
