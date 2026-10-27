"""Hand-authored PPTX package builder (ingesta-pptx).

No PPTX-writing library is a dependency of this project (the parser is a
hand-written ``zipfile`` + ``defusedxml`` extractor, by decision), so every
fixture here is assembled directly with ``zipfile`` + XML string templates
faithful to ECMA-376: the ``p:`` (presentationml), ``a:`` (drawingml) and
``r:`` (officeDocument relationships) namespaces, a ``[Content_Types].xml``
manifest, package-level ``_rels/.rels`` and per-part ``*.rels`` files.

Mirrors ``tests/support/xlsx_attack_corpus.py``'s discipline:
``verify_package_shape`` re-opens a built package as a plain zip and counts
the elements a test relies on. A test MUST call it before trusting a fixture
— a builder that silently produces the wrong shape is a confidently wrong
test.

XML is built in Python (never in a shell heredoc, which collapses escapes).
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PKG_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"

REL_OFFICE_DOCUMENT = f"{NS_R}/officeDocument"
REL_SLIDE = f"{NS_R}/slide"
REL_NOTES_SLIDE = f"{NS_R}/notesSlide"
REL_HYPERLINK = f"{NS_R}/hyperlink"
REL_IMAGE = f"{NS_R}/image"

PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


# ---------------------------------------------------------------------------
# Shape builders — each returns ONE child of a <p:spTree> as an XML string.
# ---------------------------------------------------------------------------


def _paragraphs_xml(paragraphs: Sequence[str]) -> str:
    out = []
    for text in paragraphs:
        if text:
            out.append(f'<a:p><a:r><a:rPr lang="es-AR"/><a:t>{escape(text)}</a:t></a:r></a:p>')
        else:
            out.append("<a:p/>")
    return "".join(out)


def _sp(paragraphs: Sequence[str], *, ph_type: str | None, shape_id: int, ph_idx: int = 1) -> str:
    if ph_type is None:
        ph = ""
    elif ph_type == "body-implicit":
        # A body placeholder with no `type` attribute (ECMA-376 default: body).
        ph = f'<p:ph idx="{ph_idx}"/>'
    else:
        ph = f'<p:ph type="{ph_type}" idx="{ph_idx}"/>'
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr id="{shape_id}" name="Shape {shape_id}"/>'
        f"<p:cNvSpPr/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr/>"
        f"<p:txBody><a:bodyPr/><a:lstStyle/>{_paragraphs_xml(paragraphs)}</p:txBody></p:sp>"
    )


def title(text: str, *, ph_type: str = "title", shape_id: int = 2) -> str:
    """A title placeholder (``type="title"`` or ``type="ctrTitle"``)."""
    return _sp([text], ph_type=ph_type, shape_id=shape_id, ph_idx=0)


def text_box(*paragraphs: str, shape_id: int = 3) -> str:
    """A plain (non-placeholder) text box with one ``a:p`` per paragraph."""
    return _sp(paragraphs, ph_type=None, shape_id=shape_id)


def placeholder(ph_type: str, *paragraphs: str, shape_id: int = 4) -> str:
    """A placeholder of an explicit type (``body``, ``sldNum``, ``dt``, ...)."""
    return _sp(paragraphs, ph_type=ph_type, shape_id=shape_id)


def group(*children: str, shape_id: int = 10) -> str:
    """A ``p:grpSp`` wrapping already-built shapes (nestable)."""
    return (
        f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="{shape_id}" name="Group {shape_id}"/>'
        "<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>" + "".join(children) + "</p:grpSp>"
    )


def nested_groups(depth: int, inner: str) -> str:
    """``depth`` nested ``p:grpSp`` levels around ``inner``."""
    xml = inner
    for level in range(depth):
        xml = group(xml, shape_id=1000 + level)
    return xml


def table(rows: Sequence[Sequence[str]], *, shape_id: int = 20) -> str:
    """A ``p:graphicFrame`` holding an ``a:tbl`` (one ``a:tr`` per row)."""
    cols = max((len(r) for r in rows), default=0)
    grid = "".join('<a:gridCol w="1000000"/>' for _ in range(cols))
    trs = []
    for row in rows:
        tcs = "".join(
            f"<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{_paragraphs_xml([cell])}</a:txBody>"
            "<a:tcPr/></a:tc>"
            for cell in row
        )
        trs.append(f'<a:tr h="370840">{tcs}</a:tr>')
    return (
        f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{shape_id}" name="Table {shape_id}"/>'
        '<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/>'
        "</p:nvGraphicFramePr><p:xfrm/>"
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
        f"<a:tbl><a:tblPr/><a:tblGrid>{grid}</a:tblGrid>{''.join(trs)}</a:tbl>"
        "</a:graphicData></a:graphic></p:graphicFrame>"
    )


def picture(*, rel_id: str = "rIdImg", shape_id: int = 30) -> str:
    """A ``p:pic`` referencing an image relationship — never opened."""
    return (
        f'<p:pic><p:nvPicPr><p:cNvPr id="{shape_id}" name="Picture {shape_id}"/>'
        "<p:cNvPicPr/><p:nvPr/></p:nvPicPr>"
        f'<p:blipFill><a:blip r:embed="{rel_id}"/></p:blipFill><p:spPr/></p:pic>'
    )


def many_empty_shapes(count: int) -> str:
    """``count`` minimal ``p:sp`` shapes with no text (shape-budget fixture)."""
    return "".join(
        f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="s"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr></p:sp>'
        for i in range(100, 100 + count)
    )


# ---------------------------------------------------------------------------
# Part builders
# ---------------------------------------------------------------------------


def _sp_tree(shapes_xml: str) -> str:
    return (
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
        f"</p:nvGrpSpPr><p:grpSpPr/>{shapes_xml}</p:spTree></p:cSld>"
    )


def slide_xml(shapes_xml: str, *, hidden: bool = False, prologue: str = "") -> bytes:
    """A ``p:sld`` part. ``prologue`` is inserted between the XML declaration
    and the root element (used for DTD/entity attack fixtures)."""
    show = ' show="0"' if hidden else ""
    return (
        _XML_DECL
        + prologue
        + f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"{show}>'
        + _sp_tree(shapes_xml)
        + "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"
    ).encode()


def notes_xml(body_text: str, *, slide_number_text: str = "7") -> bytes:
    """A ``p:notes`` part as PowerPoint writes it: a slide-image placeholder,
    the body placeholder holding the speaker notes, and a slide-number
    placeholder whose text must NOT reach the output."""
    shapes = (
        '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide Image"/><p:cNvSpPr/>'
        '<p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr><p:spPr/></p:sp>'
        + placeholder("body", *body_text.split("\n"), shape_id=3)
        + placeholder("sldNum", slide_number_text, shape_id=4)
    )
    return (
        _XML_DECL
        + f'<p:notes xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        + _sp_tree(shapes)
        + "</p:notes>"
    ).encode()


@dataclass
class Rel:
    """One relationship entry. ``external=True`` emits ``TargetMode="External"``."""

    rel_id: str
    rel_type: str
    target: str
    external: bool = False


def rels_xml(rels: Sequence[Rel]) -> bytes:
    entries = "".join(
        f'<Relationship Id="{r.rel_id}" Type="{r.rel_type}" Target="{escape(r.target)}"'
        + (' TargetMode="External"' if r.external else "")
        + "/>"
        for r in rels
    )
    return (_XML_DECL + f'<Relationships xmlns="{NS_PKG_RELS}">{entries}</Relationships>').encode()


@dataclass
class Slide:
    """A slide fixture. ``notes`` is the speaker-notes body text (``None`` =
    no notes part). ``extra_rels`` are appended to the slide's own rels."""

    shapes: str = ""
    notes: str | None = None
    hidden: bool = False
    extra_rels: list[Rel] = field(default_factory=list)
    prologue: str = ""
    raw_xml: bytes | None = None


