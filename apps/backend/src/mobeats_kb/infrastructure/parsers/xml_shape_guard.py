"""Name-shape guard for the XML parts of an untrusted OOXML package.

One implementation for PPTX (``ingesta-pptx``, RISK-001/SCOPED-001) and XLSX
(``xlsx-forma-nombres``). What an XML part costs to parse is NOT its byte
size: it is also the SHAPE of its names. The parsers involved keep every
distinct expanded name ``{uri}local`` alive for the whole part (pyexpat's
intern dict, ``XMLParser._names``) and expat copies the namespace URI into
every name it expands, so URI length multiplies memory (by distinct names)
and CPU (by elements); expat builds every attribute of a start tag before
any callback runs; and lxml checks the attributes of one tag for duplicates
in quadratic time. A 0.13 MiB part peaked at 101 MiB.

The guard works on the part's BYTES, before the parser that builds anything
sees them, so it does not depend on hooking that parser (openpyxl's cannot
be hooked). Every chunk passes, in order:

1. ``MarkupScanner`` — rejects a NUL byte anywhere in the part, and caps the
   bytes of ONE markup tag. NUL is not an XML 1.0 character, so a UTF-8 part
   never holds one, while every UTF-16 ``<`` (3C 00 / 00 3C) does; expat
   auto-detects UTF-16 from a BOM or from a 0x00 in either of the first two
   bytes whatever it is told, and the scanner reads UTF-8, so rejecting NUL
   is what keeps the tag count aligned with what the parser sees.
2. A handler-only expat parser (no tree) fed the same bytes, in slices:
   a namespace URI is checked when DECLARED, before any name using it is
   expanded; after each slice, every element or attribute name new to the
   part is checked for length in its expanded ``{uri}local`` form, and the
   distinct strings held for the part — names, prefixes and URIs — are
   counted. The names come from pyexpat's own intern dict, so no Python code
   runs per element. (A prefix is never length-checked, as before for PPTX:
   expansion copies the URI, never the prefix, so a prefix costs only its
   own bytes.) A DTD is forbidden (OOXML never carries
   one, and this parser would otherwise expand the entities it declares).

The guard reports structural XML errors the way the parser behind it would:
a stdlib ``xml.etree.ElementTree.ParseError`` for malformed bytes and
defusedxml's ``DTDForbidden`` for a DTD, so every caller's existing handling
applies unchanged. Only the caps raise ``ParseError``, naming their setting.

``GuardedZipFile`` applies the guard to every member read through it whose
first bytes could start an XML document, whatever the member is called.
"""

from __future__ import annotations

import itertools
import re
import zipfile
from dataclasses import dataclass
from types import TracebackType
from typing import IO, Any
from xml.etree.ElementTree import ParseError as ElementTreeParseError
from xml.parsers import expat

from defusedxml.common import DTDForbidden

from mobeats_kb.infrastructure.parsers.base import ParseError

_CHUNK_SIZE = 65_536

# Bytes handed to the guard's expat parser at a time. A caller may pass a
# whole part at once (``ZipFile.read``); the names one slice can introduce
# before the next check are bounded by the slice, not by the caller's chunk.
_PARSE_SLICE = 16_384

# Every way an XML document can start for expat or lxml (libxml2): a "<" or
# whitespace in an ASCII-compatible encoding; a UTF-8 or UTF-16 BOM (UTF-32
# BOMs start the same way); UTF-16BE or UCS-4 without a BOM (a 0x00 followed
# by "<", whitespace or another 0x00 — UTF-16LE without one starts with "<"
# or whitespace); and "<?xm" in EBCDIC, which libxml2 detects and decodes.
# Any other start is rejected by both parsers at the first character
# (test_every_two_byte_start_the_guard_lets_through_is_rejected_by_expat_and_lxml).
_XML_DOCUMENT_STARTS = (
    b"<",
    b"\t",
    b"\n",
    b"\r",
    b" ",
    b"\xef\xbb\xbf",
    b"\xfe\xff",
    b"\xff\xfe",
    b"\x00<",
    b"\x00\t",
    b"\x00\n",
    b"\x00\r",
    b"\x00 ",
    b"\x00\x00",
    b"\x4c\x6f\xa7\x94",
)
_SNIFF_BYTES = 4

