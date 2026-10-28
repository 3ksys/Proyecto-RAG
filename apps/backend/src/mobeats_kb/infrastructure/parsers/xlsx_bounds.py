"""Format-agnostic memory-bound helpers for XLSX ingestion.

ingest-xlsx-source-type, design.md D1/D7/D8. Mirrors ``json_bounds.py``'s
discipline (format-agnostic, no ``Settings`` import, only raw bytes + numeric
bounds in) and ``archive_bounds.py``'s governed-read discipline (never trust
a header-declared size; only bytes ACTUALLY produced by decompression count
against a cap). ``XLSXParser`` calls every helper here; ``XLSParser`` (ingesta-xls)
reuses only ``ProjectionBudget``, with its own format label. Each reads
``Settings`` itself and passes the numbers in.

Three independent mechanisms:

1. ``assert_shared_strings_within_bounds`` — a pre-load governed read of the
   shared-strings part ALONE, capped in bytes, run BEFORE the workbook is
   ever loaded (``xlsx_parser._load_workbook``, openpyxl's ``load_workbook``
   steps). This exists because
   ``ExcelReader.read()`` calls ``read_strings()`` unconditionally, before
   any worksheet exists (design.md Technical Approach) — no per-row budget
   can ever see this cost, since it is paid entirely inside
   ``load_workbook`` itself, before a single row is iterated. A
   98,700,171-byte ``sharedStrings.xml`` passes both the zip-container and
   decompressed-bytes caps yet costs 604.83 MiB of tracemalloc peak with
   zero rows iterated (design.md D2) — the exact "cap on the wrong
   quantity" defect this layer closes.

   The part is resolved through ``[Content_Types].xml`` — design.md D7, and
   the resolution MUST be behaviourally IDENTICAL to openpyxl's own, on
   every axis (4R review BLOCKER 1+2 — a divergent resolver silently
   charges 0 while openpyxl still materialises the real table):

   - Direct children only, matched by LOCAL NAME, namespace IGNORED.
     openpyxl's ``Serialisable.from_tree`` (``descriptors/serialisable.py``)
     does ``for el in node: tag = localname(el)`` over the DIRECT children
     of the manifest root, with NO namespace check on the element's own
     tag — ``localname()`` strips any ``{namespace}`` prefix unconditionally.
     An ``Override`` in a different namespace, no namespace, or nested
     deeper than a direct child is STILL an ``Override`` to openpyxl. This
     module's resolver walks direct children the same way, via
     ``_localname()``, never a namespace-qualified tag or a recursive
     ``.iter()`` (which would also wrongly match a nested element at any
     depth — openpyxl never does).
   - ``PartName`` is sliced UNCONDITIONALLY. openpyxl:
     ``strings_path = ct.PartName[1:]`` (``reader/excel.py``) — always
     strips exactly one leading character, never checking it is ``"/"``.
     A manifest declaring ``PartName="Xxl/sharedStrings.xml"`` (no leading
     slash) makes openpyxl open ``xl/sharedStrings.xml`` (the real part,
     first char ``X`` stripped) while a conditional ``.startswith("/")``
     slice would charge the never-opened decoy ``Xxl/sharedStrings.xml``
     instead — 0 bytes charged, full table materialised uncharged. This
     module slices the same way: ``part_name[1:]``, always.

   A missing shared-strings part charges 0 and is NOT an error — openpyxl-
   written workbooks never have one (they emit ``t="inlineStr"`` instead,
   design.md D10), and openpyxl itself resolves to an empty table in that
   case.

2. ``[Content_Types].xml`` itself is read and parsed under the SAME governed
   discipline (4R review BLOCKER 3) — never read whole into memory and
   DOM-parsed unconditionally. A package whose only real content is a huge
   manifest of repeated ``<Override .../>`` entries deflates to a tiny
   compressed size (passes the upload cap) and stays under the cumulative
   zip-container cap (``archive_bounds`` has NO per-member limit — one
   member may consume the entire ``xlsx_max_decompressed_bytes`` budget),
   yet a naive ``archive.read(...)`` + ``fromstring(...)`` would still
   allocate the whole byte buffer plus one ``Element`` + attrib ``dict`` per
   ``Override`` — hundreds of MB to low GB, entirely outside the 300 MiB
   ceiling model, and BEFORE ``load_workbook`` ever runs. This is charged
   two ways, both incremental, mirroring ``ProjectionBudget``'s own
   discipline:

   - A governed CHUNKED read (``_BoundedBinaryReader``) capped at
     ``xlsx_max_content_types_bytes`` — aborts mid-read the moment
     cumulative bytes cross the cap, never buffering the offending payload.
   - An incremental ELEMENT count, capped at ``ooxml_max_members`` (reused,
     not a new setting — a manifest can never legitimately need more
     ``Override`` entries than the zip itself has members, and
     ``archive_bounds`` already caps total members at that same value).
     Parsed via ``iterparse`` (never ``fromstring``, which unconditionally
     builds the whole DOM at once) with each element ``.clear()``-ed the
     moment it is examined, mirroring
     ``reader/strings.py:read_string_table``'s own ``node.clear()``
     discipline — the tree is never retained.
   - The name-shape guard (``xml_shape_guard``, xlsx-forma-nombres): the
     manifest's bytes pass it before ``iterparse`` sees them, because the
     byte and element caps above do not bound the SHAPE of its names (a
     512 KiB manifest with a long namespace URI behind its ~1024 elements
     would hold ~uri x names). Only the manifest is parsed here; the
     shared-strings part is only counted in bytes, never parsed, so it needs
     no guard here — openpyxl's own read of every part is guarded in
     ``xlsx_parser._load_workbook``.

3. ``ProjectionBudget`` — three INDEPENDENT counters, each with its own cap
   and its own ``ParseError`` message naming its own setting, mirroring
   ``json_bounds.FlattenBudget`` exactly (design.md D8):
   - ``charge_row`` — charged once per row ``iter_rows`` yields, BEFORE
     anything in the row is rendered. Fires regardless of whether the C1
     projection actually renders the row (a row cap that depended on a
     projection detail to stay safe would not be a bound — design.md D3 /
     spec xlsx-streaming-iteration-actual-cap).
   - ``charge_cells`` — charged with ``len(row)``, the width ACTUALLY
     EMITTED by ``iter_rows`` for that row, never the count of real,
     XML-present cells. A declared column width pads every emitted row to
     that width regardless of how many cells are really present (design.md
     D3: measured 8,192x value amplification from a declared
     ``A1:XFD1048576`` dimension on a 3-real-row, 6-real-cell sheet).
   - ``charge_output`` — charged with a rendered line's UTF-8 byte size,
     AFTER rendering but BEFORE it is appended, so the caller never appends
     a line that pushed the cumulative total over the cap.

Every charge precedes the allocation it pays for, never accumulate-then-
measure.
"""

