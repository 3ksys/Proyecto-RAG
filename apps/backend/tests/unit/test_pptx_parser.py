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
import time
import zipfile
from collections.abc import Iterator
from typing import Any

import pytest
from defusedxml.common import DefusedXmlException

import mobeats_kb.infrastructure.parsers.pptx_parser as pptx_parser_module
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.pptx_parser import PPTXParser
from mobeats_kb.infrastructure.parsers.xml_shape_guard import MarkupScanner, NameShapeCaps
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


def test_pptx_reuses_the_ooxml_decompression_bound_with_its_own_member_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The shared byte cap, but PPTX's own member cap: a 1000-slide deck has
    ~4 members per slide, far beyond the shared ooxml_max_members (1024),
    which stays as is for DOCX/XLSX."""
    calls: list[dict[str, Any]] = []
    real = pptx_parser_module.assert_decompression_within_bounds

    def spy(raw: bytes, **kwargs: Any) -> None:
        calls.append(kwargs)
        real(raw, **kwargs)

    monkeypatch.setattr(pptx_parser_module, "assert_decompression_within_bounds", spy)
    monkeypatch.setenv("OOXML_MAX_DECOMPRESSED_BYTES", "999999")
    monkeypatch.setenv("OOXML_MAX_MEMBERS", "77")
    monkeypatch.setenv("PPTX_MAX_MEMBERS", "88")

    PPTXParser().parse(c.build_deck([c.Slide(shapes=c.title("Hola"))]))

    assert calls == [
        {
            "max_total_bytes": 999_999,
            "max_members": 88,
            "max_members_setting": "pptx_max_members",
        }
    ]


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
    monkeypatch.setenv("PPTX_MAX_MEMBERS", "50")

    with pytest.raises(ParseError, match="pptx_max_members"):
        PPTXParser().parse(raw)


def test_pptx_deck_with_more_members_than_the_shared_ooxml_cap_is_accepted() -> None:
    """350 real slides with notes: 3 members per slide, 1054 in total — over
    the shared ooxml_max_members (1024) that still governs DOCX/XLSX."""
    raw = c.legit_many_members_deck(slides=350)
    shape = c.verify_package_shape(raw)
    assert shape["members"] == 1_054
    assert shape["members"] > get_settings().ooxml_max_members

    lines = PPTXParser().parse(raw).split("\n")

    assert len(lines) == 700  # one title line and one notes line per slide
    assert lines[-1] == "Diapositiva 350 | Notas: Nota 349."


def test_pptx_members_beyond_pptx_max_members_are_rejected_naming_the_setting() -> None:
    raw = c.many_members_deck(member_count=8_193)
    assert c.verify_package_shape(raw)["members"] == 8_193

    with pytest.raises(ParseError, match=r"limit of 8192 \(pptx_max_members exceeded\)"):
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


# ===========================================================================
# Requirement: pptx-projection-bounds — XML name shape (RISK-001)
#
# Every attack below runs at the SHIPPED defaults: what is pinned is that the
# default caps reject the measured shape, not that some cap can be lowered
# until it does. Each fixture's shape is measured with raw pyexpat
# (``c.measure_xml_names``) before it is trusted.
# ===========================================================================

_SLIDE_PART = "ppt/slides/slide1.xml"
# The URI is rejected when DECLARED (expat's StartNamespaceDeclHandler), before
# any name expands it — not later by the per-element name check, which only
# runs after a whole 16 KiB feed has already been expanded.
_REJECTED_AT_DECLARATION = r"namespace URI longer than 256 characters \(pptx_max_xml_name_chars"


def _slide_shape(raw: bytes) -> dict[str, int]:
    return c.measure_xml_names(c.read_part(raw, _SLIDE_PART))


def test_pptx_real_ooxml_namespaces_and_alternate_content_still_parse() -> None:
    """Control: the namespaces, extension URIs, mc:AlternateContent and long
    alt text PowerPoint really writes stay inside every name-shape cap."""
    raw = c.build_deck([c.legit_namespaces_slide()])
    shape = _slide_shape(raw)
    assert shape["ns_declarations"] >= 10
    assert 50 <= shape["max_uri_chars"] < 100
    assert shape["max_tag_bytes"] > 4_000  # the 4 KB alt text is one attribute

    assert PPTXParser().parse(raw) == (
        "Diapositiva 1 | Título: Resultados | Texto con extensiones | Contenido moderno."
    )


def test_pptx_long_namespace_uri_with_distinct_names_is_rejected_by_the_name_cap() -> None:
    """Shape A: a 16 KiB URI behind 400 distinct names — a ~30 KB part whose
    parse would hold ~uri x names (12.5 MiB here, GBs at a 1 MiB part)."""
    raw = c.build_deck([c.long_namespace_distinct_names_slide(uri_chars=16_384, names=400)])
    shape = _slide_shape(raw)
    assert shape["max_uri_chars"] == 16_384
    assert shape["distinct_names"] > 400

    with pytest.raises(ParseError, match=_REJECTED_AT_DECLARATION):
        PPTXParser().parse(raw)


def test_pptx_same_long_name_repeated_is_rejected_fast_by_the_name_cap() -> None:
    """Shape B: one name in a 16 KiB namespace repeated 20,000 times. Memory
    is flat, CPU is uri x elements. It must fail BY THE CAP, at the
    declaration, not after paying for the copies."""
    raw = c.build_deck([c.same_long_name_repeated_slide(uri_chars=16_384, repeats=20_000)])
    shape = _slide_shape(raw)
    assert shape["max_uri_chars"] == 16_384
    assert shape["elements"] > 20_000

    started = time.perf_counter()
    with pytest.raises(ParseError, match=_REJECTED_AT_DECLARATION):
        PPTXParser().parse(raw)
    assert time.perf_counter() - started < 5.0


def test_pptx_attribute_flood_on_one_element_is_rejected_by_the_tag_cap() -> None:
    """Shape C: 20,000 distinct attributes on ONE element (a ~190 KB start
    tag). expat builds them all before any callback runs, so only a bound
    applied to the bytes BEFORE the parser sees them can stop it."""
    raw = c.build_deck([c.attribute_flood_element_slide(attributes=20_000)])
    shape = _slide_shape(raw)
    assert shape["max_tag_bytes"] > 150_000

    with pytest.raises(ParseError, match="pptx_max_tag_bytes"):
        PPTXParser().parse(raw)


def test_pptx_distinct_name_flood_is_rejected_by_the_distinct_names_cap() -> None:
    raw = c.build_deck([c.distinct_names_slide(names=5_000)])
    shape = _slide_shape(raw)
    assert shape["distinct_names"] > 5_000
    assert shape["max_uri_chars"] < 100  # no long URI: the count alone trips it

    with pytest.raises(ParseError, match="pptx_max_part_distinct_names"):
        PPTXParser().parse(raw)


def test_pptx_namespace_prefix_flood_counts_against_the_distinct_names_cap() -> None:
    """5,000 distinct prefixes for ONE short URI: no new element or attribute
    name, but expat keeps every distinct prefix for the whole part."""
    raw = c.build_deck([c.namespace_prefix_flood_slide(prefixes=5_000)])
    shape = _slide_shape(raw)
    assert shape["distinct_prefixes"] > 5_000
    assert shape["distinct_names"] < 100

    with pytest.raises(ParseError, match="pptx_max_part_distinct_names"):
        PPTXParser().parse(raw)


@pytest.mark.parametrize(
    "slide",
    [
        c.attribute_dense_slide(elements=200, attributes_per_element=10),
        c.namespace_declaration_dense_slide(elements=2_000),
    ],
    ids=["attributes", "namespace_declarations"],
)
def test_pptx_attribute_dense_part_is_rejected_by_the_part_attributes_cap(
    slide: c.Slide, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Short, repeated attribute names in tags of ordinary size: neither the
    tag nor the name caps see anything, and the attribute dicts grow with the
    part's bytes. Namespace declarations are attribute syntax too."""
    raw = c.build_deck([slide])
    shape = _slide_shape(raw)
    assert shape["attributes"] + shape["ns_declarations"] > 2_000
    assert shape["distinct_names"] < 100
    monkeypatch.setenv("PPTX_MAX_PART_ATTRIBUTES", "1000")

    with pytest.raises(ParseError, match="pptx_max_part_attributes"):
        PPTXParser().parse(raw)


