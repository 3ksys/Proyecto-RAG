## Exploration: Ingest `text/csv` source type

### Discipline note
No code-execution tool was available this session (Read/Grep/Glob/WebFetch/WebSearch/mem_save only). Every claim about this repo is grounded in a specific `file:line` I read. Every claim about Python stdlib (`csv` module, `csv.Sniffer`, `csv.field_size_limit`) is general documented behavior from training knowledge, NOT verified by running code in this session — flagged inline as `[STDLIB KNOWLEDGE, UNVERIFIED THIS SESSION]`. All numeric caps are explicitly `NOT MEASURED`.

### Current State

- CSV is **completely unsupported**: `text/csv` is absent from `_REGISTRY` in `apps/backend/src/mobeats_kb/infrastructure/parsers/parser_factory.py:70-96`. An upload with that content_type gets 415 (`apps/backend/src/mobeats_kb/api/routers/sources.py:790-791`, `parsers.list_supported_types()` is the sole membership authority).
- `list_supported_types()` (`parser_factory.py:123-140`) is what both `/formats` and the upload 415-check derive from — a new CSV registry entry alone makes it 201-eligible; `_FORMAT_META` (`api/schemas/formats.py:26-51`) and `_FORMAT_MAX_BYTES` (`formats.py:64-69`) must land in the SAME commit or `tests/unit/test_formats_contract.py`'s drift gate fails (per the module's own comment at `formats.py:33-46`).
- `parser_factory.py:63-69` already contains a comment anticipating CSV: *"CSV is next on the roadmap — whoever registers it HERE must also add a tabularity decision [in `rag/tabular_formats.py`]"*.

### Cross-change dependency — MANDATORY, not optional

