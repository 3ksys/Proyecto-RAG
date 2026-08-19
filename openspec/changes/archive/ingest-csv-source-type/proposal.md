# Proposal: Ingest `text/csv` (CSV source type)

> Read `exploration.md` in this folder first (also Engram `sdd/ingest-csv-source-type/explore`).
> It holds the verified current state, the file-by-file contract surface, and the enumerated
> amplification vectors. This proposal states intent, scope, the frozen decisions, the
> deliberate speed deviations, and what each later phase owns.

## Speed posture — declared, not silent

This is the **last ingestion format** before the roadmap pivots to the UI redesign, and CSV is
the simplest of the set (no container, no manifest, no vendor SDK). The user directed
**development speed over test depth**. Four deliberate deviations, recorded here so none of
them silently becomes the new default:

| Deviation | From | Rationale |
|---|---|---|
| **Standard TDD, not Strict** | `openspec/config.yaml:22` `strict_tdd: true` | Explicit one-change deviation. The project default is unchanged. |
| **One review lens, not 4R** | XLSX ran full 4R | Pre-classified **MEDIUM**: a new leaf parser in the registry, not a chokepoint like `rag/graph.py`; no auth/permissions/payments/data-loss surface; expected well under 400 authored production lines. Repo rule gives exactly ONE dominant-risk lens for Medium. |
| **No measurement pass** | XLSX ran three | Caps are derived **analytically** below and labelled `NOT MEASURED — conservative`. See the honesty line. |
| **No XLSX-scale attack corpus** | XLSX shipped a 524-line corpus builder | That builder existed for OOXML zip bombs and shared-strings tables. CSV has neither a zip container nor a shared-strings table. |

**The line speed does NOT license crossing**: never present an unmeasured number as measured. An
invented "measured" figure escalated a review lineage twice on JSON. Every cap below states its
analytical derivation and is marked `NOT MEASURED — conservative`, with the condition that would
prompt revisiting it.

**Not cut** (cheap, and each protects something else): the `TABULAR_CONTENT_TYPES` tripwire
obligation; the four static gates (`ruff check`, `ruff format --check`, `mypy src`,
`lint-imports`); a thin behavioral spine (registry-resolution pin + enough parse tests to prove
the projection and the bound actually work).

## PRD traceability — with an explicitly named gap

**Anchor: §4.2 *Flujo de Procesamiento*, step 3** (`docs/requirements/prd-knowledge-platform-v1.0.0.md:141`)
— "El parser extrae texto plano según el tipo de archivo (pdf, docx, mp4, mp3...)". This
establishes the parser-per-file-type requirement and its ellipsis genuinely admits an additional
file-type parser. Same anchor the XLSX change used.

**Named gap — §4.1 does NOT cover this.** §4.1 *Fuentes Soportadas — v1* is a table of four
**connector-based sources**; it provides no manual-upload row for documents at all (manual upload
appears only for transcripts and audio/video). Direct `.csv` upload is therefore an **extension of
the PRD's v1 source model, not a literal requirement of it**. Stated deliberately rather than
papered over with a satisfied-looking citation.

**How much weight a PRD citation can bear**: PRD v1.0.0 is stale in places — lines 79, 90, 139,
196 and 426 specify "BullMQ", while the implementation runs **Arq** (`openspec/config.yaml:12`).
PRD sections are traceability context, not a live contract.

**Roadmap position — the honest primary driver**: MD/JSON → XLSX → **CSV**, then the UI redesign.

## Intent

| Driver | Detail |
|---|---|
| Capability gap | `text/csv` is absent from `_REGISTRY` (`parser_factory.py:70-96`), so a `.csv` upload returns **415** today (`sources.py:790-791`). CSV is the most common tabular interchange format users have on hand. |
| Roadmap | Last format before the UI pivot. `parser_factory.py:63-69` already carries the comment "CSV is next on the roadmap". |
| Low marginal cost | No new dependency, no container layer, no vendor SDK. The registry, `/formats`, and the frontend's `deriveContentType` already absorb a new entry. |

## Scope

### In Scope

