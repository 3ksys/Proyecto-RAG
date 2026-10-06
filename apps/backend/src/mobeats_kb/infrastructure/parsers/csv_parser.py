"""CSV parser — streamed row projection with a three-counter memory bound.

ingest-csv-source-type, design.md. Mirrors ``json_parser.py``'s shape (reads
``Settings``, delegates budget mechanics to a format-agnostic bounds module,
``csv_bounds.RowProjectionBudget``) and reuses ``txt_parser.TXTParser`` for
decoding BY CALLING IT — ``txt_parser.py`` is never modified, never
duplicated.

Text projection follows the frozen C1 convention: one line per logical row,
header labels repeated on every line, terminated with a real
sentence-ending period — e.g. ``Producto: Widget A | Precio: 120 | Stock: 45.``
— with NO sheet-name prefix (design.md Technical Approach step 5; CSV has no
concept of a sheet).

Honesty declaration (design.md): every one of the five caps below is
``NOT MEASURED — conservative`` (no instrument ran for this change); see
``Settings``'s ``csv_max_*`` fields for each derivation and revisit
condition, verbatim from design.md's cap table.

Two facts ARE verified by the orchestrator and are load-bearing for this
module's shape:

1. **C1 output amplification is QUADRATIC.** C1 repeats the header on every
   line, and both header width and row count scale with the input, so
   projected output grows as ``rows x header_size`` — verified at 750x on a
   ~6 MiB adversarial shape. This is why ``csv_bounds.RowProjectionBudget
   .charge_output`` is charged per rendered FRAGMENT (one ``"{label}:
   {value}"`` piece), never per LINE (design.md D6): a single adversarial
   line can itself be 2.86 MiB, so a per-line charge would let peak
   overshoot the cap by one such line.
2. ``csv.field_size_limit()`` is process-global and mutable (design.md D7) —
   a new value persists across calls, so it is set ONCE at module import
   from the cached process-wide ``Settings`` singleton, never per-parse.
   ``parse()`` performs only an idempotent RE-ASSERT if the effective value
   has drifted (e.g. another consumer of the ``csv`` module changed it) —
   it never writes a per-tenant, per-request, or per-call value, which
   would be a genuine race between concurrent worker tasks.

Behaviour (design.md ADRs):
    - D1: memory accounting lives in ``csv_bounds.RowProjectionBudget`` — a
      class DISTINCT from ``xlsx_bounds.ProjectionBudget`` so a wrong-module
      import is visible in review, not silent.
    - D2: ``charge_width`` is PER ROW, never cumulative — CSV has no
      declared-dimension lie vector (unlike XLSX), so every field already
      costs at least one input byte plus a delimiter.
    - D3 (CORRECTED post-apply, RISK-003 / review-risk CRITICAL 2): delimiter
      detection is ``_detect_delimiter`` — an O(n) quote-aware frequency
      count over the CLOSED candidate set, NOT ``csv.Sniffer().sniff()``.
      Sniffer's regex-based heuristic backtracks catastrophically on a
      crafted sample (measured 13.72s-15.25s on a 65,535-char adversarial
      input, synchronously inside the async worker with ``max_jobs=1`` — a
      real resource-exhaustion vector this module now closes structurally
      rather than bounding). On no consistent candidate, fall back to
      comma AND emit a MANDATORY ``_logger.warning`` — a span attribute is
      set only additively, if the current span ``is_recording()``, never
      instead of the log (the aggregation guard's 4R CRITICAL was
      precisely a fail-open whose only signal was a span, and
      ``otel_enabled`` defaults to ``False`` in code and chart; only the dev
      profile exports traces, to signoz-dev).
    - D4 (product decision P2, NOT user-confirmed): if EVERY probed row
      yields exactly one field under the active delimiter, re-parse the
      SAME sample with each other candidate delimiter; a candidate that
      yields a CONSISTENT >=2-field width on every row means the file was
      mis-delimited -> hard ``ParseError``. A genuine one-column CSV of
      prose splits into RAGGED widths under any wrong delimiter and never
      satisfies "same count on every row", so it is correctly accepted.
    - D5: header detection is type inference over a BOUNDED probe (row 1
      plus up to 5 following rows, stopping early at 65,536 buffered
      chars), never XLSX's vacuous ``all(isinstance(v, str) ...)`` (every
      CSV cell is already a ``str``). Zero mismatch columns -> row 1 is
      DATA, every label falls back to its column letter.
    - D6: output charged per rendered FRAGMENT, before the allocation — see
      module docstring's point 1 above.
    - D7: ``csv.field_size_limit`` set once at import — see point 2 above.
    - D8: whole-decode then stream; ``io.StringIO(text)`` copies into an
      internal UCS-4 buffer, so ``text`` is deleted immediately after
      construction (one copy live instead of two).
    - D9: ``parse()`` raises ``ParseError`` and nothing else. Own
      ``ParseError`` failures are re-raised unrelabelled. ``csv.Error``
      (the field-size limit is how an unterminated quote terminates the
      loop — the practical way this exception surfaces at all, given the
      stdlib ``csv`` reader otherwise rarely raises) is mapped to
      ``ParseError`` naming ``csv_max_field_chars``. Anything else becomes
      ``ParseError(f"Invalid or corrupt CSV: {exc}")``. No cell content,
      header label, or sample text ever enters a ``ParseError`` message or
      the delimiter-fallback log line (D10).
"""