from __future__ import annotations

import re
import zipfile
from io import BytesIO
from typing import IO
from xml.etree.ElementTree import ParseError as ElementTreeParseError

import defusedxml.ElementTree as DefusedElementTree
from defusedxml.common import DefusedXmlException

from mobeats_kb.infrastructure.parsers.base import ParseError
from mobeats_kb.infrastructure.parsers.xml_shape_guard import GuardedPartStream, NameShapeCaps

_CONTENT_TYPES_PART = "[Content_Types].xml"

# Matches openpyxl.reader.excel.SHARED_STRINGS — the content type
# ExcelReader.read_strings() searches [Content_Types].xml's Override
# elements for (design.md D7).
_SHARED_STRINGS_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
)

_CHUNK_SIZE = 65_536

# Bounds the echoed part_name in a diagnostic message (4R review CRITICAL 5)
# — its length is otherwise bounded only by the manifest size, and this
# string reaches logger.warning and is persisted verbatim into a tenant's
# sources.config->>'error' JSONB (unbounded attacker-controlled strings must
# never reach an operator surface or storage untruncated).
_ECHOED_VALUE_MAX_CHARS = 200

# Mirrors openpyxl.xml.functions.localname exactly: strip any leading
# "{namespace}" prefix from an ElementTree tag, matching by LOCAL NAME only
# — see module docstring's BLOCKER 1+2 discussion.
_LOCALNAME_RE = re.compile(r"(\{.*\})?(?P<localname>.*)")


