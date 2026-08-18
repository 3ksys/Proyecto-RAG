# Design: Ingest `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` (XLSX)

> Inputs: `reference/measurements.md` (the measurement pass — every number below traces to it,
> **including its APPENDIX M6 at line 589+, which closed the additivity question this design
> originally derived around**), `proposal.md` (approved), `specs/text-parsers/spec.md` +
> `specs/xlsx-ingestion-memory-bound/spec.md` (approved), `exploration.md` (its CORRECTED block is
> authoritative over the original paragraph), and `openspec/changes/ingest-json-source-type/design.md`
> (the derivation precedent this matches).
>
> **Revision 2 (post-M6)**: the ceiling was originally derived under an explicitly-flagged
> conservative ADDITIVE assumption. M6 measured the two peaks as **DISJOINT** (overlap fraction
> −0.0013, zero within noise). §D5 is re-derived as a `max()` over two branches, and
> `xlsx_max_rows`, `xlsx_max_output_bytes`, `xlsx_max_upload_bytes` and
> `xlsx_max_decompressed_bytes` move as a consequence. §D6 now records the result, not the plan.
>
> **Revision 3 (post-M7) — documentation correction only, NO cap changes.** `lxml` 6.1.1 turned out
> to be in `uv.lock` already, as a direct dependency of `python-docx`, and `openpyxl.LXML` is `True`
> in the project environment — which appeared to invalidate every measurement taken in the
> lxml-free venv. **The premise was wrong.** M7 (`measurements.md` lines 925-1431; the prior 924
> lines byte-identical) re-ran the original scripts unmodified in the real project environment and
> found every coefficient intact. §D5's standing condition had been written as a *dependency*
> condition on lxml; it is restated below as a *version* condition on openpyxl, with a corrected
> guard observable. **Every cap value, the two-branch `max()`, D7, the product decisions and the
> 6.74% margin are unchanged.**
>
> **Size-budget deviation, declared**: the `sdd-design` skill's 800-word budget is deliberately
> exceeded, as the JSON design precedent also does. This artifact owns CRITICAL-1 — deriving six
> cap values from measured slopes with a traceable arithmetic chain — plus three binding
> `rules.design` items and seven product decisions. Compressing it would delete the derivations,
> which are the artifact's whole purpose.

## Instrument declaration — read this before any number below

| Instrument | Used for | Never compared with |
|---|---|---|
| **`tracemalloc`** peak (Python allocations only) | **every cap derivation and the declared ceiling** — the same instrument the JSON design's 300 MiB ceiling used | RSS / `VmHWM` / `PeakWorkingSetSize` |
| governed zip read (bytes actually produced by chunked `.read()`) | container-byte caps only; `ZipInfo.file_size` never consulted | anything Python-object-sized |
| Windows `PeakWorkingSetSize` | **not used in any derivation here** | the 1536Mi pod limit, the repo's 851.3 MiB / 440.9 MiB Linux `VmHWM` figures |

`measurements.md` reports 392.11 MiB Windows `PeakWorkingSetSize` for the at-cap M5 case (404.54 MiB
re-measured in the project environment). It is recorded and then **not used**: Linux `VmHWM` is
listed NOT MEASURED, and cross-OS allocator behaviour differs. **No pod-limit arithmetic appears in
this design** — see Open Question OQ-1.

**One real cost that lives outside this design's instrument.** Loading `lxml`'s compiled extension
into the process costs a uniform **+11 to +16 MiB of `PeakWorkingSetSize`** (M1 4.7M: 1,402.86 →
1,414.96 MiB; M5 at cap: 392.11 → 404.54 MiB; M6 full iter: 345.99 → 358.52 MiB). It is a genuine
RSS-level cost and it is reported here precisely so it is not lost — but it is **`PeakWorkingSetSize`,
so it enters no `tracemalloc` ratio, no cap, and no ceiling term**, and it must not be compared
against the 1536Mi worker limit. It is also not attributable to this change: `lxml` is already
resident via `python-docx`.

## Technical Approach

Three layers, each bounding a **different quantity**, each charging **before** the allocation it
pays for (`archive_bounds.py`'s governed-read discipline, `json_bounds.py`'s budget shape):

1. **Container bytes** — `archive_bounds.assert_decompression_within_bounds()`, reused **unmodified**,
   called before `load_workbook`, outside any `try/except`, exactly as `docx_parser.py:50-54` does.
2. **Shared-strings materialisation** — a NEW pre-load governed read of the shared-strings part
   alone, capped in bytes. This is the `json_max_input_bytes` analogue: the quantity is charged
   before `openpyxl` turns it into `str` objects, because `read_strings()` runs unconditionally
   inside `ExcelReader.read()` before any worksheet exists (`reader/excel.py:142-152, :228`), so no
   per-row budget can ever observe it.
3. **Streaming projection** — a `ProjectionBudget` charging iterated rows, emitted cell values
   (`len(row)`), and rendered output bytes **per line**, incrementally.

Layer 2 exists because of one measurement and only that measurement: **a 98,700,171-byte
`sharedStrings.xml` passes BOTH existing caps** (12,282,612 compressed < `upload_max_bytes`;
98,702,995 governed-expanded < `ooxml_max_decompressed_bytes`) and costs **604.83 MiB of
`tracemalloc` peak inside `load_workbook` alone with zero rows iterated**, of which 243.60 MiB is
still retained afterwards. That is 2.5x the entire whole-path peak of the largest realistic
workbook measured (238.19 MiB, same instrument).

---

## Architecture Decisions (ADR)

### D1 — Two new modules, format-agnostic budget, `Settings` read by the parser

**Choice**: `infrastructure/parsers/xlsx_bounds.py` exposing
`assert_shared_strings_within_bounds(raw, *, max_shared_strings_bytes)` and `class ProjectionBudget`;
`infrastructure/parsers/xlsx_parser.py` reads `Settings` and passes numbers in. `archive_bounds.py`
is **called, never modified** (frozen constraint).

**Alternatives rejected**: (a) inline in `XLSXParser.parse` — untestable without 100 MB fixtures and
mixes policy with mechanism; (b) in the upload router — transport would own format memory economics
and the bound would not hold for any non-HTTP ingestion path.

**Rationale**: exact precedent — `json_bounds.py` (no `Settings` import) + `json_parser.py`
(reads `Settings`), and `ooxml_max_decompressed_bytes` checked inside `DOCXParser`, not the router.

### D2 — B2 (zip cap alone) is REJECTED, with the measurement that kills it

**Rejected**: relying on `ooxml_max_decompressed_bytes` alone, no object-layer budget.