from __future__ import annotations

import csv
import datetime
import io
import logging
import re
from itertools import chain

from opentelemetry import trace

from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.infrastructure.parsers.base import ParseError, Parser
from mobeats_kb.infrastructure.parsers.csv_bounds import RowProjectionBudget
from mobeats_kb.infrastructure.parsers.txt_parser import TXTParser

# First parser module with a logger (design.md D3) — no parser owns a span
# today, and the ingest job already emits `arq.job.*` spans, so no new span
# is created here; only the CURRENT (ambient) span's attribute is set,
# additively, if it is already recording.
_logger = logging.getLogger("mobeats_kb.parsers.csv")

# Read ONCE, at module import, from the cached process-wide Settings
# singleton (design.md D7). NEVER re-read per parse() call and NEVER
# written with a per-tenant/per-request/per-call value — csv.field_size_
# limit() is process-global and mutable, so a per-parse write would race
# between concurrent worker tasks.
_MAX_FIELD_CHARS: int = get_settings().csv_max_field_chars
csv.field_size_limit(_MAX_FIELD_CHARS)

_DELIMITER_CANDIDATES = ",;\t|"
_SNIFF_SAMPLE_CHARS = 65_536
_PROBE_MAX_ROWS = 5
_PROBE_MAX_CHARS = 65_536
# Bounds how many lines of the sample the frequency-count detector inspects
# (RISK-003 fix, below) — defensive; the sample itself is already capped at
# _SNIFF_SAMPLE_CHARS, but this keeps detection cost bounded independent of
# how few/many newlines that sample happens to contain.
_DELIMITER_PROBE_LINES = 10

# es-AR / European thousands-dot, decimal-comma shape (design.md D5) —
# produced by the same Excel locale that exports semicolon-delimited CSVs.
_THOUSANDS_DOT_RE = re.compile(r"^[+-]?\d{1,3}(\.\d{3})+(,\d+)?$")

_DATE_FORMATS: tuple[str, ...] = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y")


def _column_letter(index: int) -> str:
    """1-based column index -> Excel column letter (A, B, ..., Z, AA, ...).

    Deliberately DUPLICATED from ``xlsx_parser._column_letter`` (design.md
    D5) rather than shared — the proposal froze "no shared extraction,
    xlsx_parser.py untouched". Revisit when a THIRD row-oriented parser
    appears.
    """
    letters = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _count_delimiter_outside_quotes(line: str, delimiter: str) -> int:
    """Count occurrences of ``delimiter`` in ``line``, ignoring any span
    between matching double-quote characters. O(n) in ``len(line)``, no
    regex, no backtracking — a quoted field containing the delimiter
    character (e.g. a semicolon-delimited file whose values are quoted and
    contain an embedded ``";"``) must not be misread as an extra
    occurrence of the real delimiter.

    Callers MUST pass a true LOGICAL line (``_split_into_logical_lines``'s
    output), never a bare physical line split on ``\\n`` — this function
    itself resets ``in_quotes = False`` at the start of every call, which
    is only correct when the line boundary it is handed is guaranteed to
    fall OUTSIDE any quoted span (SCOPED-001: a quoted field spanning a
    physical newline desyncs quote tracking across a naive
    ``str.splitlines()`` split, scoring the real delimiter 0 on one
    physical line and discarding it via the all-or-nothing consistency
    rule in ``_detect_delimiter``)."""
    count = 0
    in_quotes = False
    for ch in line:
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == delimiter and not in_quotes:
            count += 1
    return count