def _localname(tag: object) -> str:
    """Strip any ``{namespace}`` prefix — mirrors
    ``openpyxl.xml.functions.localname``. A callable ``tag`` (ElementTree's
    representation of a comment/PI) is never an ``Override`` — return a
    sentinel that can never match, mirroring openpyxl's own ``"comment"``
    special-case (never equal to ``"Override"``)."""
    if callable(tag):
        return "comment"
    tag_str = tag if isinstance(tag, str) else str(tag)
    match = _LOCALNAME_RE.match(tag_str)
    return match.group("localname") if match else tag_str


def _truncate_for_message(value: str, *, max_chars: int = _ECHOED_VALUE_MAX_CHARS) -> str:
    """Bound an attacker-controlled string before it reaches a ``ParseError``
    message, a log line, or a persisted JSONB error field (4R review
    CRITICAL 5)."""
    if len(value) <= max_chars:
        return value
    return f"{value[:max_chars]}...<truncated, {len(value)} chars total>"


class _BoundedBinaryReader:
    """Wraps a binary file object, raising ``ParseError`` the moment
    cumulative bytes read cross ``max_bytes`` — never accumulate-then-
    measure. Passed to ``iterparse`` so the XML parser itself never reads
    past the cap; the offending payload is never buffered in full."""

    __slots__ = ("_source", "_max_bytes", "_total")

    def __init__(self, source: IO[bytes], *, max_bytes: int) -> None:
        self._source = source
        self._max_bytes = max_bytes
        self._total = 0

    def read(self, size: int = -1) -> bytes:
        chunk = self._source.read(size if size and size > 0 else _CHUNK_SIZE)
        self._total += len(chunk)
        if self._total > self._max_bytes:
            raise ParseError(
                f"[Content_Types].xml decompresses to more than {self._max_bytes} "
                "bytes (xlsx_max_content_types_bytes)."
            )
        return chunk


