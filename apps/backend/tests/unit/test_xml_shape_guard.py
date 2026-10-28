"""Unit tests for the shared XML name-shape guard (xlsx-forma-nombres).

``xml_shape_guard`` is the one implementation of the name-shape bound that
``ingesta-pptx`` introduced for PPTX (RISK-001, SCOPED-001), now shared with
XLSX: a part's raw bytes pass the markup scanner (NUL rule, tag cap) and a
handler-only expat parser (URI cap at declaration, name length, distinct
names) BEFORE the parser that builds anything sees them. The parser-level
tests live in ``test_pptx_parser.py`` and ``test_xlsx_parser.py``; the exact
tag-cap and NUL-rule chunking tests of the scanner stay in
``test_pptx_parser.py``, where the spec cites them.
"""

from __future__ import annotations

import io
import itertools
import time
import zipfile
from collections.abc import Callable
from xml.etree.ElementTree import ParseError as ElementTreeParseError
from xml.parsers import expat

import pytest
from defusedxml.common import DTDForbidden
from lxml import etree

from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.pptx_bounds import XmlPartReader, _GovernedPartStream
from mobeats_kb.infrastructure.parsers.xml_shape_guard import (
    GuardedPartStream,
    GuardedZipFile,
    MarkupScanner,
    NameShapeCaps,
    XmlShapeGuard,
    could_start_xml_document,
)

_PART = "xl/worksheets/sheet1.xml"


def _caps(*, tag: int = 65_536, name: int = 256, distinct: int = 4_096) -> NameShapeCaps:
    return NameShapeCaps(
        format_name="XLSX",
        max_tag_bytes=tag,
        max_xml_name_chars=name,
        max_part_distinct_names=distinct,
    )


def _feed_all(doc: bytes, caps: NameShapeCaps, *, chunk: int = 16_384) -> None:
    guard = XmlShapeGuard(_PART, caps)
    for start in range(0, len(doc), chunk):
        guard.feed(doc[start : start + chunk])
    guard.close()


def test_guard_rejects_a_long_namespace_uri_in_the_chunk_that_declares_it() -> None:
    """The URI is checked when DECLARED: the chunk carrying the declaration
    fails, before the chunk holding the names that would expand it."""
    declaration = b'<r xmlns:x="urn:' + b"u" * 300 + b'">'
    names = b"".join(b"<x:n%d/>" % i for i in range(100)) + b"</r>"
    guard = XmlShapeGuard(_PART, _caps())

    with pytest.raises(
        ParseError,
        match=r"XLSX part 'xl/worksheets/sheet1.xml' has a namespace URI longer than 256 "
        r"characters \(xlsx_max_xml_name_chars exceeded\)",
    ):
        guard.feed(declaration)
    assert names  # never fed: the declaration chunk already failed


def test_guard_name_length_cap_is_exact_on_the_expanded_clark_name() -> None:
    """``{uri}local`` of exactly the cap is admitted; one character more is
    rejected — the same expanded form PPTX always measured."""
    uri = "urn:abc"  # 7 chars: "{urn:abc}" is 9
    at_cap = b'<r xmlns:x="%s"><x:%s/></r>' % (uri.encode(), b"n" * 31)  # 9 + 31 = 40
    over = b'<r xmlns:x="%s"><x:%s/></r>' % (uri.encode(), b"n" * 32)

    _feed_all(at_cap, _caps(name=40))
    with pytest.raises(ParseError, match=r"has an XML name longer than 40 characters"):
        _feed_all(over, _caps(name=40))


def test_guard_distinct_names_cap_counts_names_prefixes_and_uris_exactly() -> None:
    """``<r xmlns:p="u"><p:a b="1"/></r>`` holds five distinct strings for
    the whole part: element names ``r`` and ``{u}a``, attribute ``b``,
    prefix ``p`` and URI ``u``."""
    doc = b'<r xmlns:p="u"><p:a b="1"/></r>'

    _feed_all(doc, _caps(distinct=5))
    with pytest.raises(
        ParseError, match=r"uses more than 4 distinct XML names \(xlsx_max_part_distinct_names"
    ):
        _feed_all(doc, _caps(distinct=4))


