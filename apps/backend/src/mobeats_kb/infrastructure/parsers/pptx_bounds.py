"""Format-agnostic bound helpers for PPTX ingestion (ingesta-pptx).

Mirrors ``xlsx_bounds.py``'s discipline: no ``Settings`` import (only numbers
in), every charge precedes the allocation it pays for, and every cap fails
closed with a ``ParseError`` naming its own setting — never a silent
truncation. ``PPTXParser`` is the only caller; it reads ``Settings`` itself.

Two mechanisms (layer 1, the container bound, is ``archive_bounds`` reused
unmodified and is NOT here):

2. ``XmlPartReader`` — every XML part (presentation, rels, slides, notes) is
   read through ONE governed reader and parsed with ``defusedxml`` with
   ``forbid_dtd=True`` (OOXML parts never carry a DTD, so any DTD is hostile;
   entities and external references are forbidden by defusedxml's defaults
   too). What a part costs is NOT its byte size: it is the DOM built for it
   plus the names the parser keeps for the whole part (RISK-001). Each cost
   has its own cap, enforced at the earliest point that can see it:

   - On the raw bytes, BEFORE the parser sees them (``_GovernedPartStream``):
     bytes per part; cumulative bytes across the deck, re-reads included (a
     part listed many times in ``sldIdLst`` is re-parsed each time); and the
     SHAPE of the part's names — the NUL rule, the bytes of one tag, the
     length of a namespace URI (checked when declared) and of every name,
     and the distinct names per part. That shape bound is the one
     ``xml_shape_guard`` shared with XLSX (xlsx-forma-nombres); see its
     docstring for the mechanism and the measurements behind it.
   - Per parsed element: elements and attributes per part (namespace
     declarations count as attributes) — these, not the bytes, bound the DOM
     held for the part. They run per parser feed (16 KiB), so a crossing is
     detected at most one feed plus one (tag-capped) tag late.

3. ``ProjectionBudget`` — slides (``sldIdLst`` entries), shapes visited
   (cumulative, inside groups too), group nesting depth, and projected
   output bytes.
"""

from __future__ import annotations

import zipfile
from typing import IO
from xml.etree.ElementTree import Element, TreeBuilder

import defusedxml.ElementTree as DefusedElementTree

from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xml_shape_guard import NameShapeCaps, XmlShapeGuard

_CHUNK_SIZE = 65_536


class _GovernedPartStream:
    """File-like wrapper charging every byte the XML parser pulls, BEFORE the
    parser sees it, against the per-part and the cumulative caps and the
    name-shape guard."""

    __slots__ = ("_source", "_reader", "_part_name", "_part_total", "_guard")

    def __init__(self, source: IO[bytes], reader: XmlPartReader, part_name: str) -> None:
        self._source = source
        self._reader = reader
        self._part_name = part_name
        self._part_total = 0
        self._guard = XmlShapeGuard(part_name, reader.name_shape_caps)

    def read(self, size: int = -1) -> bytes:
        chunk = self._source.read(size if size and size > 0 else _CHUNK_SIZE)
        self._part_total += len(chunk)
        if self._part_total > self._reader.max_part_bytes:
            raise ParseError(
                f"PPTX part {self._part_name!r} decompresses to more than "
                f"{self._reader.max_part_bytes} bytes (pptx_max_part_bytes exceeded)."
            )
        self._reader.charge_xml_bytes(len(chunk))
        if chunk:
            self._guard.feed(chunk)
        else:
            self._guard.close()
        return chunk


class _PartAccount:
    """Per-part counters charged from parser callbacks: elements and
    attributes (namespace declarations included) — what bounds the DOM held
    for the part. The name shape is bounded before the parser, by the
    guard."""

    __slots__ = ("_part_name", "_reader", "elements", "attributes")

    def __init__(self, part_name: str, reader: XmlPartReader) -> None:
        self._part_name = part_name
        self._reader = reader
        self.elements = 0
        self.attributes = 0

    def _charge_attributes(self, n: int) -> None:
        self.attributes += n
        if self.attributes > self._reader.max_part_attributes:
            raise ParseError(
                f"PPTX part {self._part_name!r} has more than "
                f"{self._reader.max_part_attributes} XML attributes "
                "(pptx_max_part_attributes exceeded)."
            )

    def on_namespace(self, prefix: str | None, uri: str | None) -> None:
        """expat's StartNamespaceDeclHandler: a declaration is attribute
        syntax, so it counts as one attribute."""
        self._charge_attributes(1)

    def on_element(self, elem: Element) -> None:
        self.elements += 1
        if self.elements > self._reader.max_part_elements:
            raise ParseError(
                f"PPTX part {self._part_name!r} has more than {self._reader.max_part_elements} "
                "XML elements (pptx_max_part_elements exceeded)."
            )
        if elem.attrib:
            self._charge_attributes(len(elem.attrib))