`apps/backend/src/mobeats_kb/rag/tabular_formats.py:16-23` defines `TABULAR_CONTENT_TYPES` (currently `application/json` + XLSX's MIME). `apps/backend/tests/unit/rag/test_tabular_formats.py` is a tripwire that imports the REAL `parser_factory._REGISTRY` and asserts (`test_every_registered_content_type_is_tabular_or_explicitly_excluded`, lines 34-50): every registry key must be in `TABULAR_CONTENT_TYPES` **or** in the test's own `_NON_TABULAR_CONTENT_TYPES` set (lines 24-31, currently PDF/DOCX/`text/plain`/`text/markdown`). Registering `text/csv` in `_REGISTRY` without a corresponding decision in ONE of those two sets makes this test FAIL — by design (`test_tabular_formats.py:9-10`: "fails CLOSED against silent guard blindness, not open"). CSV is almost certainly tabular (comma/semicolon/tab-delimited rows, same shape as XLSX's row projection) — so this change MUST add `"text/csv"` to `TABULAR_CONTENT_TYPES`. Consequence, confirmed by reading the guard's own docstring intent: once classified tabular, aggregate/count questions over a CSV source will be DECLINED by the aggregation guard — this is intended, correct behavior, not a regression, and should be called out to the user explicitly since it changes what "ask a question over your CSV" can do compared to what they might expect from a spreadsheet-like file.

### Affected Areas (files that would need to change)

- `apps/backend/src/mobeats_kb/infrastructure/parsers/parser_factory.py` — new `CSVParser()` singleton + `_REGISTRY["text/csv"] = ...`.
- `apps/backend/src/mobeats_kb/infrastructure/parsers/csv_parser.py` — NEW, the parser itself (does not exist).
- `apps/backend/src/mobeats_kb/infrastructure/parsers/csv_bounds.py` (or similar) — NEW, if a XLSX-style `ProjectionBudget` is adopted (mirrors `xlsx_bounds.py`).
- `apps/backend/src/mobeats_kb/api/schemas/formats.py` — `_FORMAT_META["text/csv"]` + possibly `_FORMAT_MAX_BYTES["text/csv"]`, same commit (drift gate).
- `apps/backend/src/mobeats_kb/api/settings.py` — new `csv_max_*` fields, following the `xlsx_max_*`/`json_max_input_bytes` naming/derivation-comment convention (e.g. `settings.py:305` `json_max_input_bytes`, `:379-469` the six `xlsx_max_*` fields).
- `apps/backend/src/mobeats_kb/rag/tabular_formats.py` — add `"text/csv"` to `TABULAR_CONTENT_TYPES` (mandatory, see above).
- `apps/backend/tests/unit/test_text_parsers.py` — registry-pinned isinstance tests, per the XLSX precedent (`xlsx_parser.py:93` CRITICAL-2/RELI-001 lineage comment).
- `apps/backend/tests/support/csv_attack_corpus.py` (or similar) — fixture builder if adversarial shapes need hand-authoring, per the "RED test is only as strong as its fixture builder" lesson.
- `apps/backend/pyproject.toml` — only if a third-party library is chosen (stdlib `csv` needs no dependency or import-linter entry: the `forbidden_modules` list at lines 260-297 only contains third-party vendor SDKs — `pypdf`, `docx`, `openpyxl`, `defusedxml`, `charset_normalizer`, `tokenizers`, `google` — no stdlib module, e.g. `json`, appears there, confirming the convention is vendor-SDK-only).
- `apps/frontend` — likely NO change needed (see MIME-variant finding below); `CreateSourceForm.tsx`'s `deriveContentType` (lines 114-126) already falls back to extension matching against the live `/formats` registry.

### Q1 — Does CSV need a new dependency?

**Read**: `apps/backend/pyproject.toml:58` lists `charset-normalizer` as a **production** dependency already (not dev-only), confirming it is reusable verbatim. `charset_normalizer` is also in the import-linter `forbidden_modules` confinement list (`pyproject.toml:288`), meaning it is already confined to `infrastructure/parsers/` — a CSV parser living in that same package can import it with zero import-linter changes.

Stdlib `csv.reader`/`csv.DictReader` require **no new dependency** at all. This is a genuine simplification vs. XLSX's `openpyxl` (a large, versioned, C-extension-adjacent third-party library with its own security surface — `defusedxml`, zip parsing, shared-strings materialization). CSV parsing needs none of that: no zip container, no shared-strings table, no OOXML manifest.

**Tradeoff to flag**: stdlib `csv` module is line/dialect-oriented but does NOT do encoding detection or delimiter sniffing robustly on its own — those remain separate concerns (Q2/Q3 below), so "no new dependency" is true for the *parsing* primitive but not necessarily for encoding/delimiter strategy, depending which approach the user picks there.

### Q2 — Delimiter detection

`[STDLIB KNOWLEDGE, UNVERIFIED THIS SESSION]` `csv.Sniffer().sniff(sample)` works by (a) counting delimiter-candidate character frequencies across sample lines and (b) a quote-and-delimiter regex heuristic, then returns a `Dialect` guess. Known unreliability modes, documented in the Python community and stdlib issue tracker (not verified by running code here):
- Single-column files (no delimiter present) frequently raise `csv.Error: Could not determine delimiter`.
- Files where the "sniffed" delimiter char also occurs inside unquoted text (e.g. thousands separators, addresses with commas) can pick the wrong character.
- Sniffer needs a reasonably sized, representative sample (typically first N lines/bytes) — a header-only or very short sample degrades accuracy.
- It has no confidence score — it is binary success/failure, so a "wrong but non-erroring" guess is possible and silent.

This means **Sniffer alone is not a safe unconditional default** — it needs a documented, tested failure mode (raise a clear `ParseError` naming what was tried) rather than silently guessing wrong and corrupting every row's projection. Three real approaches exist here (see Approaches table) with different UX tradeoffs for the user.

### Q3 — Encoding

**Read**: `txt_parser.py:43-79` (`TXTParser.parse`) already handles exactly this class of problem for `.txt`/`.md`: `charset_normalizer.from_bytes(raw)`, tie-break toward Western European encodings (`_PREFERRED_WESTERN_ENCODINGS`, lines 34-37, addressing the documented cp1250-vs-cp1252 confusion that corrupts `ñ`/`é`/`ï`), fallback to UTF-8 with `errors="replace"`, and the contract that `parse()` **never raises**. This is directly reusable verbatim for CSV's decode step — the same Excel-export encoding problems (BOM, Latin-1/cp1252 exports) apply identically to CSV as to TXT, since neither format declares its own encoding (unlike OOXML/XLSX, which is why XLSX "never faced this," confirmed by the absence of any encoding-detection code in `xlsx_parser.py`).

**Caveat specific to CSV, not present for plain TXT**: a byte-order-mark (BOM, `﻿`) at the very start of a UTF-8-with-BOM CSV (a common Excel "CSV UTF-8" export artifact) would land as a prefix of the FIRST HEADER CELL if not stripped before/after decode. `charset_normalizer` typically detects/strips BOM as part of its normalization, but this specific interaction (BOM leaking into the first column header value, e.g. `"﻿Name"` instead of `"Name"`) is a well-known CSV-specific gotcha that TXTParser's tests likely never exercise (TXT has no "first token is structurally significant" concept) — this would need its own test if the header-detection heuristic (Q6) is reused, since a corrupted first-header string breaks distinctness/matching downstream.

### Q4 — Quoted fields with embedded newlines and delimiters

`[STDLIB KNOWLEDGE, UNVERIFIED THIS SESSION]` This is the correct concern to flag as the classic CSV trap. `csv.reader` (stdlib) is NOT naive-line-based — when constructed over an iterable of text lines (e.g. iterating a `str` split by physical newlines, or a file object), it correctly re-joins physical lines that fall inside an open (unterminated) quoted field before yielding a logical row. This means:
- **Do NOT pre-split the decoded text into lines with `str.splitlines()`/`.split("\n")` before feeding a per-line hand-rolled parser** — that is the naive trap that corrupts a record whose quoted field contains an embedded newline.
- **DO feed `csv.reader` an iterator that yields physical lines lazily** (e.g. `io.StringIO(text)` after decoding, or a generator over `text.splitlines(keepends=True)`) and let `csv.reader` itself decide how many physical lines constitute one logical row.
- Interaction with C1 projection: this is fine — C1 renders one OUTPUT line per LOGICAL row, not per physical input line, exactly as XLSX already does (openpyxl's `iter_rows` also yields logical rows, abstracting away XML structure). The projection layer doesn't care how many physical bytes a logical row consumed.
- Interaction with a memory bound charging "per line": a bound must charge per **logical row** (post-`csv.reader`), never per physical newline count in the raw bytes — a naive `raw.count(b"\n")`-based row-count pre-check (the kind of shortcut that might look tempting for "check row count before parsing") would MISCOUNT any file with embedded-newline quoted fields, either under- or over-estimating the real row count.
- **Amplification vector specific to this trap**: a single value with an unterminated (or very long) opening quote can make `csv.reader` treat the ENTIRE REST OF THE FILE as one field/row, buffering it all before erroring or completing — this is exactly the "one enormous quoted field" shape in Q5.
- Stdlib safety valve: `csv.field_size_limit()` (default **131072 bytes** in CPython, `[STDLIB KNOWLEDGE, UNVERIFIED THIS SESSION]`) raises `_csv.Error: field larger than field limit` when any single field exceeds it — this is a DIFFERENT, narrower mechanism than XLSX's `ProjectionBudget` charges (it bounds ONE field, not cumulative rows/cells/output) and is process-global/mutable via `csv.field_size_limit(new_limit)`, so if used it must be set explicitly and predictably (not left at the library default) rather than assumed.
- **A streaming reader CAN bound memory while honoring quoted multi-line fields**, provided the row/cell/output budget charges happen incrementally per LOGICAL row (mirroring XLSX's `ProjectionBudget.charge_row/charge_cells/charge_output`, `xlsx_bounds.py:342-392`) rather than trying to pre-validate the raw byte structure before parsing.

### Q5 — Memory bound

Confirmed by reading `xlsx_bounds.py:1-102` and `xlsx_parser.py`'s docstring (lines 41-101): XLSX's THREE layers are (1) `archive_bounds.assert_decompression_within_bounds` — zip/OOXML-specific, **irrelevant to CSV** (no zip container); (2) `assert_shared_strings_within_bounds` resolved via `[Content_Types].xml` — **irrelevant to CSV** (no shared-strings table, no OOXML manifest); (3) `ProjectionBudget` (rows/cells/output bytes) — **directly analogous and reusable in shape** for CSV.

What CSV plausibly needs instead, by amplification shape:
- **Input byte cap** — a `csv_max_upload_bytes`/`csv_max_input_bytes`-style cap, mirroring `json_max_input_bytes` (`settings.py:305`) more than XLSX's container cap, since CSV (like JSON/TXT) is decoded whole into memory by `charset_normalizer.from_bytes(raw)` before any row iteration can begin — there is no cheaper pre-check layer analogous to XLSX's zip-bytes-before-load, because CSV has no compressed container to charge bytes against before decode.
- **A very wide row** (many delimiter-separated fields on one line) — needs its own `charge_cells`-style counter, mirroring D3's column-padding concern, though CSV has no "declared dimension" lie vector (no XML manifest to lie about width) — the amplification here is simpler: `len(row)` from `csv.reader` IS the real field count, not a padded declaration. Still needs a cap so one absurdly wide row (megabytes of commas) doesn't blow past a per-row memory budget.
- **A single enormous quoted field** — needs its own charge (or reliance on `csv.field_size_limit`, set explicitly), per Q4 above; this is the CSV-specific amplification vector XLSX has no analogue for (XLSX cells have a format-level ~32,767-char ceiling that is not attacker-adjustable, per `design.md:472-475`; CSV fields have no such format ceiling at all).
- **Millions of tiny rows** — needs a `charge_row`-style counter mirroring `xlsx_max_rows`, since CSV rows are cheap individually but unbounded in count.
- **Output bytes** — needs a `charge_output`-style counter mirroring `xlsx_max_output_bytes`, for the same reason (C1's rendered line, with header repeated per line, amplifies vs. raw input — this amplification exists for CSV too, arguably worse per-byte than XLSX since CSV input has no XML/zip overhead diluting the ratio).

**Do NOT reuse `archive_bounds`/`[Content_Types].xml`-style resolution for CSV** — explicitly confirmed irrelevant, per the user's own framing and my reading of `xlsx_bounds.py`'s docstring showing those two layers exist ONLY because of OOXML's zip-and-manifest structure.

**All numeric cap values: NOT MEASURED.** Every number in XLSX's `design.md` (D4/D5/D6) came from a dedicated measurement pass (`reference/measurements.md`) this session cannot reproduce (no code execution). A CSV design phase would need an equivalent measurement pass — likely a much smaller one, since CSV has far fewer amplification layers (no shared-strings 6.7x multiplier, no `[Content_Types].xml` DOM-parsing surface) — but "far fewer layers" is reasoning, not a measured number, and should not be treated as settled without its own measurement.

### Q6 — Header detection reusability

**Read carefully** — `xlsx_parser.py:130-155`, `_detect_header(row: tuple[object, ...])`. It is a **module-private function** (leading underscore, no `__all__` export) inside `xlsx_parser.py` — it is NOT currently importable from a shared location; reusing it for CSV requires either (a) extracting it into a shared module (e.g. a new `parsers/tabular_projection.py`) or (b) duplicating the logic into `csv_parser.py`.

**More importantly, the heuristic's core assumption breaks for CSV, and this is a genuine, non-obvious finding**: D-P1's test is `all(isinstance(v, str) for v in non_empty)` (line 147) — this works for XLSX because openpyxl gives TYPED cell values (`int`, `float`, `bool`, `datetime`, `str`, `None`), so a data row of numbers/dates is trivially excluded by the "all str" check. **`csv.reader` NEVER returns typed values — every field is always a `str`** (empty cell is `""`, not `None`). This means for CSV:
1. The "all non-empty values are `str`" branch of D-P1 is **always vacuously true** for every row, data or header — it provides ZERO discriminating signal for CSV, unlike for XLSX where it is the primary filter.
2. The remaining signal is distinctness alone (`len(set(non_empty)) == len(non_empty)`) — but a data row of unique numeric-looking strings (e.g. `"1001", "1002", "1003"` — unique customer IDs) would ALSO satisfy pure distinctness, producing a FALSE POSITIVE header detection that XLSX's typed-cell check would have correctly rejected (numeric cells aren't `str` in openpyxl).
3. The function's `None`-based "non-empty" filter (`v is not None`, line 144) also does not map onto CSV's convention of `""` for empty cells — this needs an adaptation step (treat `""` as empty) before the heuristic logic even applies.

**Conclusion**: D-P1 is reusable as an INSPIRATION (same "distinctness + type-homogeneity" shape) but NOT as-is — CSV needs either an adapted heuristic (e.g., add a numeric-parseability check: a header row is unlikely to be all-parseable-as-int/float, which XLSX gets for free from typed cells but CSV must reconstruct via `str` parsing attempts) or an explicit user-facing setting (e.g., "does this file have a header row?" — many real CSV tools, e.g. pandas' `header=` parameter, punt this decision to the caller rather than sniffing it). This is a genuine open design question the proposal phase should surface, not something safely inherited from XLSX's validated-in-dev heuristic.

`_column_letter` (lines 121-127) IS directly reusable as-is (pure index→letter conversion, no coupling to cell types) if column-letter fallback labels are wanted for a headerless CSV.

`_render_cell`'s type-branching (bool/datetime/date/time, lines 158-173) is **irrelevant for CSV** — every CSV field is already a plain string; there is no type information to recover post-parse (a date column and a numeric column are indistinguishable strings), so C1's rendering for CSV would be simpler than XLSX's (no bool-before-int/datetime-before-date ordering concern) but also strictly less informative (a `datetime` cell in XLSX renders as a clean ISO date; the "same" value in a CSV export is whatever string Excel happened to write, unnormalized).

### Q7 — MIME variants

**Read**: `apps/backend/src/mobeats_kb/api/routers/sources.py:771-791` — `content_type` is an **explicit multipart form field** (`form["content_type"]`), NOT sniffed from the HTTP request's actual `Content-Type` header or from any server-side file-content inspection. It is validated with `if content_type not in parsers.list_supported_types(): raise HTTPException(415, ...)` (line 790-791) — an exact string match against the registry.

**Read**: `apps/frontend/components/organisms/CreateSourceForm.tsx:106-126`, `deriveContentType(file, formats)` — the frontend derives this field client-side: first tries `file.type` (the browser's OWN MIME sniff for the picked `File` object) matched against the live `/formats` registry (line 115), and if that fails, falls back to **file-extension matching** against each format's registered `extensions` list (lines 118-122) — e.g. if `_FORMAT_META["text/csv"] = ("CSV", (".csv",))` is added, a browser reporting `file.type === "application/vnd.ms-excel"` for a `.csv` (a real, documented Windows/IE behavior for CSV MIME sniffing) would MISS the first match but SUCCEED via the extension fallback, deriving `"text/csv"` correctly regardless of what the browser's own sniff produced.

**Consequence**: for the packaged frontend flow, MIME variants ARE handled — extension fallback makes the actual browser-reported MIME largely irrelevant, PROVIDED `.csv` is registered as an extension in `_FORMAT_META`. This is a materially different risk profile than "a parser registered only for text/csv that never receives that MIME" — it would only be a real problem for (a) a raw/direct API caller (curl, Postman, a script) that hardcodes a different content_type string than `"text/csv"`, since the backend's 415 check is an EXACT match with no aliasing, or (b) if the frontend's extension list for CSV were ever wrong/missing. Whether to also alias `application/vnd.ms-excel`/`application/csv` server-side (multiple registry keys mapping to the same `CSVParser` instance, exactly like `text/markdown` currently aliases to the same `TXTParser` singleton at `parser_factory.py:79`) is an open product question for the proposal — the frontend doesn't strictly need it, but external/API-only tenants would.

### Approaches

**A. Parser library**

1. **stdlib `csv` module** (reader/DictReader over decoded text)
   - Pros: zero new dependency; already-proven pattern for reusing `charset_normalizer` (already a prod dependency); smallest new attack surface; no version-pin/lxml-style standing-condition risk like XLSX's D5.
   - Cons: delimiter sniffing and encoding are still separate concerns to solve (stdlib `csv` doesn't do either); `csv.Sniffer`'s reliability limits (Q2) must be designed around explicitly, not assumed away.
   - Effort: Low (parser primitive) + Medium (bounds/budget layer, header-heuristic adaptation).

2. **Third-party CSV library** (e.g. a Rust-backed or more permissive dialect-detecting library)
   - Pros: potentially more robust dialect/delimiter detection out of the box; possibly faster for very large files.
   - Cons: new dependency (new import-linter confinement entry, new supply-chain surface, potentially a new "standing condition on library internals" like XLSX's openpyxl/lxml/iterparse chain — the exact kind of hidden-coupling risk this repo's design docs go to great lengths to pin down); unclear whether any such library's benefit outweighs stdlib `csv`'s "already sufficient" case for line-delimited tabular text (unlike XLSX, which genuinely needed a real OOXML/zip-aware library).
   - Effort: Medium-High (dependency vetting + same bounds work as option 1).

3. **Hand-rolled line splitter** (not a real csv.reader)
   - Pros: none identified — this is exactly the naive trap Q4 describes.
   - Cons: breaks on any quoted embedded newline or delimiter; explicitly rejected shape, not a real option.
   - Effort: N/A — not viable.

**B. Delimiter strategy**

1. **`csv.Sniffer`, best-effort, no fallback beyond an error** — simplest, but per Q2 can silently guess wrong (not just fail loud) on ambiguous samples; "silent wrong guess" is a worse failure mode than "loud reject."
2. **Configured default (e.g. comma) + `csv.Sniffer` as an optional override / confidence check** — safer default UX (never silently wrong on samples where sniffing under-performs comma is right most of the time for US/international exports), but requires deciding what "sniffing disagrees with the default" should do (trust default? trust sniff? require an explicit per-source setting?).
3. **Require-and-fail-clearly** — surface the field to the caller (e.g. a `delimiter` field on upload, defaulting to comma, with a clear `ParseError` if actual rows don't parse consistently at the given delimiter) — most explicit and safest, but changes what a user must supply to ingest a semicolon/tab CSV (a UX change the user should decide on, per the prompt's constraint).

Effort is comparable (Low-Medium) across all three; the real difference is failure-mode UX, which is a product decision, not an engineering one.

**C. Encoding strategy**

1. **Reuse `charset_normalizer.from_bytes` verbatim, TXTParser-style** — Pros: proven code path already in production, same tie-break logic already handles the ñ/é/ï Western-European gotcha, zero new dependency. Cons: the BOM-in-first-header-cell interaction (Q3) needs its own explicit test, since TXT has no structurally-significant first token to expose that bug.
2. **Detect + require UTF-8, fail clearly on anything else** — Pros: simplest, most predictable; Cons: actively hostile to the exact "Latin-1/cp1252 Excel export" case the prompt calls out as a real-world CSV pain point — this would regress relative to what TXT/MD already support today.
3. **Require UTF-8 only, no detection at all** (strictest) — same con as #2, amplified; rejected as a real option given the prompt's explicit framing of Excel-export encodings as a must-handle case.

Approach 1 is the only one that doesn't reduce existing capability vs. TXT/MD; it is flagged as low-effort BECAUSE the code already exists and is a production dependency — but the BOM-header interaction still needs a dedicated test regardless of which encoding approach is chosen.

### Recommendation

Not making one — per the prompt's explicit instruction, these are user decisions (delimiter strategy and encoding strategy directly change what a user must do to get their file ingested). The strongest LOW-RISK, LOW-NEW-SURFACE combination this exploration surfaces, without endorsing it as final: stdlib `csv` (Q1) + `charset_normalizer` reused verbatim (Q3/encoding option 1) + a `ProjectionBudget`-shaped bound with row/cell/single-field/output charges (Q5) + mandatory `rag/tabular_formats.py` classification (cross-change dependency) + an EXPLICIT, not-yet-solved header-heuristic redesign for CSV (Q6) + a proposal-level decision on delimiter strategy (Q2, three real options, no default assumed here).

### Risks

- **New dependency**: NOT needed for the parsing primitive (stdlib `csv` suffices) or for encoding (`charset_normalizer` is already a production dependency — `pyproject.toml:58`, confined to `infrastructure/parsers/` via import-linter `pyproject.toml:288`). A new dependency would only enter the picture if the user explicitly wants a third-party CSV/dialect library (Approach A2) — not evidenced as necessary by anything read this session.
- **Upload endpoint `content_type` mechanism**: it is an explicit multipart FORM FIELD (`form["content_type"]`, `sources.py:774,785`), validated by EXACT match against `parsers.list_supported_types()` (`sources.py:790-791`) — never sniffed from the HTTP transport `Content-Type` header. The frontend derives it via `deriveContentType` (`CreateSourceForm.tsx:114-126`): `file.type` match first, extension-list fallback second — so browser MIME variance for `.csv` (`application/vnd.ms-excel`, `application/csv`, `text/plain`, etc.) is largely absorbed by the extension fallback FOR THE PACKAGED FRONTEND, provided `.csv` is registered in `_FORMAT_META`. Direct/API-only callers sending a non-`text/csv` string would still 415 unless that MIME is separately aliased in `_REGISTRY` (like `text/markdown` aliases to `TXTParser`, `parser_factory.py:79`) — an open product question for the proposal.
- **Tripwire**: `tests/unit/rag/test_tabular_formats.py::test_every_registered_content_type_is_tabular_or_explicitly_excluded` asserts `registry_keys - (TABULAR_CONTENT_TYPES | _NON_TABULAR_CONTENT_TYPES) == set()`. Registering `text/csv` in `_REGISTRY` without adding it to one of those two sets makes this FAIL immediately — MANDATORY scope, not an afterthought, and the correct/intended consequence is that aggregate queries over CSV sources get declined by the guard once classified tabular.
- **Header heuristic (Q6)**: XLSX's D-P1 heuristic's core discriminator (`all(isinstance(v, str)...)`) is **vacuous** for CSV since `csv.reader` never yields anything but `str` — reusing it as-is would be materially weaker than for XLSX and could misclassify a data row of unique numeric-looking strings as a header. This needs explicit design attention, not a copy-paste.
- **BOM-in-header interaction**: NOT MEASURED / not found tested anywhere in this session's reads — a UTF-8-BOM CSV export could leak `﻿` into the first header cell's string, silently breaking header matching/distinctness if unhandled.
- **All numeric caps**: NOT MEASURED — no measurement pass exists for CSV analogous to `reference/measurements.md` for XLSX/JSON. A design phase would need its own measurement pass before committing cap values.
- **Sizing/docstring-convention overrun**: per the stated lesson from the prior two changes (XLSX 596→876 lines, tabular-aggregation-guard ~280→507), any size forecast for this change should explicitly budget for this repo's per-module design-rationale docstring convention, observed firsthand in `xlsx_parser.py`, `xlsx_bounds.py`, and `tabular_formats.py` this session.
- **`csv.Sniffer` reliability**: `[STDLIB KNOWLEDGE, UNVERIFIED THIS SESSION]` — documented failure modes (single-column files, delimiter chars appearing in unquoted text, no confidence signal) mean it cannot be the sole, silent delimiter strategy without a documented failure mode.

### Ready for Proposal
Yes — with the explicit caveat that delimiter strategy (Q2) and encoding strategy (Q3) are user decisions this exploration deliberately did not resolve, and that the header-detection heuristic (Q6) needs real design attention rather than a direct port from XLSX.