def test_guard_bounds_the_names_one_large_chunk_can_add_before_the_check() -> None:
    """A caller may hand over a whole part at once (``ZipFile.read``); the
    guard feeds expat in bounded slices and checks after each, so one 1 MiB
    chunk of new names cannot grow the name table past the cap by more than
    one slice's worth."""
    doc = b"<r>" + b"".join(b"<n%d/>" % i for i in range(150_000)) + b"</r>"
    assert len(doc) > 1_000_000
    guard = XmlShapeGuard(_PART, _caps(distinct=4_096))

    with pytest.raises(ParseError, match="xlsx_max_part_distinct_names"):
        guard.feed(doc)
    assert guard.distinct_names < 4_096 + 4_096


def test_guard_rejects_a_dtd_with_defusedxml_exception() -> None:
    """OOXML parts never carry a DTD. The guard's own parser would otherwise
    expand the entities a DTD declares, so it forbids it the way defusedxml
    does — same exception, so every caller's existing handling still
    applies."""
    doc = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY e "x">]><r>&e;</r>'

    with pytest.raises(DTDForbidden):
        _feed_all(doc, _caps())


def test_guard_reports_malformed_xml_as_an_elementtree_parse_error() -> None:
    """Malformed bytes raise the stdlib ``ParseError`` the parser behind the
    guard would have raised, so ``Invalid or corrupt ...`` handling is
    unchanged for every caller."""
    with pytest.raises(ElementTreeParseError, match="mismatched tag"):
        _feed_all(b"<r><a></r>", _caps())


def test_guard_rejects_a_nul_byte_before_its_parser_sees_the_chunk() -> None:
    with pytest.raises(ParseError, match=r"contains a NUL byte \(UTF-16 or binary content\)"):
        _feed_all("\n<r/>".encode("utf-16-le"), _caps())


def _every_chunking(doc: bytes) -> list[list[bytes]]:
    """The document whole, split in two at EVERY offset, and byte by byte."""
    return [
        [doc],
        *([doc[:cut], doc[cut:]] for cut in range(1, len(doc))),
        [doc[k : k + 1] for k in range(len(doc))],
    ]


def test_scanner_fast_path_is_exact_for_a_tag_among_short_tags() -> None:
    """The scanner skips runs of short tags at C speed and measures exactly
    only where a tag may reach the cap. A tag of exactly the cap among short
    tags (its ``>``-in-quotes included, the next ``<`` right after it) is
    admitted and one byte more is rejected, under every chunking — and a
    ``<`` inside a comment is never taken for a tag."""
    cap = 48
    at_cap = b'<e z=">" a="' + b"v" * (cap - 15) + b'"/>'
    assert len(at_cap) == cap
    over_cap = at_cap.replace(b'a="', b'a="v', 1)
    short = b"<a/><b></b>" * 5
    comment = b"<!-- <fake " + b"x" * 200 + b"> -->"

    def doc(tag: bytes) -> bytes:
        return b"<r>" + short + tag + short + comment + short + tag + b"</r>"

    caps = NameShapeCaps(
        format_name="XLSX", max_tag_bytes=cap, max_xml_name_chars=256, max_part_distinct_names=4_096
    )
    for chunks in _every_chunking(doc(at_cap)):
        scanner = MarkupScanner(_PART, caps)
        for chunk in chunks:
            scanner.feed(chunk)
    for chunks in _every_chunking(doc(over_cap)):
        scanner = MarkupScanner(_PART, caps)
        with pytest.raises(ParseError, match=r"\(xlsx_max_tag_bytes exceeded\)"):
            for chunk in chunks:
                scanner.feed(chunk)


# ---------------------------------------------------------------------------
# Which members the guarded archive inspects: the BYTES decide, never the
# name — openpyxl opens whatever a relationship targets.
# ---------------------------------------------------------------------------

_TAILS = (
    b"<r/>",
    "<r/>".encode("utf-16-le"),
    "<r/>".encode("utf-16-be"),
    b"\x00\x00\x00<\x00\x00\x00r\x00\x00\x00/\x00\x00\x00>",
)
_LXML_PARSER = etree.XMLParser(resolve_entities=False)  # openpyxl's safe_parser


def _expat_accepts(doc: bytes) -> bool:
    try:
        expat.ParserCreate(None, "}").Parse(doc, True)
    except expat.ExpatError:
        return False
    return True


