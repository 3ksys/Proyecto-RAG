# XLSX ingestion — MEASUREMENT PASS (derivation input for the design phase)

> Purpose: supply MEASURED numbers so `design.md` can DERIVE cap values, exactly as
> `ingest-json-source-type` derived its four caps from measured ratios. This document
> deliberately makes **no cap recommendation** — it delivers evidence and ratios only.
>
> Every number below names its instrument inline. Numbers from different instruments are
> never combined into one ratio.

## Environment — a cap derived here is only valid for this toolchain

| Item | Value |
|---|---|
| `openpyxl` | **3.1.5** |
| `et_xmlfile` | 2.0.0 |
| XML backend | CPython stdlib `xml.etree.ElementTree` (`lxml` NOT installed) |
| Python | CPython **3.12.10** (64-bit) |
| OS | Windows 11 x64 |
| Isolation | throwaway venv in the session scratchpad; `apps/backend/pyproject.toml` and `uv.lock` were **not touched**, nothing was installed into the project environment |

The XML backend matters: `openpyxl.xml.functions.iterparse` resolves to `lxml` when it is
installed and to the stdlib otherwise. Two of the amplification terms measured below are
properties of the stdlib ElementTree retention behaviour, so they MUST be re-measured if
`lxml` ever enters the dependency graph.

### Instruments used

| Label | What it measures | Comparable with |
|---|---|---|
| `tracemalloc` | Python-level allocations only (`get_traced_memory()` peak / current delta) | the JSON design caps, which were derived with `tracemalloc` |
| `sys.getsizeof` | exact retained size of one named object graph | itself only |
| Windows `PeakWorkingSetSize` | whole-process peak working set (the `VmHWM`/RSS analogue) | **NOTHING here** — reported separately, never mixed into a `tracemalloc` ratio |

`gc.collect()` runs before every `tracemalloc.start()`, and each fixture is built (and its
builder garbage dropped) BEFORE the traced window opens, so fixture-construction cost is
never attributed to a measured stage. Each case ran in a FRESH subprocess.

---

## Blocking discovery: openpyxl cannot author a shared-strings fixture

**openpyxl 3.1.5 NEVER writes `xl/sharedStrings.xml`.** Verified by saving a workbook in
both normal and `write_only=True` mode and listing the zip members: no `sharedStrings`
member exists in either, and every string cell is emitted as `t="inlineStr"` with the text
inline in the worksheet XML.

Real Excel and LibreOffice DO emit a shared-strings table, so **a fixture built with
openpyxl cannot exercise the shared-strings code path at all.** Every shared-strings
measurement below therefore uses a hand-authored, format-legal XLSX package (plain
string + `zipfile` assembly), and each one is independently re-verified by unzipping it.

This has a direct consequence for the design phase beyond measurement: the repo's XLSX
test fixtures for the shared-strings path cannot be generated with `openpyxl`, so they must
be either hand-authored packages or real Excel-produced files committed as binaries.

---

## Fixture-shape verification method

No measurement below is reported unless its fixture was independently verified by
re-opening the produced bytes as a plain zip and counting the real shape — never by
trusting the builder:

- `xl/sharedStrings.xml`: count `<si>` elements, count DISTINCT `<t>` values, collect the
  set of value lengths, read the declared `uniqueCount` attribute.
- `xl/worksheets/sheet1.xml`: count `<row ` elements, count `<c ` elements, extract the
  declared `<dimension ref="...">`.
- Container bytes: the SAME governed read `archive_bounds.py` uses (open each member, read
  in 64 KiB chunks, sum bytes ACTUALLY produced). `ZipInfo.file_size` is never consulted.

Every case below is marked VERIFIED, and each measurement script asserts the intended shape
before opening its traced window. No fixture failed verification; no number below comes from
a fixture that did not come out as intended.

---

## M1 — Shared-strings table materialisation (the core risk)

### Materialisation happens at `load_workbook()`, proven not assumed

`ExcelReader.read()` calls `read_strings()` unconditionally, before any worksheet is
constructed, and hands the resulting `list[str]` to every `ReadOnlyWorksheet`
(`reader/excel.py:142-152`, `:228`). Measured proof, per case: immediately after
`load_workbook(..., read_only=True)` and with **zero rows iterated**,
`len(ws._shared_strings)` already equals the full unique-string count, and every element is
a `str`. `MATERIALISED_AT_LOAD: true` for all 12 cases plus both scale cases.

So `read_only=True` does NOT stream this table. It is an unconditional, full materialisation
step that completes before any per-row cap could observe it — structurally the same position
`json.loads` occupies relative to `FlattenBudget`.

### Marginal cost per unique shared string

Fixed `load_workbook` overhead (manifest/workbook/styles parsing) dominates at small N, so
the reported figure is the **slope between consecutive N at fixed string length** — the term
that actually scales with the attacker-controlled quantity. Both instruments agree to within
0.1%, which is the cross-check that these are real per-string costs.

| String length `L` | N segment | retained B/string (`tracemalloc`) | retained B/string (`sys.getsizeof`) | peak B/string (`tracemalloc`) | `sharedStrings.xml` B/string | retained amp | **peak amp** |
|---|---|---|---|---|---|---|---|
| 4 | 10k→100k | 52.96 | 52.95 | 133.39 | 20.0 | 2.65x | 6.67x |
| 4 | 100k→500k | 53.42 | 53.42 | 134.01 | 20.0 | 2.67x | **6.70x** |
| 40 | 10k→100k | 88.95 | 88.95 | 168.83 | 56.0 | 1.59x | 3.02x |
| 40 | 100k→500k | 89.42 | 89.42 | 170.07 | 56.0 | 1.60x | 3.04x |
| 400 | 10k→50k | 449.97 | 449.98 | 529.98 | 416.0 | 1.08x | 1.27x |
| 400 | 50k→100k | 448.13 | 448.13 | 528.52 | 416.0 | 1.08x | 1.27x |
| 32,767 | 200→1k | 33,050.13 | 32,817.00 | 33,044.11 | 32,783.0 | 1.008x | 1.008x |
| 32,767 | 1k→2k | 32,823.52 | 32,815.33 | 32,823.57 | 32,783.0 | 1.001x | 1.001x |

**The retained cost fits an exact closed form**: `49 + L` bytes per unique ASCII shared
string = 41 (CPython 3.12 compact-ASCII `str` header) + `L` + 8 (one `list` pointer).
Measured: L=4 → 53.4, L=40 → 89.4, L=400 → 448.1, L=32,767 → 32,823.5. This is the same
overhead class as JSON's measured ~49-80 B/string.

**Amplification is worst at the SHORTEST strings**, and monotonically decreases with `L` —
the opposite of the intuition that the 32,767-char cell ceiling is where the risk lives. At
`L`=32,767 the amplification is 1.001x (the format's own cell ceiling is effectively
self-limiting); at `L`=4 it is 6.70x on peak.

**Peak exceeds retained by a constant ~80 B per unique string** (134.0 vs 53.4 at L=4;
170.1 vs 89.4 at L=40; 528.5 vs 448.1 at L=400 — the same ~80 B in all three).
Mechanism identified in source: `reader/strings.py:read_string_table` calls `node.clear()`
on each `<si>` but never removes the emptied element from its parent, so one empty
ElementTree `Element` per unique string stays alive until the whole parse tree is dropped.

### Scale confirmation — the slope holds at the size the EXISTING zip cap admits

Fixture-shape note, stated explicitly: in these three cases the WORKSHEET is deliberately
tiny (2 rows / 4 cells, verified) while `xl/sharedStrings.xml` is huge. That isolates the
shared-strings term from any worksheet-iteration term (measured separately in M2). It is also
a reachable shape, not a contrivance — Excel retains orphaned shared strings after row
deletions, and the member is directly attacker-controlled.

| N unique | `L` | `sharedStrings.xml` bytes | zip compressed | zip governed-expanded | under 100 MiB cap? | `tracemalloc` peak | peak B/string | `tracemalloc` retained | peak/`sharedStrings.xml` | `PeakWorkingSetSize` (SEPARATE) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1,000,000 | 5 | 21,000,171 | 2,614,665 | 21,002,995 | yes | 135,422,642 B = **129.15 MiB** | 135.4 | 54,620,811 B | 6.45x | 302.9 MiB |
| 3,000,000 | 5 | 63,000,171 | 7,840,475 | 63,002,995 | yes | 403,818,014 B = **385.11 MiB** | 134.6 | 162,560,277 B | 6.41x | 866.4 MiB |
| **4,700,000** | 5 | **98,700,171** | **12,282,612** | **98,702,995** | **yes (94.1% of it)** | **634,208,005 B = 604.83 MiB** | 134.9 | 255,436,466 B = 243.60 MiB | 6.43x | **1,402.86 MiB** |

All three VERIFIED (`si_elements` = N, `distinct_t_values` = N, all `<t>` lengths = 5,
declared `uniqueCount` = N, worksheet `row_elements` = 2 / `c_elements` = 4) and all three
proved `MATERIALISED_AT_LOAD` with zero rows iterated. `sys.getsizeof` agrees with the
`tracemalloc` retained figure to within 0.07% at every scale (54.3 vs 54.4 B/string at 4.7M).

**This is the demonstration that the zip-level cap cannot see this quantity.** The
4,700,000-string case is accepted by BOTH existing caps — it compresses to 12,282,612 bytes
(under `upload_max_bytes` = 26,214,400) and expands to 98,702,995 bytes (under
`ooxml_max_decompressed_bytes` = 104,857,600) — and costs **604.83 MiB of `tracemalloc` peak
inside `load_workbook` alone, before a single row is read**, of which 243.60 MiB is still
retained afterwards. Its whole-process `PeakWorkingSetSize` (SEPARATE instrument, Windows,
NOT comparable to the Linux worker limit) was 1,402.86 MiB.

For scale: this single term is 2.5x the ENTIRE whole-path peak of the largest realistic
workbook measured in M5 (238.19 MiB, same instrument). The shared-strings table is the
dominant memory term of XLSX ingestion, and it is the one term no existing cap bounds.

Bears on: the new shared-strings cap (the `json_max_input_bytes` analogue).

---

## M2 — Per-row / per-cell streaming cost

Dense NUMERIC grid, `xl/sharedStrings.xml` empty (`si_elements` = 0, verified), declared
`<dimension>` matching the real extent exactly. `read_only=True`,
`iter_rows(values_only=True)`. All cases VERIFIED (`row_elements` and `c_elements` match the
requested grid; `rows_yielded` and `cells_yielded` match the XML).

| Grid | mode | worksheet XML bytes | `tracemalloc` peak | peak B/row | peak B/cell | `tracemalloc` retained | retained B/cell | peak / ws-XML | retained / ws-XML | `PeakWorkingSetSize` (SEPARATE) |
|---|---|---|---|---|---|---|---|---|---|---|
| 20,000 x 20 | discard | 12,142,530 | 2,091,053 | 104.55 | 5.23 | 83,487 | 0.209 | 0.172x | 0.007x | 84.4 MiB |
| 20,000 x 20 | retain | 12,142,530 | 17,405,935 | 870.30 | 43.52 | 15,427,081 | 38.57 | 1.433x | 1.270x | 84.4 MiB |
| 100,000 x 20 | discard | 61,644,792 | 8,494,846 | 84.95 | 4.25 | 83,168 | 0.042 | 0.138x | 0.001x | 272.5 MiB |
| 100,000 x 20 | retain | 61,644,792 | 85,118,244 | 851.18 | 42.56 | 76,740,139 | 38.37 | 1.381x | 1.245x | 321.8 MiB |
| 200,000 x 5 | discard | 34,622,467 | 16,511,527 | 82.56 | 16.51 | 79,195 | 0.079 | 0.477x | 0.002x | 170.1 MiB |

Separated as requested:

- **Transient per-row tuple cost** — in discard mode the caller retains nothing, and
  `tracemalloc` retained stays flat at ~80 KB regardless of row count (83,487 B at 20k rows;
  83,168 B at 100k rows). The row tuple itself is genuinely transient.