def _split_into_logical_lines(sample: str) -> tuple[list[str], bool]:
    """Split ``sample`` into LOGICAL lines — a newline is a line break
    ONLY when it occurs OUTSIDE a quoted span, with quote state carried
    CONTINUOUSLY across the whole sample (never reset per physical line).

    SCOPED-001 fix (scoped-fix-validator, confirmed by execution): the
    prior implementation split on ``sample.splitlines()`` (physical
    lines) and let ``_count_delimiter_outside_quotes`` reset
    ``in_quotes = False`` at every physical line start — a quoted cell
    spanning a physical newline (ordinary in es-AR/European Excel
    semicolon exports, design.md's own named population) desynced the
    quote state, scoring the real delimiter 0 on the physical line
    that fell INSIDE the quoted span, and the all-or-nothing consistency
    rule (``any(count == 0)``, ``len(set(counts)) != 1``) discarded it
    with zero tolerance for that single outlier — hard-rejecting a
    perfectly valid file with a mis-delimited error naming the CORRECT
    delimiter in its own message.

    Every returned logical line is guaranteed to itself start and end
    with balanced quotes (``in_quotes == False``): a split point is only
    ever emitted when the scanner is unquoted, so
    ``_count_delimiter_outside_quotes``'s own per-call quote reset stays
    correct when applied to these — the fix is contained entirely to
    line SPLITTING, not to per-line counting.

    Returns ``(lines, ends_cleanly)``. ``ends_cleanly`` is ``True`` iff
    the sample's tail was consumed by a genuine unquoted-newline split
    (no partial content left over) — ``False`` if the sample was
    truncated mid-row, mid-field, or mid-quote (SCOPED-001's secondary
    trigger: ``sample = text[:_SNIFF_SAMPLE_CHARS]`` can truncate a wide
    CSV mid-row, and that partial tail line — with its own, necessarily
    SMALLER delimiter count — would otherwise poison the same
    all-or-nothing consistency check) or the underlying text simply has
    no trailing newline. O(n), no regex, no backtracking.
    """
    lines: list[str] = []
    current: list[str] = []
    in_quotes = False
    for ch in sample:
        if ch == '"':
            in_quotes = not in_quotes
            current.append(ch)
        elif ch == "\n" and not in_quotes:
            lines.append("".join(current))
            current = []
        else:
            current.append(ch)
    ends_cleanly = not current
    if current:
        lines.append("".join(current))
    return lines, ends_cleanly


