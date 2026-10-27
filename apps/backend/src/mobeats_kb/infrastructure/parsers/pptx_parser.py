"""PPTX parser — hand-written OOXML extractor, no PowerPoint library (ingesta-pptx).

Uses only ``zipfile`` + ``defusedxml`` (already a direct dependency); no
``python-pptx``. Every XML read goes through ``pptx_bounds.XmlPartReader``.

Read order (never trusts part FILE NAMES for order):
    ``ppt/presentation.xml`` ``p:sldIdLst`` (in document order) -> each entry's
    ``r:id`` -> ``ppt/_rels/presentation.xml.rels`` target -> the slide part.
    Speaker notes: the slide's own rels, relationship type ``.../notesSlide``.
    Relationships with ``TargetMode="External"`` are NEVER followed (a slide
    listed through an external relationship is a ParseError; an external
    notes/hyperlink relationship is ignored). A target that resolves outside
    the package root is a ParseError. Media, embedded OLE objects, VBA
    projects and chart parts are never opened — only slide and notes parts
    are, plus the presentation part and the rels files needed to find them.

Projection (C1: every line self-describes, because ``ChunkingService.chunk``
tokenises with ``text.split()`` and loses the newlines):
    ``Diapositiva {n} | Título: {title} | {text} | {text}.`` — one line per
    slide with any text; title first, then every other text paragraph in
    ``p:spTree`` document order, recursing into ``p:grpSp`` and
    ``mc:AlternateContent`` (first ``mc:Choice``).
    ``Diapositiva {n} | Tabla: {c1} | {c2}.`` — one line per non-empty
    ``a:tbl`` row.
    ``Diapositiva {n} | Notas: {paragraph} | {paragraph}.`` — the notes
    slide's BODY placeholder only (slide image, number, date, header and
    footer placeholders are skipped).
    ``n`` is the 1-based position in ``sldIdLst``. Hidden slides
    (``show="0"``) are INCLUDED: their content is still the client's
    knowledge. Slide-number, date, footer and header placeholders on a slide
    are skipped (field boilerplate, not content). Each line ends in a
    sentence-ending character — "." is appended unless it already ends in
    ".", "!" or "?" — so a chunk boundary can snap to a line edge (the same
    load-bearing coupling ``xlsx_parser._render_line`` documents).

A deck with no extractable text returns ``""`` — the SAME contract as
DOCX/XLSX (``Parser`` ABC): the worker turns it into ``no_text_extracted``.

Bound, three layers (settings in ``api/settings.py``, ``pptx_*``):
    1. ``archive_bounds.assert_decompression_within_bounds`` with the shared
       ``ooxml_max_decompressed_bytes`` and PPTX's own ``pptx_max_members``
       (the shared 1024 would reject a legitimate deck long before
       ``pptx_max_slides``) — called BEFORE anything else, OUTSIDE the ``try``
       (same call site as ``docx_parser.py``) so its diagnostic reaches the
       operator verbatim.
    2. ``XmlPartReader``: per-part bytes, elements and attributes, cumulative
       bytes, and the shape of the names (tag bytes, name/URI length,
       distinct names) — see ``pptx_bounds``.
    3. ``ProjectionBudget``: slides, shapes, group depth, output bytes.
"""

from __future__ import annotations

import io
import posixpath
import zipfile
from collections.abc import Callable, Iterator
from xml.etree.ElementTree import Element

from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.infrastructure.parsers.archive_bounds import assert_decompression_within_bounds
from mobeats_kb.infrastructure.parsers.base import ParseError, Parser
from mobeats_kb.infrastructure.parsers.pptx_bounds import ProjectionBudget, XmlPartReader

_PRESENTATION_PART = "ppt/presentation.xml"

# Placeholder types whose text is boilerplate, never content.
_SKIPPED_SLIDE_PLACEHOLDERS = frozenset({"sldNum", "dt", "ftr", "hdr"})
_TITLE_PLACEHOLDERS = frozenset({"title", "ctrTitle"})
# Shape elements charged against pptx_max_shapes (direct children of a shape
# tree or group). Non-shape children (nvGrpSpPr, grpSpPr, extLst) are not.
_LEAF_SHAPES = frozenset({"sp", "graphicFrame", "pic", "cxnSp", "contentPart"})
_CONTAINER_SHAPES = frozenset({"grpSp", "AlternateContent"})