- **Retained per-cell cost** — 38.37-38.57 B/cell (`tracemalloc` retained), cross-checked by
  `sys.getsizeof` over the retained tuples (20,800,984 B for 2,000,000 cells = 10.4 B/cell of
  tuple slots; the remainder is the distinct `int` objects, 28 B each for values above
  CPython's small-int cache).

### Comparison against JSON's flat-array 5.3x — same instrument, denominators stated

JSON's 5.3x was `tracemalloc` peak against the RAW INPUT bytes of a `[0,0,0,...]` document.
XLSX has two candidate denominators and they give very different answers, so both are given:

| Denominator | XLSX dense-grid figure (`tracemalloc`) | JSON flat array (`tracemalloc`) |
|---|---|---|
| worksheet-XML (uncompressed) bytes | **1.38x** peak (retain) / 0.14x (discard) | — |
| zip-expanded bytes, whole path (M5) | **2.52x** peak | — |
| the uploaded (compressed) bytes, whole path (M5) | **22.23x** peak | 5.3x |

Against the uncompressed XML the XLSX grid amplifies far LESS than JSON (1.38x vs 5.3x),
because worksheet XML is verbose — 27.5-48.8 measured bytes of XML per cell against
~38-43 bytes of Python object. Against the UPLOADED bytes it amplifies far MORE (22.23x),
purely because the upload is deflate-compressed and JSON's was not. The zip layer, not the
object layer, is where XLSX's amplification lives.

### The per-row term is NOT O(1) in rows — worst case, discard mode

Discard mode means the caller retains nothing, so anything that grows here is **openpyxl's
own retention**. One cell per row (or none), declared dimension honest. All VERIFIED.

| Row XML variant | XML B/row | `tracemalloc` peak B/row | peak (500k rows) | **peak / ws-XML** |
|---|---|---|---|---|
| `<row r="i"><c r="Ai"><v>1</v></c></row>` | 48.6 | 81.4 | 40,696,936 B | 1.68x |
| `<row r="i"/>` (no cells) | 16.8 | 81.5 | 40,750,995 B | 4.86x (5.33x at 100k) |
| `<row r="i" ht="1"/>` | 23.8 | **389.2** | 194,579,965 B | **16.37x** (17.29x at 100k) |
| `<row r="i" ht="15" customHeight="1" s="0" customFormat="1"><c…></row>` | 96.6 | 432.3 | 216,129,797 B | 4.48x |

Two independent O(rows) terms, both identified in source and both released only when
iteration COMPLETES (hence they appear in peak, not in retained):

1. `worksheet/_reader.py:WorkSheetParser.parse()` calls `element.clear()` on each `<row>`
   but never removes it from `<sheetData>` — the same pattern as `read_string_table`. Costs
   ~81-85 B/row.
2. `worksheet/_reader.py:parse_row()` executes
   `self.row_dimensions[str(self.row_counter)] = attrs` whenever a row carries ANY attribute
   outside `{r, spans}`. Adds a further ~308 B/row, is unbounded in row count, and is
   triggered by 8 extra XML bytes (`ht="1"`). Real Excel routinely writes `ht`/`customHeight`/`s`
   on rows, so this fires on ordinary documents, not only crafted ones.

**Highest measured per-row amplification: 17.29x** of `tracemalloc` peak over worksheet-XML
bytes, at ~390-396 B/row, with the caller retaining nothing.

Bears on: the new per-row charge, and on whether that charge can be justified as
"transient" (measurably it cannot — it is O(rows) inside openpyxl).

---

## M3 — Legitimate expansion ratio (mirrors MG-1's methodology)

Instrument: **zipfile governed read** (bytes actually produced by chunked `.read()`);
`ZipInfo.file_size` never consulted — identical technique to `archive_bounds.py` and
`test_ooxml_expansion_headroom.py`. This is a byte-size property of the container, so
`tracemalloc` is not involved.

Two producer classes are labelled separately because openpyxl cannot emit shared strings:

| Producer | Profile | compressed | governed-expanded | **ratio** | shared strings? | headroom under 100 MiB |
|---|---|---|---|---|---|---|
| openpyxl-written | categorical 100k x 8, cardinality 50 | 3,202,044 | 66,016,984 | **20.6x** | no (inlineStr) | 1.6x |
| openpyxl-written | repeated single number 200k x 20 | 7,893,440 | **134,083,246** | 17.0x | no | **0.8x (EXCEEDS the cap)** |
| openpyxl-written | mixed realistic 100k x 12, cardinality 200 | 5,125,632 | 58,617,392 | 11.4x | no | 1.8x |
| openpyxl-written | distinct prose 60k x 3 | 1,243,107 | 16,073,932 | 12.9x | no | 6.5x |
| hand-authored | sharedStrings categorical 100k x 8, cardinality 50 | 2,587,349 | 28,245,305 | 10.9x | yes | 3.7x |
| hand-authored | sharedStrings single value 100k x 20 | 3,838,222 | 65,869,662 | 17.2x | yes | 1.6x |
| hand-authored | repeated number 200k x 20 | 7,621,519 | **110,069,643** | 14.4x | yes | **1.0x (EXCEEDS the cap)** |

**Answer to the open question — on RATIO grounds, XLSX can share DOCX's cap.** The worst
producer-realistic XLSX ratio measured is **20.6x**, well under DOCX's measured 46.4x. No
realistic XLSX profile came close to the DOCX figure.

### But a format-legal XLSX reaches 364.5x, and that is fine

Hunting the maximum rather than sampling realistic shapes:

| Profile | compressed | governed-expanded | **ratio** | openpyxl reads it? |
|---|---|---|---|---|
| wide-repeat 16,384 cols x 200 rows, cardinality 1 | 8,945,050 | 102,949,086 | 11.5x | yes |
| wide-repeat 16,384 cols x 1,000 rows | 44,879,009 | 521,828,672 | 11.6x | yes |
| **no-cell-ref 2,000 x 2,000 (`r` omitted on `<c>`)** | 233,802 | 84,041,760 | **359.5x** | yes |
| **no-cell-ref 10,000 x 1,000 (`r` omitted on `<c>`)** | 576,742 | 210,201,762 | **364.5x** | yes |
| empty-rows 1,000,000 | 2,467,086 | 16,891,745 | 6.8x | yes |

The `r` attribute on `<c>` is OPTIONAL in ECMA-376, and openpyxl reads such a sheet
correctly (verified: 1,000 values per row, all `'Yes'`). Removing it removes the only
per-cell varying bytes, so deflate's ratio explodes.

This does **not** threaten the existing bound, and is in fact a direct confirmation of its
design: `ooxml_max_decompressed_bytes` is a **flat byte cap, not a ratio** — precisely
because, as `archive_bounds.py`'s own comment puts it, "a ratio cap is arithmetically
dilutable". A ratio-based cap would have been defeated by this shape at 364.5x.

### The binding constraint is ABSOLUTE bytes, and 100 MiB is tight for XLSX

Measured worksheet-XML cost per cell, across shapes:

| Shape | cells | worksheet XML bytes | **bytes per cell** |
|---|---|---|---|
| hand-authored repeated number 200k x 20 | 4,000,000 | 110,066,992 | 27.5 |
| dense numeric 100k x 20 (5-digit values) | 2,000,000 | 61,644,792 | 30.8 |
| M5 realistic 100k x 12 (string/number/bool) | 1,200,012 | 40,506,212 | 33.8 |
| hand-authored sharedStrings categorical 100k x 8 | 800,000 | 28,240,252 | 35.3 |
| openpyxl-written mixed realistic 100k x 12 | 1,200,012 | 58,601,228 | 48.8 |

At 27.5-48.8 B/cell, the 100 MiB cap admits only roughly **2.1M-3.8M cells**. Three measured
profiles already EXCEED it:

| Profile | producer | compressed | governed-expanded | verdict at 100 MiB |
|---|---|---|---|---|
| repeated number 200k x 20 (4,000,000 cells) | hand-authored | 7,621,519 | 110,069,643 | REJECTED |
| repeated single number 200k x 20 | openpyxl-written | 7,893,440 | 134,083,246 | REJECTED |
| wide-repeat 16,384 cols x 1,000 rows | hand-authored | 44,879,009 | 521,828,672 | REJECTED |

Each compresses to well under `upload_max_bytes` (26,214,400), so each would pass the upload
gate and then be rejected by the decompression bound.

So the question the design phase actually faces is not "is 46.4x enough headroom" but "is
~2-4M cells the intended maximum spreadsheet size". At the measured realistic ratios
(8.64x-20.6x), a 26,214,400-byte upload expands to roughly **226 MB-540 MB** — 2.2x to 5.2x
over the 100 MiB cap. `upload_max_bytes` and `ooxml_max_decompressed_bytes` are therefore
inconsistent for XLSX in a way they are not for DOCX, whose measured worst case was only
3.11 MiB absolute.

Bears on: whether XLSX reuses `ooxml_max_decompressed_bytes` (100 MiB) or needs its own value.

---

## M4 — Sparse-vs-dense and the lying `<dimension>`

Fixture: `<dimension ref="A1:XFD1048576"/>` declared while the sheet holds only a handful of
real cells. The lie is VERIFIED present in the unzipped worksheet XML
(`declared_dimension` == `A1:XFD1048576`), alongside the verified real
`row_elements`/`c_elements` counts.

### (b) The declared values ARE reported — confirms "never trust them"

Measured on the 3-real-row fixture (401 bytes of worksheet XML, 6 real cells):

| Accessor | Reported |
|---|---|
| `ws.max_row` | **1,048,576** |
| `ws.max_column` | **16,384** |
| `ws.min_row` / `ws.min_column` | 1 / 1 |
| `ws.calculate_dimension()` | **"A1:XFD1048576"** |
| `hasattr(ws, "dimensions")` | **False** |

**Correction to the exploration's accessor list**: `ReadOnlyWorksheet` has **no
`.dimensions` property at all** — reading it raises `AttributeError`. The reachable (and
therefore forbidden) accessors are `max_row`, `max_column`, `min_row`, `min_column`, and
`calculate_dimension()`. The requirement is sound; one of the named accessors does not exist.

### (a) The exploration's assertion is HALF RIGHT — rows no, columns YES

| Claim | Verdict | Evidence |
|---|---|---|
| declared ROW count is not materialised | **CONFIRMED** | 3 real rows → 3 rows yielded, not 1,048,576 (`ROWS_YIELDED_EQUALS_DECLARED_ROWS: false`) |
| declared range is not materialised | **PARTIALLY REFUTED** | every yielded row is padded to the declared width of **16,384** values (`row_widths_observed: [16384]`) |

| real rows | mode | worksheet XML bytes | real cells | values yielded | **value amp** | `tracemalloc` peak | **peak / ws-XML** | `PeakWorkingSetSize` (SEPARATE) |
|---|---|---|---|---|---|---|---|---|
| 3 | discard | 401 | 6 | 49,152 | 8,192x | 555,634 B | **1,385.6x** | 37.7 MiB |
| 3 | retain | 401 | 6 | 49,152 | 8,192x | 686,643 B | 1,712.3x | 37.6 MiB |
| 1,000 | discard | 74,772 | 2,000 | 16,384,000 | 8,192x | 1,047,848 B | 14.0x | 38.1 MiB |
| 2,000 | retain | 153,772 | 4,000 | 32,768,000 | 8,192x | **262,861,554 B = 250.7 MiB** | **1,709.4x** | 299.0 MiB |

Mechanism, in source: `worksheet/_read_only.py:_get_row` computes
`max_col = max_col or self.max_column` — where `self.max_column` came from the declared
`<dimension>` — then `new_row = [None] * row_width; return tuple(new_row)`. The declared
column count therefore sizes EVERY emitted row tuple, at 8 bytes per declared column
(131,112 bytes per row at XFD). A single row alone costs 131 KB.

So: streaming protects against the declared ROW count but not the declared COLUMN count. Any
per-cell charge must be levied on `len(row)` (values ACTUALLY EMITTED), not on the real cells
present in the XML, or the column half of the lie goes uncharged.

### Two mitigations, measured (evidence, not a recommendation)

Same lying fixture, 2,000 real rows, rows RETAINED:

| Strategy | `max_row`/`max_column` after | row width emitted | values yielded | value amp | `tracemalloc` peak | vs baseline |
|---|---|---|---|---|---|---|
| baseline `iter_rows(values_only=True)` | 1048576 / 16384 | 16,384 | 32,768,000 | 8,192x | 262,861,656 B | — |
| `iter_rows(values_only=True, max_col=8)` | 1048576 / 16384 | 8 | 16,000 | 4.0x | 827,609 B | **317x lower** |
| `ws.reset_dimensions()` then `iter_rows()` | **None / None** | 2 | 4,000 | **1.0x** | 741,407 B | **355x lower** |

`reset_dimensions()` sets both to `None`, after which `_get_row` falls back to the row's own
last real column — amplification drops to exactly 1.0x (the real cell count).

### M4c — the row-index GAP: a separate vector the exploration did not enumerate

`_cells_by_row` contains a gap-fill loop
(`for _ in range(counter, idx): counter += 1; yield empty_row`) driven by the `r` attribute
of the next row element present in the XML — **not** by `<dimension>`, so it survives
`reset_dimensions()`.

Fixture: exactly TWO `<row>` elements, `r="1"` and `r="1048576"`, 8 declared columns,
496 bytes of worksheet XML. VERIFIED: `row_elements` = 2, `c_elements` = 9.

| mode | rows yielded | **row amp vs 2 XML rows** | values yielded | distinct row-tuple identities | projection lines | projection output bytes | `tracemalloc` peak | **peak / ws-XML** |
|---|---|---|---|---|---|---|---|---|
| discard | 1,048,576 | 524,288x | 8,388,608 | **2** | — | — | 75,202 B | 151.6x |
| retain | 1,048,576 | 524,288x | 8,388,608 | **3** | — | — | 8,481,910 B | 17,100.6x |
| project (C1, skips `None`) | 1,048,576 | 524,288x | 8,388,600 | — | **1** | **9** | 75,247 B | 151.7x |
| project_all (C3-like, one line per row) | 1,048,576 | 524,288x | 8,388,600 | — | **1,048,575** | **7,340,028** | **58,815,278 B = 56.09 MiB** | **118,579x** |

The distinct-identity count of 2-3 is the proof that the synthesised empty rows are the SAME
tuple object yielded repeatedly, so **retained memory does not scale with the gap** — the
vector is not a retained-memory amplifier.

**But the projection convention decides whether it is an output amplifier, and the gap is
enormous:** 496 bytes of worksheet XML produce 9 output bytes under a C1 projection that
skips `None` values and empty rows, and **7,340,028 output bytes with a 56.09 MiB
`tracemalloc` peak (118,579x)** under a C3-style one-line-per-row passthrough. This is
measured evidence bearing directly on the C1-vs-C3 product decision, independent of the
chunk-boundary argument already in the exploration.

---

## M5 — The full projection path, end to end

Excel-shaped hand-authored fixture: real `xl/sharedStrings.xml` (212 entries: 12 header
labels + 200 categorical values, VERIFIED), a header row, and a string/number/bool cell mix.
Path: governed zip read → `load_workbook(read_only=True)` → `iter_rows(values_only=True)` →
C1 row-oriented projection (one line per row, header repeated, `" | "`-joined, terminal
period) → `"\n".join(lines)`.

Sample output line:
`column_0: 25 | column_1: false | column_2: Regional Distribution Centre 0005 | column_3: 28 | …`

All three cases VERIFIED (`row_elements` = rows+1, `c_elements` = (rows+1)x12,
`si_elements` = 212, `LINES_MATCH_DATA_ROWS: true`).

| | 50,000 x 12 | 100,000 x 12 | **240,000 x 12 (AT the zip cap)** |
|---|---|---|---|
| cells | 600,012 | 1,200,012 | 2,880,012 |
| zip compressed bytes | 2,336,898 | 4,678,297 | 11,233,337 |
| zip governed-expanded bytes | 20,193,970 | 40,518,957 | **99,315,522** |
| expansion ratio | 8.64x | 8.66x | 8.84x |
| headroom under 100 MiB cap | 5.19x | 2.59x | **1.06x** |
| C1 output bytes | 16,512,999 | 33,025,959 | 79,328,924 |
| output bytes per line | 330.3 | 330.3 | 330.5 |
| **`tracemalloc` stage 1 — governed zip read peak** | 369,982 | 369,982 | 370,225 |
| **`tracemalloc` stage 2 — `load_workbook` peak** | 531,799 | 532,537 | 531,639 |
| `tracemalloc` stage 2 retained | 509,971 | 510,709 | 509,764 |
| **`tracemalloc` stage 3-4 — iter + build lines peak** | 23,367,183 | 46,265,372 | 110,775,911 |
| `tracemalloc` stage 3-4 retained | 19,037,746 | 37,907,468 | 91,063,067 |
| **`tracemalloc` stage 5 — `"\n".join` peak** | 16,513,104 | 33,026,064 | 79,329,029 |
| **`tracemalloc` WHOLE-PATH peak** | 52,100,485 B = **49.69 MiB** | 103,995,387 B = **99.18 MiB** | **249,757,161 B = 238.19 MiB** |
| whole-path peak / compressed input | 22.29x | 22.23x | **22.23x** |
| whole-path peak / zip-expanded | 2.580x | 2.567x | **2.515x** |
| whole-path peak / output bytes | 3.155x | 3.149x | **3.148x** |
| whole-path peak per data row | 1,042.0 B | 1,040.0 B | 1,040.7 B |
| whole-path peak per cell | 86.83 B | 86.66 B | 86.72 B |
| `PeakWorkingSetSize` (SEPARATE instrument) | 112.79 MiB | 183.79 MiB | **392.11 MiB** |

The three cases are linear to within 0.6% on every per-row and per-cell figure, which is what
makes the at-cap row trustworthy rather than an extrapolation.

**The single most load-bearing number for the design phase**: a realistic XLSX sized to sit
just under the EXISTING `ooxml_max_decompressed_bytes` (99,315,522 of 104,857,600 bytes,
1.06x headroom) costs **249,757,161 bytes = 238.19 MiB of `tracemalloc` peak** on the full C1
projection path, and **392.11 MiB of Windows `PeakWorkingSetSize`** (separate instrument, not
comparable to the tracemalloc figure and NOT measured on the Linux deployment target).

For orientation only, and with the denominator named: 238.19 MiB `tracemalloc` sits under the
JSON design's 300 MiB declared ceiling — but that ceiling was derived for JSON's own shapes,
and this measurement pass does not propose reusing it.

Note that `load_workbook` is only 531,639 B here — this fixture's shared table is tiny (212
entries), and M1 is where that term is exercised. Stages 3-5 dominate.