- `CSVParser` on **stdlib `csv`** + `charset_normalizer` reused from `TXTParser`'s decode path.
- `_REGISTRY["text/csv"]` + `_FORMAT_META["text/csv"]` + `_FORMAT_MAX_BYTES["text/csv"]`, all in the **same commit** (`test_formats_contract.py` drift gate).
- **`"text/csv"` added to `TABULAR_CONTENT_TYPES`** (`rag/tabular_formats.py:16-23`) — mandatory, see the tripwire risk.
- A `csv_bounds.py` `ProjectionBudget`-shaped bound (rows / cells / field bytes / output bytes) + new `csv_max_*` `Settings` fields.
- Header detection by **type inference over following rows**; delimiter by `csv.Sniffer` with a **logged** comma fallback and a single-column sanity check.
- The **RELI-001-lineage registry pin** (two assertions) + parse tests for the projection and each cap.

### Out of Scope

- A dedicated `csv-ingestion-memory-bound` spec (unlike `xlsx-ingestion-memory-bound`). CSV has no format-specific pre-parse layer to spec — the caps are parameters of the parse loop, so they belong in `text-parsers`' `csv-parser` requirement. Speed cut, stated.
- Aliasing extra MIMEs (decided below), `.tsv` as a distinct registry key, a user-supplied `delimiter` upload field, type coercion of CSV values, OCR, retroactive re-scan of ingested sources.
- Frontend changes, `archive_bounds.py`, `xlsx_parser.py` (`_detect_header` is **not** refactored into a shared module — see the frozen decision).
- A measurement pass, an XLSX-scale attack corpus, and full 4R (see Speed posture).

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `text-parsers`: ADDED requirement `csv-parser` — parse behavior, the projection, the four caps, **and** a registry-resolution scenario (not parser-behavior only).

**Deliberately NOT modified**: `aggregate-query-guard`. Its requirements are format-agnostic
("context flagged as tabular-sourced") and its spec already anticipates CSV at `spec.md:216-217`.
Adding CSV to the frozenset is an implementation-level classification, not a requirement change —
but it **is** a user-visible behavior change (see Risk 2).

## Frozen decisions — settled, do NOT re-open

1. **Projection is C1, row-oriented with terminal punctuation.** One line per **logical** row,
   header repeated on every line, each line terminated with real sentence-ending punctuation:
   `Producto: Widget A | Precio: 120 | Stock: 45.`
   **Mechanical, verified**: `ChunkingService` builds `words = text.split()`
   (`application/services/chunking.py:144`) and then tests `words[i][-1] in _SENTENCE_ENDS`
   (`:339`). `_SENTENCE_ENDS` is `frozenset(".!?\n")` (`:71`), but a whitespace-split token can
   **never** end in `\n` — that branch is dead code. Only `.`/`!`/`?` can snap a chunk boundary.
   Terminal punctuation is load-bearing, not cosmetic.
2. **NOT `XLSXParser`** (openpyxl reads OOXML zip containers, not CSV) and **NOT aliased to
   `TXTParser`** the way `text/markdown` is (`parser_factory.py:79`). That is approach C3, already
   rejected for XLSX: the header appears once at the top, so every chunk past the first line loses
   its column names.
3. **Header detection = type inference over following rows.** If row 1 is all non-numeric text
   while several columns in rows 2+ parse as number or date, row 1 is a header.
   XLSX's `_detect_header` (`xlsx_parser.py:130-155`) **cannot** be reused: its discriminator is
   `all(isinstance(v, str) for v in non_empty)` (`:147`), which is **vacuously true for every CSV
   row** because `csv.reader` returns only `str`. Reusing it would leave distinctness as the sole
   signal and misclassify a header-less CSV whose first row holds unique IDs or amounts as a
   header, mislabelling every following line with row 1's data. **Accepted cost**: an all-text CSV
   gives type inference nothing to discriminate on and falls back to the no-header path (column
   letters via `_column_letter`, which *is* reusable as-is).