# MarkupScanner states.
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
# The openers whose content may hold "<" (comments, CDATA, PIs) or that are
# not a start/end tag (declarations): the fast path stops at them.
_SPECIAL_OPENER = re.compile(rb"<[!?]")

# The guard parser's start-element handler. Assigning ANY handler makes
# pyexpat intern the element and attribute names (into the dict the guard
# reads); a C-level two-argument callable does it without a Python frame per
# element.
_NOTHING: dict[str, object] = {}
_IGNORE_START_ELEMENT = _NOTHING.get


def could_start_xml_document(head: bytes) -> bool:
    """Whether a member whose content begins with ``head`` (its first few
    bytes) could be parsed as XML by expat or lxml. A member for which this is
    ``False`` fails in either parser at its first character, so it needs no
    guard — this is what lets images and other binaries openpyxl may read
    through unchanged."""
    return head.startswith(_XML_DOCUMENT_STARTS)


@dataclass(frozen=True, slots=True)
class NameShapeCaps:
    """The three name-shape caps of one format. ``format_name`` ("PPTX",
    "XLSX") prefixes every message and, lower-cased, every setting name:
    ``{format}_max_tag_bytes``, ``{format}_max_xml_name_chars``,
    ``{format}_max_part_distinct_names``."""

    format_name: str
    max_tag_bytes: int
    max_xml_name_chars: int
    max_part_distinct_names: int

    def setting(self, cap: str) -> str:
        return f"{self.format_name.lower()}_{cap}"