def _lxml_accepts(doc: bytes) -> bool:
    try:
        etree.fromstring(doc, parser=_LXML_PARSER)
    except etree.XMLSyntaxError:
        return False
    return True


def test_every_two_byte_start_the_guard_lets_through_is_rejected_by_expat_and_lxml() -> None:
    """The guard skips a member whose first bytes cannot start an XML
    document (PNG, JPEG, EMF and every other binary openpyxl may read). That
    exemption is safe only if NEITHER parser openpyxl uses can parse such a
    member: checked for all 65,536 two-byte starts, each followed by a
    document in UTF-8, UTF-16 (both orders) and UCS-4."""
    heads = [bytes(pair) for pair in itertools.product(range(256), repeat=2)]
    exempt = [head for head in heads if not could_start_xml_document(head)]
    accepted = [
        head + tail
        for head in exempt
        for tail in _TAILS
        if _expat_accepts(head + tail) or _lxml_accepts(head + tail)
    ]

    assert len(exempt) > 60_000  # the check ran over (nearly) every start
    assert accepted == []


@pytest.mark.parametrize(
    "head",
    [
        b"<?xml",
        b"<r",
        b"\n<",
        b" <",
        b"\t<",
        b"\r\n",
        b"\xef\xbb\xbf<",
        b"\xff\xfe<\x00",
        b"\xfe\xff\x00<",
        b"\n\x00<\x00",
        b"\x00\n\x00<",
        b"\x00<\x00r",
        b"\x00\x00\x00<",
        b"\x4c\x6f\xa7\x94",  # "<?xm" in EBCDIC: libxml2 detects and decodes it
    ],
)
def test_every_start_of_an_xml_document_is_inspected(head: bytes) -> None:
    assert could_start_xml_document(head)


@pytest.mark.parametrize(
    "head",
    [
        b"\x89PNG\r\n\x1a\n",
        b"\xff\xd8\xff\xe0",  # JPEG
        b"\x01\x00\x00\x00",  # EMF
        b"\xd7\xcd\xc6\x9a",  # WMF
        b"\xd0\xcf\x11\xe0",  # OLE (vbaProject.bin, embeddings)
        b"PK\x03\x04",
        b"M\x00i\x00",  # printerSettings*.bin: a UTF-16LE printer name
        b"\x00\x05\x16\x07",  # AppleDouble
        b"",
    ],
)
def test_binary_members_are_not_inspected(head: bytes) -> None:
    assert not could_start_xml_document(head)


