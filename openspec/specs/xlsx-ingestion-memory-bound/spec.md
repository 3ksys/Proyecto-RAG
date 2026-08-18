# Spec: xlsx-ingestion-memory-bound

## Purpose

Bounds worker peak memory for XLSX ingestion across the phases that allocate memory beyond
the zip-container layer already covered by `archive_bounds.py`: shared-strings-table
materialization and the streaming row/cell projection. Closes the same "cap on the wrong
quantity" gap the JSON ingestion memory bound closed for `json.loads`/flattening — a bound on
raw zip bytes cannot see the Python-object cost of decoding those bytes into rows. New
capability — no prior spec existed for this domain.

## Requirements

### Requirement: xlsx-zip-container-bound-reuse

The system MUST call `archive_bounds.assert_decompression_within_bounds()` on the raw upload
bytes BEFORE any call to `openpyxl.load_workbook(...)`, outside any `try/except`, reusing the
existing `ooxml_max_decompressed_bytes`/`ooxml_max_members` settings unmodified (or
XLSX-specific equivalents if design's measurement shows DOCX's values unsafe for XLSX) —
mirroring `docx_parser.py`'s call site exactly. This requirement introduces no code change to
`archive_bounds.py` itself.

#### Scenario: an oversized or exploded zip container is rejected before the workbook is opened

- GIVEN an XLSX upload whose compressed member bytes or member count exceeds the
  zip-container bound
- WHEN `XLSXParser.parse()` is called
- THEN the bound raises before `load_workbook` is ever invoked, verified via a
  `load_workbook` spy that fails the test if called

#### Scenario: a workbook within the zip bound proceeds to shared-strings and row processing

- GIVEN an XLSX upload within the zip-container bound
- WHEN `XLSXParser.parse()` is called
- THEN `load_workbook` is invoked and parsing proceeds past the zip-layer check

### Requirement: xlsx-shared-strings-charge-before-allocation

The system MUST charge a dedicated shared-strings budget, exposed as a named `Settings`
field, BEFORE the shared-strings table is materialized as Python string objects — never
accumulate-then-measure the fully materialized table. Crossing the budget MUST raise
`ParseError` naming that specific setting, and MUST prevent any worksheet row from being
iterated.

#### Scenario: a shared-strings table that would cross the budget is rejected before any row iterates

- GIVEN a workbook whose shared-strings table would exceed the configured shared-strings
  budget once charged
- WHEN `parse()` is called
- THEN `ParseError` is raised and no call to `iter_rows` occurs, verified via an `iter_rows`
  spy

#### Scenario: a shared-strings table at or under the budget proceeds normally

- GIVEN a workbook whose shared-strings table is at or under the configured budget
- WHEN `parse()` is called
- THEN parsing proceeds to worksheet iteration

### Requirement: xlsx-streaming-iteration-actual-cap

The system MUST stream every worksheet via `iter_rows(values_only=True)` and cap consumption
by ACTUALLY-ITERATED rows, cells, and rendered bytes, each governed by its own named
`Settings` field. The system MUST NEVER read `ws.max_row`, `ws.max_column`, or
`ws.calculate_dimension()` to choose a processing strategy or pre-allocate a structure,
because these declared values are attacker-controllable (`ws.dimensions` is deliberately
excluded from this forbidden list — it does not exist on `ReadOnlyWorksheet`; reading it
raises `AttributeError`, so a guard against it could never fire, and a future reader MUST NOT
"helpfully" restore it). The per-cell charge MUST be levied on `len(row)` — the number of
values actually EMITTED per row by `iter_rows` — not on the count of real, XML-present cells,
because a declared column width pads every emitted row to that width regardless of how many
cells are really present.

#### Scenario: a declared-huge ROW range with few real rows is handled by real iteration, not its declared range (measured-true)

- GIVEN a worksheet whose declared range spans a very large number of rows but which contains
  few actually-populated rows
