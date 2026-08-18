# Proposal: Ingest `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` (XLSX)

> Read `exploration.md` in this folder first. It holds the verified current state, the
> 14-file contract surface, and the enumerated amplification vectors. This proposal states
> intent, scope, the frozen projection decision, and what each later phase owns.

## PRD traceability — with an explicitly named gap

**Requirement anchor: §4.2 *Flujo de Procesamiento*, step 3** — "El parser extrae texto plano
según el tipo de archivo (pdf, docx, mp4, mp3...)". This establishes the parser-per-file-type
requirement and its ellipsis is genuinely open-ended, so an additional file-type parser
implements §4.2 directly.

**Named gap — §4.1 does NOT authorize this.** §4.1 *Fuentes Soportadas — v1* is a table of four
**sources**, each with an ingestion method: Google Drive (Drive API v3 + webhooks), OpenProject
(REST polling), Transcripts (manual upload or API), and Videollamadas (manual upload). The single
occurrence of "Sheets" sits inside the Google Drive row's *challenge* column ("Formatos mixtos
(Docs, Sheets, PDFs, slides)"), describing formats reachable **through the Drive connector** — not
a manual-upload entitlement. §4.1 provides no manual-upload row for documents at all; manual upload
appears only for transcripts and audio/video. Therefore **direct `.xlsx` upload is an extension of
the PRD's v1 source model, not a literal requirement of it**, and today's 415 on such an upload
does not contradict §4.1. This gap is stated deliberately rather than papered over with a
satisfied-looking citation.

**How much weight a PRD citation can bear**: PRD v1.0.0 is stale in places — its line 79 stack
table and line 90 architecture principle both specify "BullMQ + Redis", while the implementation
runs **Arq** (`openspec/config.yaml`: "Queue: Arq (async, Redis-backed) — NOT BullMQ (Node)"). PRD
sections are traceability context, not a live contract.

**Roadmap position — the honest primary driver**: `docs/architecture/estado-actual.md:12` —
"MD/JSON → **XLSX**/PPTX → OCR".

## Intent

| Driver | Detail |
|---|---|
| Capability gap | No XLSX parser exists (zero XLSX code, no `openpyxl`). An `.xlsx` upload is rejected 415 today, and PRD §4.2 step 3 requires a parser per file type. |
| Roadmap | XLSX is the next declared format after MD/JSON (`docs/architecture/estado-actual.md:12`). This is the primary driver. |
| Raised stakes | Parsing is now the **dominant** memory term of an ingestion job (440.9 MiB VmHWM over baseline; worker limit raised to 1536Mi against a measured 851.3 MiB peak). A new parser's bound lands directly on the term that sets the pod's peak. |

## Scope

### In Scope

- `XLSXParser` via `openpyxl` read-only + `iter_rows(values_only=True)` (approach A1).
- Registry entry + `_FORMAT_META` entry, added in the **same** commit (drift gate).
- **NEW** format-agnostic memory budget module for XLSX-specific amplification.
- Text projection per the frozen decision below.
- **Pinned registry-resolution tests** (see CRITICAL-2) and XLSX fixtures.
- `openpyxl` as a main production dependency + its import-linter `forbidden_modules` entry.

### Out of Scope

- **PPTX** — separate later change `ingest-pptx-source-type`. Do not design for both.
- Legacy `.xls`, `.xlsm`, CSV; OCR of embedded images; charts, pivot tables, macros,
  formatting/styles, cell comments; retroactive re-scan of ingested sources.
- Frontend changes (`/formats`-driven derivation already absorbs a new registry entry).
- Reopening the projection convention (frozen), or `archive_bounds.py` itself (reused unmodified).

## Capabilities

### New Capabilities
- `xlsx-ingestion-memory-bound`: the bound on XML→Python-object amplification for XLSX,
  mirroring `json-ingestion-memory-bound`'s dedicated spec.

### Modified Capabilities
- `text-parsers`: ADDED requirement `xlsx-parser` — parse behavior **and** a
  registry-resolution scenario (not parser-behavior only).

## Frozen Decision — text projection is C1, row-oriented with terminal punctuation

**Decided, not open.** One line per row, header repeated on every line, each line
deliberately terminated with a real sentence-ending character:

```
Sheet1 | Producto: Widget A | Precio: 120 | Stock: 45.
```

**Why (mechanical, verified against the code)**: `ChunkingService._find_sentence_boundary`
(`application/services/chunking.py:322-342`) inspects only the last character of an
already-whitespace-split token. A trailing `.` survives `text.split()` and **does** snap a
chunk boundary; a bare newline is consumed as a separator and is never checked. C1 is the only
candidate that can opt into real boundary snapping at row edges. **C2** (key-path per cell) and
**C3** (CSV passthrough) were rejected: neither has anywhere to put terminal punctuation without
misrepresenting the data (appending a period to a raw numeric cell falsifies it), so both stay
exposed to the mid-record splitting the shipped JSON parser already lives with. Repeating the
header per line also preserves column-name locality in every chunk, which C3 loses.

