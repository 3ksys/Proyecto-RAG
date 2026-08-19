# Archive Report: Ingest `text/csv` (CSV source type)

**Change**: `ingest-csv-source-type`
**Mode**: hybrid (Engram + filesystem, both halves written)
**Archived by**: `sdd-archive` executor, 2026-08-18

> **Folder move note**: this executor has Read/Edit/Write/Glob + Engram tools only — no Bash. The
> spec merge and this report are complete; the orchestrator performs the filesystem move
> `openspec/changes/ingest-csv-source-type/` → `openspec/changes/archive/ingest-csv-source-type/`
> (no date prefix, matching the existing convention set by `ingest-xlsx-source-type`,
> `tabular-aggregation-guard`, `source-duplicate-detection`). This report does NOT claim that move
> was performed.

## Traceability — Engram observation IDs

| Artifact | Observation ID | Title |
|---|---|---|
| Proposal | #2042 | `sdd/ingest-csv-source-type/proposal` |
| Spec (delta) | #2043 | `sdd/ingest-csv-source-type/spec` |
| Design | #2045 | `sdd/ingest-csv-source-type/design` |
| Tasks | #2046 | `sdd/ingest-csv-source-type/tasks` |
| Verify report | #2050 | `sdd/ingest-csv-source-type/verify-report` |

No `sdd/ingest-csv-source-type/review/*` topics and no content-bound `receipt.json` exist for
this change. The `review-risk` lens and both scoped-fix-validator rounds were orchestrated
directly (documented in `apply-progress.md`), not through native review tooling — there is no
receipt to validate and no durable receipt reuse for this lineage.

**Important timing note on the verify-report**: Engram #2050 and the file
`reviews/verify.md` reflect the state of the change AT THE FIRST VERIFY PASS — before the
`review-risk` lens ran and before both correction rounds described below. That first pass is
genuinely "0 CRITICAL, 1 WARNING, 1 SUGGESTION" as recorded; it is not stale or wrong, it is
simply earlier in the timeline than the CRITICALs this report also documents. The authoritative
final state is `apply-progress.md`'s "Status" and "SCOPED-003 sweep" sections, both read in full
for this report.

## Task Completion Gate

`tasks.md`: 22/23 tasks checked. The one unchecked task is 4.2 (full local
`KB_REQUIRE_INTEGRATION=1uv run pytest` integration run), deliberately deferred to CI by explicit
orchestrator speed-posture override, recorded in `tasks.md`'s own task text, in
`apply-progress.md`, and in `reviews/verify.md`'s completeness table. This is not a stale
checkbox for completed work — it is an intentionally-not-executed local step whose authoritative
substitute (GitLab CI's `test:backend` with pre-warmed services, `test:backend:memory`,
`test:frontend`) is the standing protocol for this repo, consistent with the precedent already
set on the XLSX change. Archive proceeds without reconciling this checkbox to `[x]`, since it was
never claimed complete — it is honestly recorded as deferred.

No CRITICAL issues remain open in the verify report, and the two CRITICALs found by the separate
`review-risk` lens (see below) were both fixed with real RED-to-GREEN evidence and are CLOSED,
not outstanding. Archive is not blocked.

## Spec Merge

**Merged into**: `openspec/specs/text-parsers/spec.md` (existing main spec — the only capability
this change touches, per the proposal's explicit decision NOT to create a dedicated
`csv-ingestion-memory-bound` capability; CSV's caps are parse-loop parameters folded into the
`csv-projection-bounds` requirement, not a format-specific pre-parse layer).