def presentation_xml(rel_ids: Sequence[str]) -> bytes:
    ids = "".join(f'<p:sldId id="{256 + i}" r:id="{rid}"/>' for i, rid in enumerate(rel_ids))
    return (
        _XML_DECL
        + f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        + f"<p:sldIdLst>{ids}</p:sldIdLst>"
        + '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/>'
        + "</p:presentation>"
    ).encode()


def _content_types(slide_paths: Sequence[str], notes_paths: Sequence[str]) -> bytes:
    pml = "application/vnd.openxmlformats-officedocument.presentationml"
    overrides = [
        f'<Override PartName="/ppt/presentation.xml" ContentType="{pml}.presentation.main+xml"/>'
    ]
    overrides += [f'<Override PartName="/{p}" ContentType="{pml}.slide+xml"/>' for p in slide_paths]
    overrides += [
        f'<Override PartName="/{p}" ContentType="{pml}.notesSlide+xml"/>' for p in notes_paths
    ]
    return (
        _XML_DECL
        + f'<Types xmlns="{NS_CT}">'
        + '<Default Extension="rels" '
        + 'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        + '<Default Extension="xml" ContentType="application/xml"/>'
        + '<Default Extension="png" ContentType="image/png"/>'
        + "".join(overrides)
        + "</Types>"
    ).encode()