def _resolve_shared_strings_part_name(
    archive: zipfile.ZipFile,
    *,
    max_content_types_bytes: int,
    max_content_types_members: int,
    name_shape_caps: NameShapeCaps,
) -> str | None:
    """Resolve the shared-strings member's zip path via ``[Content_Types].xml``
    — mirrors openpyxl 3.1.5's own ``ExcelReader.read_manifest`` +
    ``ExcelReader.read_strings`` resolution exactly (design.md D7; see module
    docstring for the two axes on which a naive resolver diverges). Returns
    ``None`` if no ``Override`` entry declares the shared-strings content
    type — this is NOT an error; see module docstring.

    Reads and parses ``[Content_Types].xml`` under the SAME governed
    discipline as the shared-strings part itself (4R review BLOCKER 3) — a
    chunked byte-capped read via ``_BoundedBinaryReader``, and an
    incremental element cap via ``iterparse`` (never ``fromstring``, which
    unconditionally builds the whole DOM at once). The element cap counts
    EVERY parsed element, AT ANY DEPTH — not only direct children of the
    manifest root (scoped-fix-validator SCOPED-002: a version that counted
    only ``depth == 2`` children left deeply-nested content bounded by the
    byte cap alone, since stdlib ``.clear()`` empties an element while its
    still-open ANCESTOR retains it in the parent's children array, so
    elements nested several levels deep can stay alive far longer than one
    "processed and discarded" element would suggest). A real
    ``[Content_Types].xml`` is always exactly 2 levels deep (``<Types>`` +
    flat ``Default``/``Override`` children), so counting every element
    regardless of depth never rejects a legitimate manifest — it only
    closes the deep-nesting gap. The ``Override``-vs-shared-strings MATCH
    itself stays restricted to DIRECT children only (``depth == 2``),
    matching openpyxl's own ``Serialisable.from_tree`` traversal — that
    restriction is about RESOLUTION SEMANTICS (BLOCKER 1+2), not about the
    element-count cap, and the two must not be conflated.
    """
    try:
        entry_ctx = archive.open(_CONTENT_TYPES_PART)
    except KeyError:
        return None

    with entry_ctx as entry:
        bounded_entry = GuardedPartStream(
            _BoundedBinaryReader(entry, max_bytes=max_content_types_bytes),  # type: ignore[arg-type]
            _CONTENT_TYPES_PART,
            name_shape_caps,
        )
        result: str | None = None
        depth = 0
        element_count = 0
        for event, elem in DefusedElementTree.iterparse(bounded_entry, events=("start", "end")):
            if event == "start":
                depth += 1
                # Charged on every element EXCEPT the root itself (depth 1)
                # — see the docstring's SCOPED-002 note. Excluding the root
                # avoids an off-by-one that would reject a LEGITIMATE
                # manifest declaring exactly `max_content_types_members`
                # real parts (root + N children would otherwise total
                # N + 1). Still counts every descendant at ANY depth (2, 3,
                # 4, ...), which is what closes the deep-nesting gap.
                # Deliberately a separate charge from the `depth == 2`
                # check below, which governs Override-matching semantics
                # only, never the element-count cap.
                if depth > 1:
                    element_count += 1
                    if element_count > max_content_types_members:
                        raise ParseError(
                            f"[Content_Types].xml declares more than "
                            f"{max_content_types_members} entries (ooxml_max_members)."
                        )
                if depth == 2 and (  # a DIRECT child of the <Types> root
                    result is None
                    and _localname(elem.tag) == "Override"
                    and elem.get("ContentType") == _SHARED_STRINGS_CONTENT_TYPE
                ):
                    part_name = elem.get("PartName") or ""
                    # UNCONDITIONAL slice — mirrors openpyxl's
                    # `ct.PartName[1:]` exactly (never `.startswith("/")`
                    # first; see module docstring BLOCKER 1+2).
                    result = part_name[1:]
            else:  # "end" — never retain the parse tree (mirrors
                # reader/strings.py:read_string_table's node.clear())
                depth -= 1
                elem.clear()
        return result


def assert_shared_strings_within_bounds(
    raw: bytes,
    *,
    max_shared_strings_bytes: int,
    max_content_types_bytes: int,
    max_content_types_members: int,
    name_shape_caps: NameShapeCaps,
) -> None:
    """Governed chunked read of the shared-strings part ONLY, after
    resolving it through a governed, bounded read of ``[Content_Types].xml``
    itself.

    Args:
        raw: Raw bytes of the XLSX (zip) package.
        max_shared_strings_bytes: Maximum allowed decompressed byte length of
            the resolved shared-strings part, inclusive.
        max_content_types_bytes: Maximum allowed decompressed byte length of
            ``[Content_Types].xml`` itself, inclusive (4R review BLOCKER 3).
        max_content_types_members: Maximum allowed direct-child ``Override``
            (or any other) element count in ``[Content_Types].xml``,
            inclusive — reuses ``ooxml_max_members``.
        name_shape_caps: The name-shape caps ``[Content_Types].xml``'s bytes
            pass before they are parsed (``xml_shape_guard``).

    Returns:
        ``None`` if there is no shared-strings part, or it is at/under the
        cap — the caller may proceed to ``load_workbook``.

    Raises:
        ParseError: If ``[Content_Types].xml`` itself crosses either of its
            two caps or a name-shape cap; if the resolved shared-strings part's governed-read
            byte total crosses ``max_shared_strings_bytes``; if the archive
            is not a valid zip; or if ``[Content_Types].xml`` declares a
            part that does not exist in the archive.
    """
    try:
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            part_name = _resolve_shared_strings_part_name(
                archive,
                max_content_types_bytes=max_content_types_bytes,
                max_content_types_members=max_content_types_members,
                name_shape_caps=name_shape_caps,
            )
            if part_name is None:
                return  # missing part charges 0, not an error (D7/D10)

            try:
                entry_ctx = archive.open(part_name)
            except KeyError as exc:
                raise ParseError(
                    f"[Content_Types].xml declares a shared-strings part at "
                    f"{_truncate_for_message(part_name)!r} that does not exist "
                    "in the archive."
                ) from exc

            with entry_ctx as entry:
                total = 0
                while True:
                    chunk = entry.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_shared_strings_bytes:
                        raise ParseError(
                            f"Shared-strings table decompresses to more than "
                            f"{max_shared_strings_bytes} bytes "
                            "(xlsx_max_shared_strings_bytes)."
                        )
    except zipfile.BadZipFile as exc:
        raise ParseError(f"Invalid or corrupt archive: {exc}") from exc
    except (ElementTreeParseError, DefusedXmlException) as exc:
        # 4R review: exception contract (RELI-005/READ-001/RESIL-004). A
        # malformed or entity-bearing [Content_Types].xml raises a bare
        # xml.etree.ElementTree.ParseError or a defusedxml
        # EntitiesForbidden/DTDForbidden/ExternalReferenceForbidden — this
        # module's OWN contract (mirroring json_bounds.py / archive_bounds.py)
        # is that only ParseError ever escapes. A valid zip whose manifest
        # is invalid XML is exactly as malformed as a corrupt archive.
        raise ParseError(f"Invalid or corrupt [Content_Types].xml: {exc}") from exc