- WHEN `parse()` is called
- THEN only the rows that actually exist are emitted and parsing succeeds without rejection,
  and a test asserts no code path read `ws.max_row`/`ws.max_column`/`ws.calculate_dimension()`

#### Scenario: a declared-huge COLUMN range with few real cells is rejected or bounded by the per-cell charge, because streaming does not save you here

- GIVEN a worksheet whose declared range spans a very large number of columns while holding
  few real cells, so that `iter_rows` pads every emitted row to the declared column width
  (measured: a 3-real-row, 6-real-cell sheet declaring `A1:XFD1048576` yields rows padded to
  16,384 values each)
- WHEN `parse()` is called
- THEN the per-cell charge — levied on `len(row)`, the emitted width, not the real cell count
  — either rejects the workbook or bounds the emitted-value cost within the configured cap;
  a test asserts the charge is NOT bypassed just because iteration is "real" (row-count
  streaming does not protect against column-width padding)

#### Scenario: a row-index gap that synthesizes a huge row count from a tiny worksheet is still bounded by the row cap, independent of projection convention

- GIVEN a worksheet containing only two real `<row>` elements whose row indices are far
  apart (e.g. row 1 and row 1,048,576), so that the gap-fill between them synthesizes every
  intervening row as an emitted (though identical, non-retained) empty row
- WHEN `parse()` is called
- THEN the actually-iterated row cap MUST still bound this case, and this MUST hold
  regardless of which text-projection convention is configured — the frozen C1 projection
  happens to render this shape cheaply because it skips `None`/empty rows, but the row cap
  itself MUST NOT rely on that projection detail to stay safe, since a bound that only works
  because of an unrelated formatting choice is not a bound

#### Scenario: exceeding the actually-iterated row or cell cap fails the source cleanly

- GIVEN a worksheet whose actually-iterated rows or emitted cell values cross the configured
  row/cell cap before iteration completes
- WHEN `parse()` is called
- THEN `ParseError` is raised and no partial projected text is returned — the source fails,
  it does not partially ingest

### Requirement: xlsx-projected-output-byte-cap

While projecting rows to text, the system MUST enforce an independent cumulative byte budget
on the rendered output, governed by its own named `Settings` field, checked incrementally as
each line is produced — never by accumulating the full output and measuring it at the end.

#### Scenario: many small rows exceed the projected-output cap

- GIVEN a worksheet whose row count is within the row/cell caps but whose cumulative rendered
  output would exceed the projected-output byte budget
- WHEN `parse()` is called
- THEN `ParseError` is raised once the cumulative rendered bytes cross the budget, without
  first materializing the full output

#### Scenario: an ordinary workbook stays under the cap and succeeds

- GIVEN a workbook whose rendered output is at or under the projected-output byte budget
- WHEN `parse()` is called
- THEN parsing succeeds and returns the expected C1-projected text

### Requirement: xlsx-legitimate-large-workbook-not-rejected

A workbook that is large only because it legitimately contains many rows or a large but
non-adversarial shared-strings table — with no shape crossing any individual cap — MUST NOT
be rejected. This guards against false positives from any structural heuristic substituting
for the direct budget checks above.

#### Scenario: a legitimately large, low-amplification workbook is accepted

- GIVEN a workbook at or under every configured cap (zip, shared-strings, rows/cells, output
  bytes)
- WHEN `parse()` is called
- THEN parsing succeeds and the full expected text is returned

### Requirement: xlsx-peak-memory-ceiling

The layers above MUST together guarantee that no XLSX upload accepted by the zip-container
and shared-strings caps can drive parsing-plus-projection peak worker memory above a declared
ceiling below the worker pod's memory limit. This MUST hold for every shape in the attack
corpus (large shared-strings table, dense grid, formula-only workbook), each sized up to its
respective accepted cap — not only at sizes convenient to test.

#### Scenario: every corpus shape stays under the declared ceiling at its accepted caps