4. **Delimiter = `csv.Sniffer` with a comma fallback that is LOGGED.** Comma-only was rejected:
   Excel under es-AR exports semicolon CSVs by default. **Accepted risk**: a mis-detected
   semicolon CSV parses as ONE giant column, yielding one label-less line per row — silent,
   surfacing only as bad retrieval later. The fallback therefore needs a **log line, not only a
   span attribute**: the aggregation guard's 4R CRITICAL was exactly a fail-open path whose only
   signal was a span, and `otel_enabled` defaults to `False` in code, in the chart default, and in
   the dev profile. **Proposed hardening** (exploration-flagged, design to finalize): if the
   detected delimiter yields exactly one column across every row while another candidate would
   yield several, that is strong evidence of mis-detection and SHOULD be a hard `ParseError`
   rather than a silent single-column ingest.

## Approach

`CSVParser.parse(raw)` in `infrastructure/parsers/csv_parser.py`:

1. **Input cap** on `len(raw)` before decode.
2. **Decode** by reusing `TXTParser`'s proven path (`charset_normalizer.from_bytes` +
   `_PREFERRED_WESTERN_ENCODINGS` tie-break + UTF-8 `errors="replace"` fallback,
   `txt_parser.py:43-117`). **Strip a leading BOM explicitly** — a UTF-8-with-BOM Excel export
   otherwise leaks `﻿` into the first header cell, breaking header matching. TXT never
   exposed this because it has no structurally significant first token.
3. **Delimiter** via `csv.Sniffer` on a bounded sample → fallback + log + sanity check (decision 4).
4. **Stream** `csv.reader(io.StringIO(text), dialect)` and charge the budget **per logical row**.
   `csv.reader` re-joins physical lines inside an open quoted field, so quoted embedded newlines
   and delimiters are handled correctly **provided** the code never pre-splits with
   `splitlines()`/`split("\n")` and never counts rows via `raw.count(b"\n")` (that miscounts any
   file with embedded-newline fields). A streaming reader **can** bound memory while honoring
   multi-line quoted fields, because the charges are incremental per logical row.
5. **Project** C1 per row (decision 1).

**Why the output cap is the load-bearing one.** Unlike XLSX — where the shared-strings table is a
large cumulative allocation *before* iteration — CSV's only cumulative allocation is the projected
output list. Streaming keeps exactly one row live. So the input cap and the output cap together
bound total memory; the row, cell, and field caps are **pathology guards** that make failure fast
and legible rather than being the primary bound. Rejected outright, per XLSX's precedent: relying
on the global `upload_max_bytes` alone, which repeats the JSON post-mortem root cause.

**Amplification shapes and which need their own charge:**

| Shape | Own charge? | Why |
|---|---|---|
| Millions of tiny rows | Yes — `charge_row` | Rows are individually cheap but unbounded in count. |
| One very wide row | Yes — `charge_cells` | 6 MiB of commas ≈ 6.3M fields; the list of pointers alone is tens of MB. No "declared dimension" lie vector exists (`len(row)` is the real width), so the charge is simpler than XLSX's. |
| One enormous quoted field | Yes — explicit `csv.field_size_limit` | An unterminated opening quote makes `csv.reader` buffer the **entire rest of the file** as one field. This is the only **pre-allocation** guard available, since a budget charge can only run after the field already exists in memory. |
| C1 output amplification | Yes — `charge_output` | Header repeated per line. See derivation below: adversarially this is **quadratic in input size**. |

### Caps — `NOT MEASURED — chosen conservatively`, with derivations

No measurement pass runs for this change. Every value below is derived **analytically** from CSV's
structure or from the producing tool's own format ceilings, and is labelled accordingly. Design
owns finalizing them; it must keep the labels.