### M5b — where the whole-path peak actually comes from

The staged figures do not obviously sum to the whole-path peak, so rather than assert a
mechanism, `tracemalloc.get_traced_memory()` was sampled at named points inside ONE traced
window (100,000 rows x 12, fixture VERIFIED):

| Point | current | running peak |
|---|---|---|
| window opened | 0 | 0 |
| after `load_workbook` | 511,136 B (0.49 MiB) | 536,052 B (0.51 MiB) |
| after header row | 970,238 B (0.93 MiB) | 973,817 B (0.93 MiB) |
| after all lines built (iterator still alive) | 37,945,910 B (36.19 MiB) | 46,303,934 B (44.16 MiB) |
| after dropping the row iterator + `gc` | 37,867,398 B (36.11 MiB) | 46,303,934 B (44.16 MiB) |
| after `"\n".join` (`lines` list still alive) | 70,893,754 B (67.61 MiB) | 70,893,754 B (67.61 MiB) |
| **after `.encode("utf-8")` of the joined text** | 70,894,022 B (67.61 MiB) | **103,920,014 B (99.11 MiB)** |
| after dropping `lines` + `gc` | 33,067,262 B (31.54 MiB) | 103,920,014 B (99.11 MiB) |

**The peak is a THREE-way coexistence, and the third term is the UTF-8 encode, not the join**:
the rendered-lines list (36.19 MiB) + the joined `str` (31.5 MiB) + the `bytes` produced by
encoding it (31.5 MiB) = 99.2 MiB, matching the observed 99.11 MiB.

This carries a caveat the design phase must apply when using the whole-path figures above:
**they include one `.encode("utf-8")` of the ENTIRE output string.** Measured at the same
point without that encode, the peak is 70,893,754 B (67.61 MiB) rather than 103,920,014 B
(99.11 MiB) — so the peak/output-bytes ratio is **2.05x without the whole-output encode and
3.15x with it**. A `Parser.parse()` that returns `str` and never encodes the whole output at
once pays only the first two terms. Note that `json_bounds.FlattenBudget.charge_output`
already encodes each LINE individually and never the joined whole — a shape that, measurably,
avoids this third term entirely.

---

## Which measurement bears on which cap

Stated as mapping only — the derivation is the design phase's job.

| Measured quantity | Value (instrument) | Bears on |
|---|---|---|
| retained per unique shared string | `49 + L` B (`tracemalloc`, confirmed by `sys.getsizeof`) | the shared-strings cap (`json_max_input_bytes` analogue) |
| peak per unique shared string | `~129 + L` B (`tracemalloc`) | same |
| worst shared-strings amplification | 6.70x peak vs `sharedStrings.xml` bytes at L=4 (`tracemalloc`) | same |
| **shared-strings peak admitted by TODAY's caps** | **604.83 MiB at 4.7M strings, 98.7 MB of `sharedStrings.xml` (`tracemalloc`)** | whether the zip cap alone suffices (measurably it does not) |
| shared-strings term still RETAINED after load | 243.60 MiB at 4.7M strings (`tracemalloc`, and `sys.getsizeof`) | the live-memory floor for the rest of the parse |
| worst per-row peak | 389-396 B/row, 17.29x vs worksheet XML (`tracemalloc`, discard mode) | the per-row charge |
| retained per cell | 38.4 B (`tracemalloc`) | the per-cell charge |
| declared-column padding | 8 B per declared column per emitted row; 8,192x value amp at XFD (`tracemalloc`) | why the per-cell charge must use `len(row)` |
| worst producer-realistic expansion ratio | 20.6x (governed zip read) | XLSX vs DOCX 100 MiB cap reuse |
| worksheet XML bytes per cell | 27.5-48.8 B (governed zip read) | how many cells 100 MiB admits (~2.1M-3.8M) |
| legitimate 4M-cell sheet | 110,069,643 B expanded — EXCEEDS the cap (governed zip read) | whether XLSX needs its own decompression cap |
| C1 output bytes per row | 330.3-330.5 B (byte count) | the output-bytes cap |
| whole-path peak at the zip cap | 238.19 MiB (`tracemalloc`, includes one whole-output UTF-8 encode) | the overall declared ceiling |
| whole-path peak / output bytes | 3.15x with the whole-output encode, **2.05x without it** (`tracemalloc`) | relating an output cap to a memory ceiling |
| the three coexisting output terms | lines list + joined `str` + encoded `bytes` (`tracemalloc`, M5b) | whether to charge per line (as `json_bounds` does) or per joined whole |
| C3-vs-C1 on a row-gap sheet | 56.09 MiB vs 0.07 MiB peak from 496 B (`tracemalloc`) | the text-projection product decision |

---

## NOT MEASURED

Reported honestly rather than filled with an estimate, an analogy, or a documented-behaviour
claim dressed as a measurement.

1. **Merged cells (`<mergeCells>`) cost** — NOT MEASURED. Outside the five requested items;
   no fixture with merged ranges was built, so the exploration's "low risk, a handful of
   integers per entry" claim remains unverified here.
2. **`data_only=True` vs `data_only=False`** — NOT MEASURED, in either memory or the
   silent-`None` data-loss behaviour. All fixtures hold literal values, no `<f>` formula
   elements. The exploration's silent-data-loss risk is neither confirmed nor refuted here.
3. **Multi-worksheet workbooks** — NOT MEASURED. Every fixture is single-sheet. The
   shared-strings table is workbook-global so M1 covers it once, but the per-sheet parser
   overhead multiplied across N sheets, and its interaction with `ooxml_max_members`, were
   not measured.
4. **A real third-party XLSX corpus** — NOT MEASURED. No Excel- or LibreOffice-produced
   `.xlsx` file exists in the repo, and none was available in this environment. Every profile
   is synthetic (openpyxl-written or hand-authored), which is the same limitation MG-1 has for
   DOCX, but it means "worst producer-realistic ratio 20.6x" is a statement about constructed
   profiles, not about documents observed in the wild.
5. **Date/`datetime` cell allocation cost** — NOT MEASURED. openpyxl converts
   number-formatted date cells to `datetime`/`date` objects; the M3 profiles that contained
   dates were measured only for container bytes, and the M5 fixture deliberately used
   string/number/bool. The per-cell allocation cost of date conversion is unknown here.
6. **`rich_text=True` / `read_rich_text` path** — NOT MEASURED. It builds `CellRichText`
   objects instead of `str` and its cost is certainly different, but it was not exercised.
7. **Styles-heavy workbooks** — NOT MEASURED. `xl/styles.xml` was minimal in every
   hand-authored fixture. A workbook with thousands of `numFmt`/`xf` entries was not measured.
8. **Untraced wall-clock timings** — NOT MEASURED. Every timing recorded here was taken with
   `tracemalloc` ACTIVE, which inflates wall clock substantially (the JSON design measured
   ~10x). For the record, the TRACED timings were: M5 whole path 63.78 s at 100,000 rows and
   157.85 s at 240,000 rows; M1 `load_workbook` 65.78 s at 1M strings, 203.17 s at 3M, and
   354.66 s at 4.7M. **None of these is a production timing** and none should be used as a
   time budget — the untraced cost is very likely an order of magnitude lower, but that was
   not measured. Deliberately no timing assertion is offered here, matching the separation
   `test_json_memory_ceiling.py` and `test_json_time_ceiling.py` already enforce.