- GIVEN each attack shape in the corpus (large shared-strings table, dense grid, formula-only
  workbook), each constructed at or just under its accepted caps
- WHEN each is parsed and projected, measured via the same in-process memory-measurement
  technique the JSON bound uses
- THEN the measured peak memory for every shape stays under the declared ceiling, checked
  per-shape

---

## Archived — provenance and post-merge status

**Origin**: `openspec/changes/ingest-xlsx-source-type/specs/xlsx-ingestion-memory-bound/spec.md`
(the delta IS the full spec — no prior main spec existed for this capability, so it was copied
here directly with no merge resolution, per archive convention). Change also touched
`text-parsers` (see `xlsx-parser` requirement there).

**Review evidence**: full 4R bounded review (`openspec/changes/ingest-xlsx-source-type/reviews/ledger.md`).
3 BLOCKER + 4 CRITICAL findings, all fixed and covered by regression tests (shared-strings
resolver namespace/slash-stripping parity with openpyxl, `[Content_Types].xml` uncapped-read
OOMKill path, ragged-row `IndexError`, error-message truncation, output-cap fixture, format
drift-gate pinning). Scoped fix-delta validator returned `approve`. **No content-bound
`receipt.json` exists** — this review was orchestrated directly with the four lens agents
rather than through native review tooling; lifecycle gates have no receipt to validate for
this change, and durable receipt reuse must not be claimed.

**Verified ceiling (to the byte, at review time)**:
```
max( 6.745*S + F + M , 2.667*S + F + M + 485*R + 2*O + 131,072 )
= 294,382,545 B against a 300 MiB tracemalloc anchor, margin 20,190,255 B (6.418%)
```

**OQ-1 — partially closed, NOT fully validated.** A real Linux `VmHWM` figure now exists from
a dev job: worker baseline RSS 410.5 MiB, `peak_process` after the XLSX job 481.2 MiB — 70.7
MiB over baseline, leaving roughly 1,055 MiB free against the 1536Mi pod limit, zero OOMKills,
zero restarts. However, that spreadsheet produced only 216 chunks in 10.71s — a small workbook,
not an at-cap one. The 300 MiB tracemalloc ceiling above describes an AT-CAP workbook (up to
`xlsx_max_rows` 220,000 rows and `xlsx_max_output_bytes` 80 MiB), so the ceiling itself remains
**NOT validated** against the pod limit. Closing this needs a workbook near the caps, roughly
200,000 rows x 12 columns, measured on Linux. Do not read the 70.7 MiB dev figure as evidence
that the 300 MiB ceiling holds — it is evidence only that a small workbook is safe.

**SCOPED-002 — deep-nesting `[Content_Types].xml` ceiling cost remains an estimate.** The
bypass itself was closed structurally (every element charged at any depth, regardless of
nesting), but the real-world worst-case cost of deep nesting was never re-measured to a byte
figure; the ledger's own estimate (nearer 10 MB than the declared 1 MiB floor) is not a
measured value.

**Row-integrity follow-up (open, low-confidence signal).** One dev answer flagged
`Retención de IVA (información incompleta en el fragmento)`, showing 3 of 12 fields — a
possible chunk-boundary cut despite the terminal-period snap this spec's C1 projection relies
on to keep chunk boundaries at row edges. Inconclusive: the next chunk may hold the same row
complete and simply was not retrieved by top-k search. Worth one follow-up check before the
CSV ingestion change (`ingest-csv-source-type`) reuses the same C1 projection, since it would
inherit the same failure mode if real.

**Adjacent, out-of-scope limitation (not a defect of this capability).** Aggregation-style
queries (e.g. "total debits") retrieve only the top-k chunks, never all rows, so an aggregate
answer can be an order of magnitude off despite high reported confidence. This affects JSON
ingestion equally and is tracked as a separate, higher-priority change — it is not an XLSX
memory-bound gap.