| Setting | Value | Analytical derivation | Revisit when |
|---|---|---|---|
| `csv_max_upload_bytes` | 6 MiB | Matches `json_max_input_bytes` (`settings.py:305`, 6,291,456) — CSV, like JSON, is decoded whole before any iteration. Worst-case decode amplification is **4x**: one astral-plane char forces CPython's UCS-4 `str` kind, making every ASCII byte cost 4 → ≤ 24 MiB resident text. | A legitimate business CSV is rejected. |
| `csv_max_columns` | 16,384 | Excel's own hard column limit. A CSV produced by the dominant producing tool **cannot** legitimately exceed it, so this cannot false-reject real data. | A non-Excel producer legitimately exceeds it. |
| `csv_max_rows` | 1,048,576 | Excel's own hard row limit, same reasoning. Reachable within the 6 MiB input cap (≈6 B/row), so it is a real guard, not decoration. | Same. |
| `csv_max_field_bytes` | 131,072 | CPython's `csv.field_size_limit` default, **set explicitly** rather than inherited. 4x XLSX's 32,767-char format ceiling, so no spreadsheet-exported CSV can legitimately exceed it. | A legitimate long-text field is rejected. |
| `csv_max_output_bytes` | 48 MiB | 8x the input cap. C1 output ≈ `rows × (header_bytes + row_bytes)`; realistic data amplifies ~2-4x. The adversarial shape — one very long header row plus many tiny data rows — is **quadratic in input**: 1,000 columns × 3,000-char names (3 MiB header) + 3 MiB of 2-byte-per-field rows (≈1,572 rows) projects to **≈4.6 GiB**. 48 MiB caps that three orders of magnitude below, while leaving headroom for header-heavy-but-legitimate files. | A legitimate header-heavy file is rejected. |

**Gotcha for design**: `csv.field_size_limit()` is **process-global and mutable**. Setting it
per-`parse()` call would race between concurrent worker tasks. Set it **once at module scope** to
the value above and document the global nature.

### MIME variants — decided: register `text/csv` only, no aliases

`content_type` is an explicit multipart **form field** (`sources.py:774,785`) validated by exact
registry match (`:790-791`) — never sniffed from transport headers. The frontend's
`deriveContentType` (`CreateSourceForm.tsx:114-126`) tries `file.type` first and falls back to
**extension matching** against the live `/formats` list, so browser variance (`application/vnd.ms-excel`
for a `.csv` is real Windows behavior) is absorbed for the packaged frontend once `.csv` is in
`_FORMAT_META`.

**Decision: no aliases.** `/formats` is derived from `_REGISTRY` keys with no dedup, so each alias
would surface as a **duplicate CSV row in the UI file picker**, and each would additionally need
its own `_FORMAT_META` entry and its own tabularity decision in the tripwire's two sets. Direct API
callers control the form field and can read the exact string from `/formats`. Reversal cost if
API-only tenants complain: one registry line pointing at the same `CSVParser` singleton, exactly
as `text/markdown` does today.

## Affected Areas

| Area | Impact | Description |
|---|---|---|
| `infrastructure/parsers/csv_parser.py` | New | The parser |
| `infrastructure/parsers/csv_bounds.py` | New | `ProjectionBudget`-shaped budget (4 counters) |
| `infrastructure/parsers/parser_factory.py` | Modified | `_REGISTRY["text/csv"]` + import |
| `infrastructure/parsers/txt_parser.py` | Reused | **No change** — decode path called/mirrored, not modified |
| `rag/tabular_formats.py` | Modified | `"text/csv"` into `TABULAR_CONTENT_TYPES` (**mandatory**) |
| `api/schemas/formats.py` | Modified | `_FORMAT_META` + `_FORMAT_MAX_BYTES` entries, same commit |
| `api/settings.py` | Modified | Five new `csv_max_*` fields with derivation comments |
| `tests/unit/test_text_parsers.py` | Modified | Parse tests + the two pinned registry assertions |
| `tests/unit/test_formats_contract.py`, `tests/unit/rag/test_tabular_formats.py` | Verified green | Both drift gates must pass; neither needs editing if the two sets are updated correctly |
| Ingestion worker (service) | Impacted | Its memory peak is what the bound governs |
| `pyproject.toml`, `uv.lock` | **None** | Stdlib `csv` needs no dependency and no import-linter entry (`forbidden_modules`, `pyproject.toml:260-297`, lists only vendor SDKs — no stdlib module appears). `charset-normalizer` is already production (`:58`) and already confined (`:288`). |
| Frontend, DB schema, Terraform, Helm, OpenAPI | None | No change expected |