def _detect_delimiter(sample: str) -> str | None:
    """O(n) frequency-count delimiter detection over the CLOSED candidate
    set ``_DELIMITER_CANDIDATES`` — RISK-003 fix (review-risk CRITICAL 2,
    corroborated by execution). REPLACES ``csv.Sniffer().sniff()``
    entirely: Sniffer's regex-based heuristic (``_guess_quote_and_
    delimiter``'s lazy ``.*?`` under ``DOTALL``, closing on a backreference)
    backtracks catastrophically on a crafted sample — measured
    13.72s-15.25s on a 65,535-char adversarial input matching this
    function's own sample window, which ``CSVParser.parse()`` runs
    SYNCHRONOUSLY inside the async worker (``max_jobs=1``): 64 KiB of
    upload bought over 13 seconds of exclusive worker time, a real
    resource-exhaustion vector (a documented incident already exists in
    this repo for a synchronous section blocking the event loop and
    defeating ``job_timeout`` — migration ``20260816_0001``).

    For each of the four candidates, counts occurrences PER LOGICAL LINE
    (over the first ``_DELIMITER_PROBE_LINES`` non-empty logical lines of
    ``sample`` — ``_split_into_logical_lines``, SCOPED-001 fix: NEVER a
    bare physical-line split, which desyncs quote tracking across an
    embedded newline inside a quoted cell), ignoring anything inside
    quotes (``_count_delimiter_outside_quotes``). A candidate wins only if
    it is present (count > 0) on EVERY probed line AND its count is
    IDENTICAL across every probed line — the same "consistent width"
    signal ``_assert_not_mis_delimited`` (D4) already uses, just applied to
    the raw delimiter character rather than the resulting field count.
    Among winners, the one with the HIGHEST consistent count is chosen
    (more columns is a stronger signal than fewer). Returns ``None`` if no
    candidate wins — the caller falls back to comma AND logs, exactly as a
    ``csv.Sniffer`` failure would have.

    A probable PARTIAL trailing line (``sample`` truncated mid-row,
    mid-field, or mid-quote — SCOPED-001's secondary trigger, since
    ``sample`` is itself ``text[:_SNIFF_SAMPLE_CHARS]``) is dropped before
    probing, unless it is the only line available: a partial line's own
    delimiter count is necessarily smaller than a complete line's, and
    would otherwise poison the all-or-nothing consistency check exactly
    like the physical-line desync above.

    Deterministic, allocation-light (a handful of small per-line count
    lists, never a large intermediate structure), and bounded at
    ``O(len(_DELIMITER_CANDIDATES) * len(sample))`` — four linear passes
    over an already-capped sample, nothing more.
    """
    lines, ends_cleanly = _split_into_logical_lines(sample)
    if not lines:
        return None
    if not ends_cleanly and len(lines) > 1:
        lines = lines[:-1]  # drop the probable partial trailing line
    lines = [line for line in lines if line]
    if not lines:
        return None
    probe_lines = lines[:_DELIMITER_PROBE_LINES]

    best_delimiter: str | None = None
    best_count = 0
    for candidate in _DELIMITER_CANDIDATES:
        counts = [_count_delimiter_outside_quotes(line, candidate) for line in probe_lines]
        if any(count == 0 for count in counts):
            continue  # absent from at least one probed line — not a real delimiter
        if len(set(counts)) != 1:
            continue  # inconsistent count across lines — not a reliable delimiter
        count = counts[0]
        if count > best_count:
            best_count = count
            best_delimiter = candidate
    return best_delimiter


def _parses_as_number(value: str) -> bool:
    """D5 predicate: non-empty, contains >= 1 digit (rejects
    ``"NaN"``/``"Inf"``/``"Infinity"``, which ``float()`` accepts — a real
    header-label collision), then ``float()`` succeeds, or the es-AR /
    European thousands-dot shape matches."""
    stripped = value.strip()
    if not stripped or not any(ch.isdigit() for ch in stripped):
        return False
    try:
        float(stripped)
        return True
    except ValueError:
        pass
    return bool(_THOUSANDS_DOT_RE.match(stripped))


def _parses_as_date(value: str) -> bool:
    """D5 predicate: <= 32 chars, contains a digit, and ``strptime``
    succeeds for one of the four candidate formats. Which date it is never
    matters — only that it is one."""
    stripped = value.strip()
    if not stripped or len(stripped) > 32 or not any(ch.isdigit() for ch in stripped):
        return False
    for fmt in _DATE_FORMATS:
        try:
            datetime.datetime.strptime(stripped, fmt)  # noqa: DTZ007
        except ValueError:
            continue
        return True
    return False