Two requirements added (`ADDED` only, no `MODIFIED`/`REMOVED`, fully additive like the three
prior deltas in this file's chain): `csv-parser` (#7) and `csv-projection-bounds` (#8). The
Procedencia table, the requirement→origen map, and the metadata-inheritance section were all
updated to reflect the 4th change in the chain and the new requirement count (6 → 8).

**CONFIRMED — the corrected text was merged, not the original proposal-stage wording.** The
delta file on disk at `openspec/changes/ingest-csv-source-type/specs/text-parsers/spec.md`
already carried the corrected language when this phase read it (verified by direct read before
merging):

> "It MUST detect the field delimiter by counting each candidate of a CLOSED candidate set
> outside quoted spans, falling back to comma when detection fails... It **MUST NOT** use
> `csv.Sniffer`: its regex heuristic backtracks catastrophically on crafted input (measured at
> 13.7-15.3 s of synchronous worker time from a 64 KiB upload) and was removed as a
> resource-exhaustion vector."

This is the exact text now present in `openspec/specs/text-parsers/spec.md`'s `csv-parser`
requirement. The original proposal-stage `MUST` (detect via `csv.Sniffer`) was NOT resurrected
from any other artifact (proposal.md, design.md, or the Engram spec observation #2043's mirror
text) — all of which still show the pre-correction wording in their own historical text, since
those are point-in-time artifacts and are not themselves rewritten. Only the live delta file and
now the merged main spec carry the corrected `MUST NOT` language. A dedicated reconciliation
blockquote was added under `csv-parser` in the main spec, plus a top-of-file note and an
"Observaciones registradas al archivar" entry (#4), explaining why the correction happened
before this merge and why the scoped fix-delta validator escalated on the unapplied delta text
specifically.

Two additional legitimate spec/implementation reconciliations (already accepted during
`sdd-verify`, not disputed) were also carried into the merged spec's blockquotes: "field bytes"
→ `csv_max_field_chars` (CPython counts characters, not bytes); "several columns" → ">= 1
consistently-typed mismatch column" for header detection (two would false-reject the common
`producto, categoria, precio` shape). Neither changes observable behavior described in the
requirement text.

The corrected `csv_max_output_bytes` value (75,497,472 B / 72 MiB, up from the original
37,748,736 B / 36 MiB) and the two-branch ceiling (166.0 MiB / 253.1 MiB, 15.6% margin in
isolation; ~269 MiB / ~10.3% margin under the SCOPED-002 joint shape) are recorded in the new
metadata table, not silently left at the stale figure.

## Dev Validation Evidence (recorded, not re-verified this phase)

- Source `Liquidaciones en tramite cuenta 303` ingested Manual/Completado, **77 chunks**.
- A targeted lookup returned **-3680958.16**, exactly correct, plus the right
  fecha/tipo/número/detalle/comprador from the same row, CSV cited.
- **Stronger than it looks**: in that row `Acumulado` and `Imp.Origen` hold the SAME value, so
  the model had to discriminate by LABEL, not by number — validating the C1 column-name-locality
  design choice against real data, not a synthetic fixture. Accents survived end to end
  ("Deducción Comercial").
- **Only 1 of 10 retrieved fragments came from the CSV, and it was enough**, because each C1 row
  is self-describing. Under the rejected C3 passthrough alternative, that fragment would have
  been bare values and the answer impossible.

## Open Items Carried Forward (do not close silently)

1. **Ranking/retrieval quality is the weakest layer, now a named backlog priority.** Badge 0.50
   with 9 of 10 fragments from irrelevant sources on the dev validation query; the answer was
   right because one fragment was self-sufficient, NOT because search worked. The collision is
   genuine, not spurious — the XLSX sibling source really does contain overlapping
   `Liquidación` rows and `303 FACTURA` details.
2. **Guard coverage gap on ordering/extremum questions.** A prior attempt asking for "el primer
   registro" returned "no hay información suficiente" at 0.50. Such questions need all 77 chunks
   (or specifically the first) exactly as a total does, but they are not sums/counts/averages, so
   the intent classifier marks them `query`, not `aggregate`, and the aggregation guard does not
   decline them — the data was present, the mechanism could not reach it. A fix is plausibly
   small (widen the aggregate-intent definition) but tensions with the guard's deliberate
   query-biased tiebreak that avoids over-refusal — must be measured against the guard's
   near-miss suite before changing.
3. **Two projection-quality items.** A header with an EMPTY column name (e.g.
   `...,Contrato,,Imp.Origen`, where the unnamed column holds the currency) is labelled by column
   letter, producing `L: ARS` — honest but useless for retrieval. An empty cell is omitted
   entirely rather than rendered as an explicit absence — decision D-P6, taken WITHOUT user
   confirmation, and arguably wrong for accounting data where "Debe: 0" and "Debe absent" carry
   different meaning.
4. **SCOPED-002.** Branch B's `W` term understates the joint shape; the real ceiling margin under
   that combined shape is ~10.3% rather than the isolated 15.6% figure. Disclosed in `design.md`,
   does not breach the 300 MiB ceiling, deliberately not re-derived (the validator's own framing:
   a full constrained joint-optimization would be a materially larger undertaking than this
   change's scope).
5. **Three review angles were never swept.** Reliability, resilience, and readability lenses
   never ran — only `review-risk` did, per the recorded review-tier exception. The single lens
   recorded this limitation itself.

## Process Facts (recorded honestly, not smoothed over)

- **Speed posture, by user directive**: Standard TDD instead of the project's `strict_tdd: true`
  default (one deliberate exception: task 2.7's per-fragment charge received a real observed RED
  before GREEN). No dedicated measurement pass. No XLSX-scale attack corpus (CSV has no zip, no
  shared-strings table — a smaller attack surface by construction, not merely an accepted cut).
  **No ceiling test** — the 300 MiB ceiling is an analytical bound, never verified by an actual
  memory-pressure test.
- **Two recorded exceptions**, both in `tasks.md`'s Delivery decision block: (1) `size:exception`
  — production lines landed far above the ~410-480 forecast, at a final ~851 authored production
  lines after both correction rounds (584 at initial apply → 765 after round 1 → 851 after round
  2); (2) a **review-tier exception** — the repo's rules escalate anything over 400 authored
  production lines to the full 4R lens set; this change ran **ONE lens** (`review-risk`) instead,
  under the user's standing speed-over-depth directive.
- **The single lens found two CRITICALs**, both independently confirmed by direct execution
  (not trusted on the reviewer's word alone): (1) `charge_output` charged UTF-8-encoded byte
  length while CPython actually retains PEP 393 UCS-4 `str` bytes whenever any character is
  astral — measured exactly 4.00x, so a 36 MiB cap permitted ~144 MiB resident; (2) the
  `csv.Sniffer` DoS vector — measured 13.7-15.3 s of synchronous worker time from a 64 KiB
  crafted upload on a `max_jobs=1` worker, where synchronous sections defeat `job_timeout` per
  this repo's own documentation.
- **The scoped fix-delta validator escalated TWICE, both times correctly, both resolved under
  explicit maintainer authorization**: first, because the Sniffer replacement's first draft
  rejected valid semicolon-delimited CSVs containing a multi-line quoted cell — exactly the
  es-AR Excel population this change targets — caused by splitting on physical rather than
  logical lines; second, on the spec delta's unapplied `MUST` (still mandating `csv.Sniffer`)
  described above, which would have archived a durable normative requirement for the exact API
  the security fix removed had this phase not corrected it before merging.
- **No content-bound `receipt.json` exists** for this change — the `review-risk` lens and both
  scoped-fix-validator escalations were orchestrated directly, not via native review tooling.
  This report makes no claim of receipt validation or durable receipt reuse.

## Test Evidence (cited, not re-run this phase — per explicit time-budget instruction)

- Four static gates green at every checkpoint (initial apply, round 1, round 2): `ruff check`,
  `ruff format --check` (291 files), `mypy src` (138 files, 0 issues), `lint-imports` (3
  contracts kept, 0 broken).
- 73 CSV-scoped/related focused tests green at final state (39 CSV-specific + 82 combined focused
  run across `test_text_parsers.py`, `test_tabular_formats.py`, `test_formats_contract.py`,
  `test_aggregate_guard_node.py` after the aggregate-guard parametrization addendum).
- The full non-integration unit suite: **1145 passed, 0 failed** at an earlier checkpoint in this
  change (656.72s), zero regressions anywhere in the codebase from this change.
- The full integration suite (`KB_REQUIRE_INTEGRATION=1 uv run pytest`) is deferred to GitLab CI
  by standing protocol — `test:backend` (pre-warmed services), `test:backend:memory`,
  `test:frontend` remain the authoritative full-suite gate before merge. Not run locally, by
  explicit instruction, both in this phase and throughout apply/verify.

## Follow-On

**Roadmap item 3 (ingestion formats) CLOSES with CSV.** Markdown, JSON, XLSX, and CSV are all
shipped. PPTX and OCR are postponed by explicit user decision — not abandoned, not forgotten.

**Next priority: the web platform UI redesign.**

When PPTX/OCR are resumed, they inherit ready work from this change and its predecessors, not a
blank slate:
- The OOXML decompression bound pattern (from XLSX, applicable to PPTX's zip structure).
- The attack-corpus construction pattern (from XLSX).
- The ceiling-corpus / two-branch `max()` derivation pattern (from XLSX and this change).
- The C1 row/fragment projection convention (shared across XLSX and CSV, likely reusable for any
  tabular signal PPTX tables might carry).
- The obligation that any new tabular format MUST be classified in `TABULAR_CONTENT_TYPES` or
  the `test_tabular_formats.py` drift gate fails closed — by design, not a bug to route around.

## Result

- Main spec updated: `openspec/specs/text-parsers/spec.md` (6 → 8 requirements, fully additive).
- This report and its Engram mirror (`sdd/ingest-csv-source-type/archive-report`) are the audit
  trail of record for this change's closure.
- Folder move to `openspec/changes/archive/ingest-csv-source-type/` is pending — performed by the
  orchestrator, not this executor (no Bash tool available in this phase).