## Risks

| # | Risk | Severity | Owner phase | Mitigation |
|---|---|---|---|---|
| 1 | **`TABULAR_CONTENT_TYPES` tripwire fires the moment CSV is registered.** `tests/unit/rag/test_tabular_formats.py:34-50` imports the REAL `_REGISTRY` and asserts every key is in `TABULAR_CONTENT_TYPES` or the test's own `_NON_TABULAR_CONTENT_TYPES`. It fails **closed** by design (`:9-10`). This is a mechanism protecting the just-shipped aggregation guard from going silently blind to a new tabular format — not coverage. | **HIGH** | tasks + apply | Add `"text/csv"` to `TABULAR_CONTENT_TYPES` in the same commit as the registry entry. Non-negotiable scope. |
| 2 | **User-visible consequence of classifying CSV tabular**: aggregate/count questions over a CSV source will be **DECLINED** by the aggregation guard. This is intended and correct, but users may expect spreadsheet-like totals. | Medium | spec (scenario) + release note | Call it out explicitly to the user. Single-cell and filtered lookups still answer (`aggregate-query-guard/spec.md:66-77`). |
| 3 | **Silent delimiter mis-detection** → one giant column → label-less lines → bad retrieval, with no error. | Medium | design | Comma fallback emits a **log line** (not only a span — `otel_enabled` defaults `False`). Single-column sanity check proposed as a hard `ParseError`. |
| 4 | **RELI-001-lineage registry pin.** A registry entry resolving to the wrong or an aliased parser instance would pass the **entire** CSV behavior suite while bypassing the whole bound in production, because behavior tests construct the parser directly. This gap already shipped once on JSON. | **HIGH** | spec (scenario) + tasks (explicit task) | Two lines, non-negotiable: `isinstance(ParserFactory().get_parser("text/csv"), CSVParser)` — **not** merely truthy — and `"text/csv" in ParserFactory().list_supported_types()`. |
| 5 | **All five caps are `NOT MEASURED`.** Analytically derived, not measured. A wrong value either false-rejects legitimate files or leaves real headroom unused. | Medium | design | Labels preserved verbatim in code comments, each with its revisit condition. The dominant memory term (output bytes) has a worked adversarial derivation, so the risk is calibration, not absence of a bound. |
| 6 | **BOM in the first header cell.** A UTF-8-with-BOM Excel export can leak `﻿` into the first column label, breaking header matching. Not tested anywhere today (TXT has no structurally significant first token). | Medium | spec (scenario) | Explicit strip + a dedicated test with a BOM-prefixed fixture. |
| 7 | **All-text CSV falls back to column letters** even when row 1 really is a header — type inference has nothing to discriminate on. | Low | accepted | Accepted cost of decision 3, stated not hidden. Column-letter labels still preserve per-chunk locality. |
| 8 | **Size overrun vs. forecast.** XLSX forecast 600-650 authored production lines and delivered **876**; the aggregation guard forecast ~280 and delivered **507**. The driver is this repo's per-module design-rationale docstring convention. | Medium | tasks | `sdd-tasks` MUST budget the docstring convention explicitly. Estimate: **~330-420 authored production lines** (parser ~150-190, bounds ~90-120, settings ~40-60, registry/meta/frozenset ~20-30), i.e. inside 400 but with thin margin — chained PRs are a live option if the forecast lands High. |

## Rollback Plan

No infrastructure change is proposed (no Terraform, no Helm, no migration, no new dependency).
CSV never reaches production before this change, so there is nothing to un-ingest.

1. Revert `_REGISTRY["text/csv"]` (`parser_factory.py`), the `_FORMAT_META["text/csv"]` and
   `_FORMAT_MAX_BYTES["text/csv"]` entries (`api/schemas/formats.py`), **and** `"text/csv"` in
   `TABULAR_CONTENT_TYPES` (`rag/tabular_formats.py`) — **all in the same commit**. Reverting the
   registry entry alone leaves a stale MIME in `TABULAR_CONTENT_TYPES`, which fails
   `test_tabular_content_types_is_a_subset_of_the_real_registry` (`test_tabular_formats.py:53-63`);
   reverting the frozenset alone leaves the format-contract drift gate red.