def _detect_header(probe_rows: list[list[str]]) -> tuple[list[str] | None, bool]:
    """D5: row 1 is a header iff ALL of:

    1. it has >= 1 non-empty (stripped) cell;
    2. NO non-empty cell of row 1 parses as number or date;
    3. all non-empty stripped cells of row 1 are distinct;
    4. there is >= 1 type-mismatch column — a column i where the FOLLOWING
       probe rows have >= 1 non-empty value at i and EVERY one of them
       parses as number or date, while row 1's cell at i does not.

    Zero mismatch columns (including a single-row file, an all-text CSV, or
    an entirely empty probe) means ``is_header = False`` — row 1 is then
    DATA and every label falls back to ``_column_letter``.
    """
    if not probe_rows:
        return None, False

    row1 = probe_rows[0]
    following = probe_rows[1:]

    non_empty_row1 = [(i, v) for i, v in enumerate(row1) if v.strip()]
    if not non_empty_row1:
        return None, False
    if any(_parses_as_number(v) or _parses_as_date(v) for _, v in non_empty_row1):
        return None, False
    stripped_values = [v.strip() for _, v in non_empty_row1]
    if len(set(stripped_values)) != len(stripped_values):
        return None, False

    has_mismatch_column = False
    for i, header_value in enumerate(row1):
        column_values = [row[i].strip() for row in following if i < len(row) and row[i].strip()]
        if not column_values:
            continue
        if not all(_parses_as_number(v) or _parses_as_date(v) for v in column_values):
            continue
        if _parses_as_number(header_value) or _parses_as_date(header_value):
            continue
        has_mismatch_column = True
        break

    if not has_mismatch_column:
        return None, False

    labels = [
        value.strip() if value.strip() else _column_letter(i + 1) for i, value in enumerate(row1)
    ]
    return labels, True


def _assert_not_mis_delimited(
    probe_rows: list[list[str]], sample: str, active_delimiter: str
) -> None:
    """D4 (product decision P2, NOT user-confirmed): decided on the PROBE.

    If every non-empty probed row yields exactly one field under the
    ACTIVE delimiter, re-parse the SAME sample with each other candidate
    delimiter. A candidate yielding a CONSISTENT >= 2-field width across
    every non-empty row means the file was mis-delimited -> hard
    ``ParseError`` naming both delimiters. A genuine one-column CSV of
    prose splits into RAGGED widths under any wrong delimiter and never
    satisfies "same count on every row", so it is correctly accepted.

    No cell content ever enters the raised message (D10) — only delimiter
    characters and column-width counts.
    """
    non_empty_rows = [row for row in probe_rows if any(cell.strip() for cell in row)]
    if not non_empty_rows or any(len(row) != 1 for row in non_empty_rows):
        return  # active delimiter already yields >1 field somewhere — not this shape

    for candidate in _DELIMITER_CANDIDATES:
        if candidate == active_delimiter:
            continue
        candidate_rows = [
            row
            for row in csv.reader(io.StringIO(sample), delimiter=candidate)
            if any(cell.strip() for cell in row)
        ]
        if not candidate_rows:
            continue
        widths = {len(row) for row in candidate_rows}
        if len(widths) == 1 and next(iter(widths)) >= 2:
            raise ParseError(
                f"CSV appears mis-delimited: every row has exactly one column using "
                f"{active_delimiter!r}, but {candidate!r} yields a consistent "
                f"{next(iter(widths))}-column width across every row. If this is "
                "intentionally a single-column file, verify the upload's delimiter."
            )


def _render_line(
    header: list[str] | None, row: list[str], budget: RowProjectionBudget
) -> str | None:
    """C1 projection for one logical row, charging the output budget PER
    RENDERED FRAGMENT — before it joins the parts list (design.md D6, the
    load-bearing bound). Returns ``None`` if every cell is empty."""
    parts: list[str] = []
    for i, value in enumerate(row):
        if value == "":
            continue
        label = header[i] if header is not None and i < len(header) else _column_letter(i + 1)
        piece = f"{label}: {value}"
        fragment = piece if not parts else f" | {piece}"
        budget.charge_output(fragment)
        parts.append(fragment)
    if not parts:
        return None
    return "".join(parts) + "."