def _every_chunking(doc: bytes) -> Iterator[list[bytes]]:
    """The document whole, split in two at EVERY offset, and byte by byte."""
    yield [doc]
    for cut in range(1, len(doc)):
        yield [doc[:cut], doc[cut:]]
    yield [doc[k : k + 1] for k in range(len(doc))]


def _scan(chunks: list[bytes], *, max_tag_bytes: int) -> None:
    caps = NameShapeCaps(
        format_name="PPTX",
        max_tag_bytes=max_tag_bytes,
        max_xml_name_chars=256,
        max_part_distinct_names=4_096,
    )
    scanner = MarkupScanner("ppt/slides/slide1.xml", caps)
    for chunk in chunks:
        scanner.feed(chunk)


# Comments, CDATA sections and PIs may hold quotes and ">" — if the scanner
# read them as tag syntax its quote state would drift from expat's, and a
# later tag could hide behind a ">" inside an attribute value.
_DESYNC_PRELUDE = b"<!-- \" ' > --><![CDATA[ \" ' > ]]><?pi \" ' > ?>"


def test_pptx_tag_cap_is_exact_across_every_chunk_split_and_skips_comments_cdata_and_pis() -> None:
    """The scanner sees the part in parser-sized chunks; a tag (or an
    opener such as ``<![CDATA[``) can be cut anywhere. Exact at the cap:
    a tag of ``cap`` bytes passes and one of ``cap + 1`` fails, whatever the
    chunking — and markup that is NOT tag syntax is never charged."""
    cap = 48
    tag_at_cap = b'<e z=">" a="' + b"v" * (cap - 15) + b'"/>'
    assert len(tag_at_cap) == cap
    tag_over_cap = tag_at_cap.replace(b'a="', b'a="v', 1)
    long_comment = b"<!-- <fake " + b"x" * 200 + b"> -->"  # not a tag: never charged
    admitted = (
        b'<?xml version="1.0"?><r>' + _DESYNC_PRELUDE + long_comment + tag_at_cap + b"x > y</r>"
    )
    rejected = b'<?xml version="1.0"?><r>' + _DESYNC_PRELUDE + tag_over_cap + b"</r>"

    for chunks in _every_chunking(admitted):
        _scan(chunks, max_tag_bytes=cap)
    for chunks in _every_chunking(rejected):
        with pytest.raises(ParseError, match="pptx_max_tag_bytes"):
            _scan(chunks, max_tag_bytes=cap)