Accepted cost: C1 requires a header-detection heuristic, and row 1 is not always a header.
Deferred to design, not waved away.

## Approach

Two layers, matching the discipline JSON established on top of DOCX's zip cap:

1. **Zip container layer — reuse, no code change.** Call
   `archive_bounds.assert_decompression_within_bounds()` **before** `load_workbook(...)`,
   outside any `try/except`, exactly as `docx_parser.py:50-54` does. It is already
   format-agnostic by design.
2. **NEW object-materialization layer.** A budget object mirroring `json_bounds.py`'s
   `FlattenBudget`: **charge before allocating, never accumulate-then-measure**, covering
   (a) shared-strings-table materialization and (b) a running per-row/per-cell charge during
   the streaming projection loop.

Binding implementation constraints:

- **MUST** stream `iter_rows(values_only=True)` and cap by **actually-iterated** rows/cells/bytes.
- **MUST NEVER** read `ws.dimensions` / `ws.max_row` / `ws.max_column` /
  `ws.calculate_dimension()` to pick a strategy or pre-allocate — a declared range is
  attacker-controllable, the same "theater" `archive_bounds.py` already documents for
  `ZipInfo.file_size`. (Approach B3, rejected outright.)
- Relying on `ooxml_max_decompressed_bytes` alone (B2) is **structurally insufficient** — it
  repeats the exact JSON post-mortem root cause. Both B2 and B3 must be named and rejected in design.
- `isinstance(value, bool)` **before** any numeric branch — `bool` is an `int` subclass; the
  gotcha JSON's `_render_leaf()` already solved, verbatim.

### `NOT MEASURED` — no numbers are proposed here

openpyxl's per-shared-string allocation cost, XLSX's legitimate compression-expansion ratio,
and per-row/per-cell overhead are all **NOT MEASURED**. This proposal deliberately states no
cap value. **Design owns a real measurement pass** with code execution against constructed
worst-case fixtures, mirroring how MG-1 derived DOCX's 46.4x and how JSON's four caps were each
derived from measured ratios.

## Affected Areas

| Area | Impact | Description |
|---|---|---|
| `infrastructure/parsers/xlsx_parser.py` | New | The parser; mirrors `docx_parser.py`'s shape |
| `infrastructure/parsers/xlsx_bounds.py` (name TBD) | New | The new budget object |
| `infrastructure/parsers/parser_factory.py` | Modified | `_REGISTRY` entry + import |
| `infrastructure/parsers/archive_bounds.py` | Reused | **No change** — called, not modified |
| `api/schemas/formats.py` | Modified | `_FORMAT_META` (+ optional per-format upload cap) |
| `api/settings.py` | Modified | New XLSX budget fields (values from design) |
| `pyproject.toml` | Modified | `openpyxl` in `[project.dependencies]` + import-linter `forbidden_modules` |
| `uv.lock` | Modified | Mechanical (`uv lock`) |
| `tests/unit/test_text_parsers.py`, `tests/fixtures/` | Modified/New | Behavior + pinned registry tests, fixtures |
| Ingestion worker (service) | Impacted | Its memory peak is what this bound governs |
| Frontend, DB schema, Terraform, Helm | None | No change expected |

## Risks

| # | Risk | Severity | Owner phase | Mitigation |
|---|---|---|---|---|
| 1 | **New bound's cap values are undetermined.** The shared-strings table is the core risk: openpyxl must fully materialize it as Python string objects before any row iterates, and the zip cap bounds its **bytes**, not its Python-object cost — the same "cap on the wrong quantity" that escalated the JSON review. | **CRITICAL** | **design** | Real measurement pass against worst-case fixtures before any value ships. Charge before allocating; never trust declared dimensions. No number invented here. |
| 2 | **RELI-001-lineage tripwire.** A registry entry resolving to the wrong or an aliased parser instance (e.g. copy-pasted `_TXT_PARSER`, or `DOCXParser()` since both are OOXML) would pass the **entire** XLSX behavior suite while silently bypassing the whole memory bound in production, because behavior tests construct the parser directly and never go through `ParserFactory`. This already cost the project once on JSON. | **CRITICAL** | **spec** (scenario) + **tasks** (explicit task) | Two pinned tests: `isinstance(ParserFactory().get_parser("<xlsx mime>"), XLSXParser)`, and `"<xlsx mime>" in ParserFactory().list_supported_types()`. Mirrors `test_text_parsers.py:235-261`. |
| 3 | XLSX may need its own `ooxml_max_decompressed_bytes`/`ooxml_max_members` rather than DOCX's shared 100 MiB / 1024 — its legitimate expansion ratio is `NOT MEASURED` and could plausibly exceed DOCX's 46.4x. | Medium | design | Measure against a real XLSX corpus using MG-1's methodology; do not infer by analogy. |
| 4 | `data_only=True` returns `None` for workbooks never opened by a calculating engine — **silent data loss**, not a memory risk. | Medium | design | Decide an explicit fallback (cached value vs. formula source) and test it. |
| 5 | Header detection: row 1 is not always a header; a wrong guess silently degrades every following line's self-description. | Medium | design | Explicit heuristic + fixture with a non-header first row. |
| 6 | Secondary projection details: multi-sheet naming, empty cells (skip vs. placeholder), date rendering (`datetime` → `2024-01-15 00:00:00` is embedding-unfriendly). | Low | design | Decide each explicitly; merged cells and the 32,767-char cell ceiling enumerated and dismissed with reasons. |