2. Delete `infrastructure/parsers/csv_parser.py` and `infrastructure/parsers/csv_bounds.py`.
3. Revert the five `csv_max_*` `Settings` fields.
4. Remove the CSV tests and fixtures, including the two pinned registry assertions.
5. `txt_parser.py`, `archive_bounds.py`, `xlsx_parser.py`, `pyproject.toml`, and `uv.lock` are
   untouched, so nothing rolls back there. No re-scan of ingested sources.

Effect after rollback: `.csv` uploads return 415 again — the pre-change behavior. The aggregation
guard returns to its current two tabular formats. Worker memory returns to its current profile.

## Dependencies

- **No new dependency.** Stdlib `csv` (parsing) + `charset-normalizer`, already a **production**
  dependency (`pyproject.toml:58`) and already import-linter-confined to
  `infrastructure/parsers/` (`:288`). A third-party CSV/dialect library was considered and
  rejected: new supply-chain surface and a new standing condition on library internals, for no
  capability stdlib `csv` lacks.
- Builds on `TXTParser`'s decode path and `xlsx_bounds.ProjectionBudget`'s shape (`:342-392`) as
  the budget pattern to mirror — both reused by imitation, neither modified.
- Depends on `tabular-aggregation-guard` already being merged (it is — `dev`).

## Success Criteria

- [ ] A `.csv` upload ingests end to end and produces chunks; `/formats` advertises CSV with `.csv`.
- [ ] Projection matches C1 exactly, including terminal punctuation, and a test asserts a chunk boundary snaps to a row edge.
- [ ] `"text/csv"` is in `TABULAR_CONTENT_TYPES`; **all four** `test_tabular_formats.py` tests and `test_formats_contract.py` are green.
- [ ] Both pinned registry-resolution assertions exist and fail if the entry is aliased (`isinstance`, not truthiness).
- [ ] A quoted field containing an embedded newline **and** an embedded delimiter parses as ONE logical row, projected on ONE output line.
- [ ] A UTF-8-with-BOM CSV yields a first header label with no `﻿`.
- [ ] A header-less CSV whose first row holds unique IDs is **not** misclassified as a header.
- [ ] Each of the five caps has a test proving it raises `ParseError` naming its own setting; a legitimate mid-size CSV is **not** rejected.
- [ ] The Sniffer comma fallback emits a **log line** observable with `otel_enabled=False`.
- [ ] Every cap in code carries its `NOT MEASURED — conservative` label and revisit condition.
- [ ] `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`, and the full suite green once before commit.

## Proposal question round (execution mode is automatic — could not ask interactively)

None blocks the spec phase; each has a stated working assumption for user review.

1. **Aggregate refusal over CSV** — users uploading a CSV may most want totals, and classifying it
   tabular means the guard declines exactly that. Is declining acceptable for CSV, or should CSV's
   arrival be the trigger to prioritize real aggregation? *Assumption: decline, consistent with
   JSON and XLSX; prioritization is a separate change.*
2. **Single-column sanity check** — hard-fail a CSV that yields one column everywhere when another
   delimiter would yield several, or ingest it with a warning? *Assumption: hard `ParseError` —
   a legitimate single-column CSV is rare, and silent bad retrieval is the worse outcome.*
3. **`.tsv` files** — same parser, different extension. In or out? *Assumption: out; a `.tsv` can be
   uploaded as `text/csv` today and Sniffer detects tab. Revisit if users hit it.*
4. **Per-format upload cap** — does CSV get the tighter 6 MiB (like JSON) or ride the global 25 MiB
   transport cap? *Assumption: tighter 6 MiB, entered in `_FORMAT_MAX_BYTES` so `/formats`
   advertises it and the router enforces it pre-enqueue (the RESIL-001 precedent — otherwise a file
   between the two caps uploads 201, enqueues, and fails in the worker with a misleading
   "corrupted or unsupported format").*