class XmlPartReader:
    """Reads and parses XML parts of ONE package under the governed caps."""

    __slots__ = (
        "_archive",
        "max_part_bytes",
        "max_part_elements",
        "max_part_attributes",
        "name_shape_caps",
        "max_xml_bytes",
        "xml_bytes",
    )

    def __init__(
        self,
        archive: zipfile.ZipFile,
        *,
        max_part_bytes: int,
        max_part_elements: int,
        max_part_attributes: int,
        max_tag_bytes: int,
        max_xml_name_chars: int,
        max_part_distinct_names: int,
        max_xml_bytes: int,
    ) -> None:
        self._archive = archive
        self.max_part_bytes = max_part_bytes
        self.max_part_elements = max_part_elements
        self.max_part_attributes = max_part_attributes
        self.name_shape_caps = NameShapeCaps(
            format_name="PPTX",
            max_tag_bytes=max_tag_bytes,
            max_xml_name_chars=max_xml_name_chars,
            max_part_distinct_names=max_part_distinct_names,
        )
        self.max_xml_bytes = max_xml_bytes
        self.xml_bytes = 0

    def charge_xml_bytes(self, n: int) -> None:
        self.xml_bytes += n
        if self.xml_bytes > self.max_xml_bytes:
            raise ParseError(
                f"PPTX XML parts total more than {self.max_xml_bytes} bytes parsed "
                "(pptx_max_xml_bytes exceeded)."
            )

    def has_part(self, name: str) -> bool:
        try:
            self._archive.getinfo(name)
        except KeyError:
            return False
        return True

    def parse(self, name: str) -> Element:
        """Parse part ``name`` into an element tree, under every cap.

        Raises:
            ParseError: The part is missing, or a cap is crossed. XML-level
                errors (malformed XML, a DTD, an entity) propagate as the
                stdlib/defusedxml exception for the caller to wrap.
        """
        try:
            entry_ctx = self._archive.open(name)
        except KeyError as exc:
            raise ParseError(f"PPTX package is missing the part {name!r}.") from exc

        root: Element | None = None
        account = _PartAccount(name, self)
        parser = DefusedElementTree.DefusedXMLParser(target=TreeBuilder(), forbid_dtd=True)
        # Free to take: TreeBuilder has no start_ns and only "start" events
        # are requested, so nothing else installs this handler.
        parser.parser.StartNamespaceDeclHandler = account.on_namespace
        with entry_ctx as entry:
            stream = _GovernedPartStream(entry, self, name)
            for _event, elem in DefusedElementTree.iterparse(
                stream, events=("start",), parser=parser
            ):
                account.on_element(elem)
                if root is None:
                    root = elem
        if root is None:
            raise ParseError(f"PPTX part {name!r} is empty.")
        return root


class ProjectionBudget:
    """Cumulative slide/shape/output accounting plus a depth check for one
    ``parse()`` call. Independent counters, each naming its own setting."""

    __slots__ = (
        "slides",
        "shapes",
        "output_bytes",
        "max_slides",
        "max_shapes",
        "max_group_depth",
        "max_output_bytes",
    )

    def __init__(
        self, *, max_slides: int, max_shapes: int, max_group_depth: int, max_output_bytes: int
    ) -> None:
        self.slides = 0
        self.shapes = 0
        self.output_bytes = 0
        self.max_slides = max_slides
        self.max_shapes = max_shapes
        self.max_group_depth = max_group_depth
        self.max_output_bytes = max_output_bytes

    def charge_slide(self) -> None:
        """One more ``sldIdLst`` entry, BEFORE its part is read."""
        self.slides += 1
        if self.slides > self.max_slides:
            raise ParseError(
                f"PPTX deck lists more than {self.max_slides} slides (pptx_max_slides exceeded)."
            )

    def charge_shape(self) -> None:
        """One more shape visited, BEFORE its text is extracted."""
        self.shapes += 1
        if self.shapes > self.max_shapes:
            raise ParseError(
                f"PPTX deck has more than {self.max_shapes} shapes (pptx_max_shapes exceeded)."
            )

    def check_depth(self, depth: int) -> None:
        """``depth`` is the nesting level about to be entered (1 = a group
        directly in the slide's shape tree)."""
        if depth > self.max_group_depth:
            raise ParseError(
                f"PPTX shape groups nest deeper than {self.max_group_depth} levels "
                "(pptx_max_group_depth exceeded)."
            )

    def charge_output(self, line: str) -> None:
        """A rendered line's UTF-8 size, AFTER render, BEFORE append."""
        self.output_bytes += len(line.encode("utf-8"))
        if self.output_bytes > self.max_output_bytes:
            raise ParseError(
                f"PPTX projected output exceeds the configured cap of "
                f"{self.max_output_bytes} bytes (pptx_max_output_bytes exceeded)."
            )