def build_deck(
    slides: Sequence[Slide],
    *,
    order: Sequence[int] | None = None,
    file_names: Sequence[str] | None = None,
    presentation_rel_ids: Sequence[str] | None = None,
    presentation_rels_override: Sequence[Rel] | None = None,
    extra_parts: dict[str, bytes] | None = None,
    compression: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    """Assemble a PPTX package.

    Args:
        slides: Slide fixtures, stored at ``ppt/slides/{file_names[i]}``
            (default ``slide{i+1}.xml``).
        order: Presentation order as indices into ``slides`` — becomes the
            ``p:sldIdLst`` order. Default: storage order.
        file_names: Override slide part file names (to make file-name order
            disagree with ``sldIdLst`` order).
        presentation_rel_ids: Override the ``r:id`` list emitted in
            ``sldIdLst`` (e.g. one id repeated many times).
        presentation_rels_override: Replace ``ppt/_rels/presentation.xml.rels``.
        extra_parts: Additional raw zip members (media, decoys, ...).
    """
    names = (
        list(file_names)
        if file_names is not None
        else [f"slide{i}.xml" for i in range(1, len(slides) + 1)]
    )
    presentation_order = list(order) if order is not None else list(range(len(slides)))
    rel_id_of = {i: f"rId{100 + i}" for i in range(len(slides))}

    slide_paths = [f"ppt/slides/{n}" for n in names]
    notes_paths: list[str] = []

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        zf.writestr(
            "_rels/.rels",
            rels_xml([Rel("rId1", REL_OFFICE_DOCUMENT, "ppt/presentation.xml")]),
        )
        rel_ids = (
            list(presentation_rel_ids)
            if presentation_rel_ids is not None
            else [rel_id_of[i] for i in presentation_order]
        )
        zf.writestr("ppt/presentation.xml", presentation_xml(rel_ids))
        pres_rels = (
            list(presentation_rels_override)
            if presentation_rels_override is not None
            else [Rel(rel_id_of[i], REL_SLIDE, f"slides/{names[i]}") for i in range(len(slides))]
        )
        zf.writestr("ppt/_rels/presentation.xml.rels", rels_xml(pres_rels))

        for i, slide in enumerate(slides):
            if slide.raw_xml is not None:
                zf.writestr(slide_paths[i], slide.raw_xml)
            else:
                zf.writestr(
                    slide_paths[i],
                    slide_xml(slide.shapes, hidden=slide.hidden, prologue=slide.prologue),
                )
            slide_rels = list(slide.extra_rels)
            if slide.notes is not None:
                notes_name = f"notesSlide{i + 1}.xml"
                notes_path = f"ppt/notesSlides/{notes_name}"
                notes_paths.append(notes_path)
                zf.writestr(notes_path, notes_xml(slide.notes))
                slide_rels.append(Rel("rIdNotes", REL_NOTES_SLIDE, f"../notesSlides/{notes_name}"))
            if slide_rels:
                zf.writestr(f"ppt/slides/_rels/{names[i]}.rels", rels_xml(slide_rels))

        for name, data in (extra_parts or {}).items():
            zf.writestr(name, data)
        zf.writestr("[Content_Types].xml", _content_types(slide_paths, notes_paths))
    return buf.getvalue()


def verify_package_shape(raw: bytes) -> dict[str, int]:
    """Re-open ``raw`` as a plain zip and count what tests rely on: zip
    members, slide parts, notes parts, ``p:sldId`` entries, and ``p:sp`` /
    ``p:grpSp`` / ``a:tbl`` / ``a:tr`` elements across every slide part, plus
    the deepest ``p:grpSp`` nesting found in any slide part."""
    counts = {
        "members": 0,
        "slides": 0,
        "notes": 0,
        "sldId": 0,
        "sp": 0,
        "grpSp": 0,
        "tbl": 0,
        "tr": 0,
        "max_group_depth": 0,
    }
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = zf.namelist()
        counts["members"] = len(names)
        if "ppt/presentation.xml" in names:
            counts["sldId"] = zf.read("ppt/presentation.xml").count(b"<p:sldId ")
        for name in names:
            if name.startswith("ppt/notesSlides/notesSlide"):
                counts["notes"] += 1
            if name.startswith("ppt/slides/") and name.endswith(".xml"):
                counts["slides"] += 1
                data = zf.read(name)
                counts["sp"] += data.count(b"<p:sp>")
                counts["grpSp"] += data.count(b"<p:grpSp>")
                counts["tbl"] += data.count(b"<a:tbl>")
                counts["tr"] += data.count(b"<a:tr ")
                depth = deepest = 0
                for token in data.split(b"<")[1:]:
                    if token.startswith(b"p:grpSp>"):
                        depth += 1
                        deepest = max(deepest, depth)
                    elif token.startswith(b"/p:grpSp>"):
                        depth -= 1
                counts["max_group_depth"] = max(counts["max_group_depth"], deepest)
    return counts


# ---------------------------------------------------------------------------
# Attack corpus
# ---------------------------------------------------------------------------

# A DTD with an internal entity — harmless in itself, which is the point: the
# stdlib parser EXPANDS it silently (so "SECRETO" would reach the output),
# while defusedxml (forbid_dtd=True) rejects the part. This is what tells the
# two parsers apart; a billion-laughs payload alone does not, because modern
# libexpat has its own amplification guard.
DTD_ENTITY_PROLOGUE = '<!DOCTYPE p:sld [<!ENTITY secreto "SECRETO">]>\n'

BILLION_LAUGHS_PROLOGUE = (
    "<!DOCTYPE p:sld [\n"
    '<!ENTITY lol "lol">\n'
    + "".join(
        f'<!ENTITY lol{i} "' + f"&lol{i - 1 if i > 1 else ''};" * 10 + '">\n' for i in range(1, 10)
    )
    + "]>\n"
)

XXE_PROLOGUE = '<!DOCTYPE p:sld [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>\n'


def deck_with_entity_in_slide(prologue: str, entity_ref: str) -> bytes:
    """One slide whose XML carries ``prologue`` and references ``entity_ref``
    (e.g. ``&secreto;``) inside a text run."""
    shapes = (
        '<p:sp><p:nvSpPr><p:cNvPr id="3" name="t"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/>'
        f"<p:txBody><a:bodyPr/><a:p><a:r><a:t>{entity_ref}</a:t></a:r></a:p></p:txBody></p:sp>"
    )
    return build_deck([Slide(shapes=shapes, prologue=prologue)])


def zip_bomb_deck(*, decompressed_bytes: int) -> bytes:
    """A valid one-slide deck plus a media member of ``decompressed_bytes``
    zeros — deflates to a tiny compressed size."""
    return build_deck(
        [Slide(shapes=title("Bomba"))],
        extra_parts={"ppt/media/image1.png": b"\x00" * decompressed_bytes},
    )


def many_members_deck(*, member_count: int) -> bytes:
    """A valid one-slide deck padded with empty media members up to roughly
    ``member_count`` zip entries."""
    base_members = 5  # .rels, presentation + rels, slide1, [Content_Types]
    extra = {f"ppt/media/pad{i}.png": b"" for i in range(max(0, member_count - base_members))}
    return build_deck([Slide(shapes=title("Muchos"))], extra_parts=extra)


def element_heavy_slide(*, elements: int) -> Slide:
    """A slide whose text box carries ``elements`` empty ``a:p`` paragraphs
    — many XML elements, no output."""
    body = "<a:p/>" * elements
    shapes = (
        '<p:sp><p:nvSpPr><p:cNvPr id="3" name="t"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/>'
        f"<p:txBody><a:bodyPr/>{body}</p:txBody></p:sp>"
    )
    return Slide(shapes=shapes)


def text_heavy_slide(*, text_bytes: int) -> Slide:
    """A slide with ONE text run of ``text_bytes`` ASCII characters."""
    return Slide(shapes=text_box("x" * text_bytes))


def _attr_flood(tag: str, count: int) -> str:
    """``count`` empty elements with four distinct attribute values each —
    the most memory per parsed element a byte-capped part can buy (an
    attribute dict per element), measured worse than attribute-less ones."""
    return "".join(f'<{tag} a="{i}" b="{i}" c="{i}" d="{i}"/>' for i in range(count))


def every_part_at_element_cap_deck(*, elements: int) -> bytes:
    """One slide with notes where EVERY parsed XML part — presentation,
    presentation rels, slide, slide rels, notes — carries ~``elements``
    attribute-heavy elements. The parser must hold at most one part DOM at a
    time, so the peak is one part's DOM, not five. Entries are kept short so
    all five parts together stay under the shared OOXML decompression cap
    (long ones cross it first — measured)."""
    flood_slide = (
        '<p:sp><p:nvSpPr><p:cNvPr id="3" name="t"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/>'
        f"<p:txBody><a:bodyPr/>{_attr_flood('a:p', elements)}</p:txBody></p:sp>"
    )
    presentation = (
        _XML_DECL
        + f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        + '<p:sldIdLst><p:sldId id="256" r:id="rId100"/></p:sldIdLst>'
        + f"<p:extLst>{_attr_flood('p:ext', elements)}</p:extLst>"
        + "</p:presentation>"
    ).encode()
    rel_flood = "".join(f'<Relationship Id="r{i}" Type="x" Target="{i}"/>' for i in range(elements))
    pres_rels = (
        _XML_DECL
        + f'<Relationships xmlns="{NS_PKG_RELS}">'
        + f'<Relationship Id="rId100" Type="{REL_SLIDE}" Target="slides/slide1.xml"/>'
        + rel_flood
        + "</Relationships>"
    ).encode()
    slide_rels = (
        _XML_DECL
        + f'<Relationships xmlns="{NS_PKG_RELS}">'
        + f'<Relationship Id="rIdNotes" Type="{REL_NOTES_SLIDE}" '
        + 'Target="../notesSlides/notesSlide1.xml"/>'
        + rel_flood
        + "</Relationships>"
    ).encode()
    notes = (
        _XML_DECL
        + f'<p:notes xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        + _sp_tree(
            '<p:sp><p:nvSpPr><p:cNvPr id="3" name="n"/><p:cNvSpPr/>'
            '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
            f"<p:txBody><a:bodyPr/>{_attr_flood('a:p', elements)}</p:txBody></p:sp>"
        )
        + "</p:notes>"
    ).encode()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "_rels/.rels",
            rels_xml([Rel("rId1", REL_OFFICE_DOCUMENT, "ppt/presentation.xml")]),
        )
        zf.writestr("ppt/presentation.xml", presentation)
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        zf.writestr("ppt/slides/slide1.xml", slide_xml(flood_slide))
        zf.writestr("ppt/slides/_rels/slide1.xml.rels", slide_rels)
        zf.writestr("ppt/notesSlides/notesSlide1.xml", notes)
        zf.writestr(
            "[Content_Types].xml",
            _content_types(["ppt/slides/slide1.xml"], ["ppt/notesSlides/notesSlide1.xml"]),
        )
    return buf.getvalue()
