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
     bytes of ONE markup tag (``_MarkupScanner``). The tag cap is the only
     thing that bounds a single start tag: expat builds every attribute of a
     tag before any Python callback runs, so a 16 MiB tag of distinct
     attributes cost 26x its size with nothing able to interrupt it. The
     scanner reads UTF-8 (every encoding expat accepts keeps the markup bytes
     ``<``, ``>``, quotes at their ASCII values) EXCEPT UTF-16, which expat
     auto-detects whatever it is told — from a BOM, or from a 0x00 in either
     of the first two bytes, BOM or not. So any part holding a NUL byte is
     rejected, in whichever chunk carries it: NUL is not an XML 1.0
     character, so a UTF-8 part never holds one, and every UTF-16 ``<``
     (3C 00 / 00 3C) does — expat in UTF-16 mode never receives a tag to
     build. PowerPoint never writes UTF-16.
   - When a namespace is DECLARED (expat's ``StartNamespaceDeclHandler``,
     before any name using it is expanded): the URI's length. The pure-Python
     parser defusedxml uses keeps every distinct expanded name ``{uri}local``
     alive (pyexpat's intern dict + ``XMLParser._names``) and expat copies
     the URI into every name it expands, so URI length multiplies memory
     (by distinct names) and CPU (by elements and attributes).
   - Per parsed element: elements and attributes per part (namespace
     declarations count as attributes) — these, not the bytes, bound the DOM
     held for the part; the length of every expanded name; and distinct names
     per part — element and attribute names, namespace prefixes and URIs —
     which bounds the name tables. These run per parser feed (16 KiB), so a
     crossing is detected at most one feed plus one (tag-capped) tag late.

3. ``ProjectionBudget`` — slides (``sldIdLst`` entries), shapes visited
   (cumulative, inside groups too), group nesting depth, and projected
   output bytes.
"""

from __future__ import annotations

import re
import zipfile
from typing import IO
from xml.etree.ElementTree import Element, TreeBuilder

import defusedxml.ElementTree as DefusedElementTree

from mobeats_kb.infrastructure.parsers.base import ParseError

_CHUNK_SIZE = 65_536

# _MarkupScanner states.
_TEXT, _TAG, _QUOTED, _COMMENT, _CDATA, _PI = range(6)
# Markup whose content is NOT tag syntax, with the exact XML terminator expat
# uses. Comments, CDATA and PIs may contain ">" and quotes; skipping them
# whole is what keeps the scanner's quote state aligned with expat's.
_TERMINATORS = {_COMMENT: b"-->", _CDATA: b"]]>", _PI: b"?>"}
# Longest opener to classify ("<![CDATA["): a "<" closer than this to the end
# of a chunk is re-read with the next chunk.
_OPENER_LOOKAHEAD = 9
# The body of a tag up to its first ">" outside quotes, or up to an opening
# quote whose closing quote is not in the buffer. Always matches (maybe
# empty); the alternatives start with disjoint bytes, so it never backtracks.
_TAG_BODY = re.compile(rb"""(?:[^"'>]+|"[^"]*"|'[^']*')*""")


class _MarkupScanner:
    """Follows the markup structure of one part's raw bytes, chunk by chunk,
    and caps the bytes of any single tag (``pptx_max_tag_bytes``) BEFORE the
    chunk that would complete it reaches the parser."""

    __slots__ = (
        "_part_name",
        "_max_tag_bytes",
        "_state",
        "_quote",
        "_tag_bytes",
        "_carry",
    )

    def __init__(self, part_name: str, max_tag_bytes: int) -> None:
        self._part_name = part_name
        self._max_tag_bytes = max_tag_bytes
        self._state = _TEXT
        self._quote = b'"'
        self._tag_bytes = 0
        self._carry = b""

    def _charge_tag(self, n: int) -> None:
        self._tag_bytes += n
        if self._tag_bytes > self._max_tag_bytes:
            raise ParseError(
                f"PPTX part {self._part_name!r} has a markup tag longer than "
                f"{self._max_tag_bytes} bytes (pptx_max_tag_bytes exceeded)."
            )

    def feed(self, chunk: bytes) -> None:
        # Every byte of the part passes here exactly once, BEFORE the parser
        # sees it; the NUL rule is in the module docstring (SCOPED-001).
        if b"\x00" in chunk:
            raise ParseError(
                f"PPTX part {self._part_name!r} contains a NUL byte (UTF-16 or binary "
                "content); only UTF-8 parts are supported."
            )
        # ``_carry`` holds bytes ALREADY handed to the parser but not yet
        # classified (a "<" too near the chunk end, or the tail of a
        # terminator); they are re-read here, never re-charged.
        data = self._carry + chunk if self._carry else chunk
        self._carry = b""
        i, n = 0, len(data)
        while i < n:
            state = self._state
            if state == _TEXT:
                j = data.find(b"<", i)
                if j < 0:
                    return
                if n - j < _OPENER_LOOKAHEAD:
                    self._carry = data[j:]
                    return
                if data.startswith(b"<!--", j):
                    self._state, i = _COMMENT, j + 4
                elif data.startswith(b"<![CDATA[", j):
                    self._state, i = _CDATA, j + 9
                elif data.startswith(b"<?", j):
                    self._state, i = _PI, j + 2
                else:  # start tag, end tag or <!DECLARATION
                    self._state, self._tag_bytes, i = _TAG, 1, j + 1
            elif state == _TAG:
                body = _TAG_BODY.match(data, i)
                end = body.end() if body else i
                if end == n:
                    self._charge_tag(n - i)
                    return
                if data[end] == 0x3E:  # ">" — the tag is complete
                    self._charge_tag(end + 1 - i)
                    self._state, i = _TEXT, end + 1
                else:  # an opening quote whose closing quote is in a later chunk
                    self._charge_tag(n - i)
                    self._state, self._quote = _QUOTED, data[end : end + 1]
                    return
            elif state == _QUOTED:
                j = data.find(self._quote, i)
                if j < 0:
                    self._charge_tag(n - i)
                    return
                self._charge_tag(j + 1 - i)
                self._state, i = _TAG, j + 1
            else:
                terminator = _TERMINATORS[state]
                j = data.find(terminator, i)
                if j < 0:
                    self._carry = data[max(i, n - len(terminator) + 1) :]
                    return
                self._state, i = _TEXT, j + len(terminator)


class _GovernedPartStream:
    """File-like wrapper charging every byte the XML parser pulls, BEFORE the
    parser sees it, against the per-part, the cumulative and the tag caps."""

    __slots__ = ("_source", "_reader", "_part_name", "_part_total", "_scanner")

    def __init__(self, source: IO[bytes], reader: XmlPartReader, part_name: str) -> None:
        self._source = source
        self._reader = reader
        self._part_name = part_name
        self._part_total = 0
        self._scanner = _MarkupScanner(part_name, reader.max_tag_bytes)

    def read(self, size: int = -1) -> bytes:
        chunk = self._source.read(size if size and size > 0 else _CHUNK_SIZE)
        self._part_total += len(chunk)
        if self._part_total > self._reader.max_part_bytes:
            raise ParseError(
                f"PPTX part {self._part_name!r} decompresses to more than "
                f"{self._reader.max_part_bytes} bytes (pptx_max_part_bytes exceeded)."
            )
        self._reader.charge_xml_bytes(len(chunk))
        self._scanner.feed(chunk)
        return chunk


class _PartAccount:
    """Per-part counters charged from parser callbacks: elements, attributes
    (namespace declarations included), name length and distinct names."""

    __slots__ = ("_part_name", "_reader", "elements", "attributes", "_names", "_prefixes", "_uris")

    def __init__(self, part_name: str, reader: XmlPartReader) -> None:
        self._part_name = part_name
        self._reader = reader
        self.elements = 0
        self.attributes = 0
        self._names: set[str] = set()
        self._prefixes: set[str] = set()
        self._uris: set[str] = set()

    def _charge_attributes(self, n: int) -> None:
        self.attributes += n
        if self.attributes > self._reader.max_part_attributes:
            raise ParseError(
                f"PPTX part {self._part_name!r} has more than "
                f"{self._reader.max_part_attributes} XML attributes "
                "(pptx_max_part_attributes exceeded)."
            )

    def _check_name_chars(self, value: str, what: str) -> None:
        if len(value) > self._reader.max_xml_name_chars:
            raise ParseError(
                f"PPTX part {self._part_name!r} has {what} longer than "
                f"{self._reader.max_xml_name_chars} characters "
                "(pptx_max_xml_name_chars exceeded)."
            )

    def _check_distinct(self) -> None:
        if len(self._names) + len(self._prefixes) + len(self._uris) > (
            self._reader.max_part_distinct_names
        ):
            raise ParseError(
                f"PPTX part {self._part_name!r} uses more than "
                f"{self._reader.max_part_distinct_names} distinct XML names "
                "(pptx_max_part_distinct_names exceeded)."
            )

    def on_namespace(self, prefix: str | None, uri: str | None) -> None:
        """expat's StartNamespaceDeclHandler: runs when the declaration is
        read, BEFORE any element or attribute name using the URI is expanded."""
        self._charge_attributes(1)
        uri = uri or ""
        self._check_name_chars(uri, "a namespace URI")
        self._prefixes.add(prefix or "")
        self._uris.add(uri)
        self._check_distinct()

    def _admit_name(self, name: str) -> None:
        if name not in self._names:
            self._check_name_chars(name, "an XML name")
            self._names.add(name)
            self._check_distinct()

    def on_element(self, elem: Element) -> None:
        self.elements += 1
        if self.elements > self._reader.max_part_elements:
            raise ParseError(
                f"PPTX part {self._part_name!r} has more than {self._reader.max_part_elements} "
                "XML elements (pptx_max_part_elements exceeded)."
            )
        attrib = elem.attrib
        if attrib:
            self._charge_attributes(len(attrib))
        # Hot path (once per element and attribute): only a NEW name pays
        # for a method call.
        names = self._names
        if elem.tag not in names:
            self._admit_name(elem.tag)
        for key in attrib:
            if key not in names:
                self._admit_name(key)


class XmlPartReader:
    """Reads and parses XML parts of ONE package under the governed caps."""

    __slots__ = (
        "_archive",
        "max_part_bytes",
        "max_part_elements",
        "max_part_attributes",
        "max_tag_bytes",
        "max_xml_name_chars",
        "max_part_distinct_names",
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
        self.max_tag_bytes = max_tag_bytes
        self.max_xml_name_chars = max_xml_name_chars
        self.max_part_distinct_names = max_part_distinct_names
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