def _package(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_guarded_zip_inspects_xml_members_on_read_and_on_streamed_open() -> None:
    """``ZipFile.read`` (openpyxl's lxml parts) and ``open().read(n)``
    (its ``iterparse`` parts) both go through the guard."""
    hostile = b'<r xmlns:x="urn:' + b"u" * 300 + b'"/>'
    raw = _package({"a.xml": hostile, "b": hostile})

    with GuardedZipFile(io.BytesIO(raw), _caps()) as archive:
        with pytest.raises(ParseError, match=r"XLSX part 'a.xml' has a namespace URI"):
            archive.read("a.xml")
        with archive.open("b") as member, pytest.raises(ParseError, match=r"XLSX part 'b' has"):
            while member.read(16):
                pass


def test_guarded_zip_returns_xml_and_binary_members_byte_identical() -> None:
    xml = b'<?xml version="1.0"?><r a="1">' + b"<c>texto</c>" * 10_000 + b"</r>"
    png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 100  # NUL bytes included
    raw = _package({"xl/a.xml": xml, "xl/media/image1.png": png})

    with GuardedZipFile(io.BytesIO(raw), _caps()) as archive:
        assert archive.read("xl/a.xml") == xml
        assert archive.read("xl/media/image1.png") == png
        with archive.open("xl/a.xml") as member:
            assert b"".join(iter(lambda: member.read(1_000), b"")) == xml


# --- RISK-001 (xlsx-forma-nombres review): one comment or PI is ONE expat
# token. Parsed slice by slice with reparse deferral off, every slice
# re-tokenizes the whole incomplete token, which is quadratic in its size.
# Turning deferral on everywhere fixes the cost but lets expat skip whole
# slices, so tags AFTER a large comment reach the real parser unchecked. The
# guard defers only the slices that lie wholly inside one comment, PI or
# CDATA section; these two tests pin both halves.


def _guard_seconds(doc: bytes) -> float:
    """Best of three: the guard over ``doc`` in 64 KiB reads (the size
    ``GuardedPartStream`` and PPTX read)."""
    best = float("inf")
    for _ in range(3):
        guard = XmlShapeGuard(_PART, _caps())
        started = time.perf_counter()
        for start in range(0, len(doc), 65_536):
            guard.feed(doc[start : start + 65_536])
        guard.close()
        best = min(best, time.perf_counter() - started)
    return best


@pytest.mark.parametrize(
    ("opener", "closer"), [(b"<!--", b"-->"), (b"<?p ", b"?>")], ids=["comment", "pi"]
)
def test_guard_cost_is_linear_in_the_size_of_one_comment_or_pi(
    opener: bytes, closer: bytes
) -> None:
    """Quadrupling one comment or PI must roughly quadruple the guard's time,
    not multiply it by sixteen. A ratio, not a time limit: absolute times on
    this machine vary 2.5x with load, the exponent does not. Measured with
    deferral off on every slice: 14x to 17x; with the fix: about 4x."""

    def doc(mib: int) -> bytes:
        return b"<r>" + opener + b"a" * (mib * 2**20) + closer + b"</r>"

    ratio = _guard_seconds(doc(8)) / _guard_seconds(doc(2))

    assert ratio < 8, f"8 MiB took {ratio:.1f}x the time of 2 MiB: quadratic"


def _read_xlsx(doc: bytes) -> Callable[[], bytes]:
    stream = GuardedPartStream(io.BytesIO(doc), _PART, _caps())
    return lambda: stream.read(65_536)


def _read_pptx(doc: bytes) -> Callable[[], bytes]:
    reader = XmlPartReader(
        zipfile.ZipFile(io.BytesIO(_package({}))),
        max_part_bytes=2**30,
        max_part_elements=2**30,
        max_part_attributes=2**30,
        max_tag_bytes=65_536,
        max_xml_name_chars=256,
        max_part_distinct_names=4_096,
        max_xml_bytes=2**30,
    )
    stream = _GovernedPartStream(io.BytesIO(doc), reader, "ppt/slides/slide1.xml")
    return lambda: stream.read(65_536)


_OVER_CAP_NAME = b"<" + b"n" * 300 + b"/>"
_AFTER = b"<c/>" * 262_144  # 1 MiB of ordinary tags the real parser must not see


def _leak_case(opener: bytes, closer: bytes, tail: bytes) -> tuple[bytes, int]:
    """``<r>``, a 1 MiB comment/PI/CDATA, the over-cap name, then ``tail``;
    and the offset just past the over-cap name."""
    head = b"<r>" + opener + b"a" * 2**20 + closer + _OVER_CAP_NAME
    return head + tail + b"</r>", len(head)


_LEAK_CASES = {
    "comment": _leak_case(b"<!--", b"-->", _AFTER),
    "pi": _leak_case(b"<?p ", b"?>", _AFTER),
    "cdata": _leak_case(b"<![CDATA[", b"]]>", _AFTER),
    # The slice that ends the first comment also opens a second one: a guard
    # that defers whenever a slice ENDS inside a comment skips the name.
    "comment-then-new-comment": _leak_case(b"<!--", b"-->", b"<!--" + b"b" * 2**21 + b"-->"),
}


@pytest.mark.parametrize("read", [_read_xlsx, _read_pptx], ids=["xlsx", "pptx"])
@pytest.mark.parametrize("case", list(_LEAK_CASES))
def test_no_byte_past_an_over_cap_name_after_a_long_comment_reaches_the_real_parser(
    read: Callable[[bytes], Callable[[], bytes]], case: str
) -> None:
    """The real parser receives only what the stream returns. Every byte up to
    the rejection must stop before the end of the offending tag, however long
    the comment, PI or CDATA section before it."""
    doc, offending_tag_end = _LEAK_CASES[case]
    next_chunk = read(doc)
    released = 0

    with pytest.raises(ParseError, match="xlsx_max_xml_name_chars|pptx_max_xml_name_chars"):
        while chunk := next_chunk():
            released += len(chunk)
        next_chunk()  # end of part: the guard's close()

    assert released < offending_tag_end, (
        f"{released - offending_tag_end + 1} bytes from the end of the over-cap name on "
        "reached the real parser before the guard rejected it"
    )