9. **Linux `VmHWM`** — NOT MEASURED. The deployment target is a Linux worker container, but
   these measurements ran on Windows 11; the whole-process figures are Windows
   `PeakWorkingSetSize`. Cross-OS allocator and fragmentation behaviour differs, so the
   `PeakWorkingSetSize` numbers must NOT be compared against the existing 851.3 MiB / 440.9 MiB
   `VmHWM` figures in this repo, nor against the 1536Mi worker limit.
10. **`lxml`-backed openpyxl** — NOT MEASURED. `lxml` is not installed, so `iterparse`
    resolved to the stdlib. Two of the O(N) retention terms measured (M1's ~80 B/string and
    M2b's ~81-85 B/row) are stdlib-ElementTree properties and would need re-measurement under
    `lxml`.
11. **Shared strings with `L` between 5 and 40, and non-ASCII strings** — NOT MEASURED. The
    closed form `49 + L` was fitted from L = 4, 40, 400 and 32,767 and holds exactly at all
    four, but it is an ASCII-only form: CPython uses 1 byte per character only for compact
    ASCII `str`. A table of non-Latin text (2 or 4 bytes per character internally, and more
    UTF-8 bytes in the XML too) was not measured, and its amplification ratio could differ in
    either direction.
12. **Whether the 6.43x shared-strings peak ratio holds for a sheet that ALSO iterates many
    rows** — NOT MEASURED as a single combined worst case. M1 (huge table, 2-row sheet) and
    M2/M5 (tiny table, many rows) were each measured in isolation, deliberately, to attribute
    the terms. A fixture maximising BOTH at once was not built, so whether the two peaks are
    additive or overlap in time is unknown here. This matters for a declared ceiling: the JSON
    design explicitly reasoned that its four worst-case shapes were per-shape maxima and never
    a single-request sum, and no equivalent argument is established for XLSX by this pass.

---

## Reproduction

Scripts and fixtures live in the session scratchpad (not committed):
`fixtures.py`, `xlsxbuild.py` (hand-authored package builder), `verify.py` (independent
shape verification), `instrument.py` (the three instruments), `m1_shared_strings.py`,
`run_m1.py`, `m1_scale.py`, `m2_streaming.py`, `m2b_rows.py`, `m3_expansion.py`,
`m3b_maxratio.py`, `m4_lying_dimension.py`, `m4b_mitigations.py`, `m4c_row_gap.py`,
`m5_projection.py`, `m5b_peak_decomp.py`.

Should the design phase want any of these as a permanent CI gate — the role MG-1 plays for
DOCX — the M3 governed-read profile table and the M5 whole-path ceiling are the two that
port most directly, since both re-measure live rather than asserting a copied number.

---
---

# APPENDIX — M6: ADDITIVITY of the shared-strings peak and the row-iteration peak

> **Added by a later measurement pass.** Nothing above this line was modified: the original
> content is cited by `design.md`'s derivations and referenced elsewhere by `file:line`.
>
> **What this closes**: §NOT MEASURED item 12 ("whether the two peaks are additive or overlap in
> time is unknown here"), and therefore `design.md` Open Question **OQ-2** and the LOAD-BEARING
> ASSUMPTION call-out in **§D5**. The experiment run is the one **§D6** specifies.
>
> Like the rest of this document, this appendix **makes no cap recommendation**. It reports the
> measured coefficient and states which of D6's two named branches the evidence selects. The
> re-derivation is the design phase's job.

## Environment — unchanged from the original pass, re-verified in-process

| Item | Value |
|---|---|
| `openpyxl` | **3.1.5** (re-read from the installed package at run time, recorded in every result JSON) |
| `et_xmlfile` | 2.0.0 |
| XML backend | CPython stdlib `xml.etree.ElementTree` (`openpyxl.xml.functions.iterparse.__module__` asserted; `lxml` NOT installed) |
| Python | CPython **3.12.10** (64-bit) |
| OS | Windows 11 x64 |
| Isolation | the SAME throwaway venv in the session scratchpad as the original pass; `apps/backend/pyproject.toml` and `uv.lock` untouched |

Instrument discipline is unchanged: **every derived number below is `tracemalloc`**. Windows
`PeakWorkingSetSize` is recorded once per run, labelled SEPARATE, and enters no ratio.
`gc.collect()` runs before `tracemalloc.start()`; each fixture is built, written to disk, and read
back into `raw` **before** the traced window opens, so fixture I/O is never attributed to a
measured stage. Each case ran in a FRESH subprocess.

## Why a single scalar could not have answered this, and what was done instead

A single `tracemalloc.get_traced_memory()` at the end of the path returns one number that is
equally consistent with a SUM and with a MAX of the two terms. Two things were therefore done:

1. **Peak sampled over time** inside ONE traced window — at window open, immediately after
   `load_workbook` returns **with zero rows iterated**, every 10,000 iterated rows, at end of
   iteration, and after the join — so the SHAPE of the curve carries the answer.
2. **A matched ablation pair**, because "the iteration term" needs an independent value to test
   the two models against.

### The fixture pair — one worksheet, two shared tables, BYTE-IDENTICAL sheets

D6 asks for a single fixture maximising BOTH terms at once. Two packages were built whose
`xl/worksheets/sheet1.xml` member is **byte-identical** (proven by SHA-256) and whose
`xl/sharedStrings.xml` member is the ONLY difference:

| Package | `xl/sharedStrings.xml` | worksheet |
|---|---|---|
| **FULL** — the D6 fixture | 314,564 unique 4-char ASCII strings, **6,291,449 B** (7 bytes under `xlsx_max_shared_strings_bytes` = 6,291,456; L=4 is M1's worst amplification point) | 200,000 rows x 12 cells, every row carrying `ht="1"` (M2b's 432.3 B/row retention vector) |
| **CONTROL** — the ablation | the same table truncated to **200** entries, 4,163 B | **the same bytes** (SHA-256 `42dddff8...`) |

Since the worksheet is identical, the **only** term that differs between the two runs is Term 1.

Hand-authored per §D10 — openpyxl 3.1.5 still cannot author either package, because it never
writes `xl/sharedStrings.xml` (it emits `t="inlineStr"`). Re-confirmed in this pass: the
shared-strings part is resolved by openpyxl through the **content-type manifest**
(`ExcelReader.read_strings` -> `self.package.find(SHARED_STRINGS)` -> `ct.PartName[1:]`), i.e.
`[Content_Types].xml`, **not** through `xl/_rels/workbook.xml.rels` and **not** through the
literal `xl/sharedStrings.xml` path. That is a direct observation bearing on **§D7** and is
recorded here as such; it is a source reading of the installed 3.1.5, not a measurement.

**Why cell references are confined to the first 200 table entries in both packages**: it is the
only way to hold the worksheet byte-identical while varying the table size. The unreferenced
entries are **orphaned** shared strings — a shape this document already records as reachable
("Excel retains orphaned shared strings after row deletions", M1) — and orphaning is measurably
irrelevant to the term being isolated (proven in M6d below).

### Fixture-shape VERIFICATION — unzip and count, never trust the builder

Both packages were re-opened as plain zips and counted before any measurement was trusted:

| Check | FULL | CONTROL |
|---|---|---|
| `si_elements` | **314,564** | **200** |
| `distinct_t_values` | 314,564 | 200 |
| set of `<t>` lengths | `[4]` | `[4]` |
| declared `uniqueCount` | 314,564 | 200 |
| `sharedStrings.xml` bytes | **6,291,449** (<= the 6,291,456 cap) | 4,163 |
| `row_elements` | **200,000** | 200,000 |
| `c_elements` | **2,400,000** | 2,400,000 |
| rows carrying `ht="1"` | **200,000** | 200,000 |
| declared `<dimension>` | `A1:L200000` | `A1:L200000` |
| worksheet SHA-256 | `42dddff8309ae124...` | `42dddff8309ae124...` **(identical)** |
| worksheet bytes | 87,035,832 | 87,035,832 |
| `VERIFIED` | **true** | **true** |
| `MATERIALISED_AT_LOAD` (`len(ws._shared_strings)` with zero rows iterated) | **314,564** | 200 |

Container figures, **governed zip read** instrument (bytes actually produced by chunked `.read()`;
`ZipInfo.file_size` never consulted):

| Package | compressed | governed-expanded | members | shared-strings member |
|---|---|---|---|---|
| FULL | **9,018,957** | **93,329,773** | 7 | 6,291,449 |
| CONTROL | 8,195,599 | 87,042,487 | 7 | 4,163 |

**The FULL fixture is an ADMISSIBLE workbook under every cap `design.md` §D4 proposes**:
9,018,957 <= `xlsx_max_upload_bytes` (10,485,760); 93,329,773 <= `xlsx_max_decompressed_bytes`
(167,772,160); 6,291,449 <= `xlsx_max_shared_strings_bytes` (6,291,456); 200,000 iterated rows
== `xlsx_max_rows`; 2,400,000 cells <= `xlsx_max_cells`. It is not a contrivance placed outside
the bounds — it is the at-cap corner the ceiling is supposed to survive.

---

## M6a — Term 1 in isolation (`load_workbook` only, no iteration)

Both packages loaded and then measured with **zero rows iterated**.

| | FULL | CONTROL |
|---|---|---|
| `tracemalloc` peak after load | **42,438,229 B = 40.47 MiB** | 543,122 B = 0.52 MiB |
| `tracemalloc` current after load (retained) | **17,296,615 B = 16.50 MiB** | 518,103 B |
| peak / `sharedStrings.xml` bytes | **6.745x** | — |
| (retained − CONTROL's fixed overhead) / `sharedStrings.xml` bytes | **2.667x** | — |
| peak − retained (the transient) | **25,141,614 B = 23.98 MiB** | 25,019 B |
| transient per unique string | **79.9 B** | — |
| traced seconds | 8.8 | 0.0 |
| `PeakWorkingSetSize` (SEPARATE) | 136.53 MiB | 45.87 MiB |

**Both of M1's slopes reproduce at the cap size**, on a fixture built independently of M1's:
the peak amplification is **6.745x** where M1 measured 6.70x at L=4 (0.7% apart), and the retained
amplification is **2.667x** where M1's `49 + L` closed form predicts 53.4/20 = **2.67x** (exact).
CONTROL's 518,103 B is the fixed `load_workbook` overhead, consistent with M5's 531,639 B.

**The decisive observation is already visible here**: at the instant `load_workbook` returns —
before any row can possibly have been iterated — `current` is 16.50 MiB while the running peak
was 40.47 MiB. The **~80 B/string transient is already gone**. This matches the source: the
emptied `<si>` `Element` objects M1 identified live in the ElementTree parse tree that is a
FUNCTION-LOCAL of `reader/strings.py:read_string_table`; that function returns only the
`list[str]`, and `reader/excel.py:read_strings` stores only that list in `self.shared_strings`.
The transient therefore **cannot** survive `load_workbook`'s return, and iteration begins after
that return.

## M6b — the combined path, peak SAMPLED OVER TIME (the core evidence)

FULL package, full C1 path: `load_workbook(read_only=True, data_only=True)` ->
`iter_rows(values_only=True)` -> header row -> per-row `" | "`-joined projection with terminal
period, `None` skipped -> newline join. 199,999 lines, 30,999,844 output bytes. Fixture VERIFIED as
above. One traced window; `tracemalloc` throughout.

| Point | `current` | running `peak` |
|---|---|---|
| window opened | 64 B | 64 B |
| **after `load_workbook`, ZERO rows iterated** | 17,297,311 B (**16.50 MiB**) | 42,438,234 B (**40.47 MiB**) |
| after header row | 17,335,931 B (16.53 MiB) | 42,438,234 B (40.47 MiB) |
| iterating, rows = 10,000 | 22,988,386 B (21.92 MiB) | 42,438,234 B (**40.47 MiB — still FLAT**) |
| iterating, rows = 50,000 | 47,022,521 B (44.84 MiB) | 47,148,010 B (44.96 MiB — **first crossing**) |
| iterating, rows = 100,000 | 76,991,091 B (73.42 MiB) | 76,998,166 B (73.43 MiB) |
| iterating, rows = 150,000 | 105,205,960 B (100.33 MiB) | 105,228,599 B (100.35 MiB) |
| iterating, rows = 190,000 | 131,526,015 B (125.43 MiB) | 131,565,928 B (125.47 MiB) |
| **end of iteration (iterator still alive)** | 57,524,903 B (54.86 MiB) | **136,982,224 B (130.64 MiB) — the PEAK** |
| after dropping the row iterator + `gc` | 57,451,203 B (54.79 MiB) | 136,982,224 B (130.64 MiB) |
| after the newline join (`lines` still alive) | 88,451,476 B (84.35 MiB) | 136,982,224 B (130.64 MiB) |
| after dropping `lines` + `gc` | 16,827,942 B (16.05 MiB) | 136,982,224 B (130.64 MiB) |

Traced 89.4 s. `PeakWorkingSetSize` (SEPARATE instrument, Windows, NOT comparable to the Linux
worker limit): **345.99 MiB**.

**The flat plateau is the answer, and it is visible rather than inferred.** The running peak sits
unchanged at 40.47 MiB from `load_workbook`'s return all the way through 10,000 iterated rows, and
is not exceeded until somewhere between rows 10,000 and 50,000 — by which point `current` has
climbed roughly 24 MiB **from the 16.50 MiB retained baseline, not from the 40.47 MiB load peak**.
Had the two terms coexisted, the peak would have risen above 40.47 MiB from the first rows.

**Composition of the peak at the moment it occurred** (end of iteration), each term taken from an
adjacent sample delta rather than asserted:

| Term alive at the peak | Bytes | How obtained |
|---|---|---|
| shared-strings table, RETAINED | 17,297,311 | `current` after load; still 16,827,942 after `lines` is dropped |
| openpyxl per-row retention (`row_dimensions` + emptied `<row>` Elements) | **79,457,321** = **397.3 B/row** | peak − `current` at end of iteration; released the instant iteration completes |
| rendered `lines` list (199,999 `str` + list slots) | 40,227,592 | `current` at end of iteration − shared retained |
| **Total** | **136,982,224** | == the measured peak |

The 397.3 B/row openpyxl retention independently reproduces M2b's 389-396 B/row for the `ht`
variant, on a different fixture, and shows the 432.3 B/row figure `design.md` §D4 used is
conservative by ~9%.

## M6c — the discrimination, and the VERDICT

`iteration_increment` is measured on CONTROL — byte-identical worksheet, 200-entry table — as
`final_peak − current_after_load` = 120,235,693 − 518,710 = **119,716,983 B (598.58 B/row)**.

| Model | Prediction for the FULL run | Bytes | MiB |
|---|---|---|---|
| **ADDITIVE** (D5's assumption) | `peak_after_load_FULL + iteration_increment` | 162,155,217 | 154.64 |
| **DISJOINT** (D6's alternative) | `current_after_load_FULL + iteration_increment` | 137,014,294 | 130.67 |
| | **MEASURED** | **136,982,224** | **130.64** |

| | vs DISJOINT | vs ADDITIVE |
|---|---|---|
| error | **−32,070 B** | −25,172,993 B |
| error % | **−0.02%** | **−15.52%** |

The two models are separated by 25,140,923 B — exactly the transient — so the experiment has ample
resolution. Overlap fraction
`f = (measured − DISJOINT) / (ADDITIVE − DISJOINT)` = **−0.0013**, i.e. **0.00 within noise**;
the measurement lands 0.02% *below* the disjoint prediction, not between the two models.

### VERDICT: **DISJOINT** — not additive, and not partially additive

The shared-strings materialisation transient and the row/column iteration peak **do not coexist in
time**. The transient is released inside `load_workbook`, before `iter_rows` can be called. What
survives into the iteration window is only the **retained** table, at a measured **2.667x** of
`sharedStrings.xml` bytes.

The correct ceiling shape is therefore a **MAX over two branches**, not a sum of both:

```
ceiling >= max( 6.745 x S ,  2.667 x S + <iteration terms> )
```

Measured at the caps, the second branch (130.64 MiB) dominates the first (40.47 MiB) by 3.2x, so
the MAX resolves to the second branch — but the `6.745 x S` floor is a real branch and must not
simply be deleted, only out-weighed. (It would dominate for a workbook with a large table and few
rows: M1's 4.7M-string, 2-row shape is exactly that case.)

## M6d — robustness: does REFERENCED distinctness change the iteration term?

The ablation holds the worksheet byte-identical by citing only 200 of the table's entries. This
check proves that choice does not bias the result. Two 100,000-row packages, **both** carrying the
same full 314,564-entry table, worksheets of identical byte length (every `<v>` exactly 6 digits),
differing only in **how many distinct entries the cells cite**:

| | NARROW | SPREAD |
|---|---|---|
| distinct shared indices REFERENCED (VERIFIED by unzip) | **200** | **214,564** |
| worksheet bytes / rows / cells / `ht` rows (VERIFIED) | 47,055,832 / 100,000 / 1,200,000 / 100,000 | identical |
| `si_elements` (VERIFIED) | 314,564 | 314,564 |
| `tracemalloc` current after load | 17,232,539 | 17,231,349 |
| `tracemalloc` peak after load | 42,398,440 | 42,398,495 |
| `tracemalloc` final peak | 76,903,769 | 76,903,621 |
| `ITERATION_EXCEEDED_LOAD_PEAK` | **true** | **true** |
| iteration increment | 59,671,230 B | 59,672,272 B |
| **iteration increment per row** | **596.71 B** | **596.72 B** |

The two agree to **0.0017%**. Referenced distinctness is measurably irrelevant, as the source
predicts: `_shared_strings[idx]` hands back an already-live `str` object, so citing more of them
allocates nothing. Orphaning in the main ablation is validated.

**A second, independent confirmation of the verdict falls out of this table**: these runs carry the
FULL 314,564-entry table, and their per-row iteration increment (**596.71 B/row**) matches
CONTROL's — measured with a 200-entry table — of **598.58 B/row**, to **0.31%**. The presence or
absence of a 6 MiB shared-strings table does not change the per-row iteration cost at all. Under
the additive model it would have to.

A first attempt at this check ran at 20,000 rows and was **discarded as degenerate**: at that size
the iteration peak never exceeded the load peak (`ITERATION_EXCEEDED_LOAD_PEAK: false`), so
`final_peak − current_after_load` collapsed to the load transient and measured nothing about
iteration. It is recorded here because the failure mode is easy to repeat. (It is, incidentally,
one more sighting of the plateau: at 20,000 rows the whole-path peak equalled the load-only peak
to the byte, 42,398,402 B.)

## M6e — a SECOND disjointness, observed but NOT measured at cap

The M6b curve shows something the experiment was not designed to test, reported as an observation
only. The peak occurs at **end of iteration** (130.64 MiB), while `current` at the newline join is
only **84.35 MiB**. Taking adjacent sample deltas:

- at the peak: shared retained + **openpyxl per-row retention (79,457,321)** + `lines` list
- at the join: shared retained + `lines` list + **joined `str` (31,000,273 B**, i.e.
  30,999,844 output bytes + a 41-byte compact-ASCII header — exactly `1 x O`)

openpyxl's per-row retention is released **when iteration completes**, which is strictly before the
join runs. So the O(rows) openpyxl term and the joined-string duplicate **also never coexist** in
this fixture.

**This is NOT a licence to relax Term 2 or Term 3.** It was measured at O = 30,999,844 bytes —
0.41x of `xlsx_max_output_bytes` (75,497,472) — so which of the two branches binds at the output
cap was not determined, and at a larger O the join branch could overtake the iteration branch.
Establishing that needs its own fixture, sized to the output cap. Recorded as an open lead.

## What M6 bears on

Stated as mapping only; §D5's re-derivation remains the design phase's job.

| Measured quantity | Value (all `tracemalloc`) | Bears on |
|---|---|---|
| shared-strings transient released before any row is iterated | 25,141,614 B (79.9 B/string) at N = 314,564 | whether Term 1 and Term 2 may be summed |
| overlap fraction of the two peaks | **0.00** (measured −0.0013; additive model overshoots by 15.52%) | §D5's ADDITIVE assumption, §OQ-2 |
| Term 1 peak coefficient, reproduced at cap size | **6.745x** of `sharedStrings.xml` bytes | the `max()` floor branch; confirms M1's 6.70x |
| Term 1 **retained** coefficient, reproduced at cap size | **2.667x** of `sharedStrings.xml` bytes | the coefficient D6 names for the relaxed branch |
| openpyxl per-row retention on the `ht` variant, at cap | **397.3 B/row**, released at end of iteration | confirms M2b's 389-396 B/row; shows 432.3 B/row is ~9% conservative |
| per-row iteration increment, with vs without a 6 MiB table | 596.71 vs 598.58 B/row (0.31% apart) | independent confirmation of disjointness |
| whole-path peak of the at-cap D6 fixture | **136,982,224 B = 130.64 MiB** | the declared ceiling, measured rather than modelled |

**Which of D6's two branches the evidence selects**: the *relaxing* one. D6 states that confirming
disjointness drops Term 1 from `6.70 x S` to the retained-only slope `2.67 x S` — the coefficient
measured here to three digits as **2.667x** — and that spending the freed bytes raises
`xlsx_max_rows` from 200,000 to about 250,000 at the same 300 MiB ceiling. The measurement
supports that branch. Two conditions the design phase should carry into the re-derivation:

1. The ceiling must keep the **`max()`** shape. Replacing `6.70 x S` with `2.667 x S` inside a pure
   sum silently deletes the load-time branch, which still binds for large-table/few-row shapes
   (M1's 4.7M-string, 2-row workbook).
2. `2.667x` is an **L = 4, ASCII** figure — M1's worst point, and the correct worst case, but
   §OQ-5's non-ASCII caveat still applies unchanged.

## Still NOT MEASURED after M6

1. **Whether the iteration branch or the join branch binds at the OUTPUT cap** — M6e above. This
   fixture reached only 0.41x of `xlsx_max_output_bytes`.
2. **Terms 4 and 5 in combination with Terms 1-3** — the padded-row-tuple term (D3's 16,384-wide
   column lie) was not present in this fixture, so a fixture maximising the column axis
   *simultaneously* with the shared table and the row axis was not built. Its peak contribution is
   one row tuple (131,072 B) and it is unlikely to change a MAX, but that is reasoning, not a
   measurement.
3. **Linux `VmHWM`** — still NOT MEASURED (§OQ-1). The 345.99 MiB figure above is Windows
   `PeakWorkingSetSize` and must not be compared against the 1536Mi worker limit or the repo's
   Linux `VmHWM` numbers.
4. **`lxml`-backed openpyxl** — still NOT MEASURED. Both the released transient and the
   397.3 B/row retention are stdlib-ElementTree properties. **The disjointness verdict is
   version- and backend-specific**: it rests on `read_string_table` dropping its parse tree at
   return in openpyxl 3.1.5 / stdlib ElementTree, and MUST be re-measured if either changes
   (§OQ-4).
5. **Multi-sheet** — unchanged from item 3 of the original NOT MEASURED list; every fixture here is
   single-sheet.

## Reproduction (M6)

Additional scripts in the same session scratchpad (not committed), reusing the original pass's
`xlsxbuild.py` and `instrument.py`:
`d6_fixture.py` (matched-pair builder + governed reads), `d6_build.py` (builds both packages and
VERIFIES them by unzip-and-count, incl. the worksheet SHA-256 equality proof), `d6_run.py`
(the traced, time-sampled run — `full|control` x `iter|loadonly`), `d6_analyze.py` (the
ADDITIVE-vs-DISJOINT discrimination and overlap fraction), `d6_spread.py` (the M6d referenced
distinctness robustness check). Result JSONs: `d6_build.json`,
`d6_{full,control}_{iter,loadonly}.json`, `d6_verdict.json`, `d6_sp_{narrow,spread}.json`.

The run that ports most directly to a permanent CI gate is `d6_run.py full iter`: it re-measures
the at-cap whole-path peak live (130.64 MiB against the 300 MiB declared ceiling) instead of
asserting a copied number, and its time-sampled curve would catch a future openpyxl release that
starts retaining the shared-strings parse tree past `load_workbook`.

---

# APPENDIX — M7: RE-MEASUREMENT IN THE PROJECT ENVIRONMENT (`lxml` PRESENT)

> **Added by a later measurement pass.** Nothing above this line was modified. The original
> pass and APPENDIX M6 are cited by `design.md` and referenced elsewhere by `file:line`.
>
> **Why this pass exists**: the original pass and M6 both ran in a throwaway venv containing
> only `openpyxl`, and both recorded `lxml NOT installed` as an environment fact. The real
> project environment **does** contain `lxml` — 6.1.1, pulled in as a DIRECT dependency of
> `python-docx`, which is a main production dependency in `uv.lock` — and `openpyxl` prefers
> `lxml` automatically whenever it is importable. §NOT MEASURED item 4 of M6 ("`lxml`-backed
> openpyxl — still NOT MEASURED... **the disjointness verdict is version- and
> backend-specific**") is the item this appendix closes.
>
> Like the rest of this document, this appendix **makes no cap recommendation** and
> **re-derives nothing**. It reports measured numbers, the deltas against the original pass,
> and one finding about which parser actually executes. The re-derivation, if any is needed,
> remains the design phase's job.

## THE FINDING: `openpyxl.LXML is True`, but the parser that executes is stdlib ElementTree

This is the first-class result of the pass, and it inverts the premise the re-measurement was
commissioned on. `openpyxl.LXML` reports what openpyxl **believes** about its backend. For the
two code paths every number in this document measures, that belief is not what runs.

### Source evidence — `openpyxl/xml/functions.py` (installed 3.1.5)

```python
if LXML is True:
    from lxml.etree import (Element, SubElement, register_namespace, QName, xmlfile, XMLParser)
    from lxml.etree import fromstring, tostring
    safe_parser = XMLParser(resolve_entities=False)
    fromstring = partial(fromstring, parser=safe_parser)
else:
    from xml.etree.ElementTree import (Element, SubElement, fromstring, tostring, QName, register_namespace)
    from et_xmlfile import xmlfile
    if DEFUSEDXML is True:
        from defusedxml.ElementTree import fromstring

from xml.etree.ElementTree import iterparse          # <-- OUTSIDE both branches
if DEFUSEDXML is True:
    from defusedxml.ElementTree import iterparse     # <-- and defusedxml is ElementTree-backed
```

`iterparse` is imported from the **stdlib unconditionally**, outside the `LXML` branch, and is
then replaced by `defusedxml.ElementTree.iterparse` — which is also stdlib-backed. `lxml` is
bound only to `Element`, `SubElement`, `register_namespace`, `QName`, `xmlfile`, `XMLParser`,
`fromstring` and `tostring`: the DOM/writing surface and whole-document `fromstring`.

**Both measured paths use `iterparse` exclusively**, so neither ever reaches `lxml`:

| Path | Call site | Entry point |
|---|---|---|
| shared-strings materialisation (M1, M6 Term 1) | `openpyxl/reader/strings.py:5`, `:16`, `:33` | `iterparse` |
| row/cell streaming (M2, M2b, M5, M6 Term 2) | `openpyxl/worksheet/_reader.py:8`, `:154`, `:176` | `iterparse` |

### Empirical evidence — what the entry points actually yield

Recorded in-process by `backendinfo.py` before and after **every** run in this appendix, not
inferred from source:

| Probe | Result |
|---|---|
| `openpyxl.xml.functions.iterparse` over a document → node types yielded | `xml.etree.ElementTree.Element` |
| → **EFFECTIVE STREAMING PARSER** | **`xml.etree.ElementTree`** |
| `openpyxl.xml.functions.fromstring` → node type | `lxml.etree._Element` |
| → effective `fromstring` engine | **`lxml`** |
| `iterparse.__module__` (what the mismatch report saw) | `defusedxml.common` |
| `iterparse` closure cell `_iterparse` | `xml.etree.ElementTree.iterparse` |
| `iterparse` closure cell `_TreeBuilder` | `xml.etree.ElementTree.TreeBuilder` |
| `iterparse` closure cell `DefusedXMLParser` | `defusedxml.ElementTree.DefusedXMLParser` |
| `defusedxml.lxml` imported? | **no** |

`defusedxml`'s `iterparse` (`defusedxml/common.py:102-117`) constructs a `DefusedXMLParser` with
a stdlib `TreeBuilder` target and delegates to stdlib `xml.etree.ElementTree.iterparse`. It
restricts DTDs, entities and external references; it does **not** change the engine.

### What this means for the original pass

**The original pass and M6 measured the correct engine for every path they measured**, by
accident rather than by design: their `lxml`-free venv resolved `iterparse` to the same stdlib
implementation the project environment resolves it to. The environment tables in this document
are wrong about *why* (`lxml` is installed here, and `openpyxl.LXML` is `True`), but right about
*what* (`xml.etree.ElementTree` does the streaming).

Two real differences between the two environments remain, and both were measured rather than
waved away:

1. **`defusedxml` is active here and was absent from the throwaway venv.** The streaming path
   now allocates a `DefusedXMLParser` + `TreeBuilder` per `iterparse` call instead of using the
   bare stdlib entry point.
2. **`fromstring` really is `lxml` here.** `openpyxl` uses it for `[Content_Types].xml`,
   `workbook.xml`, `styles.xml` and the rels parts — fixed per-workbook overhead, not a term
   that scales with any attacker-controlled quantity.

Their combined effect is quantified in §M7f below and is a **constant offset of single-digit
kilobytes**, in both directions, on runs spanning 10,000 to 4,700,000 strings and 20,000 to
500,000 rows. No slope, coefficient, ratio or verdict moves.

## Environment — recorded in-process for EVERY run, and asserted before and after it

| Item | Original pass / M6 | **This pass (M7)** |
|---|---|---|
| Environment | throwaway venv, `openpyxl` only | **the project environment**, `cd apps/backend && uv run python ...` |
| `openpyxl` | 3.1.5 | **3.1.5** |
| `et_xmlfile` | 2.0.0 | 2.0.0 (unused: `xmlfile` resolves to `lxml` here) |
| `lxml` importable | **no** | **yes — 6.1.1.0** (direct dependency of `python-docx` in `uv.lock`) |
| `defusedxml` | not installed | **0.7.1** |
| `openpyxl.LXML` | `False` | **`True`** |
| `openpyxl.DEFUSEDXML` | `False` | **`True`** |
| `os.environ["OPENPYXL_LXML"]` | unset | **unset (`None`) — asserted per run** |
| `os.environ["OPENPYXL_DEFUSEDXML"]` | unset | unset (`None`) → defaults to `True` |
| **EFFECTIVE streaming parser** | `xml.etree.ElementTree` | **`xml.etree.ElementTree`** |
| effective `fromstring` engine | `xml.etree.ElementTree` | **`lxml`** |
| Python | CPython 3.12.10 (64-bit) | CPython **3.12.10** (64-bit) |
| OS | Windows 11 x64 | Windows 11 x64 |

**How the `OPENPYXL_LXML=False` forcing in the repository was kept out of these runs.** The
apply phase sets `os.environ.setdefault("OPENPYXL_LXML", "False")` at
`src/mobeats_kb/infrastructure/parsers/xlsx_parser.py:87` and `tests/conftest.py:61`. Neither is
imported by any script in this pass — the measurement scripts import `openpyxl` directly and
never touch `mobeats_kb` or `pytest` — and, rather than trusting that, every run **asserts**
`os.environ.get("OPENPYXL_LXML") is None`, `lxml` importable, and `openpyxl.LXML is True` before
the script body runs and **re-asserts** them after it finishes. A run that failed either
assertion would raise and produce no JSON. None did; every result JSON in this pass carries its
own `BACKEND_ASSERTED` block.

Instrument discipline is unchanged from the original pass: **every derived number below is
`tracemalloc`**; Windows `PeakWorkingSetSize` is recorded once per run, labelled SEPARATE, and
enters no ratio. `gc.collect()` runs before `tracemalloc.start()`. Every fixture is built and
verified **before** the traced window opens. Each case ran in a FRESH subprocess.

**The measurement scripts are the original pass's, executed unmodified.** `lxrun.py` runs each
one via `runpy` and merges the backend snapshot into its JSON output, so no measurement logic
differs between the two passes — only the interpreter's environment does. The M6 fixtures were
**not rebuilt**: `d6_full.xlsx` and `d6_control.xlsx` are the original pass's exact bytes,
re-verified by unzip-and-count here (§M7e), so the comparison is not confounded by a new fixture.

---

## M7a — Shared-strings materialisation (re-measures M1)

Fixtures re-verified per case (`si_elements` = N, `distinct_t_values` = N, all `<t>` lengths =
L, declared `uniqueCount` = N) and `MATERIALISED_AT_LOAD: true` (`len(ws._shared_strings)` = N
with zero rows iterated) in every case, exactly as in M1.

### Marginal cost per unique shared string — the slope

| `L` | N segment | quantity | ElementTree pass | **M7 (project env)** | delta |
|---|---|---|---|---|---|
| 4 | 10k→100k | retained B/string (`tracemalloc`) | 52.96 | **52.95** | −0.01 (−0.02%) |
| 4 | 10k→100k | peak B/string (`tracemalloc`) | 133.39 | **133.38** | −0.01 (−0.01%) |
| 4 | 100k→500k | retained B/string (`tracemalloc`) | 53.42 | **53.42** | **0.00** |
| 4 | 100k→500k | retained B/string (`sys.getsizeof`) | 53.42 | **53.42** | **0.00** |
| 4 | 100k→500k | peak B/string (`tracemalloc`) | 134.01 | **134.01** | **0.00** |
| 4 | 100k→500k | `sharedStrings.xml` B/string | 20.0 | 20.0 | 0.0 |
| 4 | 100k→500k | retained amplification | 2.67x | **2.671x** | +0.001 |
| 4 | 100k→500k | **peak amplification (the worst point)** | **6.70x** | **6.701x** | **+0.001** |
| 400 | 10k→50k | retained B/string (`tracemalloc`) | 449.97 | **449.98** | +0.01 |
| 400 | 10k→50k | peak B/string (`tracemalloc`) | 529.98 | **529.99** | +0.01 |
| 400 | 10k→50k | peak amplification | 1.27x | **1.274x** | +0.004 |

**The `49 + L` closed form survives unchanged.** L=4 → 53.42 measured against 53 predicted;
L=400 → 449.98 against 449. `sys.getsizeof` and `tracemalloc` still agree to 0.00 B/string.

### Scale — the shapes today's zip caps admit

| N unique | `L` | quantity | ElementTree pass | **M7** | delta |
|---|---|---|---|---|---|
| 1,000,000 | 5 | `tracemalloc` peak | 135,422,642 B (129.15 MiB) | **135,431,354 B (129.16 MiB)** | +8,712 B (+0.006%) |
| 1,000,000 | 5 | `tracemalloc` retained | 54,620,811 B | **54,629,190 B** | +8,379 B (+0.015%) |
| 1,000,000 | 5 | peak / `sharedStrings.xml` | 6.45x | **6.449x** | −0.001 |
| 1,000,000 | 5 | `PeakWorkingSetSize` (SEPARATE) | 302.9 MiB | **319.09 MiB** | **+16.2 MiB** |
| **4,700,000** | 5 | **`tracemalloc` peak** | **634,208,005 B (604.83 MiB)** | **634,216,447 B (604.84 MiB)** | **+8,442 B (+0.0013%)** |
| 4,700,000 | 5 | `tracemalloc` retained | 255,436,466 B (243.60 MiB) | **255,445,004 B (243.61 MiB)** | +8,538 B (+0.003%) |
| 4,700,000 | 5 | peak B/string | 134.9 | **134.94** | +0.04 |
| 4,700,000 | 5 | peak / `sharedStrings.xml` | 6.43x | **6.426x** | −0.004 |
| 4,700,000 | 5 | `PeakWorkingSetSize` (SEPARATE) | 1,402.86 MiB | **1,414.96 MiB** | **+12.1 MiB** |

Container figures are byte-identical to the original pass (4.7M case: compressed 12,282,612,
governed-expanded 98,702,995, `sharedStrings.xml` 98,700,171), because the fixture builder is
deterministic and unchanged. **The demonstration that today's zip caps cannot see this term
stands exactly as recorded**: 604.84 MiB of `tracemalloc` peak inside `load_workbook` alone,
from a workbook that passes both existing caps.

## M7b — Per-row / per-cell streaming cost (re-measures M2 / M2b)

Dense NUMERIC grids, `sharedStrings.xml` empty, honest `<dimension>`, `read_only=True`,
`iter_rows(values_only=True)`. All fixtures re-verified (`row_elements`, `c_elements`,
`rows_yielded`, `cells_yielded` all match the XML).

| Grid / mode | quantity | ElementTree pass | **M7** | delta |
|---|---|---|---|---|
| 20,000 x 20 discard | `tracemalloc` peak | 2,091,053 | **2,099,830** | +8,777 (+0.42%) |
| 20,000 x 20 retain | `tracemalloc` peak | 17,405,935 | **17,414,938** | +9,003 (+0.05%) |
| 20,000 x 20 retain | `tracemalloc` retained | 15,427,081 | **15,426,908** | −173 (−0.001%) |
| 20,000 x 20 retain | **retained B/cell** | **38.57** | **38.567** | −0.003 |
| 100,000 x 20 discard | `tracemalloc` peak | 8,494,846 | **8,503,998** | +9,152 (+0.11%) |
| 100,000 x 20 retain | `tracemalloc` peak | 85,118,244 | **85,127,077** | +8,833 (+0.01%) |
| 100,000 x 20 retain | `tracemalloc` retained | 76,740,139 | **76,739,796** | −343 (−0.0004%) |
| 100,000 x 20 retain | **retained B/cell** | **38.37** | **38.37** | **0.00** |
| 100,000 x 20 retain | peak / worksheet-XML | 1.381x | **1.381x** | 0.000 |
| 200,000 x 5 discard | `tracemalloc` peak | 16,511,527 | **16,520,304** | +8,777 (+0.05%) |

### The per-row term — worst case, discard mode, 500,000 rows

| Row XML variant | quantity | ElementTree pass | **M7** | delta |
|---|---|---|---|---|
| `<row r="i"><c r="Ai"><v>1</v></c></row>` | peak | 40,696,936 B | **40,705,713 B** | +8,777 |
| | **peak B/row** | 81.4 | **81.41** | +0.01 |
| `<row r="i"/>` | peak | 40,750,995 B | **40,759,756 B** | +8,761 |
| | peak B/row | 81.5 | **81.52** | +0.02 |
| `<row r="i" ht="1"/>` | peak | 194,579,965 B | **194,588,691 B** | +8,726 |
| | **peak B/row (worst amplification)** | **389.2** | **389.18** | −0.02 |
| | peak / worksheet-XML | 16.37x | **16.367x** | −0.003 |
| `<row r="i" ht="15" customHeight="1" s="0" customFormat="1"><c…></row>` | peak | 216,129,797 B | **216,138,882 B** | +9,085 |
| | **peak B/row (worst ABSOLUTE — the figure `design.md` §D4 uses)** | **432.3** | **432.28** | **−0.02** |
| | peak / worksheet-XML | 4.48x | **4.477x** | −0.003 |

Both O(rows) openpyxl retention terms behave identically: `parse()` clearing `<row>` elements
without unlinking them (~81 B/row), and `parse_row()` storing `row_dimensions[...] = attrs` for
any attribute outside `{r, spans}` (~308 B/row more). Neither is an artefact of the absent
`lxml` — as §M7 THE FINDING explains, `lxml` was never on this path in either environment.

## M7c — Full projection path at the zip cap (re-measures M5)

Excel-shaped hand-authored fixture, 212-entry shared table, C1 row-oriented projection, one
whole-output `.encode("utf-8")` included, as in M5. Fixtures re-verified
(`row_elements` = rows+1, `c_elements` = (rows+1)x12, `si_elements` = 212,
`LINES_MATCH_DATA_ROWS: true`).

| | quantity | ElementTree pass | **M7** | delta |
|---|---|---|---|---|
| 100,000 x 12 | `tracemalloc` WHOLE-PATH peak | 103,995,387 B (99.18 MiB) | **103,994,127 B (99.18 MiB)** | −1,260 B (−0.001%) |
| 100,000 x 12 | peak per data row | 1,040.0 B | **1,039.9 B** | −0.1 |
| 100,000 x 12 | peak per cell | 86.66 B | **86.66 B** | 0.00 |
| 100,000 x 12 | stage 2 `load_workbook` peak | 532,537 B | **527,758 B** | −4,779 B (−0.90%) |
| 100,000 x 12 | `PeakWorkingSetSize` (SEPARATE) | 183.79 MiB | **199.41 MiB** | **+15.6 MiB** |
| **240,000 x 12 (AT the zip cap)** | **`tracemalloc` WHOLE-PATH peak** | **249,757,161 B = 238.19 MiB** | **249,755,760 B = 238.19 MiB** | **−1,401 B (−0.0006%)** |
| 240,000 x 12 | whole-path peak / compressed input | 22.23x | **22.23x** | 0.00 |
| 240,000 x 12 | whole-path peak / zip-expanded | 2.515x | **2.515x** | 0.000 |
| 240,000 x 12 | whole-path peak / output bytes | 3.148x | **3.148x** | 0.000 |
| 240,000 x 12 | **peak per data row** | **1,040.7 B** | **1,040.6 B** | −0.1 |
| 240,000 x 12 | **peak per cell** | **86.72 B** | **86.72 B** | **0.00** |
| 240,000 x 12 | stage 1 governed zip read peak | 370,225 B | **370,225 B** | **0** |
| 240,000 x 12 | stage 2 `load_workbook` peak | 531,639 B | **527,713 B** | −3,926 B (−0.74%) |
| 240,000 x 12 | stage 3-4 iter + build lines peak | 110,775,911 B | **110,784,813 B** | +8,902 B |
| 240,000 x 12 | stage 5 join peak | 79,329,029 B | **79,329,029 B** | **0** |
| 240,000 x 12 | `PeakWorkingSetSize` (SEPARATE) | 392.11 MiB | **404.54 MiB** | **+12.4 MiB** |

Container and output figures are byte-identical (compressed 11,233,337; governed-expanded
99,315,522; output 79,328,924 B; 330.5 B/line). **The single most load-bearing number in the
original pass — 238.19 MiB whole-path `tracemalloc` peak at the zip cap — reproduces to
1,401 bytes.**

The one place `lxml` measurably participates is `stage 2`: `load_workbook` of a workbook with a
tiny shared table is dominated by `fromstring` over `styles.xml`/`workbook.xml`/rels, and those
now parse in `lxml`'s C extension, whose allocations `tracemalloc` does not see. That is why
stage 2 went **down** by ~4 KB while the `iterparse`-dominated stages went **up** by ~9 KB.

## M7d — ADDITIVITY under the project environment (re-runs M6, the load-bearing verdict)

Same matched pair, **same fixture bytes** (not rebuilt; re-verified in §M7e), same
`d6_run.py` / `d6_analyze.py`, one traced window, peak sampled over time.

### Term 1 in isolation (`load_workbook` only, zero rows iterated)

| | ElementTree pass | **M7** | delta |
|---|---|---|---|
| `tracemalloc` peak after load (FULL) | 42,438,229 B = 40.47 MiB | **42,446,464 B = 40.48 MiB** | +8,235 B (+0.02%) |
| `tracemalloc` retained after load (FULL) | 17,296,615 B = 16.50 MiB | **17,302,113 B = 16.50 MiB** | +5,498 B (+0.03%) |
| **peak / `sharedStrings.xml` bytes** | **6.745x** | **6.747x** | **+0.002 (+0.03%)** |
| **(retained − CONTROL overhead) / `sharedStrings.xml` bytes** | **2.667x** | **2.667x** | **0.000** |
| transient released before any row | 25,141,614 B | **25,144,351 B** | +2,737 B |
| transient per unique string | 79.9 B | **79.9 B** | 0.0 |
| CONTROL peak after load (fixed overhead) | 543,122 B | **536,354 B** | −6,768 B (−1.25%) |
| `PeakWorkingSetSize` FULL loadonly (SEPARATE) | 136.53 MiB | **147.66 MiB** | +11.1 MiB |

### The combined path, peak SAMPLED OVER TIME — the core evidence

FULL package, 200,000 rows x 12, every row carrying `ht="1"`, 199,999 lines, 30,999,844 output
bytes. `tracemalloc` throughout, one window.

| Point | `current` | running `peak` | ET-pass running `peak` |
|---|---|---|---|
| window opened | 64 B | 64 B | 64 B |
| **after `load_workbook`, ZERO rows iterated** | 17,301,965 B (16.50 MiB) | 42,446,464 B (**40.48 MiB**) | 40.47 MiB |
| after header row | 17,713,814 B (16.89 MiB) | 42,446,464 B (40.48 MiB) | 40.47 MiB |
| iterating, rows = 10,000 | 22,995,390 B (21.93 MiB) | 42,446,464 B (**40.48 MiB — still FLAT**) | 40.47 MiB — flat |
| iterating, rows = 50,000 | 47,029,581 B (44.85 MiB) | 47,155,070 B (44.97 MiB — **first crossing**) | 44.96 MiB — first crossing |
| iterating, rows = 100,000 | 76,999,895 B (73.43 MiB) | 77,007,218 B (73.44 MiB) | 73.43 MiB |
| iterating, rows = 150,000 | 105,213,020 B (100.34 MiB) | 105,235,659 B (100.36 MiB) | 100.35 MiB |
| iterating, rows = 190,000 | 131,533,075 B (125.44 MiB) | 131,572,988 B (125.48 MiB) | 125.47 MiB |
| **end of iteration (iterator still alive)** | 57,522,822 B (54.86 MiB) | **136,989,284 B (130.64 MiB) — the PEAK** | 130.64 MiB |
| after dropping the row iterator + `gc` | 57,449,058 B (54.79 MiB) | 136,989,284 B (130.64 MiB) | 130.64 MiB |
| after the newline join (`lines` still alive) | 88,449,331 B (84.35 MiB) | 136,989,284 B (130.64 MiB) | 130.64 MiB |
| after dropping `lines` + `gc` | 16,825,797 B (16.05 MiB) | 136,989,284 B (130.64 MiB) | 130.64 MiB |

Traced 83.3 s. `PeakWorkingSetSize` (SEPARATE): **358.52 MiB** (ET pass: 345.99 MiB).

**The flat plateau reproduces exactly.** The running peak is unchanged at 40.48 MiB from
`load_workbook`'s return through 10,000 iterated rows, and first exceeds it at the same sample
point (rows = 50,000) as in the original pass — by which time `current` has climbed ~24 MiB from
the 16.50 MiB **retained** baseline, not from the 40.48 MiB load peak. The ~80 B/string transient
is already gone the instant `load_workbook` returns.

Composition of the peak at the moment it occurred, each term from an adjacent sample delta:

| Term alive at the peak | M7 bytes | ET-pass bytes |
|---|---|---|
| shared-strings table, RETAINED | 17,301,965 | 17,297,311 |
| openpyxl per-row retention (`row_dimensions` + emptied `<row>` Elements) | **79,466,462 = 397.33 B/row** | 79,457,321 = 397.3 B/row |
| rendered `lines` list | 40,220,857 | 40,227,592 |
| **Total** | **136,989,284** == the measured peak | 136,982,224 |

### The discrimination and the VERDICT

`iteration_increment` measured on CONTROL (byte-identical worksheet, 200-entry table):
120,243,112 − 523,725 = **119,719,387 B (598.60 B/row)**; ET pass: 119,716,983 B (598.58 B/row),
**0.002% apart**.

| Model | Prediction | ElementTree pass | **M7** |
|---|---|---|---|
| **ADDITIVE** | `peak_after_load_FULL + iteration_increment` | 162,155,217 B (154.64 MiB) | **162,165,851 B (154.65 MiB)** |
| **DISJOINT** | `current_after_load_FULL + iteration_increment` | 137,014,294 B (130.67 MiB) | **137,021,352 B (130.67 MiB)** |
| | **MEASURED** | **136,982,224 B (130.64 MiB)** | **136,989,284 B (130.64 MiB)** |
| | model separation | 25,140,923 B | 25,144,499 B |
| | error vs DISJOINT | −32,070 B (**−0.02%**) | −32,068 B (**−0.02%**) |
| | error vs ADDITIVE | −25,172,993 B (−15.52%) | −25,176,567 B (−15.53%) |
| | **overlap fraction `f`** | **−0.0013** | **−0.0013** |

### VERDICT under the project environment: **DISJOINT** — unchanged, to four decimal places

`f = −0.0013`, identical to the original pass. The measurement again lands 0.02% *below* the
disjoint prediction rather than between the two models, with 25.1 MB of separation between them.
The two-branch `max()` ceiling shape

```
max( 6.745 x S ,  2.667 x S + <iteration terms> )
```

rests on a property of `reader/strings.py:read_string_table` dropping its parse tree at return —
and the parser doing that parsing is stdlib ElementTree in **both** environments, which is why
the verdict does not move.

### Robustness: does REFERENCED distinctness change the iteration term? (re-runs M6d)

Two 100,000-row packages carrying the same full 314,564-entry table, worksheets of identical
byte length, differing only in how many distinct table entries the cells cite. Both re-verified
by unzip-and-count in this environment (`si_elements` = 314,564; `row_elements` = 100,000;
`c_elements` = 1,200,000; 100,000 rows carrying `ht`; worksheet 47,055,832 B).

| | NARROW (200 refs) | SPREAD (214,564 refs) | ET-pass NARROW / SPREAD |
|---|---|---|---|
| `tracemalloc` current after load | 17,237,853 | 17,236,681 | 17,232,539 / 17,231,349 |
| `tracemalloc` peak after load | 42,406,754 | 42,406,754 | 42,398,440 / 42,398,495 |
| `tracemalloc` final peak | 76,911,396 | 76,911,448 | 76,903,769 / 76,903,621 |
| `ITERATION_EXCEEDED_LOAD_PEAK` | **true** | **true** | true / true |
| **iteration increment per row** | **596.74 B** | **596.75 B** | 596.71 / 596.72 B |

The two agree to **0.002%**, and both agree with the original pass to **0.005%**. Referenced
distinctness remains measurably irrelevant, so the orphaning used to hold the main ablation's
worksheet byte-identical is validated in this environment too.

## M7e — fixture verification (unzip and count, never trust the builder)

The M6 fixtures were re-verified in this environment before any number over them was trusted.
They were **not** rebuilt.

| Check | FULL | CONTROL | matches original pass |
|---|---|---|---|
| `si_elements` | 314,564 | 200 | yes |
| `distinct_t_values` | 314,564 | 200 | yes |
| set of `<t>` lengths | `[4]` | `[4]` | yes |
| declared `uniqueCount` | 314,564 | 200 | yes |
| `sharedStrings.xml` bytes | **6,291,449** (≤ 6,291,456 cap) | 4,163 | yes |
| `row_elements` | 200,000 | 200,000 | yes |
| `c_elements` | 2,400,000 | 2,400,000 | yes |
| rows carrying `ht="1"` | 200,000 | 200,000 | yes |
| declared `<dimension>` | `A1:L200000` | `A1:L200000` | yes |
| worksheet SHA-256 | `42dddff8309ae124ccbf39d7891843a3e0405713f0f63032bffda54fcdffa2f9` | identical | yes |
| worksheet bytes | 87,035,832 | 87,035,832 | yes |
| compressed / governed-expanded | 9,018,957 / 93,329,773 | 8,195,599 / 87,042,487 | yes |
| `VERIFIED` | **true** | **true** | — |
| `WORKSHEET_BYTE_IDENTICAL` | **true** | — | — |
| `MATERIALISED_AT_LOAD` (zero rows iterated) | **314,564** | 200 | yes |

Every M1/M2/M5 fixture was likewise re-verified per case by its own script before its traced
window opened, and the fixture is built **outside** that window — the discipline that the apply
phase's test-methodology bug (fixture construction traced alongside `parse()`, producing false
"over ceiling" failures) demonstrated is not optional.

## M7f — the size and shape of the environment difference

Every `tracemalloc` delta in this appendix is a **constant offset of single-digit kilobytes**,
not a change in slope. Evidence that it is constant rather than proportional:

| Run | scale | `tracemalloc` peak delta |
|---|---|---|
| M1 scale, N = 1,000,000 | 21 MB shared table | +8,712 B |
| M1 scale, N = 4,700,000 | 98.7 MB shared table | +8,442 B |
| M2b, 500,000 rows, `minimal` | 24 MB worksheet | +8,777 B |
| M2b, 500,000 rows, `styled` | 48 MB worksheet | +9,085 B |
| M2, 20,000 x 20 discard | 12 MB worksheet | +8,777 B |
| M6 FULL loadonly | 6.3 MB shared table | +8,235 B |
| M6 FULL iter | 6.3 MB table + 87 MB worksheet | +7,060 B |
| M6 CONTROL loadonly (tiny table, `fromstring`-dominated) | 4 KB shared table | **−6,768 B** |
| M5 stage 2 `load_workbook` (`fromstring`-dominated) | 212-entry table | **−3,926 B** |

The offset is +7 KB to +9 KB wherever `iterparse` dominates and −4 KB to −7 KB wherever
`fromstring` dominates, and it does **not** grow with N or with row count across a 470x range in
table size and a 25x range in row count. Attributing the two signs to the `defusedxml` wrapper
objects and to `lxml`'s C-level (untraced) `fromstring` respectively is consistent with the
source, but that attribution is **reasoning, not a measurement** — what is measured is that the
offset is constant and sub-0.5% at every scale, and 0.0013% at the largest.

`PeakWorkingSetSize` — **SEPARATE INSTRUMENT, in no ratio anywhere** — is uniformly higher in the
project environment by **+11 to +16 MiB** (M1 4.7M: 1,402.86 → 1,414.96 MiB; M5 at cap: 392.11 →
404.54 MiB; M6 full iter: 345.99 → 358.52 MiB). This is the resident cost of `lxml`'s compiled
extension being loaded into the process and is a genuine, reportable RSS-level difference. It is
Windows `PeakWorkingSetSize` and must **not** be compared against the 1536Mi Linux worker limit
or any Linux `VmHWM` figure in this repository.

## Do the design's coefficients survive?

Stated as evidence, not as a re-derivation.

| `design.md` figure | ElementTree pass | **M7 (project env)** | survives? |
|---|---|---|---|
| `6.745` — Term 1 peak coefficient | 6.745x | **6.747x** | **yes**, +0.03% |
| `2.667` — Term 1 retained coefficient | 2.667x | **2.667x** | **yes**, exact |
| `432.3` B/row — worst ABSOLUTE per-row | 432.3 | **432.28** | **yes**, −0.005% |
| `485` B/row (the design's per-row charge) | — | unchanged basis | **yes** — its measured basis is unmoved |
| `2 x O` output term | join peak 79,329,029 B | **79,329,029 B** | **yes**, identical |
| `131,072` B padded-row-tuple term | not re-measured here | — | see NOT MEASURED below |
| DISJOINTNESS (the `max()` shape) | `f` = −0.0013 | **`f` = −0.0013** | **yes**, identical |
| whole-path ceiling reference, 238.19 MiB | 249,757,161 B | **249,755,760 B** | **yes**, −0.0006% |

**Every coefficient the two-branch ceiling
`max(6.745*S + F, 2.667*S + F + 485*R + 2*O + 131,072)` rests on survives the project
environment unchanged**, and it survives for a reason that is stronger than agreement within
noise: the parser that produced them is the same parser in both environments.

## What M7 changes about the record

1. The environment tables in the original pass and M6 say "XML backend: CPython stdlib
   `xml.etree.ElementTree` (`lxml` NOT installed)". In the project environment `lxml` **is**
   installed and `openpyxl.LXML` is **`True`** — but the streaming backend is still
   `xml.etree.ElementTree`. The parenthetical was the wrong reason for a right conclusion.
2. M6 §"Still NOT MEASURED" item 4 (**`lxml`-backed openpyxl**) is **closed, with a correction**:
   there is no such thing as `lxml`-backed `iterparse` in openpyxl 3.1.5 — the library does not
   offer that configuration, whatever `openpyxl.LXML` reports. What was actually unmeasured (the
   project environment, with `defusedxml` active and `lxml` serving `fromstring`) is now measured.
3. Design **§OQ-4** ("re-measure if the backend changes") should be re-read accordingly: the
   trigger that matters is not "does `lxml` enter the dependency graph" — it already has, with no
   effect — but "does openpyxl start routing `iterparse` through `lxml`, or does `defusedxml`
   stop being ElementTree-backed". A CI assertion on
   `openpyxl.xml.functions.iterparse`'s effective engine (the empirical probe in §THE FINDING,
   not the `openpyxl.LXML` flag) would catch that, where an assertion on `openpyxl.LXML` would
   not — it is already `True`.
4. `OPENPYXL_LXML=False` forcing at `xlsx_parser.py:87` and `conftest.py:61` is measurably a
   no-op for the streaming path in openpyxl 3.1.5 — it changes `fromstring` and the writer
   surface only. This appendix does not recommend removing or keeping it; it records that the
   memory numbers do not depend on it.

## Still NOT MEASURED after M7

Reported honestly rather than filled with an estimate or a number carried over from another
environment.

1. **Linux `VmHWM`** — still NOT MEASURED (§OQ-1). Every RSS-class figure here is Windows
   `PeakWorkingSetSize` and is not comparable to the 1536Mi worker limit.
2. **The `131,072` B padded-row-tuple term (M4/D3, the 16,384-wide `<dimension>` lie)** — NOT
   RE-MEASURED in this pass. It was outside the four quantities this pass was scoped to, and its
   mechanism (one row tuple of 16,384 slots) has no XML-backend dependency; but that is reasoning,
   and no M7 number stands behind it.
3. **M3 expansion ratios and M4 sparse/lying-dimension cases** — NOT RE-MEASURED. They are
   governed-zip-read and openpyxl-API figures, not parser-allocation figures; the governed read
   is `zipfile` only and provably backend-independent (§M7c: stage 1 delta = **0 bytes**).
4. **Multi-sheet** — unchanged; every fixture here is single-sheet.
5. **Non-ASCII shared strings (§OQ-5)** — unchanged; `2.667x` remains an L = 4 ASCII figure.
6. **Whether the iteration branch or the join branch binds at the OUTPUT cap** — unchanged from
   M6e; this pass reused M6's fixture, which reaches only 0.41x of `xlsx_max_output_bytes`.

## Reproduction (M7)

Run from `apps/backend` with `uv run python`, so the project environment (with `lxml` 6.1.1 and
`defusedxml` 0.7.1) is the interpreter. Scripts in the session scratchpad (not committed):

- `backendinfo.py` — the backend snapshot and the empirical effective-parser probe; also runnable
  standalone (`python backendinfo.py`) to print the §THE FINDING table.
- `lxrun.py <out.json> <script.py> [args...]` — runs an ORIGINAL pass script unmodified via
  `runpy`, asserting the backend before and after and merging the snapshot into its JSON.
- `lx_d6_verify.py` — re-verifies the existing `d6_full.xlsx` / `d6_control.xlsx` without
  rebuilding them.

The measured scripts are the original pass's, unchanged: `m1_shared_strings.py`, `m1_scale.py`,
`m2_streaming.py`, `m2b_rows.py`, `m5_projection.py`, `d6_run.py`, `d6_analyze.py`,
`d6_spread.py`. Result JSONs are prefixed `lx_`; the original pass's D6 JSONs were preserved
under `et_` prefixes before `d6_run.py` overwrote its fixed output names.

The run that ports most directly to a permanent CI gate is unchanged from M6 — `d6_run.py full
iter` — with one addition this pass makes worthwhile: assert the **effective** `iterparse` engine
(`backendinfo.py`'s empirical probe), not `openpyxl.LXML`, since the flag is already `True` and
tells you nothing about the streaming path.

# APPENDIX — M8: `[Content_Types].xml` manifest-parsing peak (4R review BLOCKER 3 / SCOPED-001)

> **Added by the 4R review correction pass, not the original measurement pass.** Nothing above
> this line was modified. This appendix exists because BLOCKER 3 (the manifest itself was read
> whole and DOM-parsed with no cap) required a NEW bounded mechanism
> (`xlsx_bounds._resolve_shared_strings_part_name`'s governed, chunked, `iterparse`-based read
> of `[Content_Types].xml`), and the ceiling-arithmetic comment in `settings.py` cited a
> "measured" peak for that mechanism with no traceable source — a scoped-fix-validator finding
> (SCOPED-001). This appendix is that source.

### Instrument

- `tracemalloc` (stdlib), `tracemalloc.start()` immediately before the call,
  `tracemalloc.get_traced_memory()` immediately after, `tracemalloc.stop()` in a `finally`.
- Python 3.12.10, project venv (`uv run python`), same interpreter/environment as M7.
- Measured function: `xlsx_bounds.assert_shared_strings_within_bounds`, called directly (not
  through `XLSXParser.parse()`), on a package containing ONLY `[Content_Types].xml` (built via
  `tests/support/xlsx_attack_corpus.raw_content_types_xml`) plus one empty worksheet.

### Fixture

A manifest with exactly `ooxml_max_members` (1024) real `Override` entries, each declaring a
worksheet part (`PartName="/xl/worksheets/sheetN.xml"`, the longest realistic entry shape,
139 bytes each per `settings.py`'s own derivation) — the LEGITIMATE at-cap shape, not an
attack shape (an attack shape would be REJECTED before completing, and would not report a
peak worth citing as "this is what the mechanism costs when it runs to completion").
Raw manifest bytes: **141,368 B**.

### Result — 3 independent fresh-process trials, byte-identical

```
fresh-process peak: 252566 bytes
fresh-process peak: 252566 bytes
fresh-process peak: 252566 bytes
```

**252,566 B (0.2409 MiB)** at 1024 real entries. Per-entry overhead:
252,566 / 1024 ≈ 246.6 B/entry (Element + attrib dict + string values, consistent with the
~250-300 B/element order of magnitude `settings.py`'s derivation comment estimates).

NOTE: an in-process repeated-trial measurement (same interpreter, `assert_shared_strings_
within_bounds` called 3x in a loop) reports a LOWER, warmed-up figure (~191,860-191,892 B)
for trials after the first — module-import and allocator warm-up cost is real but is NOT part
of what this appendix reports; the fresh-process figure above is the conservative, "first call
in a worker's lifetime" number, and is what `settings.py`'s ceiling-arithmetic M term should
cite.

### NOT MEASURED — the deep-nesting worst case (SCOPED-002)

This appendix measures ONLY the flat, 2-level-deep legitimate shape. The element cap counts
every element at any depth (not just direct children of the root — see SCOPED-002's fix in
`xlsx_bounds.py`), so a manifest with the SAME 1024-element budget spent on deeply nested
`<a>` wrappers instead of flat `Override` entries has NOT been separately measured for its own
peak; the scoped-fix-validator's inferential estimate (~10 MB, eroding branch 2's margin to
~3.6%) remains an ESTIMATE, not a measurement, pending a dedicated pass if the margin ever
needs to be tightened again.