# SCOPED-001: the tag cap reads UTF-8 bytes, and expat auto-detects UTF-16
# from a BOM OR from a 0x00 in either of the first two bytes, whatever it is
# told. Sniffing the start cannot follow expat's heuristic; a structural
# invariant can: NUL is not an XML 1.0 character, so a UTF-8 part never holds
# one, and every UTF-16 "<" (3C 00 / 00 3C) does. Rejecting any chunk with a
# 0x00 BEFORE the parser sees it leaves expat nothing but NUL-free bytes.
_REJECTED_FOR_NUL = r"contains a NUL byte \(UTF-16 or binary content\); only UTF-8"


def test_pptx_utf16_part_is_rejected_before_parsing() -> None:
    """A UTF-16 part with a BOM: its markup carries NUL bytes, so the NUL
    rule rejects it before the parser sees a byte. PowerPoint never writes
    one."""
    raw = c.utf16_slide_deck("Hola")
    assert c.read_part(raw, _SLIDE_PART)[:2] == b"\xff\xfe"

    with pytest.raises(ParseError, match=_REJECTED_FOR_NUL):
        PPTXParser().parse(raw)


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_pptx_bomless_utf16_part_hiding_a_tag_flood_is_rejected_by_the_nul_rule(
    encoding: str,
) -> None:
    """No BOM, no declaration, a leading newline: expat still reads it as
    UTF-16 (measured below with raw pyexpat), and ``z="∀>"`` makes a UTF-8
    byte reader see the flood tag end early — the tag cap would never count
    the 20,000 attributes that follow."""
    raw = c.quote_unit_tag_flood_deck(attributes=20_000, encoding=encoding)
    part = c.read_part(raw, _SLIDE_PART)
    assert part[:2] in (b"\n\x00", b"\x00\n")  # neither a BOM nor a 2-byte "<"
    assert c.measure_xml_names(part)["attributes"] > 20_000  # expat parses it
    text = part.decode(encoding)
    flood_tag = text[text.index("<p:ext ") :]
    flood_tag = flood_tag[: flood_tag.index("/>") + 2]
    assert len(flood_tag.encode("utf-8")) > get_settings().pptx_max_tag_bytes

    with pytest.raises(ParseError, match=_REJECTED_FOR_NUL):
        PPTXParser().parse(raw)


def test_pptx_same_quote_unit_tag_in_utf8_parses_and_its_flood_hits_the_tag_cap() -> None:
    """Control: in UTF-8 ``∀`` is E2 88 80 (no NUL, no quote byte), so the
    same tag is ordinary markup — a small one parses, the flood is caught by
    the tag cap, never by the NUL rule."""
    small = c.quote_unit_tag_flood_deck(attributes=10, encoding="utf-8")
    assert b"\x00" not in c.read_part(small, _SLIDE_PART)
    assert PPTXParser().parse(small) == "Diapositiva 1 | Título: Hola."

    flood = c.quote_unit_tag_flood_deck(attributes=20_000, encoding="utf-8")
    with pytest.raises(ParseError, match="pptx_max_tag_bytes"):
        PPTXParser().parse(flood)


def test_pptx_nul_byte_late_in_a_utf8_part_is_rejected_by_the_nul_rule() -> None:
    """The rule covers every byte of the stream, not the first read: a NUL
    200 KB into an ordinary UTF-8 part is rejected by name, not left to
    expat's generic "invalid token"."""
    raw = c.late_nul_deck(text_bytes=200_000)
    part = c.read_part(raw, _SLIDE_PART)
    assert part.startswith(b"<?xml")
    assert part.index(b"\x00") > 200_000

    with pytest.raises(ParseError, match=_REJECTED_FOR_NUL):
        PPTXParser().parse(raw)


def test_pptx_scanner_rejects_a_nul_byte_at_any_offset_under_every_chunking() -> None:
    """First byte, inside a tag, last byte: whatever chunk carries the NUL
    is rejected — including a chunk that is only the NUL."""
    doc = b'<?xml version="1.0"?><r a="1">text</r>'
    for at in (0, len(doc) // 2, len(doc)):
        poisoned = doc[:at] + b"\x00" + doc[at:]
        for chunks in _every_chunking(poisoned):
            with pytest.raises(ParseError, match=_REJECTED_FOR_NUL):
                _scan(chunks, max_tag_bytes=1_000)
