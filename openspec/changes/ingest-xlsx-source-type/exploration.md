# Exploration: `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` (XLSX) ingestion

> Scope: XLSX ONLY. PPTX is a separate, later change (`ingest-pptx-source-type`) and is
> explicitly out of scope here — do not design for both. This exploration does not implement
> anything; it reads code and reports. **No code-execution tool was available in this session**
> (only Read/Grep/Glob/WebFetch/WebSearch/mem_save — no Bash/Python execution, no file Write). Every
> number below that would normally require running code (openpyxl memory behavior, per-cell/
> per-string CPython overhead, a real XLSX corpus's expansion ratio) is explicitly labelled
> `NOT MEASURED` rather than invented.
>
> **Corrected 2026-08-17 after orchestrator gatekeeper review** (3 corrections applied — see
> "Corrections applied" section at the end for the full record, including one point where the
> orchestrator's literal claim was independently re-verified and found imprecise, then refined
> with evidence rather than blindly inverted).

## Current State — verified against `dev`

### The registry is the sole authority, and XLSX is anticipated but not present

`infrastructure/parsers/parser_factory.py:62-80` — `_REGISTRY` currently maps `application/pdf`,
DOCX's full OOXML MIME, `text/plain`, `text/markdown` (aliased to `TXTParser`), and
`application/json` (to `JSONParser`). `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
is NOT a key. `UnsupportedFormatError.__init__` (line ~48) already has a
comment anticipating this: "a new registered format (e.g. XLSX, frozen decision 10) never needs a
second, independently-maintained copy here" — the registry is genuinely the only place format
membership must be added; `api/schemas/formats.py`'s `_FORMAT_META` is metadata-only and degrades
gracefully if missing (never blocks, but `tests/unit/test_formats_contract.py` — the drift gate —
fails CI if a registered key has no metadata).

`docs/architecture/estado-actual.md:12` states the roadmap explicitly: "MD/JSON → XLSX/PPTX → OCR" —
this change is the next item, confirmed.

### No XLSX code, no XLSX dependency exists today

- Grep for `xlsx|openpyxl|spreadsheet|worksheet` across the repo: 5 hits, all incidental
  (a "spreadsheet/console copy-paste" comment in an unrelated design.md, and a CreateSourceForm
  test match that is not about xlsx). **Zero XLSX-specific code exists.**
- Grep for `is_not_registered` in the test suite: only `test_application_json_is_not_registered`
  is referenced, and only in a comment (`tests/unit/test_text_parsers.py:223`) noting it was
  ALREADY DELETED in the same commit that registered JSON — it no longer exists as a live test.
  **No `test_application_xlsx_is_not_registered`-style test exists in this repo today.** There is
  nothing to remove in the same commit that registers XLSX.

### Dependency tree — openpyxl is a NEW production dependency; pandas does not help

- `apps/backend/pyproject.toml` — no `openpyxl`, no `xlrd`, no `pandas` anywhere in
  `[project.dependencies]` or the `dev` group's declared list.
- `uv.lock` grep for `name = "pandas"` — pandas IS present in the lock file, but only as a
  **transitive dependency of `ragas`** (the `dev` dependency-group's eval framework), never
  imported by application code, and never usable in production even if it were: it lives in
  the `dev` group, which is excluded from the production image (`uv sync --frozen --no-dev`,
  same reasoning `python-multipart`'s own placement comment documents at `pyproject.toml:39-47`).
  `openpyxl`/`xlrd` do not appear in the lock at all — `pandas.read_excel()` would need one of
  them as an engine anyway, so routing through pandas would add a HEAVIER dependency graph
  (pandas itself plus numpy plus an xlsx engine) for zero capability gain over using the xlsx
  engine library directly.
- **Recommendation**: `openpyxl` (read-only mode) is the standard, de facto Python library for
  reading XLSX — same category as `python-docx`/`pypdf`/`charset-normalizer` already in
  `[project.dependencies]`: a library that implements a published open format (OOXML
  SpreadsheetML / ECMA-376), not a vendor/proprietary API client. This is consistent with the
  project's existing "standard protocols, no vendor SDK" convention (the import-linter contract
  comment at `pyproject.toml:246-254` names exactly this category: "Parser vendor libs (ADR-020 /
  B3.8)... MUST be confined to infrastructure/parsers/"). `openpyxl` would need adding to that
  SAME `forbidden_modules` list (alongside `pypdf`, `docx`, `charset_normalizer`, `tokenizers`,
  `google`) in the "Domain/application/ports/rag are pure" import-linter contract.
- `openpyxl.load_workbook(BytesIO(raw), read_only=True, data_only=<TBD>)` +
  `worksheet.iter_rows(values_only=True)` is the standard low(er)-memory read path: `read_only=True`
  makes openpyxl parse each worksheet's XML via a streaming/iterator approach instead of building
  a full in-memory object graph for every cell up front (the default, non-read-only mode holds a
  `Cell` object for literally every populated cell in memory simultaneously — categorically worse).
  This is documented library behavior, **NOT MEASURED in this repo.**

## The Memory Bound — core risk, NEW risk surface beyond `archive_bounds.py`

### What is REUSED as-is

XLSX is OOXML — a zip container, exactly like DOCX. `archive_bounds.assert_decompression_within_bounds()`
(`infrastructure/parsers/archive_bounds.py:32`) is explicitly
format-agnostic by design (its own docstring: "a future XLSX/PPTX parser can reuse it unmodified") —
it takes only raw bytes + numeric bounds, no DOCX knowledge, no `Settings` import. It should be
called BEFORE `openpyxl.load_workbook(...)`, exactly as `docx_parser.py:50-54` calls it before
`docx.Document(...)`, OUTSIDE any try/except so the diagnostic isn't relabelled. This closes:
zip bombs, an oversized `sharedStrings.xml`/worksheet-XML member, and (via `max_members`) an
explosion in the NUMBER of zip parts — which also caps the number of worksheets indirectly, since
every worksheet is >= 1 zip member (`xl/worksheets/sheetN.xml`); `ooxml_max_members = 1024` already
bounds "too many worksheets" generously.

**Open question for design, not decided here**: reuse the SAME `ooxml_max_decompressed_bytes`
(100 MiB) / `ooxml_max_members` (1024) settings values as DOCX, or introduce XLSX-specific ones?
DOCX's 100 MiB default was derived from a MEASURED worst-case legitimate DOCX expansion ratio
(46.4x, `settings.py:249-256`, re-verified live by `test_ooxml_expansion_headroom.py`/MG-1 on
every CI run). XLSX's legitimate expansion ratio is **NOT MEASURED** — a spreadsheet with heavy
column-repeated categorical strings (compresses very well: shared strings + high repetition) could
plausibly compress BETTER than prose-heavy DOCX text, meaning its legitimate ratio could be
HIGHER than 46.4x, which would make a shared 100 MiB cap either too tight (rejects legitimate
large real spreadsheets) or fine — this must be measured against a real XLSX corpus (mirroring
MG-1's methodology) before the design phase picks a number, not inferred by analogy to DOCX.

### What is NEW — the zip-bytes bound does not stop XML→Python-object amplification

The DOCX/zip-level cap bounds "bytes actually produced by inflating the zip", but (exactly as with
JSON's `json.loads`) that is NOT the same quantity as the memory cost of turning those XML bytes
into Python objects. This is the load-bearing lesson from the `ingest-json-source-type` escalation:
a cap on the wrong quantity is structurally blind, not fixable by tuning its threshold. Enumerated
amplification shapes for XLSX specifically:

1. **Shared strings table (`xl/sharedStrings.xml`)** — the single biggest analog to JSON's
   `json.loads` tree-materialization problem. XLSX deduplicates repeated string values into one
   table referenced by index from every cell across every sheet; `openpyxl`, even in `read_only`
   mode, MUST fully parse and hold this ENTIRE table as Python string objects in memory BEFORE any
   worksheet row can be iterated (cell values reference string indices into it) — this is an
   unconditional, unavoidable full materialization step, structurally identical in shape to why
   `json_max_input_bytes` had to exist as a pre-parse cap independent of the flatten-time budget.
   The RAW BYTES of `sharedStrings.xml` are bounded by `ooxml_max_decompressed_bytes` (it's a zip
   member), but the PYTHON-OBJECT cost of materializing millions of short strings (CPython string
   object overhead, NOT MEASURED here but structurally analogous to JSON's ~49-80B/string
   overhead class) is a DIFFERENT quantity that the zip-level cap cannot see — same failure
   pattern the JSON escalation review found. **This needs its own charge/cap, analogous to
   `json_max_input_bytes`, sized to what openpyxl actually allocates per unique shared string —
   requires real measurement in design, not estimation.**

2. **Declared dimensions can lie, in BOTH directions** — a worksheet's `<dimension ref="A1:XFD1048576"/>`
   XML element is advisory/attacker-controllable, exactly like `ZipInfo.file_size`
   in the zip case (`archive_bounds.py`'s own documented "theater" lesson). The concrete
   architectural conclusion: **any implementation MUST stream via `iter_rows(values_only=True)`
   and cap by ACTUALLY-ITERATED rows/cells/bytes, and MUST NEVER read `ws.max_row`
   / `ws.max_column` / `ws.calculate_dimension()` to decide a processing strategy or
   pre-allocate a structure.**

   > **CORRECTED 2026-08-17 by the measurement pass — this paragraph originally claimed a safety
   > property that does not hold.** The original text said a declared-huge/actually-sparse sheet
   > "is not a real risk to a streaming reader (rows/cells that don't exist in the XML are simply
   > never emitted by the iterator)". That is HALF WRONG, and the wrong half is exploitable.
   > Measured on openpyxl 3.1.5, `read_only=True`: the declared range is honored for **COLUMNS**
   > but not for rows. A sheet holding ONE real cell while declaring `A1:XFD3` emits 1 row
   > containing **16,384 cell slots** — the declared column count. Measured amplification: 8,192x
   > on values, 250.7 MiB tracemalloc peak from 153 KB of worksheet XML. A streaming reader is
   > therefore NOT automatically safe against a lying dimension, and the per-cell charge must
   > bound the column axis explicitly.
   >
   > Also corrected: `ws.dimensions` does NOT exist on `ReadOnlyWorksheet` (`hasattr` is False),
   > so forbidding it is dead guidance. The accessors that DO exist and DO report inflated
   > declared values are `max_row`, `max_column` and `calculate_dimension()` — verified
   > independently returning 1048576 / 16384 / `A1:XFD1048576` for a one-cell sheet.
   >
   > Evidence: `reference/measurements.md`. See also the separate row-index **gap** vector
   > recorded there (1,048,576 rows from 496 bytes, surviving `reset_dimensions()`).

3. **Sparse vs. dense grids** — a dense 1,048,576-row grid, fully populated with small values, has
   its raw-byte cost already bounded by #1 above (zip-level cap), but the PER-CELL Python object
   overhead during streamed iteration (a tuple of values per row via `iter_rows()`) still
   multiplies beyond raw bytes, analogous to JSON's flat-array case (measured there at ~5.3x for
   `[0,0,0,...]` — the LOWEST of JSON's five measured shapes, because a flat/non-nested structure
   has no recursion-depth amplification term). XLSX's grid is inherently flat (no nesting), so the
   JSON precedent's WORST amplification class — `(D+1)/2` prefix-accumulation from recursion depth
   — has **no direct analog here**: a genuine structural difference that REDUCES this specific
   risk relative to JSON.

4. **Merged cells** — stored as a `<mergeCells>` list of ranges per sheet; each entry is cheap (a
   handful of integers). Low risk; likely does not need its own cap, but should be enumerated and
   explicitly dismissed in design (not silently ignored).

5. **Huge single cell** — the OOXML/Excel format itself caps a cell's string content at 32,767
   characters (a well-known, widely-documented Excel/SpreadsheetML limit — **not independently
   verified against this repo's toolchain**, but a FORMAT-LEVEL ceiling, not attacker-adjustable,
   unlike JSON where a key/value string has no such built-in cap).

6. **Formula strings vs. cached values** — a formula cell's XML holds BOTH the formula text
   (`<f>`) and, if the workbook was ever saved by a calculating application, a cached computed
   value (`<v>`). `openpyxl`'s `data_only` flag picks which one `parse()` sees: `data_only=False`
   (default) returns the formula source string; `data_only=True` returns the cached value, OR
   `None` if no cache exists (e.g. a workbook generated headlessly by a script that never opened
   it in a calculating engine) — a known, documented openpyxl gotcha, not a memory risk but a
   SILENT DATA LOSS risk. Surfaced under Text Projection below.

### Net conclusion on the bound

Reuse `archive_bounds.assert_decompression_within_bounds` unmodified for the zip-container layer
(no code change needed to that module). On top of it, this change needs at minimum ONE new
format-agnostic budget object (mirroring `json_bounds.py`'s `FlattenBudget` pattern: charge BEFORE
the allocation, never accumulate-then-measure) covering: (a) shared-strings-table materialization
cost, and (b) a running per-row/per-cell charge during the streaming `iter_rows()` loop that the
XLSX→text projection step drives — this is where "parsing is now the dominant memory term of an
ingestion job" (440.9 MiB VmHWM over baseline, worker limit just raised to 1536Mi with a measured
851.3 MiB peak) lands most directly. **All specific byte/count values for this new budget are
undecided and require real measurement** (a design-phase task with actual openpyxl execution
against constructed worst-case fixtures), mirroring exactly how `ingest-json-source-type`'s four
cap values were each derived from measured ratios, not chosen by intuition.

## Text Projection — a product decision with retrieval-quality consequences, NOT resolved here

### The chunker, precisely — corrected after independent re-verification

The chunking service lives at `apps/backend/src/mobeats_kb/application/services/chunking.py`
(application layer — pure, stdlib-only, no I/O, no infra imports; its `TokenCounter` is a
`Protocol` injected via the `ChunkingService.__init__` constructor, default `CharTokenCounter`).
This is a DIFFERENT file from `domain/entities/chunk.py` (the `Chunk` entity — not the chunking
logic) — every reference below uses the full, correct path.

`chunking.py:71` declares `_SENTENCE_ENDS = frozenset(".!?\n")`, and the `chunk()` docstring
(`chunking.py:80-81`) states intent: "break at `.`, `!`, `?` or newline characters to avoid cutting
mid-sentence." Read together with the actual data flow, both claims are true of the CODE'S STATED
INTENT, but the ACTUAL runtime behavior is narrower than that intent for one of the four
characters, and this is worth stating precisely rather than either extreme (neither "newline is
inert" nor "newline works exactly like the other three"):

- `chunk()` tokenizes with `words = text.split()` (`chunking.py:144`), called with NO separator
  argument. Per Python's own semantics, this treats every run of whitespace (spaces, tabs, AND
  newlines) as a delimiter and **never includes the delimiter itself in any resulting token** —
  this is standard, unambiguous `str.split()` behavior, not a guess.
- `_find_sentence_boundary` (`chunking.py:322-342`) only ever inspects `words[i][-1]` — the LAST
  CHARACTER of an already-whitespace-stripped token — against `_SENTENCE_ENDS`.
- Consequence, traced precisely: `.`, `!`, `?` CAN survive as `words[i][-1]` (they are not
  whitespace, so `.split()` leaves them attached to the preceding token, e.g. `"word5."` from
  `"word5. word6"`). A literal `\n`, however, is whitespace by definition, and BY THE SAME
  TOKENIZATION RULE, can never be the trailing character of any `words[i]` — the newline is always
  consumed as (part of) a separator before `_find_sentence_boundary` ever inspects the token. This
  is corroborated (not just derived) by `tests/unit/test_chunking_service.py`'s only
  sentence-boundary test, `test_sentence_boundary_snapping` (line 425-434), which exercises ONLY
  period-terminated words — no test anywhere in that file exercises a bare newline as a boundary
  signal, and none would pass if it tried given the above.
- **Net finding**: `_SENTENCE_ENDS` including `\n` and the docstring's "or newline characters" are
  the code's stated INTENT; the reachable, actually-firing boundary characters, given how
  tokenization happens first, are exactly `.`, `!`, `?`. This is a real, previously-undocumented
  gap between the code's comment and its behavior (worth flagging to the codebase's maintainers
  independent of this change), not an inference error on either side — the corrector was right
  that `\n` is DECLARED as a boundary character, and the original exploration draft understated
  that declared intent; the precise, verified behavior is that it never actually fires.

### Why this matters for the XLSX text-projection decision — refined, not inverted

This refines rather than inverts the original tradeoff: **no candidate convention gets boundary
protection "for free" from bare newlines** — the JSON parser's shipped `"\n".join(lines)` already
lives with exactly this exposure today (a chunk boundary can fall between any two `key.path: value`
lines with zero snapping, because those lines don't end in `.`/`!`/`?` either — this is
the SAME accepted tradeoff the JSON exploration already named, now confirmed to be even more
literally true than assumed). Given that, the real, evidence-based argument is:

- **Row-oriented (C1)** is the one candidate that can practically OPT IN to real boundary
  protection: if each rendered row's line is deliberately terminated with a real sentence-ending
  character (e.g. rendering a row as `"Header1: v1 | Header2: v2."`, closing with a period), that
  trailing `.` DOES survive `.split()` and DOES get checked by `_find_sentence_boundary` — chunk
  boundaries would then reliably snap to row edges. This is a genuine, verifiable argument FOR
  C1, but it depends on a deliberate formatting choice (appending terminal punctuation to every
  row), not on newlines alone.
- **JSON-analogous key-path per cell (C2)** and **CSV/TSV passthrough (C3)** have no equally
  natural place to add such punctuation without it reading as data corruption (appending a fake
  trailing period to a raw numeric cell value, for instance, would misrepresent the data) — so
  both remain exposed to the same mid-record splitting the shipped JSON parser already accepts.

**No recommendation is made on which convention to ship** — this remains a user/product decision,
per the original instruction not to silently pick — but if C1 (row-oriented) is chosen, the design
phase SHOULD deliberately terminate each rendered row with a sentence-ending character specifically
to exploit this verified (not assumed) chunker behavior; this is now a concrete, evidence-backed
recommendation the design doc can act on, rather than a vague "row-oriented feels safer" claim.

Cross-cutting open questions, explicitly NOT decided by this exploration (must go to
proposal/design):

- **Headers**: assume row 1 is a header row? Not always true; a wrong assumption silently degrades
  every subsequent line's self-description.
- **Multiple worksheets**: prefix lines with the sheet name to disambiguate — direct analog of
  JSON's root-array indexing decision.
- **Empty cells**: skip (mirrors JSON's "empty container contributes nothing") vs. placeholder.
- **Dates**: openpyxl auto-converts number-formatted date cells to Python `datetime`/`date`
  objects; a bare `str()` render produces a verbose, embedding-unfriendly `2024-01-15 00:00:00`
  even for date-only cells. Needs an explicit render decision.
- **Booleans**: openpyxl returns native Python `bool` — the EXACT gotcha JSON's `_render_leaf()`
  already solved (`bool` is an `int` subclass; must check `isinstance(value, bool)` BEFORE any
  generic fallback). Directly reusable code shape.
- **Formulas — cached value vs. formula source**: `data_only=True` gives the more useful cached
  value, but silently returns `None` for any workbook never opened by a calculating application —
  a genuine, real-world-reachable silent-data-loss risk the proposal/design MUST call out and
  decide a fallback for.

## Registry + Contract Surface — files that must change

| # | File | Change |
|---|---|---|
| 1 | `infrastructure/parsers/parser_factory.py` | New `_REGISTRY` entry: `"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": XLSXParser()`, plus import |
| 2 | `infrastructure/parsers/xlsx_parser.py` **new** | The parser itself — mirrors `docx_parser.py`'s shape (calls the zip-level bound, then the real parse) |
| 3 | `infrastructure/parsers/xlsx_bounds.py` (or similar, name TBD) **new** | Format-agnostic budget object for the NEW amplification vectors above — mirrors `json_bounds.py`'s discipline (no `Settings` import, raw values in) |
| 4 | `api/schemas/formats.py` | New `_FORMAT_META` entry (`"Excel Spreadsheet (XLSX)", (".xlsx",)`); possibly a `_FORMAT_MAX_BYTES` entry if a tighter-than-global ingestion cap is set (mirrors JSON's own entry) |
| 5 | `api/settings.py` | New `Settings` fields for the new XLSX-specific budget (values undecided — needs design-phase measurement) |
| 6 | `pyproject.toml` `[project.dependencies]` | Add `openpyxl` — MUST be a main dependency (not `dev`), same reasoning as `python-multipart`'s placement note |
| 7 | `pyproject.toml` `[tool.importlinter]` forbidden_modules | Add `"openpyxl"` to the "Domain/application/ports/rag are pure" contract's list, alongside `pypdf`/`docx`/`charset_normalizer`/`tokenizers`/`google` |
| 8 | `uv.lock` | Regenerated (`uv lock`) — mechanical |
| 9 | `tests/unit/test_text_parsers.py` | New cases — **MUST include the RELI-001-lineage pinned tests** (see Tripwires below), not just factory/parse-behavior tests |
| 10 | `tests/unit/test_formats_contract.py` | No code change — it's the drift gate; will fail CI until #4 lands, by design |
| 11 | `tests/fixtures/` | New XLSX fixtures — at minimum: a populated sheet, an empty sheet, likely a formula-cells sheet and a multi-sheet workbook |
| 12 | `openspec/specs/text-parsers/spec.md` | Receives a new `ADDED` requirement (e.g. `xlsx-parser`) via this change's delta — MUST include a scenario for the registry-resolution pin (see Tripwires) |
| 13 | Possibly a new spec capability (e.g. `xlsx-ingestion-memory-bound`) | Mirrors `ingest-json-source-type`'s dedicated `json-ingestion-memory-bound` spec file |
| 14 | `docs/architecture/estado-actual.md:12` | Roadmap line update once shipped — non-blocking docs item |

`tests/integration/test_upload_source_endpoint.py`'s existing 415 test uses a FAKE registry
(`upload_client` fixture) and is unaffected by adding a real registry entry — confirmed by reading
its own comment (`test_upload_source_endpoint.py:212-216`). No count-based assertion
(`len(_REGISTRY) == N` or similar) exists anywhere in the test suite — grepped and confirmed.

## Tripwires — including a known, already-paid-for failure mode this change touches directly

No test currently asserts XLSX is NOT registered (unlike JSON's `test_application_json_is_not_registered`,
which existed and had to be deleted). **Nothing needs to be deleted** for this change.

**But a DIFFERENT, more important tripwire lesson from the same commit applies directly, and must
survive into spec and tasks, not stay a footnote here.** `tests/unit/test_text_parsers.py:220-232`
documents review finding **RELI-001** from `ingest-json-source-type`:

> `test_application_json_is_not_registered` was deleted (same commit as the registry entry) and
> **nothing was pinned in its place** — no test asserted `get_parser("application/json") ->
> JSONParser`, nor that `list_supported_types()` contains it. A one-line copy mistake in
> `_REGISTRY` (e.g. aliasing the new type to the SAME `_TXT_PARSER` singleton the way
> `text/markdown` does two entries above) would have passed the ENTIRE suite while silently
> bypassing the whole memory bound — every JSON-behaviour test constructs `JSONParser()` directly
> and never goes through the registry.

The fix that closed RELI-001 for JSON is two pinned tests
(`test_parser_factory_returns_json_parser_for_application_json`,
`test_list_supported_types_includes_application_json`, `test_text_parsers.py:235-261`), each
resolving through `ParserFactory.get_parser(...)` and asserting `isinstance(parser, JSONParser)` —
not merely truthy, not merely "is registered."

**This is the exact same code path XLSX is about to touch, so the same failure mode is directly
reachable for XLSX**: a one-line mistake aliasing the new MIME type to any existing singleton
parser (`_TXT_PARSER`, or even `DOCXParser()` by copy-paste since both are OOXML) would pass every
XLSX-behavior test (which will likely construct `XLSXParser()` directly, same as JSON's own tests
do) while silently bypassing the entire new memory bound in production. **This MUST be recorded as
an explicit requirement for XLSX, carried forward into both the spec (a scenario requiring
registry-path resolution, not just parser-behavior) and tasks (an explicit task to add the pinned
tests, mirroring `test_text_parsers.py:235-261` exactly)**:

1. A test resolving `ParserFactory().get_parser("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")`
   and asserting `isinstance(parser, XLSXParser)`.
2. A test asserting `"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in
   ParserFactory().list_supported_types()`.

## Approaches Compared

### A — Library choice

| # | Approach | Pros | Cons | Effort |
|---|---|---|---|---|
| A1 | `openpyxl`, read-only mode, `values_only` iteration | Standard OOXML library, same category as existing `python-docx`/`pypdf`; no new heavy transitive deps | Still must fully materialize the shared-strings table (format constraint, not an openpyxl defect); exact ceiling NOT MEASURED | Low-Medium |
| A2 | `pandas.read_excel()` (still needs `openpyxl`/`xlrd` underneath) | Familiar API, DataFrame convenience | Adds pandas + numpy to production deps for zero capability gain over A1; pandas is currently dev-only (ragas transitive) and moving it to prod contradicts the repo's minimal-deps convention | Medium (dependency footprint), no functional benefit |
| A3 | Hand-rolled minimal OOXML/zip+XML reader (skip openpyxl entirely) | Total control over what gets materialized | Reimplements a nontrivial spec (shared strings, number formats, merged cells, formula caching) that openpyxl already gets right; high correctness risk for a marginal, unproven memory win | High |

**Recommendation**: A1. Consistent with existing parser precedent, smallest new dependency
surface, and the memory risk (shared-strings materialization) is a FORMAT-INHERENT cost that A3
would still have to pay in some form.

### B — Memory bound

| # | Approach | Pros | Cons | Effort |
|---|---|---|---|---|
| B1 | Reuse `archive_bounds.py` unmodified for the zip layer + a NEW format-agnostic budget object (mirrors `json_bounds.py`) for shared-strings + per-row/cell charging | Matches the repo's established two-layer discipline exactly as JSON did on top of DOCX's zip cap; each new cap charged BEFORE its allocation | Real work: needs measured values, not estimated ones | Medium-High |
| B2 | Rely on `ooxml_max_decompressed_bytes` alone, no new budget | Zero new code | **Structurally insufficient** — repeats the exact JSON post-mortem's root cause | Low (false economy) |
| B3 | Trust `ws.dimensions`/`ws.max_row`/`ws.max_column` as a cheap pre-check | Looks cheap | **Rejected outright** — same "theater" failure `archive_bounds.py` already documented for `ZipInfo.file_size` | Low (false security) |

**Recommendation**: B1. B2/B3 should be explicitly named and rejected in the design doc.

### C — Text projection

| # | Approach | Pros | Cons | Effort |
|---|---|---|---|---|
| C1 | Row-oriented, header repeated per row, deliberately terminated with `.`/`!`/`?` | Verifiably gets real chunk-boundary snapping at row edges (see corrected chunker analysis above); groups a row as a retrievable unit | Requires a header-detection heuristic; requires deliberately adding terminal punctuation, a formatting choice not "free" | Medium |
| C2 | JSON-analogous key-path per cell | Cheapest to design — directly reuses shipped JSON convention and render-leaf logic | No natural terminal punctuation to add without misrepresenting data; same mid-record-split exposure JSON already accepts | Low-Medium |
| C3 | CSV/TSV passthrough, headers once at top | Cheapest to implement | Headers not repeated per chunk; same boundary exposure as C2, plus loses column-name locality entirely once past the header line | Low |

**No recommendation is made here** — this is an explicit product decision with retrieval-quality
consequences. C1 has a genuine, now evidence-backed argument (real boundary snapping IF terminal
punctuation is deliberately added); C2 is cheaper and precedent-consistent. Surface this choice
explicitly to the user during proposal.

## Risks

1. **CRITICAL / must be settled in DESIGN, not spec**: the new memory budget's actual numeric caps
   (shared-strings materialization charge, per-row/per-cell charge) are entirely undetermined and
   require real measurement with code execution against constructed worst-case XLSX fixtures.
2. **CRITICAL / must survive into SPEC and TASKS, not stay a footnote**: the RELI-001-lineage
   tripwire — a registry entry that resolves to the wrong (or a shared/aliased) parser instance
   would pass the entire XLSX behavior-test suite while silently bypassing the whole memory bound
   in production, because behavior tests construct the parser directly and never go through
   `ParserFactory`. The spec MUST include a registry-resolution scenario (not just parser-behavior
   scenarios), and tasks MUST include an explicit task to add the two pinned tests named above.
3. Must be settled in design/proposal: whether XLSX reuses `ooxml_max_decompressed_bytes`/
   `ooxml_max_members` as-is or needs its own values — depends on measuring XLSX's own legitimate
   compression-expansion ratio (NOT MEASURED).
4. Must be settled in proposal: the text-projection convention — now informed by a precisely
   verified chunker boundary mechanism (only `.`/`!`/`?` actually fire; `\n` is declared as intent
   in `_SENTENCE_ENDS`/the docstring but never reachable given `text.split()`'s tokenization), not
   a vague structure-agnostic claim.
5. Must be settled in design: header-detection heuristic, multi-sheet naming convention, empty-cell
   handling, date rendering, and the formula cached-value-vs-source silent-`None` gap.
6. Not a blocker: whether `XLSXParser` needs a module-level `import openpyxl` (like `pdf_parser.py`)
   or a local import inside `parse()` (like `docx_parser.py`) — precedent exists both ways.
7. Session-level limitation, not a codebase risk: this exploration was performed with NO
   code-execution capability. Every openpyxl-specific memory number is analytical/documented-
   behavior only. The design phase MUST include a real measurement pass before any cap value ships.

## Ready for Proposal

Yes, with explicit caveats. The registry/contract surface is fully mapped (14 files), the
zip-level bound is a direct, low-risk reuse of existing code, and no XLSX-specific tripwire test
needs removal — but a DIFFERENT tripwire requirement (RELI-001-lineage: pin the registry
resolution, not just parser behavior) is now explicit and MUST reach spec and tasks. Before or
during the proposal, the user needs to make explicit product decisions on: the text-projection
convention (now informed by the corrected, precise chunker-boundary analysis), header-row
handling, and formula cached-value-vs-source behavior. The design phase needs a real measurement
pass to derive the new memory bound's concrete cap values.

## Corrections applied (orchestrator gatekeeper review, 2026-08-17)

1. **Chunker boundary behavior** — independently re-verified against the full `chunk()` method
   body (`chunking.py:113-190`), `_find_sentence_boundary` (`:322-342`), and
   `test_chunking_service.py`'s only sentence-boundary test (`:425-434`). Finding: `_SENTENCE_ENDS`
   DOES declare `\n` as intended boundary character (the orchestrator was right that this is the
   code's stated intent, and the original draft understated it) — but `words = text.split()`
   (`:144`) makes it provably impossible for any token to end with a literal `\n` (Python's
   whitespace-only `.split()` consumes separators, never preserves them), so that branch never
   actually fires; only `.`/`!`/`?` are reachable in practice. The projection tradeoff was
   rewritten around this precise, verified mechanism rather than either the original vague framing
   or a blind inversion — the result is a genuine, evidence-backed argument for C1 (row-oriented)
   conditioned on deliberately adding terminal punctuation per row, not on newlines alone.
2. **File path** — every chunker reference now reads the full, correct
   `apps/backend/src/mobeats_kb/application/services/chunking.py`, with an explicit note
   distinguishing it from `domain/entities/chunk.py` (the `Chunk` entity, a different file).
3. **RELI-001 tripwire lesson** — elevated from an unstated gap to an explicit, MUST-level
   requirement in Tripwires, Risks (#2, CRITICAL), and the Registry/Contract Surface table (items 9
   and 12), naming the exact two pinned tests XLSX needs (registry-resolution `isinstance` check +
   `list_supported_types()` membership), so it survives into spec and tasks rather than staying a
   footnote.
