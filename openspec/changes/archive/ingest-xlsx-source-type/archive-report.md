# Archive Report: ingest-xlsx-source-type

**Change**: `ingest-xlsx-source-type`
**Mode**: hybrid (Engram + OpenSpec filesystem)
**Date**: 2026-08-18
**Git state**: merged to `dev` at `747bdf3` (merge of `feat/ingest-xlsx-source-type`, commits
`092b87e`, `05e4ffb`, `827da72`), image `dev-747bdf34`, working tree clean. Validated in `dev`
with real data. This report closes the SDD cycle for a change already shipped — it does not
decide whether to ship.

**Archive folder move**: NOT performed by this agent (no Bash access). The orchestrator must
move `openspec/changes/ingest-xlsx-source-type/` to
`openspec/changes/archive/2026-08-18-ingest-xlsx-source-type/` after this report is written.

## Artifact Traceability (Engram observation IDs)

| Artifact | Engram topic | Observation ID |
|---|---|---|
| Proposal | `sdd/ingest-xlsx-source-type/proposal` | #1992 |
| Spec (delta) | `sdd/ingest-xlsx-source-type/spec` | #1994 |
| Design | `sdd/ingest-xlsx-source-type/design` | #1997 |
| Tasks | `sdd/ingest-xlsx-source-type/tasks` | #2000 |
| Apply progress | `sdd/ingest-xlsx-source-type/apply-progress` | #2004 |
| Verify report | `sdd/ingest-xlsx-source-type/verify-report` | #2008 |
| Archive report (this file) | `sdd/ingest-xlsx-source-type/archive-report` | written below |

The review ledger (`openspec/changes/ingest-xlsx-source-type/reviews/ledger.md`) has **no
Engram mirror** — it was authored as a file artifact only, consistent with its own provenance
note (no native review tooling was used, so there is no receipt/transaction pipeline to persist
to Engram either).

## Task Completion Gate

`openspec/changes/ingest-xlsx-source-type/tasks.md`: all 11 phases, every checkbox `[x]`
(40 sub-items across Phases 1-11, plus the Deferred section resolved as DISJOINT/no-action).
No stale unchecked implementation tasks. Gate passes without reconciliation.

## Review Receipt Gate

**No content-bound `receipt.json` exists for this change.** The 4R review was orchestrated
directly with the four lens agents rather than through the native review-transaction tooling,
as `reviews/ledger.md` states explicitly in its own "Provenance note" section. The archive gate
therefore has nothing to validate through `review-validate`; this archive proceeds on the
documented review evidence instead (ledger, verify report, final test run), stated here plainly.
**This is not a receipt-validated archive** — no durable receipt reuse is claimed.

Review outcome recorded in the ledger: 3 BLOCKER + 4 CRITICAL findings, all `deterministic`,
all `corroborated` and `FIXED`; one scoped fix-delta validation with verdict `approve` (two
`info` rows raised and closed). Zero CRITICAL findings remain — the Strict-vs-OpenSpec archive
policy's hard block on CRITICAL issues does not apply here.

## Spec Merges Performed

### 1. `text-parsers` — merged into existing main spec

File: `openspec/specs/text-parsers/spec.md` (existing — third change merged into this chain,
after `bloque-3-api-ingesta` and `web-source-upload-and-delete`).

- Added `### Requirement: xlsx-parser` (1 ADDED requirement, 9 scenarios) to the `## Requirements`
  section, verbatim from the delta, preserving the existing Given/When/Then style used by the
  chain's most recent prior entry.
- Updated the file's provenance header, `Procedencia` table, and `Mapa requirement → origen`
  table to include `ingest-xlsx-source-type` as the third link in the chain (now 6 total
  requirements).
- Added a `Metadata inherited from ingest-xlsx-source-type` table recording design/review
  references and the dev-validation summary (see below).
- Updated the header-row heuristic scenario's tag from "working assumption ... not
  user-confirmed" to "validated by dev evidence on real data ... not a formal user-confirmed
  product decision" — an explicit, disclosed status update, not a silent promotion to a
  confirmed product decision. Recorded the exact reasoning in a new "Observaciones" entry
  (point 3).
- Left the all-empty-workbook scenario's tag **unchanged** (still "not user-confirmed") — no
  empty workbook was tested in dev.
- No requirement was removed or condensed; all 3 deltas in this capability's chain remain
  purely `ADDED`.

### 2. `xlsx-ingestion-memory-bound` — new capability, created

File: `openspec/specs/xlsx-ingestion-memory-bound/spec.md` (did not exist before this archive;
there is no prior `json-ingestion-memory-bound` directory in `openspec/specs/` to mirror layout
from, so the simpler "new, non-merged capability" convention used elsewhere in this repo, e.g.
`text-sanitization/spec.md` and `source-duplicate-detection/spec.md` — `# Spec: {name}` /
`## Purpose` / `## Requirements`, no procedencia table — was followed instead).

