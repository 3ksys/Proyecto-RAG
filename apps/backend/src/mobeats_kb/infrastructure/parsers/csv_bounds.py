"""Format-agnostic memory-bound helper for CSV ingestion.

ingest-csv-source-type, design.md D1/D2/D6. Mirrors ``json_bounds.FlattenBudget``
and ``xlsx_bounds.ProjectionBudget``'s shape exactly (format-agnostic, no
``Settings`` import, only numeric bounds passed in) — ``CSVParser`` is the
only caller today; it reads ``Settings`` itself and passes the numbers in.

``RowProjectionBudget`` is a DISTINCT class from ``xlsx_bounds.ProjectionBudget``
on purpose (design.md D1): its ``ParseError`` messages name ``csv_max_*``
settings, never ``xlsx_max_*`` — importing the wrong module's budget class by
mistake would misdirect an operator debugging a CSV failure, and a distinct
class name makes that mistake visible in review (an ``isinstance`` check or
even a passing type checker would not catch a shape-compatible wrong import).

Three independent counters, each with its own cap and its own ``ParseError``
message naming its own setting:

- ``charge_row`` — charged once per LOGICAL row (``csv.reader`` owns the
  physical-to-logical line joining for quoted multi-line fields), BEFORE
  anything in the row is rendered. Design.md D2: unlike XLSX, CSV has no
  declared-dimension lie vector that can synthesise cells from nothing —
  every field costs at least one input byte plus a delimiter, so this cap
  and ``charge_width`` are what make "6 MiB of commas on one line" fail fast
  and legibly, not decoration.
- ``charge_width`` — charged with ``len(row)`` (the column count of the
  row ``csv.reader`` actually emits), PER ROW, before any value in it is
  rendered. Deliberately NO cumulative cell counter (design.md D2 rejects
  XLSX's ``charge_cells`` here): CSV's total field count across the whole
  file is already bounded at ~3.1M by ``csv_max_upload_bytes`` alone, so a
  cumulative counter would add nothing a per-row width cap does not already
  cover.
- ``charge_output`` — charged with a rendered FRAGMENT's WORST-CASE
  RETAINED byte size (one ``"{label}: {value}"`` piece plus its separator),
  BEFORE it joins the parts list — never with a whole rendered LINE's size
  (design.md D6). A single C1 line's size is unbounded by anything except
  the input cap itself (the verified adversarial header is 2.86 MiB on
  line 1 alone); charging per LINE would let peak overshoot the cap by one
  such line. Charging per FRAGMENT instead bounds the overshoot to
  ``2 x csv_max_field_chars x 4 B/char`` — the size of one in-flight
  fragment, not one C1 line.

  **RISK-001 correction (review-risk CRITICAL 1, corroborated by
  execution)**: the charge is ``len(fragment) * 4``, NOT
  ``len(fragment.encode("utf-8"))``. A fragment's retained cost is
  governed by CPython's PEP 393 flexible string representation, not its
  UTF-8 encoding: ONE astral code point (>= U+10000) anywhere in a string
  forces THE WHOLE STRING to the 4-byte-per-char UCS-4 kind, not just that
  one character. Measured (``sys.getsizeof``): a 1,000,001-char string
  that is ASCII except for one astral char retains 4,000,064 bytes while
  its UTF-8 encoding is only 1,000,004 bytes — a 4.00x gap. Because C1
  repeats the header on every line, ONE astral char in a single header
  label taints every rendered line, then the whole joined document. This
  mirrors the SAME 4x decode-amplification premise ``Settings.
  csv_max_upload_bytes``'s own comment and design.md's ``S`` (StringIO)
  term already state for the DECODE stage — the output stage was
  previously exempted from that premise by mistake. Charging
  ``len(fragment) * 4`` unconditionally (rather than inspecting the
  fragment's actual PEP 393 "kind") is the safe, simple choice: a
  per-fragment "actual kind" charge would UNDER-count whenever a LATER,
  wider fragment on the SAME line retroactively forces the whole joined
  line (and every earlier, already-charged-as-narrow fragment in it) to
  the wider kind — the join operation promotes the ENTIRE result to the
  widest kind of ANY of its parts, not just the part that introduced it.
  A correct per-fragment "actual kind" charge would need to retroactively
  revise every prior fragment's charge in the same line, which reintroduces
  exactly the "measure after the fact" pattern this whole budget is built
  to avoid. The always-4x charge trades legitimate-document headroom for
  that safety guarantee — reflected in ``csv_max_output_bytes``'s own
  corrected, smaller value (see ``Settings`` comment).

``charge_width`` is the one exception to "every charge precedes the
allocation": ``csv.reader`` yields a fully materialised ``list[str]`` row
BEFORE ``charge_width(len(row))`` can reject it (RISK-002,
review-risk WARNING) — there is no stdlib hook to inspect a row's width
before the reader has already built it. This is a STRUCTURAL limit of
``csv.reader``'s iterator protocol, not a bug in this module; the actual
guard against a pathologically wide single row is ``csv_max_upload_bytes``
(the raw-byte budget a wide row must fit inside) plus ``csv_max_field_chars``
(which bounds one FIELD's size, never the field COUNT). ``charge_row`` and
``charge_output`` both DO precede the allocation they pay for; see
design.md's ceiling table for the corrected ``W`` (one live logical row)
term this WARNING drove.
"""