## Rollback Plan

No infrastructure change is proposed (no Terraform, no Helm, no migration). XLSX never
reaches production before this change, so there is nothing to un-ingest.

1. Revert `_REGISTRY["...spreadsheetml.sheet"]` (`parser_factory.py`) and the matching
   `_FORMAT_META` entry (`api/schemas/formats.py`) **in the same commit** — the
   `test_formats_contract.py` drift gate fails otherwise.
2. Delete `infrastructure/parsers/xlsx_parser.py` and the new bounds module.
3. Revert the new XLSX `Settings` fields.
4. Revert `openpyxl` from `[project.dependencies]` and from the import-linter
   `forbidden_modules` list; re-run `uv lock`.
5. Remove the XLSX tests and fixtures, including the two pinned registry tests.
6. `archive_bounds.py` is untouched, so nothing rolls back there. No re-scan of ingested sources.

Effect after rollback: XLSX uploads return 415 again — the pre-change behavior. Worker memory
returns to the current measured 851.3 MiB peak profile.

## Dependencies

- **New production dependency**: `openpyxl` — MUST be in `[project.dependencies]`, not `dev`
  (the `dev` group is excluded from the production image via `uv sync --frozen --no-dev`).
  `pandas` is dev-only (a `ragas` transitive) and would add pandas + numpy + an xlsx engine for
  zero capability gain (approach A2, rejected). A hand-rolled OOXML reader (A3) is rejected as
  high correctness risk for an unproven memory win.
- Builds on the existing `archive_bounds.py` governed-read discipline and `json_bounds.py` as
  the budget pattern to mirror.
- Design phase requires **code-execution capability** for the measurement pass (the exploration
  had none).

## Success Criteria

- [ ] An XLSX upload ingests end to end and produces chunks; `/formats` advertises XLSX.
- [ ] Projection matches C1 exactly, including terminal punctuation, and a test asserts a chunk
      boundary snaps to a row edge.
- [ ] Every shipped cap value traces to a **recorded measurement**, not an estimate.
- [ ] A declared-huge / actually-sparse worksheet is handled by actual iteration; a test proves
      no code path reads `ws.dimensions`/`ws.max_row`/`ws.max_column`.
- [ ] Worst-case fixtures (large shared-strings table, dense grid, formula-only workbook) are
      rejected or bounded within a declared budget; a legitimate large spreadsheet is **not**
      rejected (no false positives).
- [ ] Both pinned registry-resolution tests exist and fail if the entry is aliased.
- [ ] Measured worker peak with XLSX ingestion stays within the 1536Mi limit with recorded headroom.
- [ ] `ruff check`, `ruff format --check`, mypy strict, import-linter, and the full suite are green.

## Open product questions (for user review)

Execution mode is automatic, so these could not be asked interactively. None blocks the spec
phase; each has a stated working assumption.

1. **Header row**: assume row 1 is a header, or detect heuristically? *Assumption: heuristic
   with a documented fallback to "no header", since a wrong guess degrades every line.*
2. **Formulas**: prefer the cached value and fall back to the formula source when the cache is
   `None`, or reject such workbooks? *Assumption: cached value, fall back to formula source,
   never emit `None` silently.*
3. **Per-format upload cap**: does XLSX get a tighter-than-global cap like JSON did?
   *Assumption: yes if the measurement pass shows the global cap is unsafe; design decides.*
4. **Empty worksheets**: a workbook whose sheets are all empty → `no_text_extracted` (JSON's
   precedent) or a hard parse error? *Assumption: `no_text_extracted`, matching JSON.*