class CSVParser(Parser):
    """Streams a CSV file's logical rows into C1-projected text."""

    def parse(self, raw: bytes) -> str:
        """Parse and project raw CSV bytes.

        Args:
            raw: Raw bytes of a CSV file.

        Returns:
            One C1-projected line per non-empty logical row, joined by
            ``\\n``. ``""`` if the file has no non-empty rows (the existing
            ``no_text_extracted`` path handles this upstream).

        Raises:
            ParseError: The input cap is crossed; the row/column/output
                projection bound is crossed; the detected delimiter yields
                a mis-delimited single-column shape (D4); a field crosses
                ``csv_max_field_chars``; or the bytes are otherwise not
                valid/decodable CSV.
        """
        settings = get_settings()

        # Outside try/except (design.md Sequence Diagram): the diagnostic
        # reaches the operator verbatim instead of being relabelled.
        if len(raw) > settings.csv_max_upload_bytes:
            raise ParseError(
                f"Input is {len(raw)} bytes, exceeding the configured limit of "
                f"{settings.csv_max_upload_bytes} bytes (csv_max_upload_bytes)."
            )

        try:
            return self._project(raw, settings)
        except ParseError:
            # Our OWN bound-check failures — never relabelled (design.md D9).
            raise
        except csv.Error as exc:
            # The practical way `csv.Error` surfaces at all: an unterminated
            # opening quote makes `csv.reader` buffer the rest of the file
            # as one field until it crosses the field-size limit.
            raise ParseError(
                f"CSV field exceeds the configured limit or the file is "
                f"otherwise malformed (csv_max_field_chars): {exc}"
            ) from exc
        except Exception as exc:
            raise ParseError(f"Invalid or corrupt CSV: {exc}") from exc

    def _project(self, raw: bytes, settings: Settings) -> str:
        # Idempotent re-assert (design.md D7) — never a per-tenant/per-
        # request/per-call value; re-affirms the SAME process-wide number
        # every writer writes, in case another `csv` consumer drifted it.
        if csv.field_size_limit() != _MAX_FIELD_CHARS:
            csv.field_size_limit(_MAX_FIELD_CHARS)

        text = TXTParser().parse(raw)
        if text.startswith("﻿"):
            text = text[1:]

        sample = text[:_SNIFF_SAMPLE_CHARS]
        delimiter = _detect_delimiter(sample)
        if delimiter is None:
            delimiter = ","
            # MANDATORY and PRIMARY (design.md D3, task-must-exist #6):
            # `otel_enabled` defaults to False in code and in the chart
            # default (only the dev profile exports traces) — a span-only
            # signal would be invisible exactly where it matters. No cell content, header
            # label, or sample text in this line (D10) — only a length,
            # content-free.
            _logger.warning(
                "CSV delimiter detection found no consistent candidate "
                "(sample_chars=%d). Falling back to comma.",
                len(sample),
            )
            span = trace.get_current_span()
            if span.is_recording():
                # Additive to the log, never instead of it.
                span.set_attribute("csv.delimiter_fallback", True)

        stream = io.StringIO(text)
        del text  # StringIO copies into its own UCS-4 buffer (design.md D8)
        reader = csv.reader(stream, delimiter=delimiter)

        budget = RowProjectionBudget(
            max_rows=settings.csv_max_rows,
            max_columns=settings.csv_max_columns,
            max_output_bytes=settings.csv_max_output_bytes,
        )

        probe_rows: list[list[str]] = []
        probe_chars = 0
        for row in reader:
            budget.charge_row()
            budget.charge_width(len(row))
            probe_rows.append(row)
            probe_chars += sum(len(cell) for cell in row)
            if len(probe_rows) >= _PROBE_MAX_ROWS or probe_chars >= _PROBE_MAX_CHARS:
                break

        _assert_not_mis_delimited(probe_rows, sample, delimiter)

        header, is_header = _detect_header(probe_rows)

        lines: list[str] = []
        for index, row in enumerate(chain(probe_rows, reader)):
            if index >= len(probe_rows):
                # Probe rows were already charged above, BEFORE buffering —
                # only rows read here, past the probe, need charging now.
                budget.charge_row()
                budget.charge_width(len(row))
            if index == 0 and is_header:
                continue  # row 1 IS the header — never rendered as a data line
            line = _render_line(header, row, budget)
            if line is not None:
                lines.append(line)

        return "\n".join(lines)