class ProjectionBudget:
    """Cumulative row/cell/output-byte accounting for one ``parse()`` call.

    Three INDEPENDENT counters, each with its own cap and its own
    ``ParseError`` message naming its own setting — see module docstring.

    Shared by the two spreadsheet parsers (ingesta-xls, spec
    xls-projection-budget). ``format_name`` ("XLSX", "XLS") prefixes every
    message and, lower-cased, names every setting —
    ``{format}_max_rows``, ``{format}_max_cells``,
    ``{format}_max_output_bytes`` — the ``NameShapeCaps.format_name``
    pattern, so a label and its setting names cannot disagree. The default
    keeps the XLSX messages byte-identical for callers that predate XLS.
    """

    __slots__ = (
        "rows",
        "cells",
        "output_bytes",
        "max_rows",
        "max_cells",
        "max_output_bytes",
        "format_name",
    )

    def __init__(
        self,
        *,
        max_rows: int,
        max_cells: int,
        max_output_bytes: int,
        format_name: str = "XLSX",
    ) -> None:
        self.rows = 0
        self.cells = 0
        self.output_bytes = 0
        self.max_rows = max_rows
        self.max_cells = max_cells
        self.max_output_bytes = max_output_bytes
        self.format_name = format_name

    def _setting(self, cap: str) -> str:
        return f"{self.format_name.lower()}_{cap}"

    def charge_row(self) -> None:
        """Register one more iterated row, BEFORE anything in it is rendered."""
        self.rows += 1
        if self.rows > self.max_rows:
            raise ParseError(
                f"{self.format_name} worksheet has more than {self.max_rows} rows "
                f"({self._setting('max_rows')} exceeded)."
            )

    def charge_cells(self, n: int) -> None:
        """Charge ``n`` — ``len(row)``, the width ACTUALLY EMITTED by
        ``iter_rows`` — BEFORE any value in the row is rendered."""
        self.cells += n
        if self.cells > self.max_cells:
            raise ParseError(
                f"{self.format_name} worksheet emits more than {self.max_cells} cell values "
                f"({self._setting('max_cells')} exceeded)."
            )

    def charge_output(self, line: str) -> None:
        """Charge a rendered line's UTF-8 byte size, AFTER render, BEFORE append."""
        self.output_bytes += len(line.encode("utf-8"))
        if self.output_bytes > self.max_output_bytes:
            raise ParseError(
                f"{self.format_name} projected output exceeds the configured cap of "
                f"{self.max_output_bytes} bytes ({self._setting('max_output_bytes')})."
            )