class MarkupScanner:
    """Follows the markup structure of one part's raw bytes, chunk by chunk:
    rejects a NUL byte, and caps the bytes of any single tag, BEFORE the
    chunk that would complete it reaches a parser."""

    __slots__ = ("_part_name", "_caps", "_state", "_quote", "_tag_bytes", "_carry")

    def __init__(self, part_name: str, caps: NameShapeCaps) -> None:
        self._part_name = part_name
        self._caps = caps
        self._state = _TEXT
        self._quote = b'"'
        self._tag_bytes = 0
        self._carry = b""

    def _charge_tag(self, n: int) -> None:
        self._tag_bytes += n
        if self._tag_bytes > self._caps.max_tag_bytes:
            raise ParseError(
                f"{self._caps.format_name} part {self._part_name!r} has a markup tag longer "
                f"than {self._caps.max_tag_bytes} bytes "
                f"({self._caps.setting('max_tag_bytes')} exceeded)."
            )

    def _skip_short_tags(self, data: bytes, i: int, n: int) -> int:
        """Fast path, in text state from ``i``: skips every start or end tag
        that provably fits the cap, at C speed, and returns where the exact
        state machine must resume.

        A tag never contains a "<" (XML forbids it in attribute values; on a
        stray one, expat and lxml both stop with an error before building the
        tag), so a tag is no longer than the distance from its "<" to the
        next one. Up to the next comment, CDATA, PI or declaration opener (the
        only markup whose content may hold "<"), if every such distance is
        under the cap, every tag in between is too. The exact machine resumes
        at the last "<" before that opener (its tag may continue past the
        data), or at the first "<" whose distance to the next is not under the
        cap. Measured on an 85 MB worksheet of 11 million tags: 26 s tag by
        tag, 1.2 s this way."""
        special = _SPECIAL_OPENER.search(data, i)
        end = special.start() if special else n
        last = data.rfind(b"<", i, end)
        if last < 0:
            return end  # only text before the opener, or before the end
        first = data.find(b"<", i, last)
        if first < 0:
            return last
        gaps = data[first:last].split(b"<")  # gaps[0] is empty: data[first] is "<"
        cap = self._caps.max_tag_bytes
        if max(map(len, gaps)) < cap:
            return last
        pos = first
        for gap in itertools.islice(gaps, 1, None):
            if len(gap) >= cap:
                return pos
            pos += 1 + len(gap)
        return last  # unreachable: some gap was not under the cap

    def feed(self, chunk: bytes) -> bool:
        """Scans ``chunk``. Returns whether it lay wholly inside ONE comment,
        CDATA section or PI that began before it: such a chunk neither
        completes nor starts any tag, so it adds no name."""
        # Every byte of the part passes here exactly once, BEFORE a parser
        # sees it; the NUL rule is in the module docstring (SCOPED-001).
        if b"\x00" in chunk:
            raise ParseError(
                f"{self._caps.format_name} part {self._part_name!r} contains a NUL byte "
                "(UTF-16 or binary content); only UTF-8 parts are supported."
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
                j = data.find(b"<", self._skip_short_tags(data, i, n))
                if j < 0:
                    return False
                if n - j < _OPENER_LOOKAHEAD:
                    self._carry = data[j:]
                    return False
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
                    return False
                if data[end] == 0x3E:  # ">" — the tag is complete
                    self._charge_tag(end + 1 - i)
                    self._state, i = _TEXT, end + 1
                else:  # an opening quote whose closing quote is in a later chunk
                    self._charge_tag(n - i)
                    self._state, self._quote = _QUOTED, data[end : end + 1]
                    return False
            elif state == _QUOTED:
                j = data.find(self._quote, i)
                if j < 0:
                    self._charge_tag(n - i)
                    return False
                self._charge_tag(j + 1 - i)
                self._state, i = _TAG, j + 1
            else:
                terminator = _TERMINATORS[state]
                j = data.find(terminator, i)
                if j < 0:
                    self._carry = data[max(i, n - len(terminator) + 1) :]
                    # i == 0 only on the first pass: the chunk opened inside
                    # this markup and never left it.
                    return i == 0
                self._state, i = _TEXT, j + len(terminator)
        return False


class XmlShapeGuard:
    """Guards ONE part: ``feed`` every chunk, in order, before the chunk
    reaches the real parser; ``close`` at the end of the part."""

    __slots__ = ("_part_name", "_caps", "_scanner", "_names", "_declared", "_checked", "_parser")

    def __init__(self, part_name: str, caps: NameShapeCaps) -> None:
        self._part_name = part_name
        self._caps = caps
        self._scanner = MarkupScanner(part_name, caps)
        # pyexpat interns every element/attribute name ("uri}local" when
        # namespaced), prefix and URI it reports into this dict and keeps it
        # for the whole parse: the guard's own name table, read, never copied.
        # Keys are str, plus None for the default namespace's prefix.
        self._names: dict[Any, Any] = {}
        # Prefixes and URIs as declared: in the name table, but not names.
        self._declared: set[str | None] = set()
        self._checked = 0
        parser = expat.ParserCreate(None, "}", intern=self._names)
        parser.ordered_attributes = True
        parser.StartElementHandler = _IGNORE_START_ELEMENT
        parser.StartNamespaceDeclHandler = self._on_namespace
        parser.StartDoctypeDeclHandler = self._forbid_dtd
        self._parser: expat.XMLParserType | None = parser

    @property
    def distinct_names(self) -> int:
        """Distinct names, prefixes and URIs held for the part so far."""
        return len(self._names) - (None in self._names)

    def _name_chars_error(self, what: str) -> ParseError:
        return ParseError(
            f"{self._caps.format_name} part {self._part_name!r} has {what} longer than "
            f"{self._caps.max_xml_name_chars} characters "
            f"({self._caps.setting('max_xml_name_chars')} exceeded)."
        )

    def _check_distinct(self) -> None:
        if self.distinct_names > self._caps.max_part_distinct_names:
            raise ParseError(
                f"{self._caps.format_name} part {self._part_name!r} uses more than "
                f"{self._caps.max_part_distinct_names} distinct XML names "
                f"({self._caps.setting('max_part_distinct_names')} exceeded)."
            )

    def _on_namespace(self, prefix: str | None, uri: str | None) -> None:
        """expat's StartNamespaceDeclHandler: runs when the declaration is
        read, BEFORE any element or attribute name using the URI is
        expanded."""
        uri = uri or ""
        if len(uri) > self._caps.max_xml_name_chars:
            raise self._name_chars_error("a namespace URI")
        self._declared.update((prefix, uri))
        self._check_distinct()

    def _forbid_dtd(
        self, name: str, sysid: str | None, pubid: str | None, has_internal_subset: bool
    ) -> None:
        raise DTDForbidden(name, sysid, pubid)

    def _check_names(self) -> None:
        names = self._names
        if len(names) == self._checked:
            return
        self._check_distinct()
        cap = self._caps.max_xml_name_chars
        declared = self._declared
        for name in itertools.islice(names, self._checked, None):
            # Expanded names arrive as "uri}local" and are measured as
            # "{uri}local"; a local name never contains "}" (it is not a
            # NameChar). URIs were checked when declared.
            if name is None or name in declared:
                continue
            if len(name) + ("}" in name) > cap:
                raise self._name_chars_error("an XML name")
        self._checked = len(names)

    def _parse(self, data: bytes, *, final: bool, defer: bool = False) -> None:
        parser = self._parser
        if parser is None:
            raise ValueError("the guard is closed")
        # Reparse deferral (expat >= 2.6) lets expat skip a whole call until
        # its buffer doubles: the names in that call would reach the real
        # parser unchecked. It is allowed ONLY for a slice wholly inside one
        # comment, CDATA section or PI, which adds no name. Without it, each
        # such slice would re-tokenize the whole open comment or PI from its
        # start: quadratic in its size (RISK-001, xlsx-forma-nombres).
        if hasattr(parser, "SetReparseDeferralEnabled"):
            parser.SetReparseDeferralEnabled(defer)
        try:
            parser.Parse(data, final)
        except expat.ExpatError as exc:
            # Mirrors xml.etree.ElementTree.XMLParser._raiseerror.
            err = ElementTreeParseError(str(exc))
            err.code, err.position = exc.code, (exc.lineno, exc.offset)
            raise err from None

    def feed(self, chunk: bytes) -> None:
        # The scanner sees each slice just before expat: both run before the
        # caller releases the chunk, and the scanner's verdict on the slice
        # decides whether expat may defer it.
        for start in range(0, len(chunk), _PARSE_SLICE):
            piece = chunk[start : start + _PARSE_SLICE]
            inert = self._scanner.feed(piece)
            self._parse(piece, final=False, defer=inert)
            self._check_names()

    def close(self) -> None:
        """End of the part. Idempotent."""
        if self._parser is None:
            return
        self._parse(b"", final=True)
        self._check_names()
        self._parser = None


class GuardedPartStream:
    """Read-only file object over one member: every byte it returns has
    already passed an ``XmlShapeGuard`` for that member."""

    __slots__ = ("_source", "_guard", "_done")

    def __init__(self, source: IO[bytes], part_name: str, caps: NameShapeCaps) -> None:
        self._source = source
        self._guard = XmlShapeGuard(part_name, caps)
        self._done = False

    def _admit(self, chunk: bytes) -> bytes:
        if chunk:
            self._guard.feed(chunk)
        elif not self._done:
            self._done = True
            self._guard.close()
        return chunk

    def read(self, size: int | None = -1) -> bytes:
        if size is not None and size >= 0:
            return self._admit(self._source.read(size)) if size else b""
        chunks = []
        while chunk := self._admit(self._source.read(_CHUNK_SIZE)):
            chunks.append(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        self._source.close()

    def __enter__(self) -> GuardedPartStream:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


class GuardedZipFile(zipfile.ZipFile):
    """A read-only ``ZipFile`` whose members, when their first bytes could
    start an XML document, are read through ``GuardedPartStream`` — by
    ``open()`` and by ``read()`` alike (``ZipFile.read`` opens the member
    through ``open``). The bytes decide, never the member name: a reader such
    as openpyxl opens whatever a relationship targets."""

    def __init__(self, file: IO[bytes], caps: NameShapeCaps) -> None:
        super().__init__(file)
        self._name_shape_caps = caps

    def open(
        self,
        name: str | zipfile.ZipInfo,
        mode: str = "r",
        pwd: bytes | None = None,
        *,
        force_zip64: bool = False,
    ) -> IO[bytes]:
        member = super().open(name, mode, pwd, force_zip64=force_zip64)
        if not isinstance(member, zipfile.ZipExtFile):  # opened for writing
            return member
        if not could_start_xml_document(member.peek(_SNIFF_BYTES)[:_SNIFF_BYTES]):
            return member
        part_name = name.filename if isinstance(name, zipfile.ZipInfo) else name
        return GuardedPartStream(member, part_name, self._name_shape_caps)  # type: ignore[return-value]