from __future__ import annotations

from mobeats_kb.infrastructure.parsers.base import ParseError


class RowProjectionBudget:
    """Cumulative row/width/output-byte accounting for one ``parse()`` call.

    Three INDEPENDENT counters, each with its own cap and its own
    ``ParseError`` message naming its own setting — see module docstring for
    why each exists and what it charges.
    """

    __slots__ = (
        "rows",
        "output_bytes",
        "max_rows",
        "max_columns",
        "max_output_bytes",
    )

    def __init__(self, *, max_rows: int, max_columns: int, max_output_bytes: int) -> None:
        self.rows = 0
        self.output_bytes = 0
        self.max_rows = max_rows
        self.max_columns = max_columns
        self.max_output_bytes = max_output_bytes

    def charge_row(self) -> None:
        """Register one more LOGICAL row, BEFORE anything in it is rendered."""
        self.rows += 1
        if self.rows > self.max_rows:
            raise ParseError(f"CSV has more than {self.max_rows} rows (csv_max_rows exceeded).")

    def charge_width(self, n: int) -> None:
        """Charge ``n`` — ``len(row)``, PER ROW — BEFORE any value in the row
        is rendered. NOT cumulative across rows (design.md D2): a fresh row
        of up to ``max_columns`` fields is always legitimate on its own."""
        if n > self.max_columns:
            raise ParseError(
                f"CSV row has more than {self.max_columns} columns (csv_max_columns exceeded)."
            )

    def charge_output(self, fragment: str) -> None:
        """Charge one rendered FRAGMENT's WORST-CASE RETAINED byte size,
        BEFORE it is appended to the parts list (design.md D6 — per
        fragment, never per line). Cumulative ACROSS the whole parse() call.

        RISK-001 correction: charges ``len(fragment) * 4`` — a conservative
        assumption that the retained ``str`` is CPython's 4-byte-per-char
        UCS-4 kind, never the fragment's UTF-8 ENCODED byte size. A single
        astral code point (>= U+10000) anywhere in a string forces the
        WHOLE string object to UCS-4, so charging UTF-8 bytes can under-
        count retained memory by up to 4x (measured) — see module
        docstring for the full derivation and the "why not inspect the
        actual kind" rejection.
        """
        self.output_bytes += len(fragment) * 4
        if self.output_bytes > self.max_output_bytes:
            raise ParseError(
                f"CSV projected output exceeds the configured cap of "
                f"{self.max_output_bytes} bytes (csv_max_output_bytes)."
            )