**Why, measured**: the 4,700,000-unique-string workbook above passes both existing caps and costs
604.83 MiB `tracemalloc` peak before a single row is read. The zip cap bounds *bytes of XML*; the
cost is *Python `str` objects*. Measured closed form: **`49 + L` bytes retained per unique ASCII
shared string** (41-byte CPython 3.12 compact-ASCII header + `L` + one 8-byte list pointer),
confirmed independently by `sys.getsizeof` to within 0.07% at 4.7M strings, plus a constant
**~80 B/string of peak** from `reader/strings.py:read_string_table` calling `node.clear()` without
detaching the emptied `Element`. Worst amplification **6.70x peak vs `sharedStrings.xml` bytes at
L=4**, falling monotonically to 1.001x at L=32,767. B2 is the exact "cap on the wrong quantity"
root cause that escalated the JSON review; tuning its threshold cannot fix a structural blindness.

### D3 — B3 (trusting declared dimensions) is REJECTED, and streaming alone is NOT sufficient

**Rejected**: reading `ws.max_row` / `ws.max_column` / `ws.calculate_dimension()` to pick a strategy
or pre-allocate.

**Why, measured**: on a 3-real-row, 6-real-cell sheet declaring `A1:XFD1048576`, openpyxl reports
`max_row` = 1,048,576, `max_column` = 16,384, `calculate_dimension()` = `"A1:XFD1048576"`.
(`ws.dimensions` does **not exist** on `ReadOnlyWorksheet` — `hasattr` is `False` — so it is
deliberately absent from the forbidden list, per the spec's own note.)

**And the correction that matters**: streaming protects the ROW axis but **not the COLUMN axis**.
`worksheet/_read_only.py:_get_row` computes `max_col = max_col or self.max_column` from the declared
`<dimension>`, then `new_row = [None] * row_width` — so every emitted row is padded to the declared
width. Measured **8,192x value amplification**; 2,000 real rows produced 32,768,000 values and
**250.7 MiB `tracemalloc` peak from 153 KB of worksheet XML**. Therefore the per-cell charge is
levied on **`len(row)`** — values actually emitted — never on real XML cells. Mitigations
(`max_col=`, `reset_dimensions()`) are deliberately NOT used as the primary defence: both are
openpyxl-version-coupled behaviours, and `reset_dimensions()` does not stop the row-index **gap**
vector (1,048,576 rows synthesised from 496 bytes, measured, survives `reset_dimensions()`).

### D4 — Cap derivation (CRITICAL-1) — post-M6 values

Every value derives from a measured slope in `measurements.md`, named with its instrument.
**Reference profile**: 220,000 rows x 12 columns, the M5 shape scaled to the row cap.

| Setting | Value | Derived from (all `tracemalloc` unless stated) |
|---|---|---|
| `xlsx_max_upload_bytes` | `12_582_912` (12 MiB) | governed zip read: the reference profile compresses at **46.8 B/row** (11,233,337 B / 240,000 rows, M5) = 10,296,000 B at 220,000 rows; 12 MiB admits it with **1.22x** headroom. Tighter than the global `upload_max_bytes` (26,214,400), wired through `_FORMAT_MAX_BYTES` (RESIL-001 precedent). |
| `xlsx_max_decompressed_bytes` | `184_549_376` (176 MiB) | **XLSX-specific, replaces DOCX's 100 MiB for this format only.** Max expanded bytes of a workbook that passes every object cap = S (6,291,456) + max rendered cells (**3,050,403** = O / 27.5 B of C1 output per rendered cell) x **worst measured 48.8 B of worksheet XML per cell** (148,859,666) + ~1,000,000 for styles/rels/theme = **156,151,122 B (148.9 MiB)**. Rounded up to 176 MiB; the 18.2% gap is deliberate headroom for styles-heavy workbooks, which are NOT MEASURED. |
| `ooxml_max_members` | `1024` (reused, unmodified) | one member per sheet + shared strings + styles + rels; unchanged from DOCX. Multi-sheet cost is NOT MEASURED — see OQ-3. |
| `xlsx_max_shared_strings_bytes` | `6_291_456` (6 MiB) | **unchanged.** Two measured coefficients now apply, one per ceiling branch (D5): peak **6.745x** and retained **2.667x** of `sharedStrings.xml` bytes, both reproduced at cap size by M6a on an independently-built fixture (M1 measured 6.70x and predicted 2.67x from the `49 + L` closed form). Admits 314,572 unique 4-char or 112,347 unique 40-char strings (20 B and 56 B of XML per string, measured). |
| `xlsx_max_rows` | `220_000` | worst measured absolute per-row peak **432.3 B/row** (M2b's `ht="15" customHeight="1" s="0" customFormat="1"` variant) + **50 B per rendered line** (measured 49.2 B/line = 41-byte `str` header + 8-byte list slot) = **485 B/row** => `485 x 220,000 = 106,700,000 B (101.76 MiB)`. **432.3 is deliberately retained over M6b's 397.3 B/row**: M6b measured the `ht="1"` variant, which is a *less* attributed row than M2b's four-attribute variant, so 432.3 remains the worst measured absolute and 485 is conservative by ~9% against M6b's own composition. |
| `xlsx_max_cells` | `8_000_000` | **unchanged.** Bounds the D3 column-padding and gap vectors, which are **allocation-traffic**, not peak-memory, attacks. Peak contribution is one padded row tuple: `8 B x 16,384 (the format's own column ceiling) = 131,072 B`. Reachability: for *populated* cells `xlsx_max_output_bytes` fires first (at 3,050,403 rendered cells); this cap is the **only** one that sees `None`-padded slots, which render to nothing under C1. |
| `xlsx_max_output_bytes` | `83_886_080` (80 MiB) | measured C1 output **330.5 B/line** at 12 columns => the reference profile needs 72,710,000 B; 80 MiB gives **1.15x** headroom for wider rows. Ceiling term `2 x O` (rendered-lines list + the joined `str`). |

**Instrument-discipline note on one figure I did not propagate.** `measurements.md` states
"2.05x without the whole-output encode". Recomputed from its own raw numbers, that ratio is
**2.147x** (70,893,754 B peak / 33,025,959 B output), and it is exactly `3.147x − 1.0x` (the encoded
copy equals the output bytes). The design uses the mechanism-level decomposition (`1 x O` for the
lines text + `1 x O` for the joined `str`, i.e. **`2 x O`**), which matches the raw measurement, and
**not** the 2.05x figure.

**Every cap is reachable** (a cap that can never fire is the defect that escalated the last review):
S fires on the 98.7 MB shared-strings shape; R fires on the 1,048,576-row gap shape (496 bytes of
XML); C fires on the 16,384-wide padding shape after 488 rows; O fires on a 220,000-row x 30-column
sheet (~182 MB rendered); `xlsx_max_decompressed_bytes` fires on the measured wide-repeat
16,384 x 1,000 profile (521,828,672 B expanded).

**Cross-check against the M6 at-cap fixture** — the corner these caps are supposed to survive, and
the only workbook ever built that maximises the shared table and the row axis simultaneously:
compressed 9,018,957 <= 12,582,912; expanded 93,329,773 <= 184,549,376; shared strings 6,291,449
<= 6,291,456 (7 bytes under); 200,000 rows <= 220,000; 2,400,000 cells <= 8,000,000; output
30,999,844 <= 83,886,080. **Admissible under every cap, and its measured whole-path peak is
136,982,224 B (130.64 MiB) against the 300 MiB ceiling — 2.30x headroom.**

### D5 — Declared ceiling: 300 MiB of `tracemalloc` peak, as a **`max()` over two branches** (post-M6)

> ## STANDING CONDITION ON THIS ENTIRE DERIVATION — an openpyxl VERSION condition, not an lxml dependency condition
>
> **Revision 2 of this section was wrong, and its correction is worth stating plainly.** It read:
> "`openpyxl.xml.functions.iterparse` resolves to `lxml` whenever lxml is installed, and lxml is not
> currently in the dependency graph... if `lxml` ever enters the tree the verdict is invalidated."
> Both halves were false. **`lxml` 6.1.1 was already in `uv.lock` before this change began**, as a
> direct dependency of `python-docx`, and `openpyxl.LXML` is `True` in the project environment —
> and none of it touches the measured paths.
>
> **What actually executes, in openpyxl 3.1.5.** `openpyxl/xml/functions.py` imports `iterparse`
> from `xml.etree.ElementTree` **outside** the `if LXML:` branch, then substitutes
> `defusedxml.ElementTree.iterparse`, whose closure cells are the stdlib `iterparse` and stdlib
> `TreeBuilder`. `lxml` is bound only to `Element`, `SubElement`, `register_namespace`, `QName`,
> `xmlfile`, `XMLParser`, `fromstring` and `tostring`. **Both paths these caps depend on use
> `iterparse` exclusively** — shared-strings materialisation (`reader/strings.py:5, :16, :33`) and
> row streaming (`worksheet/_reader.py:8, :154, :176`). Proven empirically, not only from source:
> openpyxl's `iterparse` yields `xml.etree.ElementTree.Element` while its `fromstring` yields
> `lxml.etree._Element`. **There is no lxml-backed `iterparse` in openpyxl 3.1.5 — the library does
> not offer that configuration, whatever `openpyxl.LXML` reports.**
>
> **The standing condition is therefore a VERSION condition on openpyxl, not a dependency condition
> on lxml.** A future openpyxl release could route `iterparse` through lxml, or `defusedxml` could
> stop being ElementTree-backed; **either would invalidate the disjointness verdict, the 2.667x
> retained coefficient and the 397.3-432.3 B/row retention term, and the caps would need
> re-measuring.** lxml's presence in the graph is not, by itself, a trigger and never was.
>
> **The guard must observe the node type `iterparse` actually yields — NOT `openpyxl.LXML`.** That
> flag reports what openpyxl believes about its own capabilities; it is `True` today while the
> streaming path is stdlib, so a guard on it would assert something true and meaningless. The CI
> guard asserts the **effective** streaming engine by running `iterparse` over a small document and
> checking the yielded node type. `iterparse.__module__` is likewise not a valid observable — it
> reads `defusedxml.common` in the project environment, which is what produced the original false
> alarm.

**Note for apply, so no derivation is built on it**: the apply phase set
`os.environ.setdefault("OPENPYXL_LXML", "False")` in `xlsx_parser.py` and `conftest.py` as a
mitigation for this same false alarm. It is **measurably a no-op for the streaming path** (it moves
`fromstring` and the writer surface only), every M7 number was taken with `OPENPYXL_LXML` asserted
unset, and it is being removed. **No cap, coefficient or test in this design may depend on it
existing.**

**M7 re-measurement of every load-bearing coefficient, project environment, backend asserted before
and after each run** (`measurements.md` lines 925-1431):

| Coefficient | Original (lxml-free venv) | Project env (lxml 6.1.1 + defusedxml 0.7.1) | Delta |
|---|---|---|---|
| Term 1 peak `6.745x` | 6.745x | **6.747x** | +0.03% |
| Term 1 retained `2.667x` | 2.667x | **2.667x** | exact |
| Worst absolute B/row `432.3` | 432.3 | **432.28** | −0.005% |
| Retained B/cell | 38.37 | **38.37** | 0.00 |
| `2 x O` output term (join peak) | 79,329,029 B | **79,329,029 B** | identical |
| Whole-path at cap | 249,757,161 B (238.19 MiB) | **249,755,760 B** | −1,401 B (−0.0006%) |
| **DISJOINTNESS (the `max()` shape)** | `f` = −0.0013 | **`f` = −0.0013** | identical |

The agreement is stronger than "within noise": **the parser that produced both sets of numbers is
the same parser.** The original pass measured the correct engine by accident — its lxml-free venv
resolved `iterparse` to the same stdlib implementation the project environment resolves it to. Its
environment table was wrong about *why*, right about *what*.

Ceiling = **314,572,800 B (300 MiB) of `tracemalloc` peak attributable to `XLSXParser.parse()`** —
unchanged, same instrument and same value as the shipped JSON bound. Justification is a **policy
anchor, not pod arithmetic**: XLSX must not make the parse stage a larger memory citizen than the
already-shipped, already-reviewed JSON bound permits. No cross-instrument inference is used
anywhere in this choice.

**M6 measured the SHAPE of the ceiling, and it is a MAX, not a sum.** The shared-strings transient
(25,141,614 B = 79.9 B/string at N = 314,564) is released *inside* `load_workbook`, before
`iter_rows` can be called: at the instant `load_workbook` returned with zero rows iterated,
`current` was 17,297,311 B while the running peak had been 42,438,229 B — and the running peak then
sat **flat at 40.47 MiB through 10,000 iterated rows**, first crossing only between rows 10,000 and
50,000, climbing from the 16.50 MiB retained baseline rather than from the 40.47 MiB load peak. The
matched ablation (byte-identical worksheet, SHA-256 proven, 200-entry table) puts a number on it:
measured **136,982,224 B** against DISJOINT 137,014,294 (**−0.02%**) and ADDITIVE 162,155,217
(**−15.52%**); overlap fraction **f = −0.0013**, i.e. zero within noise.

```
ceiling >= max(  6.745 x S + F ,                                   <- branch 1: load
                 2.667 x S + F + 485 x R + 2 x O + 131,072  )      <- branch 2: iteration
```

| Branch | Term | Bytes | Derivation |
|---|---|---|---|
| **1 — load** | shared-strings peak | 42,435,871 (40.47 MiB) | `6.745 x xlsx_max_shared_strings_bytes` (M6a; reproduces M1's 6.70x to 0.7% on an independently-built fixture) |
| | `load_workbook` fixed overhead (F) | 2,000,000 (1.91 MiB) | measured 518,103 B (M6a CONTROL) / 531,639 B (M5); reserve rounded up |
| | **Branch 1 total** | **44,435,871 (42.38 MiB)** | |
| **2 — iteration** | shared-strings table, RETAINED through iteration | 16,779,313 (16.00 MiB) | `2.667 x S` (M6a; exactly the `49 + L` closed form's 53.4/20 at L=4) |
| | `load_workbook` fixed overhead (F) | 2,000,000 (1.91 MiB) | as above |
| | iterated rows: openpyxl retention + rendered line objects | 106,700,000 (101.76 MiB) | `485 B/row x xlsx_max_rows` |
| | rendered lines text + the `"\n".join` duplicate | 167,772,160 (160.00 MiB) | `2 x xlsx_max_output_bytes` |
| | one padded row tuple | 131,072 (0.13 MiB) | `8 B x 16,384` (format column ceiling) |
| | **Branch 2 total** | **293,382,545 (279.79 MiB)** | |
| | **`max()` = branch 2** | **293,382,545 (279.79 MiB)** | **<= 314,572,800 (300 MiB)**; margin **21,190,255 B (20.21 MiB, 6.74%)** |

**Which branch binds, and why branch 1 is kept anyway.** At the shipped caps branch 2 out-weighs
branch 1 by **6.60x**, so the binding constraint is *unchanged* from revision 1: the iteration
branch. Branch 1 becomes binding exactly when `4.078 x S > 485 x R + 2 x O + 131,072` — i.e. for
large-table/few-row workbooks, and **M1's 4,700,000-string, 2-row shape is precisely that case**,
the very shape `xlsx_max_shared_strings_bytes` exists to bound. Collapsing the model to the
iteration branch alone would delete the only term that sees it and would silently mis-model any
future change that raises S while lowering R or O. The `max()` is therefore kept in the model
**and in the ceiling test**, whose corpus includes an M1-shaped entry that exercises branch 1 and
would pass vacuously under a single-branch model.

**The decomposition is validated against two independent measurements, not asserted.**
- M5's 100,000-row fixture (no `ht` attribute, so ~85 B/row openpyxl + 50 B/line):
  `2 x 33,025,959 + 135 x 100,000 + 531,639 = 80,083,557 B` vs **measured 70,893,754 B** — 1.13x
  conservative.
- M6's at-cap fixture: `2.667 x 6,291,449 + 485 x 200,000 + 2 x 30,999,844 + 2,000,000 =
  177,778,982 B` vs **measured 136,982,224 B** — 1.30x conservative. M6b's own attribution of that
  peak (17,297,311 retained table + 79,457,321 openpyxl rows + 40,227,592 lines list) shows the
  485 B/row coefficient covers the measured 397.3 B/row + 46.14 B/line with ~9% to spare.

**The whole-output UTF-8 encode is deliberately excluded, by design.** M5b measured a THREE-way
coexistence — lines list (36.19 MiB) + joined `str` (31.5 MiB) + `bytes` from encoding the whole
output (31.5 MiB) = 99.2 MiB, matching the observed 99.11 MiB. `parse()` returns `str` and **never
encodes the joined whole**; `ProjectionBudget.charge_output` encodes each LINE individually, exactly
as `json_bounds.FlattenBudget.charge_output` already does. That measurably removes the third term.

**`2 x O` is deliberately NOT relaxed, although M6e saw a second disjointness.** M6e observed that
openpyxl's per-row retention is released when iteration completes — strictly before the join runs —
so in that fixture the O(rows) term and the joined-`str` duplicate also never coexisted. But that
fixture reached only **0.41x** of `xlsx_max_output_bytes`, so which branch binds *at* the output cap
was not determined, and at a larger O the join branch could overtake the iteration branch. Relaxing
Term 3 on an untested extrapolation is exactly the move this change exists to prevent. Recorded as
**OQ-7**, not spent.

**A false positive this re-derivation does NOT close, with the trade now priced.** A 220,000-row
spreadsheet whose text column holds 220,000 *unique* 40-character strings needs ~12.3 MB of shared
strings and is still rejected by `xlsx_max_shared_strings_bytes`. The exchange rate is now measured
rather than guessed: doubling S to 12,582,912 costs `2.667 x 6,291,456 = 16,779,313 B` in the
binding branch, i.e. **13,548 rows** off `xlsx_max_rows` (branch 1 would still be non-binding at
that S: `6.745 x 12,582,912 + 2,000,000 = 86,871,741 B`). No cap is moved on this basis without a
decision; the number is recorded so the user can make one.

### D6 — The additivity experiment: RUN, and what its result actually bought

`measurements.md` APPENDIX M6 (line 589+) is the experiment §D6 specified, executed. The original
587 lines are byte-identical, so nothing this design cites by `file:line` moved.

**Verdict: DISJOINT — not additive, and not partially additive.** Fixture VERIFIED by
unzip-and-count: 314,564 `<si>` elements, all `<t>` of length 4, declared `uniqueCount` 314,564,
6,291,449 B (7 bytes under the cap); 200,000 rows / 2,400,000 cells / 200,000 rows carrying
`ht="1"`; the ablation CONTROL's worksheet is byte-identical by SHA-256. Two confirmations
independent of the primary discrimination:

- the per-row iteration increment measured **with** a 6 MiB table (596.71 B/row) and **without** one
  (598.58 B/row) agree to **0.31%** — under the additive model they could not;
- a referenced-distinctness ablation (200 vs 214,564 distinct indices cited from the same table)
  agrees to **0.0017%**, proving the orphaned-entry construction did not bias the result.

**D6's own forecast, corrected rather than taken on faith.** D6 predicted `xlsx_max_rows` ≈ 250,000.
The coefficient landed exactly (predicted 2.67x, measured **2.667x**), but the row forecast was
arithmetically optimistic:

| Step | Value | Why |
|---|---|---|
| Term 1 before | 42,152,755 B | `6.70 x S`, additive model |
| Term 1 after | 16,779,313 B | `2.667 x S`, iteration branch |
| **Freed** | **25,373,442 B** | |
| D6's forecast | `+52,316 rows` → ~250,000 | divides the freed bytes by `485 B/row` — **the row term alone** |
| **Actual exchange rate** | **1,238.54 B/row** | `485 + 2 x 376.77`: rows and output MUST move together. 250,000 rows x 330.5 B/line = 82,625,000 B would have exceeded the old 75,497,472 output cap, making the row cap unreachable for the 12-column reference profile — the same incoherence revision 1 avoided. `376.77 = 1.14 x 330.5` preserves revision 1's output headroom factor. |
| **Rows actually bought** | **+20,486** | `25,373,442 / 1,238.54` |
| **Shipped** | `xlsx_max_rows` **220,000** and `xlsx_max_output_bytes` **83,886,080** | rounded to round values; the residual stays in the ceiling margin |

Margin moves 7.09% → **6.74%** deliberately: the freed budget was spent on capability, not on
padding, and 6.74% still covers what M6 left unmeasured (OQ-3, OQ-5, OQ-7, and Terms 4+5 in
combination). `xlsx_max_upload_bytes` and `xlsx_max_decompressed_bytes` then follow **mechanically**
from the new R and O (D4) — they are consequences, not independent choices.

**What M6 did NOT close**, carried into Open Questions unchanged: whether the iteration branch or the
join branch binds at the output cap (OQ-7); Terms 4 and 5 in combination with 1-3, on a fixture
maximising the column axis simultaneously; Linux `VmHWM` (OQ-1); the XML backend (OQ-4 — since
closed by M7, see D5); multi-sheet (OQ-3).

### D7 — Shared-strings part resolution is load-bearing, and its path MUST be verified against the installed openpyxl

The layer-2 cap only holds if it charges **the member openpyxl actually reads**. A workbook
declaring a non-conventional target would bypass a cap keyed to the literal `xl/sharedStrings.xml`
path — and the only remaining bound would be `xlsx_max_decompressed_bytes`, i.e. 176 MiB x 6.745 =
**1.24 GB of peak**, which is exactly the structural blindness this change exists to close.

**Updated by M6 (source reading of the installed 3.1.5, explicitly NOT a measurement).** openpyxl
resolves the shared-strings part through the **content-type manifest**:
`ExcelReader.read_strings` -> `self.package.find(SHARED_STRINGS)` -> `ct.PartName[1:]`, i.e.
**`[Content_Types].xml`** — **not** `xl/_rels/workbook.xml.rels` (revision 1's guess) and **not** the
literal path.

**This does not close the risk; it relocates it.** A non-conventional path is still declarable
*through* `[Content_Types].xml`, so the cap MUST charge the part resolved that way. Binding
requirements for apply, unchanged in force:

1. `assert_shared_strings_within_bounds` parses `[Content_Types].xml` (itself a small member, read
   under the same governed discipline), finds the `Override` whose `ContentType` is the
   shared-strings content type, and charges **that** `PartName`. The conventional path is a
   fallback, never the primary lookup.
2. Re-confirm the resolution against `openpyxl/reader/excel.py` at the **pinned installed version**
   during apply — this design records a source reading taken in a scratch venv, not a pin.
3. A **RED test** using a workbook whose shared-strings part sits at a non-conventional path
   declared through `[Content_Types].xml`. This test is the actual proof; items 1-2 are how it
   passes.

A missing part is **not** an error (openpyxl-written workbooks have none — see D10) and charges 0;
openpyxl finds none either and produces an empty table.

Inline strings (`t="inlineStr"`, what openpyxl itself writes) are not deduplicated and never enter
this table; they materialise transiently per row and are bounded by the per-cell and output caps.

### D8 — Charge sites, mirroring `FlattenBudget` exactly

| Charge | When | Cap | Bounds |
|---|---|---|---|
| `assert_shared_strings_within_bounds` | governed chunked read of the shared-strings member, **before** `load_workbook`; aborts mid-read at the cap, never reads `ZipInfo.file_size` | `xlsx_max_shared_strings_bytes` | Term 1 |
| `charge_row()` | on each row yielded by `iter_rows`, **before** anything is rendered | `xlsx_max_rows` | Term 2 |
| `charge_cells(len(row))` | immediately after the row tuple is received, **before** any value is rendered | `xlsx_max_cells` | D3's column axis + the gap vector |
| `charge_output(line)` | after the line is rendered, **before** it is appended | `xlsx_max_output_bytes` | Term 3 |

Each raises `ParseError` naming **its own** setting. `charge_row` fires for every iterated row
regardless of whether C1 renders it — satisfying the spec's requirement that the row cap must not
depend on a projection detail to stay safe.

### D9 — Multi-tenancy and RBAC impact (`rules.design` (c))

| Concern | Assessment |
|---|---|
| Tenant isolation | `XLSXParser` is a pure `bytes -> str` function with no tenant identity, no DB, no storage. The upload endpoint enforces `require(Action.WRITE)` and sets the tenant GUC inside its transaction (`api/routers/sources.py`); the worker sets its own GUC from the queue payload. **This change introduces no new tenant-scoped surface.** |
| RBAC | Unchanged. XLSX becomes visible through `GET /projects/{id}/sources/formats`, which already requires `Action.READ`; `/formats` derives from the live registry, so no new authorisation branch exists. |
| Per-tenant caps | **Deliberately none.** All six caps are global `Settings`, so no tenant can raise its own limits, and the `/formats` response advertises the identical `xlsx_max_upload_bytes` to every tenant via `resolve_max_bytes`. |
| Noisy neighbour | The worker runs `max_jobs = 1`, so one XLSX job at the caps occupies the worker for its whole duration and delays every other tenant's queue — the same property JSON's D7 named. The caps bound the magnitude; they do not make the worker concurrent. Recorded, not solved here. |
| Data exposure | None. Projected text follows the existing per-source chunk/RLS path unchanged. |

### D10 — Fixture strategy is constrained by a measured openpyxl limitation

**openpyxl 3.1.5 never writes `xl/sharedStrings.xml`** — verified in both normal and
`write_only=True` mode; every string cell is emitted as `t="inlineStr"`. **A fixture built with
openpyxl therefore cannot exercise the shared-strings code path at all**, which is the single
highest-cost path in this design.

**Choice**: commit `apps/backend/tests/support/xlsx_attack_corpus.py` — a hand-authored,
format-legal package builder (plain string templates + `zipfile`), mirroring
`tests/support/json_attack_corpus.py`'s role. Every fixture it produces is verified by re-opening
the bytes as a plain zip and counting `<si>` / `<row ` / `<c ` elements before use — the
measurement pass's own discipline, carried into CI.

**Alternatives rejected**: (a) committing real Excel-produced `.xlsx` binaries — opaque to review,
unverifiable in a diff, and no Excel/LibreOffice is available in this toolchain; (b) generating
fixtures with openpyxl — measurably cannot reach the path.

---

## Sequence Diagram (`rules.design` (a))

```
Worker        XLSXParser        archive_bounds      xlsx_bounds        openpyxl
  |                |                   |                 |                 |
  |-- parse(raw) ->|                   |                 |                 |
  |                |-- assert_decompression_within_bounds(raw, 176 MiB, 1024)
  |                |                   |  governed chunked read, ZipInfo.file_size NEVER read
  |                |<-- ParseError -----|  (outside try/except: message reaches the operator verbatim)
  |                |                   |                 |                 |
  |                |-- assert_shared_strings_within_bounds(raw, 6 MiB) --->|
  |                |                   |  resolve part via [Content_Types].xml (D7), chunked, abort at cap
  |                |<-- ParseError ---------------------|                 |
  |                |                   |                 |                 |
  |                |-- load_workbook(BytesIO(raw), read_only=True, data_only=True) ------->|
  |                |                   |                 |  read_strings() materialises the table
  |                |                   |                 |  (already bounded above: 6 MiB x 6.70)
  |                |<---------------------------------------------- workbook |
  |                |                                                          |
  |                | for ws in wb.worksheets:            [sheet order = workbook order]
  |                |   for row in ws.iter_rows(values_only=True):
  |                |     budget.charge_row()             -> ParseError (xlsx_max_rows)
  |                |     budget.charge_cells(len(row))   -> ParseError (xlsx_max_cells)
  |                |     line = render_C1(sheet, header, row)   [None values skipped]
  |                |     budget.charge_output(line)      -> ParseError (xlsx_max_output_bytes)
  |                |     lines.append(line)
  |                |                                                          |
  |                | if not lines and data_only:  wb.close(); del wb          |  <- D-P2 retry,
  |                |   load_workbook(..., data_only=False); repeat projection |     peaks sequential
  |                |                                                          |
  |<-- "\n".join(lines) ---|   ("" -> existing no_text_extracted path)        |
```

`ws.max_row` / `ws.max_column` / `ws.calculate_dimension()` appear nowhere in this flow (D3).
Every charge precedes the allocation it pays for.

---

## Product Decisions — **NOT USER-CONFIRMED**

> Execution mode is automatic, so none of these could be asked interactively. Each is decided with a
> rationale below and each is **open to the user's objection before apply**. The spec tagged the
> affected scenarios as working assumptions; decisions D-P1, D-P2 and D-P4 map to those tags.
>
> **Revision 2 status**: **D-P2 is now USER-CONFIRMED**, including its accepted mixed-workbook gap.
> D-P1 and D-P3..D-P7 remain unconfirmed working assumptions. D-P3's value changed as a mechanical
> consequence of the M6 re-derivation (see D4/D6), not as a reopened decision.

| # | Question | Decision | Rationale |
|---|---|---|---|
| **D-P1** | Header row | **Heuristic with a documented fallback.** Row 1 is a header iff it has >=1 non-empty value, **every** non-empty value in it is a `str`, and all its non-empty values are distinct. Otherwise: no header, and labels fall back to the Excel column letter (`A:`, `B:`, ... via `openpyxl.utils.get_column_letter`). Detection is per sheet, on the first row `iter_rows` yields — never via `ws.max_row`. | A wrong guess degrades every following line's self-description (proposal risk 5). Type-homogeneity + distinctness are the two properties a label row has and a data row usually lacks. Column letters keep the fallback meaningful to a spreadsheet user instead of emitting `col_1`. |
| **D-P2** ✅ **user-confirmed** | Formulas | **`data_only=True`, single load. If and only if the whole projection yields ZERO lines, close and drop the workbook, then retry once with `data_only=False` and project formula sources.** Two loads never coexist, so their peaks are sequential, not additive — the same disjointness M6 measured for the load/iteration terms, here enforced by construction rather than observed. | **The spec's working assumption ("cached value, falling back to formula source") is not implementable per cell in one pass** — `data_only` is fixed at load time and openpyxl discards the other representation, and with `values_only=True` a formula-without-cache is indistinguishable from an empty cell (both `None`). The alternatives were: `data_only=False` always (degrades every Excel-saved workbook's numbers into `=SUM(...)` strings — a much larger, much more common loss), or a second load always (re-pays the dominant measured memory term). **Disclosed limitation**: a workbook with SOME cached and SOME uncached formulas still renders the uncached ones as empty. This is a documented gap, not a solved problem. `data_only`/formula cost is NOT MEASURED (`measurements.md` item 2). |
| **D-P3** | Per-format upload cap | **Yes — `xlsx_max_upload_bytes = 12_582_912` (12 MiB)**, wired through `_FORMAT_MAX_BYTES` (RESIL-001 precedent). Raised from revision 1's 10 MiB as a mechanical consequence of `xlsx_max_rows` moving to 220,000. | Derived in D4. It does **not** eliminate the post-upload rejection window entirely — impossible for a compressed container, whose ratio spans a measured 8.64x-20.6x for realistic profiles and 364.5x format-legal — but at the M5 realistic 8.84x a 12 MiB upload expands to 111 MB, well inside the 176 MiB container cap, and the worst-ratio shape that would exceed it (the 20.6x categorical profile, 32.02 B/row compressed) reaches ~393,000 rows at 12 MiB and is rejected by `xlsx_max_rows` regardless — so the container cap opens **no new** rejection window. |
| **D-P4** | All-empty workbook | **`""` -> the existing `no_text_extracted` failure path.** No hard parse error. | JSON precedent, and the spec scenario. Also the terminal state of D-P2's retry. |
| **D-P5** | Multi-sheet naming | **Sheet name is the first segment of every line**: `Sheet1 \| Producto: Widget A \| Precio: 120.` Sheets processed in workbook order; header detection per sheet; ONE budget shared across all sheets. | Matches the frozen C1 example verbatim. A workbook-global budget is required — per-sheet budgets would let N sheets multiply the ceiling by N. |
| **D-P6** | Empty cells | **Skipped** — no `label: ` segment emitted; a row whose emitted values are all `None` produces **no line at all**. | Mirrors JSON's "empty container contributes nothing", and it is what makes the measured gap vector render 9 output bytes instead of 7,340,028 (C3-style) from 496 bytes of XML. The row cap charges the row anyway (D8), so safety does not depend on this. |
| **D-P7** | Dates | `datetime` -> `isoformat()`; a `datetime` at exactly midnight -> `date().isoformat()` (`2024-01-15`); `date`/`time` -> `isoformat()`. Render order: `None` (skip) -> **`bool`** -> `datetime` -> `date` -> `time` -> `str(value)`. | A bare `str()` yields the embedding-unfriendly `2024-01-15 00:00:00` for a date-only cell. `bool` MUST precede any numeric branch (`bool` is an `int` subclass — JSON's `_render_leaf` gotcha, verbatim). `datetime` MUST precede `date` (subclass). Accepted cost: a genuine midnight timestamp renders as a bare date. Date-cell allocation cost is NOT MEASURED (`measurements.md` item 5). |

**Enumerated and dismissed with reasons** (proposal risk 6): **merged cells** — a `<mergeCells>` list
of ranges, cost NOT MEASURED but bounded by `ooxml_max_decompressed_bytes` as ordinary member bytes;
no dedicated cap, and the projection reads values only. **32,767-char cell ceiling** — a
FORMAT-level limit, not attacker-adjustable, and measured to be the *least* dangerous shape
(1.001x amplification at L=32,767; amplification is worst at the SHORTEST strings, 6.70x at L=4).

---

## File Changes

| File | Action | Description |
|---|---|---|
| `apps/backend/src/mobeats_kb/infrastructure/parsers/xlsx_bounds.py` | Create | `assert_shared_strings_within_bounds` + `ProjectionBudget`. No `Settings` import, no XLSX policy — mirrors `json_bounds.py`. |
| `apps/backend/src/mobeats_kb/infrastructure/parsers/xlsx_parser.py` | Create | `XLSXParser`. Zip bound -> shared-strings bound -> `load_workbook` -> C1 projection. Reuses JSON's `bool`-before-numeric render order. |
| `apps/backend/src/mobeats_kb/infrastructure/parsers/archive_bounds.py` | **Reused, NOT modified** | Called with XLSX-specific numbers (D4). |
| `apps/backend/src/mobeats_kb/api/settings.py` | Modify | 6 new fields, each with its D4/D5 derivation and instrument in the comment (the `json_max_input_bytes` comment is the template). |
| `apps/backend/src/mobeats_kb/infrastructure/parsers/parser_factory.py` | Modify | `_REGISTRY["...spreadsheetml.sheet"] = XLSXParser()` + import. |
| `apps/backend/src/mobeats_kb/api/schemas/formats.py` | Modify | `_FORMAT_META` entry `("Excel Spreadsheet (XLSX)", (".xlsx",))` **and** `_FORMAT_MAX_BYTES` entry -> `"xlsx_max_upload_bytes"`, **same commit** (drift gate). |
| `apps/backend/pyproject.toml` | Modify | `openpyxl` in `[project.dependencies]` (NOT `dev`) + `"openpyxl"` added to the import-linter `forbidden_modules` list alongside `pypdf`/`docx`/`charset_normalizer`. **`openpyxl` SHOULD be version-pinned or bounded**: D5's standing condition is a version condition, and an openpyxl upgrade is the change that could invalidate the coefficients. No constraint on `lxml` is needed or wanted — it is already present via `python-docx` and does not touch the measured paths. |
| `apps/backend/uv.lock` | Modify | Mechanical (`uv lock`). |
| `apps/backend/tests/support/xlsx_attack_corpus.py` | Create | D10 hand-authored package builder + shape verifier. |
| `apps/backend/tests/unit/test_xlsx_parser.py` | Create | Behaviour + per-cap tests at shrunk caps (`monkeypatch.setenv`). |
| `apps/backend/tests/unit/test_xlsx_memory_ceiling.py` | Create | D5 ceiling per branch, shipped defaults, `tracemalloc`, **no timing assertion**. Includes the D5 standing-condition backend guard (`iterparse.__module__`). |
| `apps/backend/tests/unit/test_text_parsers.py` | Modify | The two RELI-001-lineage pinned registry tests (CRITICAL-2). Nothing to delete — no `test_application_xlsx_is_not_registered` exists. |
| `apps/backend/tests/unit/test_formats_contract.py` | Unchanged | Drift gate; fails until the `_FORMAT_META` entry lands. |
| `docs/architecture/estado-actual.md:12` | Modify | Roadmap line, non-blocking. |

---

## Interfaces / Contracts

```python
# xlsx_bounds.py — format-agnostic, no Settings import (mirrors json_bounds.py)
def assert_shared_strings_within_bounds(raw: bytes, *, max_shared_strings_bytes: int) -> None:
    """Governed chunked read of the shared-strings part ONLY. Aborts mid-read at the cap.
    ZipInfo.file_size is never consulted. A missing part charges 0 and is NOT an error (D7/D10)."""

class ProjectionBudget:
    __slots__ = ("rows", "cells", "output_bytes", "max_rows", "max_cells", "max_output_bytes")
    def __init__(self, *, max_rows: int, max_cells: int, max_output_bytes: int) -> None: ...
    def charge_row(self) -> None: ...                # BEFORE anything in the row is rendered
    def charge_cells(self, n: int) -> None: ...      # n == len(row), the EMITTED width (D3)
    def charge_output(self, line: str) -> None: ...  # per LINE; never the joined whole (D5)
```

Import-linter: `xlsx_bounds` imports only `parsers.base`; `xlsx_parser` imports `api.settings`
(established precedent, `docx_parser.py:28`) and `openpyxl` (confined to `infrastructure/parsers/`).
No new layer edges.

`XLSXParser.parse()` raises **only** `ParseError`, per the `Parser` ABC. openpyxl raises `BadZipFile`,
`InvalidFileException`, and `KeyError` for malformed packages — all wrapped, with the two bound
calls placed **outside** the `try` so their diagnostics reach the operator verbatim.

---

## Testing Strategy

| Layer | What to test | Approach |
|---|---|---|
| Unit (behaviour) | C1 rendering with terminal punctuation; a chunk boundary snapping at a row edge; `bool` before numeric; D-P1 header heuristic + no-header fallback; D-P5 sheet prefix; D-P6 empty-cell skip; D-P7 date rendering incl. midnight; malformed bytes -> `ParseError` | Hand-authored fixtures (D10); caps shrunk via `monkeypatch.setenv` (the autouse `get_settings` cache clear already exists) |
| Unit (per cap) | Each of the 5 object/container caps fires with an error message naming **its own** setting, and aborts within one unit of crossing | Shrunk caps; assert message content, not just exception type |
| Unit (corpus) | Measured attack shapes: 4.7M-string table (**branch-1 shape — the ceiling test passes vacuously without it**); 16,384-wide declared-column padding; the 1,048,576-row gap from 496 bytes; wide-repeat 16,384 x 1,000; **shared-strings part at a NON-conventional path declared through `[Content_Types].xml` (D7)**; a formula-only uncalculated workbook (D-P2) | `xlsx_attack_corpus.py`; every fixture shape verified by unzip-and-count before use |
| Unit (backend guard) | Run `openpyxl.xml.functions.iterparse` over a small document and assert the **node type it yields** is `xml.etree.ElementTree.Element` — i.e. the EFFECTIVE streaming engine, empirically | Standing condition of D5, and the guard's observable is the whole point. **Do NOT assert `openpyxl.LXML`** (already `True`, and meaningless for this path) and **do NOT assert `iterparse.__module__`** (reads `defusedxml.common` in the project environment — this is exactly what produced the original false alarm). A future openpyxl release that routes `iterparse` through lxml, or a `defusedxml` that stops being ElementTree-backed, **fails this test** and lands the maintainer on D5 instead of silently inheriting an invalidated derivation |
| Unit (no-declared-dimension) | Assert no code path reads `ws.max_row` / `ws.max_column` / `ws.calculate_dimension()` | Spy/patch those attributes on `ReadOnlyWorksheet` to raise; the suite must stay green. `ws.dimensions` is deliberately NOT spied — it does not exist |
| Memory ceiling | No workbook passing the caps drives `parse()` peak above 314,572,800 B, checked **per branch**: the M1-shaped large-table/few-row entry for branch 1, the M6-shaped at-cap entry for branch 2 | `tracemalloc`, shipped defaults, **no timing assertion** (JSON D6's separation). Ports `d6_run.py full iter` as a permanent gate: it re-measures the at-cap whole-path peak live (130.64 MiB observed) instead of asserting a copied number, and its time-sampled curve would catch a future openpyxl release that starts retaining the shared-strings parse tree past `load_workbook` — the exact behaviour D5's `max()` shape depends on |
| False positives | The M5-shaped realistic **220,000-row x 12-col** reference profile is **accepted** and returns full text; so is M6's at-cap FULL fixture (6,291,449 B of shared strings + 200,000 `ht`-attributed rows) | Shipped defaults |
| Registry (CRITICAL-2) | `isinstance(ParserFactory().get_parser(<xlsx mime>), XLSXParser)`; `<xlsx mime> in list_supported_types()` | Mirrors `test_text_parsers.py:235-261` exactly |
| Expansion headroom | XLSX profile table re-measured live, MG-1 style, against `xlsx_max_decompressed_bytes` | Port the M3 governed-read profile table as a permanent gate |
| Mutation | Removing any one bound fails >=1 test | Manual mutation checklist in tasks |

**Fixture constraint carried into every row above**: no shared-strings fixture may be generated with
openpyxl (D10). A test that "exercises the shared-strings path" using an openpyxl-written workbook
exercises `inlineStr` instead and proves nothing.

## Threat Matrix

**N/A** — this change introduces no routing, shell command, subprocess, VCS/PR automation,
executable-file classification, or process-integration boundary. The resource-exhaustion surface is
the entire subject of D2-D8 and is bounded there, with a dedicated attack corpus.

## Migration / Rollout

No migration, no Terraform, no Helm, no feature flag. XLSX never reached production, so there is
nothing to un-ingest and no retroactive re-scan. Adding the `_REGISTRY` entry makes the format appear
via `/formats` with zero frontend changes. Rollback is the proposal's 6-step sequence, unchanged;
`archive_bounds.py` is untouched, so nothing rolls back there.

**Delivery**: the user elected a **single PR with `size:exception` recorded**, against the chained-PR
recommendation. At ~600-650 authored production lines this classifies **HIGH** review tier, so
post-apply review is the **full 4R set** (`review-risk`, `review-resilience`, `review-readability`,
`review-reliability`) rather than a single dominant-risk lens. `sdd-tasks` should forecast against
that resolved decision rather than re-proposing slices.

## Open Questions

- [ ] **OQ-1 (ceiling vs pod)** — the 300 MiB ceiling is a `tracemalloc` policy anchor. **No pod
      arithmetic is offered**, because Linux `VmHWM` for XLSX is NOT MEASURED and the only
      whole-process figures available are Windows `PeakWorkingSetSize` (392.11 MiB at the M5 at-cap
      case), which must not be compared against the 1536Mi limit or the repo's 851.3 MiB Linux
      `VmHWM`. A Linux `VmHWM` measurement of one at-cap XLSX job belongs in `sdd-verify`; if it
      shows generous headroom, raising the ceiling above 300 MiB is a legitimate follow-up.
- [x] **OQ-2 (additivity, D5/D6) — CLOSED by `measurements.md` APPENDIX M6.** Verdict **DISJOINT**
      (overlap fraction −0.0013). The ceiling is now a `max()` over two branches; `xlsx_max_rows`
      rose to 220,000, not the ~250,000 D6 forecast — see D6 for why that forecast was optimistic.
- [ ] **OQ-3 (multi-sheet)** — per-sheet parser overhead across N sheets is NOT MEASURED, and M6 did
      not change this (every M6 fixture is single-sheet). Budgets are workbook-global (D-P5) so the
      object caps hold, but `ooxml_max_members` = 1024 permits many sheets and the fixed per-sheet
      parser cost is unquantified.
- [x] **OQ-4 (toolchain coupling) — CLOSED by M7, with a correction to how it was framed.** The
      question was "what happens if `lxml` enters the dependency graph". It already had — `lxml`
      6.1.1 via `python-docx`, with `openpyxl.LXML` `True` — and the answer is **nothing**: openpyxl
      3.1.5 imports `iterparse` from the stdlib outside its `LXML` branch, and both measured paths
      use `iterparse` exclusively. Every coefficient re-measured in the project environment to
      within 0.03%, and the disjointness verdict is identical to four decimal places. **The
      surviving condition is a VERSION condition on openpyxl** (see D5), guarded by asserting the
      node type `iterparse` actually yields — never `openpyxl.LXML`, which is already `True` and
      says nothing about the streaming path.
- [ ] **OQ-7 (output-cap branch, new — from M6e)** — M6e observed that openpyxl's per-row retention
      is released before the `"\n".join` runs, so the O(rows) term and the joined-`str` duplicate did
      not coexist either. It was measured at only **0.41x** of `xlsx_max_output_bytes`, so which of
      the two binds AT the output cap is undetermined. `2 x O` is kept unrelaxed until a fixture
      sized to the output cap settles it. Relaxing it would buy up to 80 MiB of ceiling.
- [ ] **OQ-8 (Terms 4+5 in combination, from M6; still open after M7)** — no fixture has maximised
      the column axis (the 16,384-wide declared-column lie) *simultaneously* with the shared table
      and the row axis, and M7 did not re-measure the 131,072 B padded-row-tuple term either (it was
      outside that pass's scope). Its mechanism — one row tuple of 16,384 slots — has no XML-backend
      dependency, and it is unlikely to change a `max()`, but that is reasoning and no measured
      number stands behind it.
- [ ] **OQ-5 (non-ASCII)** — the `49 + L` closed form is ASCII-only (CPython compact-ASCII `str`).
      Non-Latin shared-strings tables were NOT MEASURED and their amplification could differ in
      either direction.
- [ ] **OQ-6 (product decisions)** — **D-P2 is now USER-CONFIRMED**, including its accepted
      mixed-workbook gap (a workbook with some cached and some uncached formulas still renders the
      uncached cells as empty). **D-P1 and D-P3..D-P7 remain working assumptions, not
      user-confirmed**, and the user may still object before apply. D-P3's *value* changed as a
      mechanical consequence of the M6 re-derivation, not as a reopened decision.
- [ ] **OQ-9 (shared-strings part resolution, D7)** — M6 recorded that openpyxl 3.1.5 resolves the
      part through `[Content_Types].xml` (source reading, not a measurement). That relocates the
      risk rather than closing it: a non-conventional path is still declarable through
      `[Content_Types].xml`, so the RED test in D7 remains a hard requirement, and the resolution
      must be re-confirmed against the pinned installed version during apply.