- The delta IS the full spec (no existing main spec to merge into); copied its 6 requirements
  and all 12 scenarios verbatim, including their assumption language.
- Appended an "Archived — provenance and post-merge status" section carrying: origin file
  reference, review evidence summary, the verified ceiling formula/margin, and the open items
  below (OQ-1 partial closure caveat, SCOPED-002 estimate, the row-integrity follow-up signal,
  and the adjacent aggregation-hallucination limitation as explicitly out-of-scope context).

## Dev Validation Evidence (post-merge, in `dev`)

- **C1 row projection: VALIDATED.** Query for the `Saldo` of movement `Registro 1800036901`
  returned `-1039568088.52`, matching the spreadsheet's row 2 column I exactly — correct column
  selected among four numeric siblings (Debe, Haber, Saldo, Imp. origen), correct row's date and
  detail carried along. Confidence 0.98.
- **D-P1 (header-row heuristic): VALIDATED on real data.** A summary query enumerated the
  real column names, not the `_column_letter` fallback. Previously tagged not-user-confirmed;
  now has dev evidence. Spec tag updated to reflect this (see merge notes above) without
  claiming a formal user-confirmed product decision.
- **D-P7 (date rendering): VALIDATED.** Dates render as `14/08/2026`, no `00:00:00` suffix.
- **D-P4 (all-empty workbook -> `no_text_extracted`): still NOT validated.** No empty workbook
  was tested. Tag left unchanged in the spec — remains an unconfirmed working assumption.

## Open Items Carried Forward

1. **OQ-1 — partially closed, NOT fully validated.** Real Linux `VmHWM` now exists: worker
   baseline RSS 410.5 MiB, `peak_process` after the XLSX job 481.2 MiB (70.7 MiB over baseline),
   ~1,055 MiB free against the 1536Mi pod limit, zero OOMKills, zero restarts — but that
   spreadsheet produced only 216 chunks in 10.71s, a small workbook. The 300 MiB tracemalloc
   ceiling describes an AT-CAP workbook (up to `xlsx_max_rows` 220,000 and
   `xlsx_max_output_bytes` 80 MiB), so the ceiling itself remains **NOT validated** against the
   pod limit. Closing it needs a workbook near the caps (~200,000 rows x 12 columns) measured
   on Linux. The 70.7 MiB figure must not be read as evidence the ceiling holds.
2. **SCOPED-002** — the deep-nesting `[Content_Types].xml` ceiling cost remains an estimate
   (nearer 10 MB than the declared 1 MiB floor per the ledger); the bypass itself was closed
   structurally (every element charged at any depth).
3. **Row-integrity follow-up signal, inconclusive.** One dev answer flagged `Retención de IVA
   (información incompleta en el fragmento)`, showing 3 of 12 fields — suggests a possible
   chunk-boundary cut despite the terminal-period snap the C1 projection relies on. The next
   chunk may hold the row complete and simply wasn't retrieved by top-k search — not confirmed
   either way. Matters directly to `ingest-csv-source-type`, which will reuse the same C1
   projection and would inherit the issue if real.
4. **`ignore=400` breadth** (low severity, pre-existing, NOT caused by this change):
   `ensure_index()` passes `ignore=400` for `ResourceAlreadyExistsException`, which also
   swallows mapping/settings errors. Observed during dev log review; recorded as noted debt.

## Final Evidence (from review/verify)

- `KB_REQUIRE_INTEGRATION=1 uv run pytest` on the final tree: **1416 passed, 1 skipped, exit 0**,
  2269.68s, coverage 89%.
- Memory-ceiling suite (`-m memory`, 7 entries): 7 passed, 885.28s.
- `ruff check`, `ruff format --check` (275 files), `mypy src` (131 files), `lint-imports`
  (3 contracts): all green.
- Review outcome: 3 BLOCKER + 4 CRITICAL, all closed; scoped fix-delta validator returned
  `approve`.
- Delivered: ~876 production lines, ~2311 test lines, one PR with `size:exception` recorded,
  four commits.

## Follow-on Context (not part of this change's scope)

- Next changes in the roadmap: `ingest-csv-source-type` (reuses the C1 projection — open item 3
  matters directly), then `ingest-pptx-source-type`, then OCR.
- A separate, higher-priority change is being opened for tabular-aggregation hallucination: a
  "total debits"-style query answered at confidence 0.90 with a result an order of magnitude
  off, because retrieval returns top-k chunks, never all rows. This affects JSON ingestion
  equally and is **not a defect of this change** — recorded here so a future reader does not
  mistake it for an XLSX-specific gap.

## SDD Cycle Status

Proposal -> spec -> design -> tasks -> apply -> verify -> archive: all phases complete. Change
is live in `dev`, validated with real data, specs merged, review evidence documented without
receipt-validation claims. Ready for the orchestrator to perform the filesystem archive move.