_SENTENCE_ENDS = (".", "!", "?")

# A slide has exactly one notes part. Only the first few notesSlide
# relationships are kept (external ones are skipped, never followed), so a
# flooded slide rels part cannot build an unbounded dict.
_MAX_NOTES_RELATIONSHIPS = 8


def _localname(tag: object) -> str:
    """``{namespace}local`` -> ``local``. Matching by local name accepts both
    Transitional and Strict OOXML namespaces. A comment/PI tag (callable) is
    never a shape."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _child(elem: Element, name: str) -> Element | None:
    for child in elem:
        if _localname(child.tag) == name:
            return child
    return None


def _children(elem: Element, name: str) -> Iterator[Element]:
    for child in elem:
        if _localname(child.tag) == name:
            yield child


def _relationship_id(elem: Element) -> str | None:
    """The ``r:id`` attribute, namespace-agnostic (Transitional or Strict)."""
    for key, value in elem.attrib.items():
        if key.startswith("{") and key.endswith("}id") and "relationships" in key:
            return value
    return None


def _rels_part_for(part: str) -> str:
    directory, name = posixpath.split(part)
    return posixpath.join(directory, "_rels", f"{name}.rels")


def _resolve_target(source_part: str, target: str) -> str:
    """Resolve a relationship target against its source part's directory
    (or the package root for an absolute ``/...`` target). A target that
    escapes the package root is rejected."""
    if target.startswith("/"):
        resolved = posixpath.normpath(target.lstrip("/"))
    else:
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source_part), target))
    if resolved == ".." or resolved.startswith("../") or resolved.startswith("/"):
        raise ParseError(f"PPTX relationship target {target[:200]!r} points outside the package.")
    return resolved


class _Relationship:
    __slots__ = ("rel_type", "target", "external")

    def __init__(self, rel_type: str, target: str, external: bool) -> None:
        self.rel_type = rel_type
        self.target = target
        self.external = external


def _read_rels(
    reader: XmlPartReader,
    part: str,
    wanted: Callable[[str, str], bool],
    *,
    limit: int | None = None,
) -> dict[str, _Relationship]:
    """Relationships of ``part`` for which ``wanted(rel_id, rel_type)`` holds,
    by id (at most ``limit`` of them, in document order); ``{}`` if the part
    has no rels file.

    Only the WANTED entries are kept and the rels DOM is dropped on return —
    a flooded rels part must not stay resident while slide parts are parsed
    (at most ONE part DOM is alive at a time; see the memory test).
    """
    rels_part = _rels_part_for(part)
    if not reader.has_part(rels_part):
        return {}
    rels: dict[str, _Relationship] = {}
    for rel in _children(reader.parse(rels_part), "Relationship"):
        rel_id = rel.get("Id")
        rel_type = rel.get("Type", "")
        if rel_id is None or not wanted(rel_id, rel_type):
            continue
        if limit is not None and len(rels) >= limit:
            break
        rels[rel_id] = _Relationship(
            rel_type=rel_type,
            target=rel.get("Target", ""),
            external=rel.get("TargetMode") == "External",
        )
    return rels


def _paragraph_text(paragraph: Element) -> str:
    """Concatenate ``a:t`` runs (``a:r`` and ``a:fld``) in order; ``a:br`` is a
    space. Whitespace is collapsed — newlines are lost downstream anyway."""
    pieces: list[str] = []
    for node in paragraph.iter():
        name = _localname(node.tag)
        if name == "t" and node.text:
            pieces.append(node.text)
        elif name == "br":
            pieces.append(" ")
    return " ".join("".join(pieces).split())


def _text_body_paragraphs(container: Element) -> list[str]:
    """Non-empty paragraph texts of the ``txBody`` directly under ``container``."""
    body = _child(container, "txBody")
    if body is None:
        return []
    texts = (_paragraph_text(p) for p in _children(body, "p"))
    return [t for t in texts if t]


def _placeholder_type(shape: Element) -> str | None:
    """``p:nvSpPr/p:nvPr/p:ph@type``; a ``p:ph`` with no ``type`` is ``body``
    (ECMA-376 default). ``None`` when the shape is not a placeholder."""
    nv_sp_pr = _child(shape, "nvSpPr")
    nv_pr = _child(nv_sp_pr, "nvPr") if nv_sp_pr is not None else None
    ph = _child(nv_pr, "ph") if nv_pr is not None else None
    if ph is None:
        return None
    return ph.get("type", "body")


def _table_rows(frame: Element) -> list[list[str]]:
    """Rows of the ``a:tbl`` inside a ``p:graphicFrame`` (``[]`` if the frame
    holds a chart, diagram or OLE object — none of which is ever opened)."""
    graphic = _child(frame, "graphic")
    data = _child(graphic, "graphicData") if graphic is not None else None
    tbl = _child(data, "tbl") if data is not None else None
    if tbl is None:
        return []
    rows: list[list[str]] = []
    for tr in _children(tbl, "tr"):
        cells = [" ".join(_text_body_paragraphs(tc)) for tc in _children(tr, "tc")]
        if any(cells):
            rows.append(cells)
    return rows


class _SlideContent:
    __slots__ = ("title", "texts", "tables")

    def __init__(self) -> None:
        self.title: str | None = None
        self.texts: list[str] = []
        self.tables: list[list[list[str]]] = []


def _walk_shapes(
    tree: Element, content: _SlideContent, budget: ProjectionBudget, depth: int, *, notes: bool
) -> None:
    """Visit the shapes of a shape tree / group in document order.

    ``notes=True`` keeps only body-placeholder text (speaker notes) and no
    tables. Every shape is charged BEFORE its text is read; every group's
    depth is checked BEFORE it is entered.
    """
    for shape in tree:
        name = _localname(shape.tag)
        if name in _CONTAINER_SHAPES:
            budget.charge_shape()
            budget.check_depth(depth + 1)
            if name == "grpSp":
                _walk_shapes(shape, content, budget, depth + 1, notes=notes)
            else:  # mc:AlternateContent — first mc:Choice only, never both branches
                choice = _child(shape, "Choice")
                if choice is not None:
                    _walk_shapes(choice, content, budget, depth + 1, notes=notes)
            continue
        if name not in _LEAF_SHAPES:
            continue
        budget.charge_shape()
        if name == "sp":
            ph_type = _placeholder_type(shape)
            if notes:
                if ph_type == "body":
                    content.texts.extend(_text_body_paragraphs(shape))
                continue
            if ph_type in _SKIPPED_SLIDE_PLACEHOLDERS:
                continue
            paragraphs = _text_body_paragraphs(shape)
            if ph_type in _TITLE_PLACEHOLDERS and content.title is None and paragraphs:
                content.title = " ".join(paragraphs)
            else:
                content.texts.extend(paragraphs)
        elif name == "graphicFrame" and not notes:
            rows = _table_rows(shape)
            if rows:
                content.tables.append(rows)


def _shape_tree(root: Element) -> Element | None:
    c_sld = _child(root, "cSld")
    return _child(c_sld, "spTree") if c_sld is not None else None


def _terminate(line: str) -> str:
    return line if line.endswith(_SENTENCE_ENDS) else f"{line}."


class PPTXParser(Parser):
    """Extracts slide text, tables and speaker notes from a PPTX deck."""

    def parse(self, raw: bytes) -> str:
        """Parse and project raw PPTX bytes.

        Returns:
            C1 lines joined by ``\\n``; ``""`` if the deck has no text.

        Raises:
            ParseError: The container bound rejects the bytes; any
                ``pptx_*`` cap is crossed; a relationship is external or
                escapes the package where a slide is expected; or the bytes
                are not a valid PPTX (corrupt zip, missing part, malformed
                XML, DTD/entity rejected by defusedxml).
        """
        settings = get_settings()

        # Outside try/except: the diagnostic reaches the operator verbatim.
        assert_decompression_within_bounds(
            raw,
            max_total_bytes=settings.ooxml_max_decompressed_bytes,
            max_members=settings.pptx_max_members,
            max_members_setting="pptx_max_members",
        )

        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                return "\n".join(_project_deck(archive, settings))
        except ParseError:
            # Our own bound/structure diagnostics — never relabelled.
            raise
        except Exception as exc:
            # zipfile.BadZipFile, xml.etree.ElementTree.ParseError, defusedxml's
            # DTDForbidden/EntitiesForbidden/ExternalReferenceForbidden, ... —
            # ParseError is the ONLY exception parse() may raise (Parser ABC).
            raise ParseError(f"Invalid or corrupt PPTX: {exc}") from exc


def _project_deck(archive: zipfile.ZipFile, settings: Settings) -> list[str]:
    reader = XmlPartReader(
        archive,
        max_part_bytes=settings.pptx_max_part_bytes,
        max_part_elements=settings.pptx_max_part_elements,
        max_part_attributes=settings.pptx_max_part_attributes,
        max_tag_bytes=settings.pptx_max_tag_bytes,
        max_xml_name_chars=settings.pptx_max_xml_name_chars,
        max_part_distinct_names=settings.pptx_max_part_distinct_names,
        max_xml_bytes=settings.pptx_max_xml_bytes,
    )
    budget = ProjectionBudget(
        max_slides=settings.pptx_max_slides,
        max_shapes=settings.pptx_max_shapes,
        max_group_depth=settings.pptx_max_group_depth,
        max_output_bytes=settings.pptx_max_output_bytes,
    )
    if not reader.has_part(_PRESENTATION_PART):
        raise ParseError(f"Not a PPTX package: {_PRESENTATION_PART!r} is missing.")

    # sldIdLst -> plain r:id strings, charged per ENTRY while collecting (so a
    # flooded list stops at pptx_max_slides); the presentation DOM is dropped
    # before any other part is parsed.
    slide_rel_ids: list[str] = []
    slide_list = _child(reader.parse(_PRESENTATION_PART), "sldIdLst")
    for slide_id in _children(slide_list, "sldId") if slide_list is not None else ():
        budget.charge_slide()
        slide_rel_ids.append(_relationship_id(slide_id) or "")
    del slide_list
    wanted_ids = set(slide_rel_ids)
    presentation_rels = _read_rels(
        reader, _PRESENTATION_PART, lambda rel_id, _type: rel_id in wanted_ids
    )

    lines: list[str] = []

    def emit(line: str) -> None:
        line = _terminate(line)
        budget.charge_output(line)
        lines.append(line)

    for number, rel_id in enumerate(slide_rel_ids, start=1):
        rel = presentation_rels.get(rel_id)
        if rel is None:
            raise ParseError(f"PPTX slide {number} has no matching relationship.")
        if rel.external:
            raise ParseError(f"PPTX slide {number} is an external relationship; not followed.")
        if not rel.rel_type.endswith("/slide"):
            raise ParseError(f"PPTX slide {number} relationship is not of type slide.")
        slide_part = _resolve_target(_PRESENTATION_PART, rel.target)

        content = _SlideContent()
        tree = _shape_tree(reader.parse(slide_part))
        if tree is not None:
            _walk_shapes(tree, content, budget, 0, notes=False)
        del tree  # drop the slide DOM before the notes part is parsed

        parts = ([f"Título: {content.title}"] if content.title else []) + content.texts
        if parts:
            emit(f"Diapositiva {number} | " + " | ".join(parts))
        for rows in content.tables:
            for cells in rows:
                emit(f"Diapositiva {number} | Tabla: " + " | ".join(cells))

        notes = _notes_text(reader, slide_part, budget)
        if notes:
            emit(f"Diapositiva {number} | Notas: " + " | ".join(notes))
    return lines


def _notes_text(reader: XmlPartReader, slide_part: str, budget: ProjectionBudget) -> list[str]:
    """Body-placeholder paragraphs of the slide's notes, via its rels.
    External notes relationships are ignored — never followed."""
    notes_rels = _read_rels(
        reader,
        slide_part,
        lambda _id, rel_type: rel_type.endswith("/notesSlide"),
        limit=_MAX_NOTES_RELATIONSHIPS,
    )
    for rel in notes_rels.values():
        if rel.external:
            continue
        tree = _shape_tree(reader.parse(_resolve_target(slide_part, rel.target)))
        if tree is None:
            return []
        content = _SlideContent()
        _walk_shapes(tree, content, budget, 0, notes=True)
        return content.texts
    return []
